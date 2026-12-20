# kb-sync-bot

Automated Help Center scraper, Markdown normalizer, and stateless daily delta uploader to a **Google Gemini File Search Store** (vector store) via API, plus a lightweight OptiBot Web UI.

## Architecture & Chunking Strategy
1. **Scrape & Normalize (`src/scraper.py`):** Pulls ≥ 30 published articles (default `40`) via the Zendesk Help Center API, strips nav/ads/scripts with `BeautifulSoup4`, converts HTML to clean ATX Markdown with `markdownify` (preserving headings, fenced code blocks, and relative links), prepends an explicit `Article URL:` header for accurate citations, and computes a deterministic SHA-256 `content_hash`.
2. **Programmatic Vector Store & Chunking (`src/vector_store.py`):** Uploads `.md` files exclusively through the `google-genai` API (`file_search_stores.upload_to_file_search_store`) using `white_space_config` with **`max_tokens_per_chunk=400`** and **`max_overlap_tokens=50`** (12.5% overlap). A 400-token window keeps step-by-step support procedures together without diluting retrieval precision, while the 50-token overlap prevents context loss across section boundaries.
3. **Stateless Daily Delta Sync:** Each indexed document stores `article_id` and `content_hash` in Gemini `custom_metadata`. On every run, `main.py` lists remote documents and uploads only new (`added`) or modified (`updated`, deleting the stale document with `force=True`) articles while skipping unchanged ones (`skipped`)—no external database required.

## Setup & Run Locally
```bash
python -m venv .venv
# Windows: .venv\Scripts\activate  |  macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
cp .env.sample .env   # Add your Gemini API key to API_KEY
python main.py        # Scrape + delta sync (logs added/updated/skipped, files & chunks)
python ask.py -v "How do I add a YouTube video?"
uvicorn web.app:app --port 8000  # Interactive Web UI at http://localhost:8000
```

## Run with Docker
```bash
docker build -t kb-sync-bot .
docker run --rm -e API_KEY=your_gemini_api_key kb-sync-bot main.py
```
Runs once and exits with code `0`.

## Tests
```bash
pytest -v
```

## Daily Job Logs & Live Demo
- **Daily Docker Cron Job:** Scheduled daily at `02:00 UTC` via GitHub Actions (`.github/workflows/daily-sync.yml`, also includes `render.yaml`).
  - **Public Job Logs / Last Run Artifact:** _[Add GitHub Actions run URL after first trigger]_
- **Live OptiBot Web UI (Extra Credit — Vercel):** _[Add Vercel URL after deployment]_

## Sanity Check Screenshot
Question: **"How do I add a YouTube video?"**

![Assistant Sanity Check](assets/sanity_check.png)
