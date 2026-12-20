"""Unit tests for stateless delta detection and chunk estimation."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from types import SimpleNamespace

import pytest

from src.scraper import NormalizedArticle, compute_content_hash
from src.vector_store import GeminiVectorStoreSync, estimate_chunk_count


@dataclass
class _FakeMetadataItem:
    key: str
    string_value: str


class _FakeDocumentsAPI:
    def __init__(self, docs: list[SimpleNamespace]) -> None:
        self._docs = list(docs)
        self.deleted: list[tuple[str, dict]] = []

    def list(self, parent: str):
        return list(self._docs)

    def delete(self, name: str, config: dict):
        self.deleted.append((name, config))
        self._docs = [d for d in self._docs if d.name != name]


class _FakeFileSearchStoresAPI:
    def __init__(self, existing_docs: list[SimpleNamespace]) -> None:
        self._stores = [
            SimpleNamespace(name="fileSearchStores/store-1", display_name="kb-support-store")
        ]
        self.documents = _FakeDocumentsAPI(existing_docs)
        self.uploaded: list[dict] = []

    def list(self):
        return list(self._stores)

    def create(self, config: dict):
        store = SimpleNamespace(
            name="fileSearchStores/store-new",
            display_name=config["display_name"],
        )
        self._stores.append(store)
        return store

    def upload_to_file_search_store(
        self, file: str, file_search_store_name: str, config: dict
    ):
        self.uploaded.append(
            {
                "file": file,
                "store": file_search_store_name,
                "config": config,
            }
        )
        return SimpleNamespace(done=True, error=None)


class _FakeClient:
    def __init__(self, existing_docs: list[SimpleNamespace]) -> None:
        self.file_search_stores = _FakeFileSearchStoresAPI(existing_docs)
        self.operations = SimpleNamespace(get=lambda op: op)


def _make_article(tmp_path: Path, article_id: str, body: str) -> NormalizedArticle:
    md = f"# Title {article_id}\n\nArticle URL: https://example.com/{article_id}\n\n{body}\n"
    path = tmp_path / f"{article_id}-slug.md"
    path.write_text(md, encoding="utf-8")
    return NormalizedArticle(
        article_id=article_id,
        slug=f"{article_id}-slug",
        title=f"Title {article_id}",
        article_url=f"https://example.com/{article_id}",
        updated_at="2026-12-20T00:00:00Z",
        markdown=md,
        content_hash=compute_content_hash(md),
        file_path=path,
    )


def test_estimate_chunk_count_sliding_window():
    assert estimate_chunk_count("", 400, 50) == 0
    assert estimate_chunk_count("word " * 400, 400, 50) == 1
    assert estimate_chunk_count("word " * 401, 400, 50) == 2
    assert estimate_chunk_count("word " * 750, 400, 50) == 2
    assert estimate_chunk_count("word " * 751, 400, 50) == 3

    with pytest.raises(ValueError):
        estimate_chunk_count("hello", 100, 100)


def test_delta_sync_classifies_added_updated_and_skipped(tmp_path: Path):
    unchanged = _make_article(tmp_path, "1", "Same content")
    updated = _make_article(tmp_path, "2", "New revised content " * 250)
    added = _make_article(tmp_path, "3", "Brand new article")

    existing_docs = [
        SimpleNamespace(
            name="fileSearchStores/store-1/documents/doc-1",
            display_name="1-slug",
            custom_metadata=[
                _FakeMetadataItem("article_id", "1"),
                _FakeMetadataItem("content_hash", unchanged.content_hash),
                _FakeMetadataItem("updated_at", "2026-12-19T00:00:00Z"),
            ],
        ),
        SimpleNamespace(
            name="fileSearchStores/store-1/documents/doc-2",
            display_name="2-slug",
            custom_metadata=[
                _FakeMetadataItem("article_id", "2"),
                _FakeMetadataItem("content_hash", "stale-hash-value"),
                _FakeMetadataItem("updated_at", "2026-12-18T00:00:00Z"),
            ],
        ),
    ]

    fake_client = _FakeClient(existing_docs)
    syncer = GeminiVectorStoreSync(
        client=fake_client,
        store_display_name="kb-support-store",
        chunk_max_tokens=400,
        chunk_overlap_tokens=50,
    )

    summary = syncer.sync([unchanged, updated, added])

    assert summary.scraped == 3
    assert summary.added == 1
    assert summary.updated == 1
    assert summary.skipped == 1
    assert summary.files_embedded == 2
    assert summary.chunks_embedded >= 3

    # Old version of article 2 must be force-deleted before re-upload.
    assert fake_client.file_search_stores.documents.deleted == [
        ("fileSearchStores/store-1/documents/doc-2", {"force": True})
    ]
    # Only articles 2 and 3 should be uploaded.
    uploaded_slugs = [u["config"]["display_name"] for u in fake_client.file_search_stores.uploaded]
    assert uploaded_slugs == ["2-slug", "3-slug"]
