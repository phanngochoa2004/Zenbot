"""Zendesk Help Center scraper and HTML-to-Markdown normalizer."""

from __future__ import annotations

import hashlib
import logging
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, Sequence
from urllib.parse import urlparse

import requests
from bs4 import BeautifulSoup, Tag
from markdownify import MarkdownConverter

from src.config import DEFAULT_ZENDESK_BASE_URL, REQUIRED_ARTICLE_IDS

logger = logging.getLogger(__name__)

# Tags that never carry primary documentation content.
NOISE_TAGS = (
    "nav",
    "header",
    "footer",
    "aside",
    "script",
    "style",
    "noscript",
    "iframe",
    "form",
    "button",
    "svg",
)

# Class/ID patterns associated with navigation, ads, or feedback chrome.
NOISE_ATTR_PATTERN = re.compile(
    r"(^|[-_\s])(ad|ads|advert|advertisement|promo|banner|sidebar|nav|navbar|"
    r"breadcrumb|breadcrumbs|article-votes|article-subscribe|share|social|"
    r"cookie|feedback|related-articles)([-_\s]|$)",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class NormalizedArticle:
    """Cleaned Markdown article ready for persistence and vector-store indexing."""

    article_id: str
    slug: str
    title: str
    article_url: str
    updated_at: str
    markdown: str
    content_hash: str
    file_path: Path


class _CleanMarkdownConverter(MarkdownConverter):
    """Custom MarkdownConverter that preserves fenced code blocks and relative links."""

    def convert_pre(self, el: Tag, text: str, parent_tags: set[str]) -> str:
        code_el = el.find("code")
        raw = code_el.get_text() if code_el else el.get_text()
        lang = ""
        if code_el:
            for cls in code_el.get("class") or []:
                if cls.startswith("language-"):
                    lang = cls.removeprefix("language-").strip()
                    break
                if cls.startswith("lang-"):
                    lang = cls.removeprefix("lang-").strip()
                    break
        raw = raw.strip("\n")
        if not raw:
            return ""
        return f"\n\n```{lang}\n{raw}\n```\n\n"

    def convert_a(self, el: Tag, text: str, parent_tags: set[str]) -> str:
        href = (el.get("href") or "").strip()
        label = text.strip()
        if not href:
            return label
        if not label:
            return f"<{href}>"
        return f"[{label}]({href})"


def compute_content_hash(content: str) -> str:
    """Return deterministic SHA-256 hex digest for normalized Markdown text."""
    return hashlib.sha256(content.encode("utf-8")).hexdigest()


def build_slug(article_id: int | str, title: str, html_url: str = "") -> str:
    """Derive a clean filesystem-safe slug, preferring the canonical Zendesk URL slug."""
    candidate = ""
    if html_url:
        path = urlparse(html_url).path.rstrip("/")
        last_segment = path.split("/")[-1] if path else ""
        if last_segment:
            candidate = last_segment

    if not candidate:
        candidate = f"{article_id}-{title}"

    slug = re.sub(r"[^a-zA-Z0-9]+", "-", candidate.lower()).strip("-")
    if not slug:
        slug = str(article_id)
    return slug[:120].rstrip("-")


def clean_html_to_markdown(html: str) -> str:
    """Strip navigation/ads/scripts from HTML and convert to clean ATX Markdown."""
    if not html or not html.strip():
        return ""

    soup = BeautifulSoup(html, "html.parser")

    # 1. Remove noisy structural/non-content tags.
    for tag_name in NOISE_TAGS:
        for el in soup.find_all(tag_name):
            el.decompose()

    # 2. Remove elements flagged by ad/nav/feedback classes or IDs.
    for el in list(soup.find_all(True)):
        if el.attrs is None:
            continue
        classes = " ".join(el.get("class") or [])
        el_id = str(el.get("id") or "")
        role = str(el.get("role") or "").lower()
        if role in {"navigation", "banner", "complementary", "contentinfo"}:
            el.decompose()
            continue
        if (classes and NOISE_ATTR_PATTERN.search(classes)) or (
            el_id and NOISE_ATTR_PATTERN.search(el_id)
        ):
            el.decompose()

    # 3. Unwrap presentational <span> wrappers while keeping inner markup intact.
    for span in soup.find_all("span"):
        span.unwrap()

    # 4. Convert cleaned HTML to Markdown.
    converter = _CleanMarkdownConverter(
        heading_style="ATX",
        bullets="-",
        strip=["img"],
    )
    markdown = converter.convert_soup(soup)

    # 5. Normalize whitespace without corrupting fenced code blocks.
    lines = [line.rstrip() for line in markdown.splitlines()]
    normalized = "\n".join(lines)
    normalized = re.sub(r"\n{3,}", "\n\n", normalized).strip()
    return normalized


def render_article_markdown(
    *,
    article_id: int | str,
    title: str,
    article_url: str,
    updated_at: str,
    body_html: str,
) -> str:
    """Produce a complete Markdown document with an explicit metadata header."""
    cleaned_body = clean_html_to_markdown(body_html)
    header = (
        f"# {title.strip()}\n\n"
        f"Article URL: {article_url.strip()}\n"
        f"Article ID: {article_id}\n"
        f"Last Updated: {updated_at.strip()}\n\n"
        "---"
    )
    if cleaned_body:
        return f"{header}\n\n{cleaned_body}\n"
    return f"{header}\n"


def normalize_article(raw: dict, output_dir: Path) -> NormalizedArticle:
    """Transform a raw Zendesk article dict into a NormalizedArticle."""
    article_id = str(raw["id"])
    title = (raw.get("title") or f"Article {article_id}").strip()
    article_url = (raw.get("html_url") or "").strip()
    updated_at = (raw.get("updated_at") or raw.get("edited_at") or "").strip()
    body_html = raw.get("body") or ""

    slug = build_slug(article_id, title, article_url)
    markdown = render_article_markdown(
        article_id=article_id,
        title=title,
        article_url=article_url,
        updated_at=updated_at,
        body_html=body_html,
    )
    content_hash = compute_content_hash(markdown)
    file_path = output_dir / f"{slug}.md"

    return NormalizedArticle(
        article_id=article_id,
        slug=slug,
        title=title,
        article_url=article_url,
        updated_at=updated_at,
        markdown=markdown,
        content_hash=content_hash,
        file_path=file_path,
    )


def fetch_zendesk_articles(
    *,
    base_url: str = DEFAULT_ZENDESK_BASE_URL,
    max_articles: int = 40,
    required_article_ids: Sequence[int] = REQUIRED_ARTICLE_IDS,
    timeout: int = 30,
    session: requests.Session | None = None,
) -> list[dict]:
    """Fetch published, non-empty articles from the Zendesk Help Center API."""
    http = session or requests.Session()
    http.headers.setdefault("Accept", "application/json")
    http.headers.setdefault("User-Agent", "kb-sync-bot/1.0")

    collected: list[dict] = []
    seen_ids: set[int] = set()
    per_page = min(100, max(max_articles, 30))
    next_url: str | None = (
        f"{base_url}/articles.json?per_page={per_page}&sort_by=updated_at&sort_order=desc"
    )

    while next_url and len(collected) < max_articles:
        logger.info("Fetching Zendesk articles page: %s", next_url)
        resp = http.get(next_url, timeout=timeout)
        resp.raise_for_status()
        payload = resp.json()

        for article in payload.get("articles") or []:
            if article.get("draft"):
                continue
            if not (article.get("body") or "").strip():
                continue
            aid = int(article["id"])
            if aid in seen_ids:
                continue
            seen_ids.add(aid)
            collected.append(article)
            if len(collected) >= max_articles:
                break

        next_url = payload.get("next_page")

    # Ensure key reference articles (e.g. YouTube guide) are always present.
    for req_id in required_article_ids:
        if req_id in seen_ids:
            continue
        url = f"{base_url}/articles/{req_id}.json"
        logger.info("Fetching required reference article: %s", url)
        resp = http.get(url, timeout=timeout)
        if resp.status_code == 200:
            article = resp.json().get("article")
            if article and not article.get("draft") and (article.get("body") or "").strip():
                if len(collected) >= max_articles and collected:
                    collected[-1] = article
                else:
                    collected.append(article)
                seen_ids.add(req_id)

    logger.info("Fetched %d published articles from Zendesk API.", len(collected))
    return collected


def save_articles(articles: Iterable[NormalizedArticle], output_dir: Path) -> list[NormalizedArticle]:
    """Write normalized Markdown files to output_dir and return the saved list."""
    output_dir.mkdir(parents=True, exist_ok=True)
    saved: list[NormalizedArticle] = []
    for article in articles:
        article.file_path.write_text(article.markdown, encoding="utf-8")
        saved.append(article)
    logger.info("Saved %d Markdown files to %s.", len(saved), output_dir)
    return saved


def scrape_and_save(
    *,
    output_dir: Path,
    max_articles: int = 40,
    base_url: str = DEFAULT_ZENDESK_BASE_URL,
    timeout: int = 30,
) -> list[NormalizedArticle]:
    """End-to-end Layer 1 + Layer 2 pipeline: fetch, clean, normalize, and write .md files."""
    raw_articles = fetch_zendesk_articles(
        base_url=base_url,
        max_articles=max_articles,
        timeout=timeout,
    )
    normalized = [normalize_article(raw, output_dir) for raw in raw_articles]
    return save_articles(normalized, output_dir)
