"""FastAPI backend serving the OptiBot Mini-Clone interactive Web UI."""

from __future__ import annotations

import re
import time
from pathlib import Path
from typing import Any, Literal

from fastapi import FastAPI, HTTPException
from fastapi.responses import HTMLResponse
from google import genai
from google.genai import types
from pydantic import BaseModel, Field

from src.config import SYSTEM_PROMPT, Settings
from src.vector_store import GeminiVectorStoreSync
from web.ui_html import INDEX_HTML

URL_PATTERN = re.compile(r"https?://[^\s\)\]>\"']+")


class HistoryTurn(BaseModel):
    role: Literal["user", "model"]
    text: str = Field(..., min_length=1, max_length=4000)


class ChatRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=2000)
    history: list[HistoryTurn] = Field(default_factory=list)


class RetrievedChunk(BaseModel):
    title: str
    preview: str


class TokenUsage(BaseModel):
    prompt_tokens: int | None = None
    output_tokens: int | None = None
    total_tokens: int | None = None


class ChatResponse(BaseModel):
    answer: str
    citations: list[str]
    chunks: list[RetrievedChunk]
    usage: TokenUsage
    latency_ms: int
    model: str
    store_name: str


FALLBACK_MODELS = ("gemini-2.5-flash", "gemini-2.5-flash-lite")


def _is_transient_error(exc: Exception) -> bool:
    msg = str(exc).upper()
    return any(code in msg for code in ("503", "UNAVAILABLE", "429", "RESOURCE_EXHAUSTED", "OVERLOADED"))


def _generate_with_retry(
    client: Any,
    primary_model: str,
    contents: Any,
    config: types.GenerateContentConfig,
) -> tuple[Any, str]:
    """Call Gemini with short retry + fallback models on temporary 503/429 spikes."""
    candidate_models: list[str] = [primary_model]
    for m in FALLBACK_MODELS:
        if m not in candidate_models:
            candidate_models.append(m)

    last_exc: Exception | None = None
    for model_name in candidate_models:
        for attempt in range(2):
            try:
                resp = client.models.generate_content(
                    model=model_name,
                    contents=contents,
                    config=config,
                )
                return resp, model_name
            except Exception as exc:
                last_exc = exc
                if not _is_transient_error(exc):
                    raise
                if attempt == 0:
                    time.sleep(1.5)
    assert last_exc is not None
    raise last_exc


