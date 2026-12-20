<div align="center">

# ZenBot

**Automated Help Center scraper, stateless daily delta sync to Google Gemini File Search Store, and interactive RAG support assistant.**

<a href="https://zenbot-mu-six.vercel.app/"><img src="https://img.shields.io/badge/Live_Demo-Vercel-16a34a?style=flat-square&logo=vercel&logoColor=white" alt="Live Demo"></a>
<a href="https://github.com/phanngochoa2004/Zenbot/actions/workflows/daily-sync.yml"><img src="https://img.shields.io/github/actions/workflow/status/phanngochoa2004/Zenbot/daily-sync.yml?style=flat-square&label=daily%20sync" alt="Daily Sync"></a>
<img src="https://img.shields.io/badge/Python-3.13-3776AB?style=flat-square&logo=python&logoColor=white" alt="Python 3.13">
<img src="https://img.shields.io/badge/Gemini-File_Search_API-4285F4?style=flat-square&logo=google&logoColor=white" alt="Gemini File Search">
<img src="https://img.shields.io/badge/Docker-exit_0-2496ED?style=flat-square&logo=docker&logoColor=white" alt="Docker">
<img src="https://img.shields.io/badge/pytest-8%2F8_passed-16a34a?style=flat-square" alt="Tests">

<br><br>

<table>
<tr>
<td align="center" width="25%"><h3>40 articles</h3>Clean Markdown<br><sub>Zendesk API → ATX headings, code &amp; relative links</sub></td>
<td align="center" width="25%"><h3>400 / 50</h3>Chunking window<br><sub>tokens/chunk · 12.5% overlap via Gemini API</sub></td>
<td align="center" width="25%"><h3>0 external DBs</h3>Stateless delta sync<br><sub>SHA-256 hash stored in <code>custom_metadata</code></sub></td>
<td align="center" width="25%"><h3>Daily Cron</h3>Dockerized job<br><sub>Logs <code>added</code>, <code>updated</code>, <code>skipped</code> &amp; exits <code>0</code></sub></td>
</tr>
</table>

**[Live Demo](https://zenbot-mu-six.vercel.app/) · [Daily Job Logs](https://github.com/phanngochoa2004/Zenbot/actions/runs/50581291121) · [Architecture](docs/ARCHITECTURE.md) · [Quick Start](#quick-start) · [Docker](#docker) · [Sanity Check](#sanity-check)**

</div>

---

## Architecture

```text
Zendesk API ──▶ Clean Markdown + SHA-256 ──▶ Stateless Delta Sync ──▶ Gemini File Search Store ──▶ Assistant / Web UI
```

| Stage | Module | What it does |
| :--- | :--- | :--- |
| **1. Scrape & Clean** | `src/scraper.py` | Fetches ≥ 30 published articles (default `40`) via Zendesk API, strips nav/ads/scripts (`BeautifulSoup4`), converts to clean ATX Markdown (`markdownify`), prepends `Article URL:` for reliable citations, and computes a SHA-256 `content_hash`. |
| **2. Chunk & Embed** | `src/vector_store.py` | Uploads `.md` files exclusively via `google-genai` API (`upload_to_file_search_store`) with `white_space_config` (**`400` tokens/chunk, `50` overlap**). 400 tokens keeps step-by-step procedures intact; 50-token overlap prevents boundary context loss. Logs `files_embedded` and `chunks_embedded`. |
| **3. Stateless Delta** | `main.py` | Stores `article_id` & `content_hash` in Gemini `custom_metadata`. Each daily run lists remote docs and uploads only `added` or `updated` (force-deleting stale docs) while skipping unchanged ones (`skipped`)—no external database needed. |
| **4. Assistant & UI** | `ask.py`, `web/app.py` | Queries Gemini with the verbatim system prompt + `FileSearch` tool. Includes CLI grounding inspector (`ask.py -v`) and a live FastAPI Web UI deployed on Vercel. |

---

## Quick Start

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate  |  macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
cp .env.sample .env                                # Set API_KEY=<your_gemini_api_key>

python main.py                                     # Scrape + delta upload (logs counts & chunks)
python ask.py -v "How do I add a YouTube video?"   # CLI sanity check with grounding chunks
uvicorn web.app:app --port 8000                    # Local Web UI at http://localhost:8000
pytest -v                                          # Automated unit tests (8/8 passing)
```

## Docker

```bash
docker build -t zenbot .
docker run --rm -e API_KEY=your_gemini_api_key zenbot main.py
```

Runs a single scrape + delta-sync pass and exits with code `0`. Scheduled daily at `02:00 UTC` via [GitHub Actions](https://github.com/phanngochoa2004/Zenbot/actions/workflows/daily-sync.yml) ([latest verified run logs](https://github.com/phanngochoa2004/Zenbot/actions/runs/50581291121)).

---

## Sanity Check

<div align="center">

Prompt: **"How do I add a YouTube video?"** — answered from uploaded docs with cited `Article URL:`

<img src="assets/sanity_check.png" alt="ZenBot Sanity Check" width="520">

</div>
