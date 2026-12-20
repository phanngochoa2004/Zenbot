"""Unit tests for HTML cleaning, Markdown conversion, slugging, and hashing."""

from __future__ import annotations

from pathlib import Path

from src.scraper import (
    build_slug,
    clean_html_to_markdown,
    compute_content_hash,
    normalize_article,
)


def test_clean_html_removes_nav_ads_and_scripts():
    raw_html = """
    <nav class="top-nav"><a href="/home">Home</a></nav>
    <div class="ad-banner">Buy now!</div>
    <script>alert('xss')</script>
    <style>.x { color: red; }</style>
    <div id="article-votes">Was this helpful?</div>
    <h2>Setup Steps</h2>
    <p>Open <a href="/hc/en-us/articles/123">the guide</a> and run:</p>
    <pre><code class="language-bash">echo "hello"</code></pre>
    <footer>Copyright 2026</footer>
    """
    md = clean_html_to_markdown(raw_html)

    assert "Home" not in md
    assert "Buy now!" not in md
    assert "alert" not in md
    assert "Was this helpful?" not in md
    assert "Copyright 2026" not in md

    assert "## Setup Steps" in md
    assert "[the guide](/hc/en-us/articles/123)" in md
    assert '```bash\necho "hello"\n```' in md


def test_build_slug_prefers_canonical_url_segment():
    slug = build_slug(
        article_id=360051014713,
        title="How to Use YouTube with OptiSigns",
        html_url="https://support.optisigns.com/hc/en-us/articles/360051014713-How-to-Use-YouTube-with-OptiSigns",
    )
    assert slug == "360051014713-how-to-use-youtube-with-optisigns"


def test_normalize_article_includes_url_header_and_stable_hash(tmp_path: Path):
    raw = {
        "id": 42,
        "title": "Sample Guide",
        "html_url": "https://support.optisigns.com/hc/en-us/articles/42-Sample-Guide",
        "updated_at": "2026-12-01T10:00:00Z",
        "body": "<h3>Overview</h3><p>Use <a href=\"#step1\">Step 1</a>.</p>",
    }
    article_a = normalize_article(raw, tmp_path)
    article_b = normalize_article(raw, tmp_path)

    assert article_a.article_id == "42"
    assert article_a.slug == "42-sample-guide"
    assert article_a.file_path == tmp_path / "42-sample-guide.md"
    assert "Article URL: https://support.optisigns.com/hc/en-us/articles/42-Sample-Guide" in article_a.markdown
    assert "### Overview" in article_a.markdown
    assert "[Step 1](#step1)" in article_a.markdown
    assert article_a.content_hash == article_b.content_hash
    assert article_a.content_hash == compute_content_hash(article_a.markdown)
