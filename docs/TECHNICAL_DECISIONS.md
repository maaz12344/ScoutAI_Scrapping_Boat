# ScoutAI — Technical Decisions & Feasibility Analysis

## 1. Technology Stack Evaluation

| Layer | Selected Choice | Advantages | Limitations | Alternatives Considered |
|---|---|---|---|---|
| **Backend API** | Python 3.12+ / FastAPI / Pydantic v2 | Native async I/O, automatic OpenAPI docs, strong runtime validation, ideal ecosystem for scraping & LangGraph. | Requires disciplined async vs. sync boundary handling with Celery/SQLAlchemy. | Django + DRF (heavier boilerplate), Node.js/NestJS (weaker Python scraping/AI ecosystem). |
| **ORM & Migrations** | SQLAlchemy 2.x + Alembic | Explicit typed ORM (`Mapped[]`), mature Postgres/JSONB/pgvector support, reversible migrations. | Steeper learning curve than simple query builders. | Tortoise ORM (smaller ecosystem), raw `asyncpg` (manual migration overhead). |
| **Telegram Bot** | `python-telegram-bot` (v21+) | Async-native, supports both local polling and production webhooks, clean handler/conversation primitives. | Webhook mode requires public HTTPS TLS endpoint. | `aiogram` (comparable), raw HTTP webhook parsing (error-prone). |
| **AI Orchestration** | LangGraph + Google Gemini (`LLMProvider` Abstraction) | Explicit stateful graphs, deterministic checkpoints, free-tier Gemini (`gemini-helium`) + `gemini-embedding-2` support, easy provider swapping. | Adds dependency complexity if overused for simple deterministic tasks. | Raw SDK loops (harder state tracking), CrewAI (too autonomous/unpredictable). |
| **Web Scraping** | `HTTPX` + `BeautifulSoup` + `Playwright` | Fast static/API fetching via HTTPX/BS4; Playwright handles JS-heavy SPAs when required. | Playwright is memory-intensive (~150–300 MB/context) and fragile against anti-bot walls. | Scrapy (awkward inside Celery tasks), Selenium (slower, heavier than Playwright). |
| **Task Queue** | Celery + Redis + Celery Beat | Battle-tested retries, task revocation, cron scheduling, progress states, worker scaling. | Redis single-point-of-failure unless persisted/monitored; Celery async bridging needs care. | Dramatiq / ARQ (simpler async, less built-in Beat/ecosystem maturity), APScheduler (not distributed). |
| **Database** | PostgreSQL 16 + `pgvector` | ACID guarantees, JSONB indexing, native `pgvector` avoids running a separate vector DB in Phase 10. | `pgvector` HNSW indexes consume RAM at large scale (fine for personal/team scale). | SQLite (no concurrency/vector scale), MongoDB (weaker relational integrity), Pinecone (extra vendor). |
| **Gmail Integration** | Google OAuth 2.0 + Gmail API | Official, passwordless, granular scopes (`gmail.send`), reliable deliverability. | Requires Google Cloud OAuth consent verification for external/unlisted users (>100 test users). | SMTP with app passwords (less secure, poor UX, deprecated by Google). |
| **Admin Dashboard** | React + TypeScript + Tailwind + Recharts + React Flow | Fast component iteration, rich data visualization, interactive DAG/workflow visualization for agent/job pipelines. | Separate build artifact to serve via Nginx or static mount. | Next.js (unnecessary SSR complexity for internal admin console), Streamlit (limited UI polish). |
| **Containerization** | Docker + Docker Compose | Reproducible multi-service stack (FastAPI, Worker, Beat, Postgres, Redis, Frontend). | Local Docker RAM footprint (~2–3 GB with Playwright). | Bare-metal systemd scripts (harder reproducibility). |

---

## 2. Key Architectural Decisions (ADRs)

### ADR-001: Hybrid Deterministic + Bounded Agentic Execution
- **Decision**: Use LangGraph + LLM strictly for intent parsing, execution planning, and summarization/diff explanation; keep scraping, URL validation, deduplication, DB persistence, and exports 100% deterministic.
- **Rationale**: Prevents hallucinated URLs, prompt-injected tool calls, and runaway token costs while retaining natural-language UX.

### ADR-002: Static-First Scraping Escalation
- **Decision**: Always prefer `API / RSS (HTTPX)` → `Static HTML (HTTPX + BS4)` → `Playwright` (only when configured or required).
- **Rationale**: 10–30x faster, lower RAM, and far higher reliability than launching Chromium for every URL.

