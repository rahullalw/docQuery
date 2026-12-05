# DocQuery

Upload a **PDF** or **DOCX**, ask questions, and get **cited answers** with page numbers and verbatim quotes — or an explicit **"I couldn't find this in the document."** when the answer isn't there. Works via the Web UI and WhatsApp.

---

## Quick Start (Docker — Easiest Way)

1. **Copy the environment template and add your OpenRouter API key:**
   ```bash
   cp .env.example .env
   ```
   Open `.env` and set `OPENROUTER_API_KEY=...` (leave `DATABASE_URL` as `@db:5432` for Docker).

2. **Start PostgreSQL + DocQuery:**
   ```bash
   docker compose up --build
   ```
   This automatically starts `pgvector/pgvector:pg16`, runs `alembic upgrade head`, and launches the app.

3. **Open the Web UI:**
   Visit **http://localhost:8000**, upload a PDF or DOCX, wait for the status badge to turn `ready`, and start chatting.

---

## Testing WhatsApp

### Option A: Offline Simulator (No Twilio Account Needed)
Run against a local running Postgres (`localhost:5432` in `.env`):
```bash
WHATSAPP_PROVIDER=console python scripts/fake_whatsapp.py --file sample/crescent-harbor-condominium-ccr.pdf --ask "What are the pet rules?"
```

### Option B: Live Twilio Sandbox + Cloudflare Tunnel
1. Run `docker compose up`.
2. Expose port 8000 using Cloudflare Tunnel (`cloudflared`):
   ```bash
   cloudflared tunnel --url http://localhost:8000
   ```
   Copy the generated `https://<subdomain>.trycloudflare.com` URL.
3. Set `PUBLIC_BASE_URL`, `TWILIO_ACCOUNT_SID`, and `TWILIO_AUTH_TOKEN` in `.env` and restart `docker compose up`.
4. In **Twilio Console → Messaging → Try it out → WhatsApp Sandbox**, set **"When a message comes in"** to `https://<subdomain>.trycloudflare.com/webhooks/whatsapp` (`POST`).
5. Send a PDF/DOCX on WhatsApp, wait for `"Ready, ask me anything."`, then ask questions or use `/list`, `/use <n>`, `/new`.

---

## Running Tests

```bash
# Fast offline unit tests
pytest tests/unit -v

# End-to-end RAG evaluation (requires Postgres + OPENROUTER_API_KEY)
pytest tests/eval -m eval -v
```

---

## Architecture

```text
  Web UI (HTML + HTMX)                 WhatsApp (Twilio / Console)
           │                                       │
           ▼                                       ▼
  ┌────────────────────────── FastAPI ──────────────────────────┐
  │  /documents     /documents/{id}/chat     /webhooks/whatsapp │
  │                          │                                  │
  │               ┌──────────▼──────────┐                       │
  │               │   answer() service  │  (channel-agnostic)   │
  │               └──────────┬──────────┘                       │
  │   ingest.py · chunking.py · retrieval.py · rerank.py        │
  └──────────────┬─────────────────────────────────┬────────────┘
                 ▼                                 ▼
     PostgreSQL 16 + pgvector                 OpenRouter API
   (documents, chunks, vectors,           (LLM, embeddings, rerank)
     tsvector, chats, messages)
```

### Key Design Choices
- **Ingestion:** `PyMuPDF` (PDF) and `python-docx` (DOCX) extract text per page, reject scanned/empty PDFs, split into ~800-token chunks (100-token overlap) keeping exact `page` metadata, and embed in batches via LiteLLM + OpenRouter (`EMBEDDING_DIM=4096`).
- **Hybrid Retrieval + RRF:** Every question runs both `pgvector` cosine search (`TOP_K_VECTOR=20`) and PostgreSQL `tsvector` full-text search (`TOP_K_KEYWORD=20`) scoped to one `document_id`, fused via Reciprocal Rank Fusion (`1 / (60 + rank)`).
- **Rerank & Not-Found Gate:** Top candidates are scored via OpenRouter's `/api/v1/rerank` (`TOP_K_RERANK=5`). If the best score is below `NOT_FOUND_THRESHOLD` (`0.30`), the LLM is skipped and `"I couldn't find this in the document."` is returned immediately.
- **Verified Citations:** The LLM returns structured JSON with verbatim quotes; `verify_citations()` checks each quote against its chunk text in Python and drops invalid citations.
- **Extensible WhatsApp Provider:** `WhatsAppProvider` (`app/providers/whatsapp_base.py`) decouples Twilio/Console from webhook routing so Meta Cloud API can be added later as a single provider class.

