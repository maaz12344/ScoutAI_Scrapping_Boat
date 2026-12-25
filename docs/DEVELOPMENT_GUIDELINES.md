# ScoutAI — Development Guidelines

## 1. Architectural & Code Structure Standards

ScoutAI adheres to **Clean Architecture** with strict unidirectional dependencies:

```text
api / telegram_bot / workers  (Delivery & Entry Points)
          ↓
    services / agents         (Business Logic & Bounded AI Orchestration)
          ↓
      repositories            (Data Access & Mandatory user_id Isolation)
          ↓
  database / integrations     (SQLAlchemy Models, HTTPX, Google Gemini, Gmail)
```

### Layer Rules
- **Routes (`api/`) & Bot Handlers (`telegram_bot/`)**: Parse/validate input with Pydantic, authenticate the caller, invoke a Service, and serialize the response. Zero direct SQL queries or scraping logic in handlers.
- **Services (`services/`)**: Contain deterministic domain logic (SSRF validation, deduplication, job lifecycle, exports, diffing). Stateless and unit-testable via injected repositories/clients.
- **Repositories (`repositories/`)**: Encapsulate all SQLAlchemy queries. Every user-owned query method MUST accept `user_id: int` and filter explicitly by `user_id`.
- **Scrapers (`scrapers/`)**: Implement `BaseScraperAdapter` (`fetch()`, `parse()`, `health_check()`). Never bypass `URLSecurityValidator` or `DomainRateLimiter`.

---

## 2. Python Coding Standards

- **Runtime & Typing**: Python 3.12+. Full type annotations (`from __future__ import annotations` where helpful, strict `mypy` / `ruff` compliance). Avoid `Any` unless interfacing with untyped third-party payloads that are immediately validated via Pydantic.
- **Validation**: Use **Pydantic v2** (`BaseModel`, `BaseSettings`) for all API schemas, configuration settings, LangGraph inputs/outputs, and normalized scraper records.
- **Async / Sync Discipline**:
  - FastAPI, `python-telegram-bot`, `HTTPX`, and Playwright async APIs use `async`/`await` without blocking the event loop (never call `time.sleep`, `requests.get`, or heavy synchronous file I/O inside async handlers).
  - Celery worker tasks run synchronously by default; bridge async scraper/service coroutines cleanly via a dedicated per-task event loop helper (`asyncio.run(...)` or scoped runner) and dispose async DB engines/pools cleanly after task completion.
- **Dependency Injection**: Use FastAPI `Depends()` for DB sessions, current user resolution, and service factories; pass dependencies explicitly into services for effortless mocking in Pytest.

---

## 3. Target Repository Layout

```text
ScoutAI/
├── docs/                       # Phase 0 Architecture & Design Specifications
├── backend/
│   ├── app/
│   │   ├── api/                # FastAPI routers (health, auth, jobs, exports, integrations, admin)
│   │   ├── agents/             # LangGraph workflow & bounded agent nodes
│   │   ├── telegram_bot/       # Commands, NL handler, middleware, formatters
│   │   ├── scrapers/           # URL validator, rate limiter, HTTPX/BS4/Playwright, adapters
│   │   ├── services/           # Job orchestration, processing, exports, monitoring, RAG
│   │   ├── workers/            # Celery app, scraping tasks, Beat schedules
│   │   ├── database/           # SQLAlchemy engine, base, models, Alembic migrations
│   │   ├── schemas/            # Pydantic v2 request/response/agent DTOs
│   │   ├── integrations/       # Google Gemini provider abstraction, Google OAuth & Gmail API
│   │   ├── repositories/       # Tenant-isolated DB repositories
│   │   └── config/             # Settings, logging, security constants
│   └── tests/
│       ├── unit/
│       ├── integration/
│       └── security/
├── frontend/
│   └── src/                    # React + TypeScript + Tailwind Admin Dashboard
├── infra/                      # Dockerfiles, Nginx config, init scripts
├── README.md
├── DEVELOPMENT_STATUS.md
├── .env.example
└── docker-compose.yml
```

---

## 4. Error Handling & Structured Logging

- **Domain Exceptions**: Define typed domain exceptions (`UnauthorizedAccessError`, `SSRFBlockedError`, `SourceExecutionError`, `IntegrationNotConnectedError`, `JobNotFoundError`) mapped centrally in FastAPI exception handlers and Telegram error responders.
- **Structured Logging (`structlog`)**: Emit JSON logs containing `timestamp`, `level`, `logger`, `correlation_id`, `user_id`, `job_id`, and `event`.
- **Secret Redaction**: Automatically scrub any field matching `token`, `secret`, `password`, `api_key`, `authorization`, or `cookie` before logging.

---

## 5. Testing & Quality Gates

Every phase must pass its relevant checks before completion:
1. **Unit Tests (`pytest tests/unit`)**: Test URL canonicalization, SHA-256 deduplication, HTML cleaning, cron validation, Pydantic agent schemas (using mock LLM provider), and export formatters.
2. **Security Tests (`pytest tests/security`)**: Test SSRF blocking (localhost, RFC-1918, IPv6 `::1`, cloud metadata `169.254.169.254`, unsafe redirects), cross-user BOLA/IDOR denial, and prompt-injection delimiters.
3. **Integration Tests (`pytest tests/integration`)**: Test Alembic migrations, repository tenant isolation against PostgreSQL, Celery task state transitions, and API contracts.
4. **Frontend Checks**: `npm run lint`, TypeScript typecheck (`tsc --noEmit`), and production build (`npm run build`).

---

## 6. Global Development Rules Checklist

1. Complete and approve Phase 0 before writing application code.
2. Implement one approved phase at a time; never skip phases.
3. Update `DEVELOPMENT_STATUS.md` and `docs/IMPLEMENTATION_ROADMAP.md` (when milestones shift) after each phase.
4. Run relevant tests after every implementation phase and report results honestly.
5. Never claim a feature works unless it has been implemented and tested.
6. Keep documentation, SQLAlchemy models, Alembic migrations, Pydantic schemas, and API contracts strictly synchronized.