### ADR-003: Single-Provider LLM Abstraction (Google Gemini Free-Tier Default)
- **Decision**: Wrap LLM calls behind `LLMProvider` protocol (`backend/app/integrations/llm/`), defaulting to **Google Gemini** (`gemini-helium` for text/reasoning, `gemini-embedding-2` for embeddings via `GEMINI_API_KEY`).
- **Rationale**: Provides a free-tier-capable LLM + embedding stack out of the box, unit testing with deterministic mock providers, centralized token accounting, and future provider portability without touching agent logic.

### ADR-004: Starter Permitted Public Sources (Phase 2)
To validate multi-source research ethically without brittle anti-bot workarounds, Phase 2 begins with **3 reliable public sources**:
1. **Hacker News Official Firebase/Algolia API** (`hn.algolia.com/api/v1/search`) — Tech/AI articles & discussions (JSON API, no auth required, high reliability).
2. **Configurable Tech & AI RSS/Atom Feeds** (e.g., official engineering blogs / public news RSS feeds) — Standard XML/RSS extraction via `HTTPX` + `BeautifulSoup`.
3. **Public Remote/Tech Job Feeds** (e.g., Remotive / Arbeitnow public JSON APIs + RSS job feeds) — Structured job listings supporting Scenario 2 ("Python developer jobs").

---

## 3. Scraping Limitations & Feasibility Boundaries

- **Anti-Bot / CAPTCHA / Paywalls**: ScoutAI **will not** attempt to bypass Cloudflare challenges, CAPTCHAs, login walls, or paywalls. Targets returning HTTP 403/429 or challenge pages fail transparently with an informative source error.
- **DOM Drift**: Website-specific HTML adapters break if target sites redesign markup; adapters must degrade gracefully and include automated fixture tests.
- **JS Rendering Cost**: Headless Playwright consumes significant CPU/RAM; workers cap concurrent browser contexts (default `max=2` per worker) and enforce 25s page timeouts.
- **Legal & `robots.txt` Compliance**: Configured domains check `robots.txt` crawl directives and respect conservative per-domain rate limits.

---

## 4. External Services, Credentials & Cost Checklist

| Service / Credential | Purpose | Required By | Estimated Cost |
|---|---|---|---|
| **Telegram Bot Token** (`@BotFather`) | Bot intake & message delivery | Phase 1 | Free |
| **Telegram Allowed User IDs / Admin ID** | Initial access control | Phase 1 | Free |
| **Google Gemini API Key** (`GEMINI_API_KEY`) | Intent, planning, summaries (`gemini-helium`), embeddings (`gemini-embedding-2`) | Phase 5, 10 | Free tier available via Google AI Studio |
| **Google Cloud Project + OAuth 2.0 Client** (`GMAIL_ENABLED=true`, optional/deferred) | Gmail API authorization & email delivery (bypassed for now) | Phase 6 (Deferred) | Free tier (100 test users before verification) |
| **Fernet Encryption Key** (`TOKEN_ENCRYPTION_KEY`) | Encrypt OAuth tokens at rest | Phase 6 | Free (generated locally) |
| **JWT Signing Secret** (`JWT_SECRET_KEY`) | Admin dashboard authentication | Phase 8 | Free (generated locally) |
| **PostgreSQL 16 (+ pgvector) & Redis 7** | Persistence & Celery broker | Phase 3, 4 | Free via Docker local; managed cloud optional ($0–$25/mo) |

---

## 5. Runtime Environment Note (AI Studio Preview vs. Target Docker Stack)

- **Target Production/Repo Stack**: Multi-container Docker Compose stack (`Python 3.12 + FastAPI + Celery + Redis + PostgreSQL/pgvector + React`).
- **AI Studio Preview Container Note**: This AI Studio workspace currently runs a Linux Node.js 22 preview container exposing HTTP port `3000` (with an ephemeral filesystem and outbound HTTP/S only). When proceeding into Phases 1–11, we must align on whether to:
  1. Author the full Python/FastAPI/Docker codebase in `backend/`, `frontend/`, `infra/` for local/cloud Docker execution (plus optionally serve the React dashboard on port 3000 in preview), **and/or**
  2. Verify which Python/Postgres/Redis runtimes are available in this container versus Docker.
  *(Documented in `DEVELOPMENT_STATUS.md` Open Questions for user confirmation before Phase 1.)*
