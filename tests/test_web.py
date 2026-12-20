"""Unit tests for the FastAPI OptiBot Mini-Clone Web UI."""

from __future__ import annotations

from fastapi.testclient import TestClient

from web.app import ChatResponse, RetrievedChunk, TokenUsage, app, bot_service


def test_serve_index_returns_html():
    client = TestClient(app)
    resp = client.get("/")
    assert resp.status_code == 200
    assert "OptiBot" in resp.text


def test_health_endpoint(monkeypatch):
    monkeypatch.setattr(
        bot_service,
        "health",
        lambda: {
            "status": "ok",
            "store_name": "fileSearchStores/demo",
            "store_display_name": "kb-support-store",
            "model": "gemini-2.5-flash",
            "indexed_documents": 40,
            "system_prompt": "You are OptiBot",
        },
    )
    client = TestClient(app)
    resp = client.get("/api/health")
    assert resp.status_code == 200
    assert resp.json()["indexed_documents"] == 40


def test_chat_endpoint_returns_answer_and_chunks(monkeypatch):
    monkeypatch.setattr(
        bot_service,
        "chat",
        lambda req: ChatResponse(
            answer="Use Files/Assets -> Apps -> YouTube.\nArticle URL: https://support.optisigns.com/hc/en-us/articles/360051014713",
            citations=["https://support.optisigns.com/hc/en-us/articles/360051014713"],
            chunks=[
                RetrievedChunk(
                    title="360051014713-how-to-use-youtube-with-optisigns",
                    preview="From the OptiSigns portal, go to Files/Assets...",
                )
            ],
            usage=TokenUsage(prompt_tokens=70, output_tokens=120, total_tokens=1900),
            latency_ms=850,
            model="gemini-2.5-flash",
            store_name="fileSearchStores/demo",
        ),
    )
    client = TestClient(app)
    resp = client.post("/api/chat", json={"message": "How do I add a YouTube video?"})
    assert resp.status_code == 200
    payload = resp.json()
    assert "YouTube" in payload["answer"]
    assert len(payload["citations"]) == 1
    assert payload["chunks"][0]["title"] == "360051014713-how-to-use-youtube-with-optisigns"


def test_docs_endpoint_lists_indexed_documents(monkeypatch):
    monkeypatch.setattr(
        bot_service,
        "list_docs",
        lambda: {
            "store_name": "fileSearchStores/demo",
            "store_display_name": "kb-support-store",
            "total_documents": 1,
            "documents": [
                {
                    "article_id": "360051014713",
                    "display_name": "360051014713-how-to-use-youtube-with-optisigns",
                    "content_hash": "abc123",
                    "updated_at": "2026-11-25T18:07:32Z",
                    "document_name": "fileSearchStores/demo/documents/doc-1",
                }
            ],
        },
    )
    client = TestClient(app)
    resp = client.get("/api/docs")
    assert resp.status_code == 200
    assert resp.json()["total_documents"] == 1
    assert resp.json()["documents"][0]["article_id"] == "360051014713"
