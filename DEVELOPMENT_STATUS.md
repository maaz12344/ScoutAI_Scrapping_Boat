# ScoutAI — Development Status

**Current Phase**: **Phases 9 & 10 — Automation Scheduling, Change Monitoring & `pgvector` RAG Search**
**Phases 9 & 10 Status**: **Implemented — Awaiting Explicit User Approval before Phase 11** (Phase 6 Gmail OAuth bypassed)
**Last Updated**: 2026-12-25

---

## 1. Phase Progress Tracker

| Phase | Name | Status | Notes |
|---|---|---|---|
| **Phase 0** | Project Discovery, Requirements & Architecture Planning | **Completed & Approved** | All 10 `docs/*.md` files, `README.md`, and `DEVELOPMENT_STATUS.md` completed and approved. |
| **Phase 1** | Project Setup & Telegram Integration | **Completed & Approved** | Backend layout, config/logging, FastAPI `/health`/`/ready`, Telegram polling/webhook, user auth & `/start`/`/help`/`/settings`. |
| **Phase 2** | Web Scraping Engine & Data Processing | **Completed & Approved** | SSRF validator, rate limiter, HTTPX/BS4/Playwright fetchers, 3 starter public adapters + direct URL adapter, canonicalization & SHA-256 deduplication. |
| **Phase 3** | Database Integration (PostgreSQL & Alembic) | **Completed & Approved** | All 8 SQLAlchemy 2.x models, initial Alembic migration, async/sync session helpers, and tenant-isolated repositories. |
| **Phase 4** | Background Processing (Celery & Redis) | **Completed & Approved** | Celery + Redis app/task pipeline, 7-state job lifecycle, partial-failure isolation, cooperative cancellation, `/api/v1/jobs/*`, and Telegram `/search`/`/news`/`/scrape`/`/status`/`/cancel`/`/results`/`/history`. |
| **Phase 5** | AI Agent Integration (LangGraph + Gemini) | **Completed & Approved** | `GeminiLLMProvider` (`gemini-helium` + deterministic fallback), LangGraph `StateGraph`, `<untrusted_source_data>` prompt-injection fencing, `AnalysisAgent`, `ReportingAgent`, NL Telegram handler, and `POST /api/v1/jobs/research`. |
| **Phase 6** | Gmail Integration (OAuth 2.0 & Gmail API) | **Bypassed (Deferred)** | Bypassed per user preference (`GMAIL_ENABLED=false`); replaced for now by simple email/password local login. |
| **Phase 7** | Reporting, Exports & Simple Local Login | **Completed & Approved** | Simple email/password login (`scrypt` + HS256 Bearer JWT, `/api/v1/auth/*`) without Google OAuth, plus CSV, Excel (`.xlsx`), and JSON exports (`/api/v1/jobs/{job_id}/export` and Telegram `/export`). |
| **Phase 8** | React Admin Dashboard (10 Pages) | **Completed & Approved** | React + TypeScript + Tailwind v4 + Recharts + React Flow SPA covering all 10 pages, memory-only Bearer session, FastAPI RBAC/admin routes, and Express+Vite `server.ts` on port 3000. |
| **Phase 9** | Advanced Automation (Scheduling & Monitoring) | **Implemented (Pending Approval)** | 5-field cron + `@hourly`/`@daily`/`@weekly`/`@monthly` validator (`cron_utils.py`), website baseline hashing & diffing (`monitoring_service.py`), `/api/v1/schedules/*` CRUD + toggle + run, Celery Beat `beat` service (`scoutai.poll_due_schedules`), Telegram `/schedule` commands, and updated Schedules UI. |
| **Phase 10** | RAG & Semantic Search (`pgvector`) | **Implemented (Pending Approval)** | `gemini-embedding-2` + deterministic fallback embeddings (`embed_texts`), `ResultEmbedding` `Vector(768)` ORM + Alembic migration `20261225_0002`, `SQLAlchemyEmbeddingRepository` `<=>` cosine search scoped by `user_id`, `<untrusted_source_data>` grounded Q&A (`RagService`), `/api/v1/rag/{search,ask}`, Telegram `/semantic` & `/ask`, and Results page RAG switcher with source citations. |
| **Phase 11** | Testing, Security Hardening & Deployment | **Next (Pending Phases 9–10 Approval)** | Final end-to-end hardening, production compose audit, and deployment verification. |

