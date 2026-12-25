# ScoutAI — AI-Powered Telegram Web Scraping & Research Assistant

**ScoutAI** is a modular, production-minded personal research, permitted web scraping, and intelligent data collection platform accessible primarily through Telegram and backed by a FastAPI + LangGraph + Celery + PostgreSQL + React Admin Dashboard stack.

> **Current Stage**: **Phase 0 Complete (Pending Review & Approval)** — Architecture, requirements, database schema, AI agent boundaries, security controls, and implementation roadmap are complete under `docs/`. No application code will be implemented until Phase 0 is explicitly approved.

---

## Key Capabilities

- **Telegram-First Research Assistant**: Supports slash commands (`/start`, `/help`, `/search`, `/scrape`, `/news`, `/results`, `/history`, `/status`, `/cancel`, `/export`, `/email`, `/schedule`, `/settings`) as well as natural-language requests.
- **Controlled AI Orchestration (LangGraph)**: Interprets intent, builds validated execution plans, selects permitted sources, and produces structured summaries and insights while strictly separating extracted facts from AI commentary.
- **Permitted Web Scraping Engine**: Static HTML (`BeautifulSoup`), dynamic JS (`Playwright`), and public API/RSS (`HTTPX`) adapters protected by SSRF validation, DNS/IP checks, redirect re-validation, and per-domain rate limiting.
- **Data Cleaning & Deduplication**: HTML sanitization, canonical URL normalization, SHA-256 content hashing, date normalization, and source attribution.
- **Asynchronous Background Processing**: Redis + Celery workers with 7-state job lifecycle tracking, partial-failure resilience, cooperative cancellation, and Celery Beat scheduled tasks/website change monitoring.
- **Authorized Gmail Integration**: Passwordless Google OAuth 2.0 with Fernet-encrypted token storage to email research digests with CSV/Excel attachments.
- **Multi-Format Exports & Admin Dashboard**: Telegram reports, CSV, Excel (`.xlsx`), JSON exports, and a 10-page React + TypeScript + Tailwind CSS administrative console.

---

## Planned Repository Structure

```text
ScoutAI/
├── docs/                       # Phase 0 Architecture & Design Specifications
├── backend/                    # FastAPI, LangGraph Agents, Telegram Bot, Scrapers, Celery, DB
├── frontend/                   # React + TypeScript + Tailwind Admin Dashboard
├── infra/                      # Dockerfiles, Nginx, Infrastructure configs
├── README.md
├── DEVELOPMENT_STATUS.md
├── .env.example
└── docker-compose.yml
```

*(Note: Currently, the repository contains Phase 0 documentation plus minimal preview server scaffolding from initial workspace setup. `backend/`, `frontend/`, `infra/`, and `docker-compose.yml` will be created starting in Phase 1 upon approval.)*

---

## Documentation Index (`docs/`)

| Document | Purpose |
|---|---|
| [`docs/PROJECT_REQUIREMENTS.md`](docs/PROJECT_REQUIREMENTS.md) | Business objectives, Mandatory/MVP/Advanced/Future classification, and Module 1–9 specs |
| [`docs/SYSTEM_ARCHITECTURE.md`](docs/SYSTEM_ARCHITECTURE.md) | System architecture, Mermaid diagrams, sync/async flows, and failure propagation |
| [`docs/USER_FLOWS.md`](docs/USER_FLOWS.md) | End-to-end journeys for all 5 core scenarios, exports, and error handling |
| [`docs/AI_AGENT_DESIGN.md`](docs/AI_AGENT_DESIGN.md) | LangGraph topology and specs/boundaries for all 8 agents |
| [`docs/DATABASE_DESIGN.md`](docs/DATABASE_DESIGN.md) | PostgreSQL + pgvector ER diagram, 8 core entities, indexes, and tenant isolation |
| [`docs/TECHNICAL_DECISIONS.md`](docs/TECHNICAL_DECISIONS.md) | Stack evaluation, ADRs, starter sources, scraping limits, and credential checklist |
| [`docs/SECURITY_AND_RISKS.md`](docs/SECURITY_AND_RISKS.md) | Threat model (Telegram auth, SSRF, prompt injection, OAuth, DoS) & risk register |
| [`docs/IMPLEMENTATION_ROADMAP.md`](docs/IMPLEMENTATION_ROADMAP.md) | Phases 0–11 deliverables, exit gates, and dependency graph |
| [`docs/REQUIREMENT_TRACEABILITY.md`](docs/REQUIREMENT_TRACEABILITY.md) | End-to-end requirement-to-component/table/phase/test mapping |
| [`docs/DEVELOPMENT_GUIDELINES.md`](docs/DEVELOPMENT_GUIDELINES.md) | Clean architecture, typing, async/Celery rules, logging, and testing gates |

---

## External Prerequisites (Required for Full Implementation)

- **Telegram Bot Token** (`@BotFather`, polling mode by default—no webhook URL/secret required) & allowed Telegram User IDs
- **Google Gemini API Key** (`GEMINI_API_KEY`, free tier supported for `gemini-helium` & `gemini-embedding-2`)
- **Google Cloud OAuth 2.0 Credentials** *(Optional / bypassed while `GMAIL_ENABLED=false`)*
- **Docker & Docker Compose** (for PostgreSQL 16 + pgvector, Redis 7, FastAPI, Celery Worker/Beat, and React frontend)

See [`DEVELOPMENT_STATUS.md`](DEVELOPMENT_STATUS.md) for current phase status, credential checklist, and open questions prior to Phase 1.