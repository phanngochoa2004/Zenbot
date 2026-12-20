"""Main entrypoint for daily scrape + delta upload to Gemini File Search Store."""

from __future__ import annotations

import argparse
import logging
import sys

from src.config import Settings
from src.scraper import scrape_and_save
from src.vector_store import GeminiVectorStoreSync


def configure_logging() -> None:
    """Configure structured stdout logging suitable for Docker and Cloud Cron logs."""
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s | %(levelname)-7s | %(name)s | %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
        stream=sys.stdout,
    )


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Scrape Help Center articles to Markdown and delta-sync to Gemini File Search."
    )
    parser.add_argument(
        "--scrape-only",
        action="store_true",
        help="Only scrape and save cleaned Markdown files without uploading to Gemini.",
    )
    return parser.parse_args(argv)


def run(scrape_only: bool = False) -> int:
    """Execute one complete sync run and return process exit code (0 on success)."""
    configure_logging()
    logger = logging.getLogger("main")

    settings = Settings.from_env(require_api_key=not scrape_only)
    logger.info(
        "Starting sync job | max_articles=%d output_dir=%s store=%s chunk=%d/%d",
        settings.max_articles,
        settings.output_dir,
        settings.vector_store_name,
        settings.chunk_max_tokens,
        settings.chunk_overlap_tokens,
    )

    articles = scrape_and_save(
        output_dir=settings.output_dir,
        max_articles=settings.max_articles,
        base_url=settings.zendesk_base_url,
        timeout=settings.request_timeout_seconds,
    )

    if scrape_only:
        logger.info("Scrape-only mode complete | scraped=%d", len(articles))
        return 0

    syncer = GeminiVectorStoreSync(
        api_key=settings.api_key,
        store_display_name=settings.vector_store_name,
        chunk_max_tokens=settings.chunk_max_tokens,
        chunk_overlap_tokens=settings.chunk_overlap_tokens,
    )
    summary = syncer.sync(articles)

    print(
        f"\nSync completed successfully:\n"
        f"  Store          : {summary.store_name}\n"
        f"  Scraped        : {summary.scraped}\n"
        f"  Added          : {summary.added}\n"
        f"  Updated        : {summary.updated}\n"
        f"  Skipped        : {summary.skipped}\n"
        f"  Files embedded : {summary.files_embedded}\n"
        f"  Chunks embedded: {summary.chunks_embedded}"
    )
    return 0


def main() -> None:
    args = parse_args()
    try:
        exit_code = run(scrape_only=args.scrape_only)
    except Exception:
        logging.getLogger("main").exception("Sync job failed.")
        sys.exit(1)
    sys.exit(exit_code)


if __name__ == "__main__":
    main()
