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
  - `POST /api/chat` — Multi-turn RAG chat returning `{ answer, citations, chunks, usage, latency_ms }`.
