"""Google Gemini File Search Store management and stateless delta synchronization."""

from __future__ import annotations

import logging
import math
import time
from dataclasses import dataclass
from typing import Any, Iterable

from google import genai

from src.scraper import NormalizedArticle

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class RemoteDocument:
    """Representation of an indexed document stored in Gemini File Search Store."""

    name: str
    display_name: str
    article_id: str
    content_hash: str
    updated_at: str


@dataclass
class SyncSummary:
    """Aggregated counts produced by a single delta-sync run."""

    store_name: str
    scraped: int = 0
    added: int = 0
    updated: int = 0
    skipped: int = 0
    files_embedded: int = 0
    chunks_embedded: int = 0


def estimate_chunk_count(
    text: str,
    max_tokens_per_chunk: int = 400,
    max_overlap_tokens: int = 50,
) -> int:
    """Estimate chunk count matching white_space_config sliding-window parameters."""
    if max_tokens_per_chunk < 1:
        raise ValueError("max_tokens_per_chunk must be >= 1")
    if max_overlap_tokens < 0 or max_overlap_tokens >= max_tokens_per_chunk:
        raise ValueError("max_overlap_tokens must be in [0, max_tokens_per_chunk)")

    tokens = text.split()
    total_tokens = len(tokens)
    if total_tokens == 0:
        return 0
    if total_tokens <= max_tokens_per_chunk:
        return 1

    stride = max_tokens_per_chunk - max_overlap_tokens
    return 1 + math.ceil((total_tokens - max_tokens_per_chunk) / stride)


def _extract_custom_metadata(doc: Any) -> dict[str, str]:
    """Extract key -> string_value map from a Gemini Document's custom_metadata."""
    result: dict[str, str] = {}
    items = getattr(doc, "custom_metadata", None) or []
    for item in items:
        if isinstance(item, dict):
            key = item.get("key")
            value = item.get("string_value")
            if value is None and item.get("numeric_value") is not None:
                value = str(item.get("numeric_value"))
        else:
            key = getattr(item, "key", None)
            value = getattr(item, "string_value", None)
            if value is None and getattr(item, "numeric_value", None) is not None:
                value = str(getattr(item, "numeric_value"))
        if key and value is not None:
            result[str(key)] = str(value)
    return result