class _BotService:
    """Lazy-initialized wrapper around Gemini client and File Search Store."""

    def __init__(self) -> None:
        self._settings: Settings | None = None
        self._client: Any | None = None
        self._store_name: str | None = None

    def _ensure_ready(self) -> tuple[Settings, Any, str]:
        if self._settings is None:
            self._settings = Settings.from_env(require_api_key=True)
        if self._client is None:
            self._client = genai.Client(api_key=self._settings.api_key)
        if self._store_name is None:
            syncer = GeminiVectorStoreSync(
                client=self._client,
                store_display_name=self._settings.vector_store_name,
            )
            self._store_name = syncer.get_or_create_store()
        return self._settings, self._client, self._store_name

    def health(self) -> dict[str, Any]:
        settings, client, store_name = self._ensure_ready()
        syncer = GeminiVectorStoreSync(
            client=client,
            store_display_name=settings.vector_store_name,
        )
        remote_docs = syncer.list_remote_documents(store_name)
        return {
            "status": "ok",
            "store_name": store_name,
            "store_display_name": settings.vector_store_name,
            "model": settings.gemini_model,
            "indexed_documents": len(remote_docs),
            "system_prompt": SYSTEM_PROMPT,
        }

    def list_docs(self) -> dict[str, Any]:
        settings, client, store_name = self._ensure_ready()
        syncer = GeminiVectorStoreSync(
            client=client,
            store_display_name=settings.vector_store_name,
        )
        remote_docs = syncer.list_remote_documents(store_name)
        items = [
            {
                "article_id": d.article_id,
                "display_name": d.display_name,
                "content_hash": d.content_hash,
                "updated_at": d.updated_at,
                "document_name": d.name,
            }
            for d in sorted(remote_docs.values(), key=lambda x: x.updated_at, reverse=True)
        ]
        return {
            "store_name": store_name,
            "store_display_name": settings.vector_store_name,
            "total_documents": len(items),
            "documents": items,
        }

    def chat(self, req: ChatRequest) -> ChatResponse:
        settings, client, store_name = self._ensure_ready()

        contents: list[types.Content] = []
        for turn in req.history[-10:]:
            contents.append(
                types.Content(
                    role=turn.role,
                    parts=[types.Part.from_text(text=turn.text)],
                )
            )
        contents.append(
            types.Content(
                role="user",
                parts=[types.Part.from_text(text=req.message.strip())],
            )
        )

        started = time.perf_counter()
        gen_config = types.GenerateContentConfig(
            system_instruction=SYSTEM_PROMPT,
            temperature=0.2,
            tools=[
                types.Tool(
                    file_search=types.FileSearch(
                        file_search_store_names=[store_name]
                    )
                )
            ],
        )
        response, used_model = _generate_with_retry(
            client=client,
            primary_model=settings.gemini_model,
            contents=contents,
            config=gen_config,
        )
        latency_ms = int((time.perf_counter() - started) * 1000)

        answer = (getattr(response, "text", None) or "").strip()
        citations = _extract_citations(answer)
        chunks = _extract_grounding_chunks(response)

        usage_obj = getattr(response, "usage_metadata", None)
        usage = TokenUsage(
            prompt_tokens=getattr(usage_obj, "prompt_token_count", None) if usage_obj else None,
            output_tokens=getattr(usage_obj, "candidates_token_count", None) if usage_obj else None,
            total_tokens=getattr(usage_obj, "total_token_count", None) if usage_obj else None,
        )

        return ChatResponse(
            answer=answer,
            citations=citations,
            chunks=chunks,
            usage=usage,
            latency_ms=latency_ms,
            model=used_model,
            store_name=store_name,
        )


def _extract_citations(text: str) -> list[str]:
    seen: list[str] = []
    for match in URL_PATTERN.findall(text):
        cleaned = match.rstrip(".,;:")
        if cleaned not in seen:
            seen.append(cleaned)
    return seen[:3]


def _extract_grounding_chunks(response: Any) -> list[RetrievedChunk]:
    candidates = getattr(response, "candidates", None) or []
    grounding = getattr(candidates[0], "grounding_metadata", None) if candidates else None
    raw_chunks = getattr(grounding, "grounding_chunks", None) or [] if grounding else []

    extracted: list[RetrievedChunk] = []
    for chunk in raw_chunks:
        ctx = getattr(chunk, "retrieved_context", None)
        if not ctx:
            continue
        title = getattr(ctx, "title", None) or "unknown-document"
        raw_text = (getattr(ctx, "text", None) or "").strip()
        preview = raw_text[:360] + ("..." if len(raw_text) > 360 else "")
        extracted.append(RetrievedChunk(title=title, preview=preview))
    return extracted


bot_service = _BotService()
app = FastAPI(title="OptiBot Mini-Clone", version="1.0.0")


@app.get("/", response_class=HTMLResponse)
def serve_index() -> HTMLResponse:
    return HTMLResponse(content=INDEX_HTML)


@app.get("/api/health")
def get_health() -> dict[str, Any]:
    try:
        return bot_service.health()
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@app.get("/api/docs")
def get_docs() -> dict[str, Any]:
    try:
        return bot_service.list_docs()
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@app.post("/api/chat", response_model=ChatResponse)
def post_chat(req: ChatRequest) -> ChatResponse:
    try:
        return bot_service.chat(req)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc
