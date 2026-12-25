# ScoutAI — Implementation Roadmap

## 1. Release Strategy: MVP vs. Advanced & Future Scope

- **Core MVP (Phases 1–7 + Core Phase 8)**: Delivers all mandatory manager assignment requirements—Telegram bot (commands + NL), permitted multi-source scraping + URL scraping, deduplication, PostgreSQL persistence, Celery/Redis async execution, LangGraph AI summaries, Gmail OAuth delivery, CSV/Excel/JSON exports, and essential Admin Dashboard visibility.
- **Advanced (Phases 8–9)**: Full 10-page React Admin Dashboard (analytics, audit logs, React Flow), scheduled recurring research (Celery Beat), website change monitoring, keyword alerts, and LLM usage/cost tracking.
- **Future / Extensible (Phase 10–11)**: `pgvector` embeddings, semantic search, conversational RAG over collected research, historical comparisons, full security hardening, and production Docker deployment.

---

## 2. Phase-by-Phase Plan & Gates

### Phase 0 — Project Discovery, Requirements & Architecture Planning *(Current)*
- **Deliverables**: 10 files under `docs/`, updated `README.md`, `DEVELOPMENT_STATUS.md`.
- **Exit Gate**: Cross-checked consistency across requirements, schemas, agents, security, and roadmap + **Explicit User Approval**.

### Phase 1 — Project Setup & Telegram Integration
- **Scope**: Repository directory structure (`backend/`, `frontend/`, `infra/`), `.env.example`, Pydantic settings config, structured JSON logging, FastAPI skeleton (`/health`, `/ready`), `python-telegram-bot` polling/webhook handler, Telegram user authorization middleware, `/start`, `/help`, `/settings` stub, and basic command routing.
- **Exit Gate**: Bot responds to `/start` and `/help`, blocks unauthorized Telegram IDs, unit tests pass.

### Phase 2 — Web Scraping Engine & Data Processing
- **Scope**: `URLSecurityValidator` (SSRF + redirect checks), `HTTPX` fetcher, `BeautifulSoup` parser, `Playwright` renderer, rate limiter, 2–3 starter permitted adapters (Hacker News API, RSS/Atom News adapter, Public Jobs API adapter), HTML cleaner, canonical URL generator, SHA-256 deduplicator, and date/keyword normalization.
- **Exit Gate**: Scraper & SSRF test suites pass on fixture data; live smoke test on starter public sources succeeds.

### Phase 3 — Database Integration
- **Scope**: SQLAlchemy 2.x models for all 8 core entities, Alembic initial migration (`upgrade`/`downgrade`), tenant-isolated repository layer (`user_id` enforced), and connection to PostgreSQL.
- **Exit Gate**: Migrations run cleanly; repository unit/integration tests verify user-level isolation and deduplication constraints.

### Phase 4 — Background Processing (Celery & Redis)
- **Scope**: Celery app, Redis broker config, async-safe task execution wrapper, full 7-state job lifecycle (`PENDING` → `COMPLETED` / `PARTIALLY_COMPLETED` / `FAILED` / `CANCELLED`), progress updates, per-source partial failure isolation, `/status [job_id]`, `/cancel [job_id]`, `/results`, `/history`.
- **Exit Gate**: Jobs run asynchronously via worker, survive single-source failures as `PARTIALLY_COMPLETED`, and support cooperative cancellation.

### Phase 5 — AI Agent Integration (LangGraph + Gemini)
- **Scope**: Google Gemini provider abstraction (`gemini-helium`, + mock provider for tests), LangGraph state machine (`IntentAgent`, `PlanningAgent`, `SourceDiscoveryAgent`, `AnalysisAgent`, `ReportingAgent`), natural-language Telegram intake, prompt-injection fencing, token usage tracking, and deterministic fallback.
- **Exit Gate**: Scenarios 1 & 2 work end-to-end via natural-language Telegram messages with verified Pydantic outputs.

### Phase 6 — Gmail Integration *(Bypassed / Deferred Until Google Account Setup)*
- **Scope**: Feature-flagged behind `GMAIL_ENABLED=false` for now so Phases 7–11 can proceed without a Google Cloud OAuth app; when enabled, implements Google OAuth 2.0 consent/callback, Redis CSRF `state`, Fernet token encryption, `/email`, and disconnect/revoke flow.
- **Exit Gate**: When bypassed, `/email` reports clearly that Gmail delivery is disabled; when enabled, OAuth connects Gmail and delivers report emails + attachments.

### Phase 7 — Reporting & Export
- **Scope**: Telegram multi-chunk formatter with source links & timestamps, `/export csv`, Excel (`.xlsx` via `openpyxl`), and JSON exports via both Telegram document upload and FastAPI download endpoints.
- **Exit Gate**: Exported CSV, XLSX, and JSON files validate cleanly and respect user ownership.

### Phase 8 — React Admin Dashboard
- **Scope**: React + TypeScript + Tailwind + Recharts + React Flow SPA + FastAPI admin REST API + JWT/RBAC auth covering all 10 pages:
  1. Dashboard Overview
  2. Scraping Jobs
  3. Collected Results
  4. Configured Sources
  5. Scheduled Tasks
  6. Gmail Integrations
  7. User Management
  8. Analytics
  9. Audit Logs
  10. Settings
- **Exit Gate**: Frontend builds cleanly (`npm run build`), displays live backend data (no mock stats), and enforces admin RBAC.

### Phase 9 — Advanced Automation
- **Scope**: Celery Beat scheduler, `/schedule` Telegram command, cron validation, Scenario 3 (website change monitoring + baseline hash + AI meaningful diffing), Scenario 5 (daily 9 AM scheduled news summary), keyword alerts, and cost/usage dashboards.
- **Exit Gate**: Scheduled tasks and website change alerts trigger automatically and record notifications.

### Phase 10 — RAG & Semantic Search
- **Scope**: `pgvector` extension migration (`result_embeddings`), Gemini embedding pipeline (`gemini-embedding-2`), semantic search API/command, conversational RAG chat (powered by `gemini-helium`) over user's historical results with strict source citations, and historical comparison views.
- **Exit Gate**: RAG queries return grounded answers citing only the requesting user's stored `scraped_results`.

### Phase 11 — Testing, Security Hardening & Deployment
- **Scope**: Full integration & security regression suite (SSRF, BOLA/IDOR, prompt injection, OAuth encryption), production `docker-compose.yml` + Dockerfiles (non-root), webhook TLS setup guide, load/resource limit verification, and final documentation audit.
- **Exit Gate**: All test suites pass, Docker Compose stack boots cleanly, and `DEVELOPMENT_STATUS.md` reflects 100% verified functionality.

---

## 3. Dependency Flow

```mermaid
flowchart LR
    P0[Phase 0: Docs] --> P1[Phase 1: Setup & Bot]
    P1 --> P2[Phase 2: Scrapers]
    P1 --> P3[Phase 3: PostgreSQL]
    P2 --> P4[Phase 4: Celery/Redis]
    P3 --> P4
    P4 --> P5[Phase 5: LangGraph AI]
    P3 --> P6[Phase 6: Gmail OAuth]
    P4 --> P7[Phase 7: Exports/Reports]
    P5 --> P7
    P6 --> P7
    P7 --> P8[Phase 8: React Dashboard]
    P5 --> P9[Phase 9: Scheduling & Monitoring]
    P7 --> P9
    P3 --> P10[Phase 10: pgvector & RAG]
    P5 --> P10
    P8 --> P11[Phase 11: Hardening & Docker]
    P9 --> P11
    P10 --> P11
```
