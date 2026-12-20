"""Configuration and constants for kb-sync-bot."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

# Verbatim system prompt required by the specification.
SYSTEM_PROMPT = (
    "You are OptiBot, the customer-support bot for OptiSigns.com.\n"
    "• Tone: helpful, factual, concise.\n"
    "• Only answer using the uploaded docs.\n"
    "• Max 5 bullet points; else link to the doc.\n"
    '• Cite up to 3 "Article URL:" lines per reply.'
)

DEFAULT_ZENDESK_BASE_URL = "https://support.optisigns.com/api/v2/help_center/en-us"
# Ensure the YouTube article is always included for sanity checks.
REQUIRED_ARTICLE_IDS = (360051014713,)


@dataclass(frozen=True)
class Settings:
    """Application settings loaded from environment variables."""

    api_key: str
    vector_store_name: str
    max_articles: int
    output_dir: Path
    chunk_max_tokens: int
    chunk_overlap_tokens: int
    gemini_model: str
    zendesk_base_url: str
    request_timeout_seconds: int = 30

    @classmethod
    def from_env(cls, require_api_key: bool = True) -> "Settings":
        """Load settings from .env (if present) and OS environment variables."""
        load_dotenv(override=False)

        api_key = (os.getenv("API_KEY") or os.getenv("GEMINI_API_KEY") or "").strip()
        if require_api_key and not api_key:
            raise ValueError(
                "Missing Gemini API key. Set API_KEY (or GEMINI_API_KEY) in the environment."
            )

        max_articles = int(os.getenv("MAX_ARTICLES", "40"))
        if max_articles < 1:
            raise ValueError("MAX_ARTICLES must be >= 1.")

        chunk_max_tokens = int(os.getenv("CHUNK_MAX_TOKENS", "400"))
        chunk_overlap_tokens = int(os.getenv("CHUNK_OVERLAP_TOKENS", "50"))
        if chunk_overlap_tokens >= chunk_max_tokens:
            raise ValueError("CHUNK_OVERLAP_TOKENS must be smaller than CHUNK_MAX_TOKENS.")

        return cls(
            api_key=api_key,
            vector_store_name=os.getenv("VECTOR_STORE_NAME", "kb-support-store").strip(),
            max_articles=max_articles,
            output_dir=Path(os.getenv("OUTPUT_DIR", "data/articles")),
            chunk_max_tokens=chunk_max_tokens,
            chunk_overlap_tokens=chunk_overlap_tokens,
            gemini_model=os.getenv("GEMINI_MODEL", "gemini-2.5-flash").strip(),
            zendesk_base_url=os.getenv("ZENDESK_BASE_URL", DEFAULT_ZENDESK_BASE_URL).rstrip("/"),
        )