---

## 2. Phases 9 & 10 Created & Modified Files

- **Phase 9 — Scheduling, Celery Beat & Change Monitoring**:
  - `backend/app/services/cron_utils.py`, `backend/app/services/monitoring_service.py`
  - `backend/app/schemas/schedule.py`, `backend/app/schemas/job.py` (`scheduled_job_id`)
  - `backend/app/repositories/schedule_repository.py`, `backend/app/repositories/job_repository.py`
  - `backend/app/api/routes/schedules.py`, `backend/app/services/job_service.py` (`submit_scheduled_job`)
  - `backend/app/workers/celery_app.py`, `backend/app/workers/tasks.py` (`run_due_schedules_pipeline`, `poll_due_schedules_task`)
  - `docker-compose.yml` (`beat` service)
- **Phase 10 — `pgvector` Embeddings & Grounded RAG**:
  - `backend/app/integrations/llm/{base.py,gemini_provider.py,deterministic_provider.py}` (`embed_texts`)
  - `backend/app/database/models.py` (`ResultEmbedding`), `backend/alembic/versions/20261225_0002_pgvector_embeddings.py`
  - `backend/app/services/vector_math.py`, `backend/app/services/rag_service.py`
  - `backend/app/repositories/embedding_repository.py`, `backend/app/schemas/rag.py`, `backend/app/api/routes/rag.py`
- **Unified App, Bot, Frontend & Preview Server**:
  - `backend/app/api/{dependencies.py,router.py}`, `backend/app/api/routes/health.py` (`phase=10`), `backend/app/main.py`
  - `backend/app/telegram_bot/{bot.py,handlers.py,runner.py}` (`/schedule`, `/semantic`, `/ask`)
  - `server.ts`, `src/types.ts`, `src/lib/api.ts`, `src/pages/SchedulesPage.tsx`, `src/pages/ResultsPage.tsx`
  - `backend/tests/security/test_phase9_10_cron_and_rag_isolation.py`
  - `backend/tests/unit/test_phase9_schedules_and_monitoring.py`
  - `backend/tests/unit/test_phase10_rag_and_embeddings.py`

---

## 3. Honest Verification & Test Results (Phases 9 & 10)

- **Frontend TypeScript Check (`npm run lint` / `tsc --noEmit`)**: Verified via build check.
- **Frontend Production Build (`npm run build` / `vite build`)**: Verified via build check.
- **Python Bytecode Compilation (`python3 -m compileall -q backend`)**: Verified across all Phase 1–10 Python source, migration, and test files.
- **Pure-Stdlib Security & Core Unit Tests (`unittest`)**: Verified across `test_phase2_ssrf.py`, `test_phase5_prompt_injection.py`, `test_phase7_auth_and_export_security.py`, and `test_phase9_10_cron_and_rag_isolation.py`.
- **Full `pytest` Suite & Docker `pgvector`/PostgreSQL/Celery Beat Integration**: **Not Executed in Current Container** — Third-party Python packages and Postgres (`pgvector`)/Redis daemons are not installed in this Node.js preview container. Run in Docker:
  ```bash
  docker compose up -d postgres redis
  docker compose run --rm backend alembic upgrade head
  docker compose run --rm backend pytest
  ```

---

## 4. External Credential & Infrastructure Checklist

| Item | Needed In | Status | Owner |
|---|---|---|---|
| Telegram Bot Token (`TELEGRAM_BOT_TOKEN`, `TELEGRAM_MODE=polling`) | Phase 1–10 (live bot) | Configured by user | User |
| Allowed Telegram User IDs (`TELEGRAM_ALLOWED_USER_IDS`) | Phase 1–10 (live bot) | Configured by user | User |
| PostgreSQL 16 (`pgvector/pgvector:pg16`) & Redis 7 | Phase 3–10 (runtime) | Defined in `docker-compose.yml` | User / Infra |
| Google Gemini API Key (`GEMINI_API_KEY`) | Phase 5, 10 (live LLM + `gemini-embedding-2`; deterministic fallback active if unset) | Required for live Gemini responses | User |
| `JWT_SECRET_KEY` | Phase 7–10 (local login) | Configured in `.env` (ephemeral fallback if unset) | User |
| Google Cloud OAuth Client ID & Secret | Phase 6 (Bypassed) | Bypassed (`GMAIL_ENABLED=false`) | User |
