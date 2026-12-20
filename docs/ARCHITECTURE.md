# ZenBot — System Architecture

A high-level overview of how ZenBot ingests Help Center articles, maintains a stateless daily delta sync, and serves grounded answers.

---

## System Flow

```mermaid
flowchart LR
    A["Zendesk Help Center API<br/>(40+ published articles)"] --> B["Scraper & Cleaner<br/>src/scraper.py<br/>HTML → Clean Markdown + SHA-256"]
    B --> C{"Stateless Delta Sync<br/>src/vector_store.py<br/>Compare article_id & content_hash"}
    C -- "New / Changed" --> D["Gemini File Search Store<br/>400/50 token chunks + embeddings<br/>+ custom_metadata"]
    C -- "Unchanged" --> E["Skip (no re-upload)"]
    D --> F["Assistant & Web UI<br/>ask.py · web/app.py<br/>Gemini + FileSearch Tool"]
    G["GitHub Actions Daily Cron<br/>Docker (02:00 UTC · exit 0)"] -.-> A
```

---

## Core Design Decisions

### 1. Clean Ingestion (`src/scraper.py`)
- Pulls published, non-empty articles from the public Zendesk Help Center API (`sort_by=updated_at`).
- Strips non-content DOM nodes (`nav`, `footer`, `script`, `style`, ad/feedback containers) with `BeautifulSoup4` and converts to ATX Markdown via `markdownify`, preserving headings, fenced code blocks, and relative links.
- Prepends an explicit `Article URL:` header to every `<slug>.md` file so the model always retrieves the exact citation URL inside the top chunk.

### 2. Chunking Strategy (`400 tokens / 50 overlap`)
- Files are uploaded programmatically via `google-genai` (`upload_to_file_search_store`) using `white_space_config`:
  - **`max_tokens_per_chunk = 400`**: Keeps multi-step support procedures together in a single retrieval unit without diluting vector similarity.
  - **`max_overlap_tokens = 50` (12.5%)**: Prevents context splits when a step crosses a chunk boundary.

### 3. Stateless Daily Delta Sync (`main.py`)
- Because cloud cron containers run on ephemeral filesystems, local state files do not persist between runs.
- Each uploaded document stores `article_id`, `content_hash` (SHA-256), `updated_at`, and `article_url` directly inside Gemini's **`custom_metadata`**.
- On every run, `main.py` lists remote documents from the File Search Store and classifies each article:
  - **Added**: Not present remotely → upload.
  - **Updated**: Same `article_id`, different `content_hash` → delete stale doc (`force=True`) and re-upload.
  - **Skipped**: Identical `content_hash` → no API write.
- Result: **zero external database required** and single source of truth between state and vector index.

### 4. Grounded Retrieval & Web UI (`ask.py`, `web/app.py`)
- Uses Gemini's managed `FileSearch` tool alongside the verbatim system prompt (helpful/concise tone, docs-only guardrail, ≤ 5 bullets, up to 3 `Article URL:` citations).
- **CLI (`ask.py -v`)**: Exposes full `grounding_metadata` (retrieved chunks, answer-to-chunk mapping, and token usage).
- **Web UI (`web/app.py`)**: Lightweight FastAPI app deployed on Vercel:
  - `GET /` — Clean OptiBot-style chat interface.
  - `GET /api/health` — Store connection and indexed document count.
  - `GET /api/docs` — Lists all indexed documents (`article_id`, `content_hash`, `updated_at`) from the Gemini File Search Store.
  - `POST /api/chat` — Multi-turn RAG chat returning `{ answer, citations, chunks, usage, latency_ms }` with automatic retry & model fallback on transient `503`/`429` spikes.

---

## Testing & Verification

### Automated Unit Tests (`pytest -v` — 9/9 Passing)
All tests run offline using mocked Gemini clients (zero API quota consumed) and are executed automatically inside the Docker image during every GitHub Actions run:

| Test File | Tests | What is verified |
| :--- | :---: | :--- |
| **`tests/test_scraper.py`** | 3 | Strips `<nav>`, ads, `<script>`, `<style>`, `<footer>`, vote widgets; preserves ATX headings, fenced code blocks, and relative links; derives canonical slugs; ensures `Article URL:` header & deterministic SHA-256 hash. |
| **`tests/test_delta_sync.py`** | 2 | Sliding-window chunk count calculation (`400 / 50` tokens, invalid overlap guard); stateless delta classification (`added`, `updated` with `force=True` delete before re-upload, `skipped`). |
| **`tests/test_web.py`** | 4 | Serves HTML UI (`GET /`), store health check (`GET /api/health`), Gemini document inspector (`GET /api/docs`), and RAG chat response + citations (`POST /api/chat`). |

### Live End-to-End Checks
- **Docker Single-Run:** `docker run --rm -e API_KEY=*** zenbot main.py` verified scraping 40 articles, matching all 40 remote hashes (`added=0, updated=0, skipped=40`), and exiting with code `0`.
- **Daily CI Workflow:** Verified on GitHub Actions (`Build Docker image` → `9/9 pytest` → `Delta Sync container` → `daily-sync-log` artifact).
- **Sanity & Guardrail Checks:** Verified live on Vercel (`https://zenbot-mu-six.vercel.app/`) for *"How do I add a YouTube video?"* (≤ 5 bullets + clickable `Article URL:`), multilingual support (English & Vietnamese), and strict out-of-scope refusal.
