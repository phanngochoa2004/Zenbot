"""CLI sanity-check helper to query the Assistant backed by Gemini File Search Store."""

from __future__ import annotations

import sys

from google import genai
from google.genai import types

from src.config import SYSTEM_PROMPT, Settings
from src.vector_store import GeminiVectorStoreSync

DEFAULT_QUESTION = "How do I add a YouTube video?"


def ask_question(question: str) -> str:
    """Query Gemini with the verbatim system prompt and File Search Store grounding."""
    settings = Settings.from_env(require_api_key=True)
    syncer = GeminiVectorStoreSync(
        api_key=settings.api_key,
        store_display_name=settings.vector_store_name,
    )
    store_name = syncer.get_or_create_store()

    client = genai.Client(api_key=settings.api_key)
    response = client.models.generate_content(
        model=settings.gemini_model,
        contents=question,
        config=types.GenerateContentConfig(
            system_instruction=SYSTEM_PROMPT,
            temperature=0.2,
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
    print(f"Query : {question}\n")
    print("Answer:")
    print(response.text or "(empty response)")
    return response.text or ""


def main() -> None:
    question = " ".join(sys.argv[1:]).strip() or DEFAULT_QUESTION
    ask_question(question)


if __name__ == "__main__":
    main()
