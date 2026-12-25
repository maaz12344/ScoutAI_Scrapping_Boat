# ScoutAI — AI-Powered Telegram Web Scraping & Research Assistant

**ScoutAI** is a modular personal research, permitted web scraping, and intelligent data collection platform accessible through Telegram and a React Admin Dashboard, backed by FastAPI, LangGraph, Google Gemini, Celery/Redis, and PostgreSQL with `pgvector`.

> **Current Stage**: **Phase 11 Complete (Production & Render Blueprint Ready)** — Phase 6 (Gmail OAuth) is bypassed in favor of local email/password sign-in.

---

## One-Click Deploy to Render (Free Tier Ready)

This repository includes a Free-Tier [`render.yaml`](render.yaml) Blueprint (zero paid worker instances required):
- Free PostgreSQL 16 (`scoutai-db` with `pgvector`)
- Free FastAPI Backend (`scoutai-backend` running migrations, Telegram webhook, and `WORKER_MODE=inline` background jobs/schedules)
- Free React Admin Dashboard (`scoutai-frontend`)

*(If you want dedicated paid Celery workers, Redis Key Value, and a separate polling bot container later, deploy [`render.production.yaml`](render.production.yaml).)*

Once pushed to GitHub, open:

```text
https://render.com/deploy?repo=https://github.com/<YOUR_GITHUB_USERNAME>/<YOUR_REPO_NAME>
```

Or click below (after updating the `repo=` URL to your GitHub repository):

[![Deploy to Render](https://render.com/images/deploy-to-render-button.svg)](https://render.com/deploy)

Render will prompt once for your 4 runtime values (`TELEGRAM_BOT_TOKEN`, `TELEGRAM_ALLOWED_USER_IDS`, `TELEGRAM_ADMIN_USER_IDS`, `GEMINI_API_KEY`) and deploy all services automatically.

---

## Key Capabilities

- **Telegram-First Research Assistant**: Supports `/start`, `/help`, `/search`, `/scrape`, `/news`, `/results`, `/history`, `/status`, `/cancel`, `/export`, `/schedule`, `/semantic`, `/ask`, and `/settings`, plus natural-language queries.
- **Controlled AI Orchestration (LangGraph + Gemini)**: Classifies intent (`gemini-3.5-flash-lite`), enforces URL/source boundaries, and summarizes untrusted content fenced inside `<untrusted_source_data>` tags with deterministic fallback.
- **Permitted Web Scraping Engine**: Static HTML (`BeautifulSoup`), dynamic JS (`Playwright`), and public API/RSS (`HTTPX`) adapters with SSRF validation, DNS/IP blocking, redirect re-validation, and per-domain rate limiting.
- **Semantic Search & Grounded RAG (`pgvector`)**: Embeds collected records and supports similarity search (`/semantic`) and cited Q&A (`/ask`).
- **Scheduling & Change Monitoring**: Cron schedules and webpage diff alerts powered by Celery Beat.
- **Admin Dashboard & Multi-Format Exports**: 10-page React + TypeScript + Tailwind v4 console with email/password authentication (`Setup Admin` bootstrap) and CSV, Excel (`.xlsx`), and JSON exports.

---

## Local Development (Docker Compose)

1. Copy `.env.example` to `.env` and set `TELEGRAM_BOT_TOKEN`, `TELEGRAM_ALLOWED_USER_IDS`, `TELEGRAM_ADMIN_USER_IDS`, and `GEMINI_API_KEY`.
2. Start all services and run migrations:
   ```bash
   docker compose up -d --build
   docker compose run --rm backend alembic upgrade head
   ```
3. Run the backend test suite:
   ```bash
   docker compose run --rm backend pytest
   ```
4. Start the React dashboard on `http://localhost:3000`:
   ```bash
   npm install
   npm run dev
   ```

---

## Documentation Index (`docs/`)

| Document | Purpose |
|---|---|
| [`docs/PROJECT_REQUIREMENTS.md`](docs/PROJECT_REQUIREMENTS.md) | Business objectives and functional specifications |
| [`docs/SYSTEM_ARCHITECTURE.md`](docs/SYSTEM_ARCHITECTURE.md) | System architecture, sync/async flows, and failure isolation |
| [`docs/USER_FLOWS.md`](docs/USER_FLOWS.md) | End-to-end user journeys and error handling |
| [`docs/AI_AGENT_DESIGN.md`](docs/AI_AGENT_DESIGN.md) | LangGraph topology and agent safety boundaries |
| [`docs/DATABASE_DESIGN.md`](docs/DATABASE_DESIGN.md) | PostgreSQL + `pgvector` schema and tenant isolation |
| [`docs/TECHNICAL_DECISIONS.md`](docs/TECHNICAL_DECISIONS.md) | Stack decisions, starter sources, and credential checklist |
| [`docs/SECURITY_AND_RISKS.md`](docs/SECURITY_AND_RISKS.md) | Threat model (Telegram auth, SSRF, prompt injection, DoS) |
| [`docs/IMPLEMENTATION_ROADMAP.md`](docs/IMPLEMENTATION_ROADMAP.md) | Phases 0–11 deliverables and exit gates |
| [`docs/REQUIREMENT_TRACEABILITY.md`](docs/REQUIREMENT_TRACEABILITY.md) | End-to-end requirement mapping |
| [`docs/DEVELOPMENT_GUIDELINES.md`](docs/DEVELOPMENT_GUIDELINES.md) | Architecture, async/Celery rules, logging, and testing gates |

See [`DEVELOPMENT_STATUS.md`](DEVELOPMENT_STATUS.md) for current build and verification status.