class GeminiVectorStoreSync:
    """Stateless delta sync between normalized Markdown files and Gemini File Search Store."""

    def __init__(
        self,
        *,
        api_key: str | None = None,
        client: Any | None = None,
        store_display_name: str = "kb-support-store",
        chunk_max_tokens: int = 400,
        chunk_overlap_tokens: int = 50,
        poll_interval_seconds: float = 2.0,
    ) -> None:
        if client is not None:
            self.client = client
        else:
            if not api_key:
                raise ValueError("api_key is required when no client is provided.")
            self.client = genai.Client(api_key=api_key)

        self.store_display_name = store_display_name
        self.chunk_max_tokens = chunk_max_tokens
        self.chunk_overlap_tokens = chunk_overlap_tokens
        self.poll_interval_seconds = poll_interval_seconds

    def get_or_create_store(self) -> str:
        """Return the resource name of the File Search Store, creating it if missing."""
        for store in self.client.file_search_stores.list():
            if getattr(store, "display_name", None) == self.store_display_name:
                logger.info(
                    "Found existing File Search Store: %s (%s)",
                    store.name,
                    self.store_display_name,
                )
                return store.name

        created = self.client.file_search_stores.create(
            config={"display_name": self.store_display_name}
        )
        logger.info(
            "Created new File Search Store: %s (%s)",
            created.name,
            self.store_display_name,
        )
        return created.name

    def list_remote_documents(self, store_name: str) -> dict[str, RemoteDocument]:
        """Build an article_id -> RemoteDocument map directly from the remote store."""
        index: dict[str, RemoteDocument] = {}
        for doc in self.client.file_search_stores.documents.list(parent=store_name):
            meta = _extract_custom_metadata(doc)
            article_id = meta.get("article_id", "")
            if not article_id:
                continue
            index[article_id] = RemoteDocument(
                name=doc.name,
                display_name=getattr(doc, "display_name", "") or "",
                article_id=article_id,
                content_hash=meta.get("content_hash", ""),
                updated_at=meta.get("updated_at", ""),
            )
        logger.info(
            "Loaded %d indexed documents from remote store %s.",
            len(index),
            store_name,
        )
        return index

    def _upload_article(self, store_name: str, article: NormalizedArticle) -> int:
        """Upload a single Markdown file with chunking_config + custom_metadata and wait."""
        operation = self.client.file_search_stores.upload_to_file_search_store(
            file=str(article.file_path),
            file_search_store_name=store_name,
            config={
                "display_name": article.slug,
                "mime_type": "text/markdown",
                "chunking_config": {
                    "white_space_config": {
                        "max_tokens_per_chunk": self.chunk_max_tokens,
                        "max_overlap_tokens": self.chunk_overlap_tokens,
                    }
                },
                "custom_metadata": [
                    {"key": "article_id", "string_value": article.article_id},
                    {"key": "content_hash", "string_value": article.content_hash},
                    {"key": "updated_at", "string_value": article.updated_at},
                    {"key": "article_url", "string_value": article.article_url},
                ],
            },
        )

        while not getattr(operation, "done", False):
            time.sleep(self.poll_interval_seconds)
            operation = self.client.operations.get(operation)

        error = getattr(operation, "error", None)
        if error:
            raise RuntimeError(f"Failed to index {article.slug}: {error}")

        chunks = estimate_chunk_count(
            article.markdown,
            max_tokens_per_chunk=self.chunk_max_tokens,
            max_overlap_tokens=self.chunk_overlap_tokens,
        )
        return chunks

    def _delete_document(self, document_name: str) -> None:
        """Delete an outdated document (and its chunks) from the store."""
        self.client.file_search_stores.documents.delete(
            name=document_name,
            config={"force": True},
        )

    def sync(self, articles: Iterable[NormalizedArticle]) -> SyncSummary:
        """Run stateless delta synchronization and return counts."""
        article_list = list(articles)
        store_name = self.get_or_create_store()
        remote_index = self.list_remote_documents(store_name)

        summary = SyncSummary(store_name=store_name, scraped=len(article_list))

        for article in article_list:
            existing = remote_index.get(article.article_id)

            if existing is None:
                chunks = self._upload_article(store_name, article)
                summary.added += 1
                summary.files_embedded += 1
                summary.chunks_embedded += chunks
                logger.info(
                    "ADDED   | id=%s slug=%s chunks=%d",
                    article.article_id,
                    article.slug,
                    chunks,
                )
            elif existing.content_hash != article.content_hash:
                self._delete_document(existing.name)
                chunks = self._upload_article(store_name, article)
                summary.updated += 1
                summary.files_embedded += 1
                summary.chunks_embedded += chunks
                logger.info(
                    "UPDATED | id=%s slug=%s chunks=%d (old_hash=%s new_hash=%s)",
                    article.article_id,
                    article.slug,
                    chunks,
                    existing.content_hash[:8],
                    article.content_hash[:8],
                )
            else:
                summary.skipped += 1
                logger.debug(
                    "SKIPPED | id=%s slug=%s (hash=%s)",
                    article.article_id,
                    article.slug,
                    article.content_hash[:8],
                )

        logger.info(
            "SUMMARY | store=%s scraped=%d added=%d updated=%d skipped=%d "
            "files_embedded=%d chunks_embedded=%d",
            summary.store_name,
            summary.scraped,
            summary.added,
            summary.updated,
            summary.skipped,
            summary.files_embedded,
            summary.chunks_embedded,
        )
        return summary
