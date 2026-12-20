"""CLI sanity-check helper to query the Assistant backed by Gemini File Search Store."""

from __future__ import annotations

import argparse
from typing import Any

from google import genai
from google.genai import types

from src.config import SYSTEM_PROMPT, Settings
from src.vector_store import GeminiVectorStoreSync

DEFAULT_QUESTION = "How do I add a YouTube video?"


def _print_grounding_details(response: Any) -> None:
    """Print retrieved files, chunks, and token usage from Gemini grounding_metadata."""
    candidates = getattr(response, "candidates", None) or []
    grounding = getattr(candidates[0], "grounding_metadata", None) if candidates else None

    print("\n--- Retrieved Files & Chunks (Grounding Metadata) ---")
    if not grounding:
        print("  (No grounding_metadata returned by the API)")
    else:
        chunks = getattr(grounding, "grounding_chunks", None) or []
        if not chunks:
            print("  (No grounding_chunks returned)")
        for idx, chunk in enumerate(chunks, start=1):
            ctx = getattr(chunk, "retrieved_context", None)
            if not ctx:
                continue
            title = getattr(ctx, "title", None) or "(untitled)"
            uri = getattr(ctx, "uri", None) or ""
            text = (getattr(ctx, "text", None) or "").strip()
            preview = text[:300].replace("\n", " ") + ("..." if len(text) > 300 else "")
            print(f"  [{idx}] File/Title : {title}")
            if uri:
                print(f"      URI        : {uri}")
            if preview:
                print(f"      Chunk text : {preview}")

        supports = getattr(grounding, "grounding_supports", None) or []
        if supports:
            print("\n--- Grounding Supports (Answer <-> Chunk Mapping) ---")
            for sup in supports:
                seg = getattr(sup, "segment", None)
                seg_text = (getattr(seg, "text", None) or "").strip()
                indices = getattr(sup, "grounding_chunk_indices", None) or []
                scores = getattr(sup, "confidence_scores", None) or []
                chunk_refs = [i + 1 for i in indices]
                score_str = f" scores={[round(s, 3) for s in scores]}" if scores else ""
                if seg_text:
                    print(f"  - chunks={chunk_refs}{score_str}: {seg_text[:140]}")

    usage = getattr(response, "usage_metadata", None)
    if usage:
        print("\n--- Token Usage ---")
        print(
            f"  prompt_tokens={getattr(usage, 'prompt_token_count', None)} | "
            f"output_tokens={getattr(usage, 'candidates_token_count', None)} | "
            f"total_tokens={getattr(usage, 'total_token_count', None)}"
        )


def ask_question(question: str, verbose: bool = False) -> str:
    """Query Gemini with the verbatim system prompt and File Search Store grounding."""
    settings = Settings.from_env(require_api_key=True)
    syncer = GeminiVectorStoreSync(
        api_key=settings.api_key,
        store_display_name=settings.vector_store_name,
    )
    store_name = syncer.get_or_create_store()

    client = genai.Client(api_key=settings.api_key)
    temperature = 0.2
    response = client.models.generate_content(
        model=settings.gemini_model,
        contents=question,
        config=types.GenerateContentConfig(
            system_instruction=SYSTEM_PROMPT,
            temperature=temperature,
            tools=[
                types.Tool(
                    file_search=types.FileSearch(
                        file_search_store_names=[store_name]
                    )
                )
            ],
        ),
    )

    print(f"Store : {store_name}")
    print(f"Model : {settings.gemini_model}")
    print(f"Query : {question}")

    if verbose:
        print(f"Temp  : {temperature}")
        print("\n--- System Prompt Sent ---")
        print(SYSTEM_PROMPT)

    print("\n--- Answer ---")
    print(response.text or "(empty response)")

    if verbose:
        _print_grounding_details(response)

    return response.text or ""


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Query OptiBot Mini-Clone backed by Gemini File Search Store."
    )
    parser.add_argument(
        "question",
        nargs="*",
        help=f'Question to ask (default: "{DEFAULT_QUESTION}")',
    )
    parser.add_argument(
        "-v",
        "--verbose",
        action="store_true",
        help="Show exact system prompt, retrieved files/chunks (grounding metadata), and token usage.",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    question = " ".join(args.question).strip() or DEFAULT_QUESTION
    ask_question(question, verbose=args.verbose)


if __name__ == "__main__":
    main()
