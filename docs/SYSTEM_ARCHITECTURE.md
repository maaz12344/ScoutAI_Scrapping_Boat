# ScoutAI — System Architecture

## 1. Architectural Style & Layers

ScoutAI follows a **modular Clean Architecture** split across an asynchronous API/Bot control plane, a distributed background worker plane, a persistent data plane, and an administrative UI plane:

1. **Presentation / Edge Layer**:
   - **Telegram Bot Adapter** (`python-telegram-bot`): Polling mode for local development; webhook endpoint (`/api/v1/telegram/webhook`) with secret-token verification for production.
   - **FastAPI REST API** (`backend/app/api`): Serves Telegram webhooks, Google OAuth callbacks, Admin Dashboard APIs, export downloads, and health probes (`/health`, `/ready`).
   - **React Admin Dashboard** (`frontend/`): React + TypeScript + Tailwind CSS + Recharts + React Flow SPA consuming authenticated FastAPI endpoints.
2. **Application & Orchestration Layer**:
   - **LangGraph AI Orchestrator** (`backend/app/agents`): Bounded state-machine coordinating intent recognition, task planning, source selection, AI summarization, and report synthesis.
   - **Domain Services** (`backend/app/services`): Deterministic business logic for job lifecycle, URL/SSRF validation, HTML normalization/deduplication, export generation (CSV/XLSX/JSON), website diffing, and notification dispatch.
3. **Execution & Integration Layer**:
   - **Celery Workers & Celery Beat** (`backend/app/workers`): Asynchronous scraping execution, retries, partial failure isolation, scheduled tasks, and periodic website monitoring.
   - **Web Scraping Engine** (`backend/app/scrapers`): Unified adapter interface backed by `HTTPX`, `BeautifulSoup`, and pooled headless `Playwright`.
   - **External Integrations** (`backend/app/integrations`): Google Gemini (`google-genai` SDK, `gemini-helium`) provider abstraction and optional/deferred Google OAuth 2.0 / Gmail API client.
4. **Persistence Layer**:
   - **Repositories** (`backend/app/repositories`): Tenant-isolated (`user_id` scoped) SQLAlchemy 2.x async/sync repositories.
   - **PostgreSQL (+ pgvector)** & **Redis**: Primary relational store + vector store (Phase 10) and Celery broker/rate-limit/cancellation cache.

---

## 2. High-Level System Architecture Diagram

```mermaid
flowchart TB
    subgraph External["External Services & Channels"]
        TG["Telegram Bot API"]
        WEB["Permitted Public Websites & APIs"]
        OAI["Google Gemini / LLM Provider"]
        GMAIL["Google OAuth 2.0 & Gmail API"]
    end

    subgraph Edge["Control & UI Plane"]
        ADMIN["React Admin Dashboard\n(TS + Tailwind + Recharts + React Flow)"]
        API["FastAPI Backend\n(REST, Webhooks, OAuth Callback, Exports)"]
        BOT["Telegram Bot Handler\n(Polling Dev / Webhook Prod)"]
    end

    subgraph Core["Application & Worker Plane"]
        LG["LangGraph AI Orchestrator\n(Intent, Planning, Analysis, Reporting)"]
        SVC["Deterministic Services\n(SSRF Gate, Dedup, Exports, Diffing)"]
        CEL["Celery Workers"]
        BEAT["Celery Beat Scheduler"]
        SCR["Scraping Engine\n(HTTPX + BS4 + Playwright + Adapters)"]
    end

    subgraph Data["Data & Messaging Plane"]
        PG[("PostgreSQL + pgvector")]
        RED[("Redis\nBroker, Locks, Rate Limits")]
    end

    TG <-->|Updates / Replies| BOT
    BOT --> API
    ADMIN <-->|HTTPS JSON / JWT| API
    API --> LG
    API --> SVC
    API <--> PG
    API -->|Enqueue Tasks| RED
    RED <--> CEL
    BEAT -->|Trigger Schedules| RED
    CEL --> SVC
    CEL --> SCR
    CEL --> LG
    CEL <--> PG
    SCR -->|Validated HTTP/Browser| WEB
    LG <-->|Structured JSON / Prompts| OAI
    SVC <-->|OAuth Tokens & Email| GMAIL
```

---

## 3. Component Communication Sequence (Sync vs. Async)

```mermaid
sequenceDiagram
    participant TG as Telegram API
    participant API as FastAPI / Bot Handler
    participant AG as LangGraph (Intent + Plan)
    participant DB as PostgreSQL
    participant RD as Redis Broker
    participant WK as Celery Worker
    participant SC as Scraper Engine + Processor
    participant GM as Gmail API

    Note over TG,API: Synchronous Intake (< 1.5s)
    TG->>API: Message / Command
    API->>DB: Authenticate telegram_user_id
    API->>AG: Parse intent & validate plan
    AG-->>API: Structured TaskPlan
    API->>DB: Create scraping_job (PENDING)
    API->>RD: Enqueue execute_scraping_job(job_id)
    API->>DB: Update status = QUEUED
    API-->>TG: Instant acknowledgment ("Job #101 queued")

    Note over RD,GM: Asynchronous Execution
    RD->>WK: Deliver task
    WK->>DB: Update status = RUNNING
    WK->>SC: Validate URLs (SSRF) -> Scrape -> Clean -> Deduplicate
    SC-->>WK: Normalized items + per-source errors
    WK->>DB: Persist scraped_results
    WK->>AG: Run AnalysisAgent + ReportingAgent
    AG-->>WK: Structured summary + insights
    WK->>DB: Update status = COMPLETED / PARTIALLY_COMPLETED
    WK->>TG: Push formatted Telegram report
    opt Gmail Delivery Requested
        WK->>GM: Refresh token if needed & send email + attachment
    end
```

---

## 4. Synchronous vs. Asynchronous Boundaries & Failure Propagation

### Synchronous Operations
- **Telegram Webhook/Command Intake**: Authentication, slash-command parsing, intent classification, SSRF pre-validation, job creation, and immediate acknowledgement.
- **FastAPI REST Queries**: Reading job status, paginated results, audit logs, dashboard analytics, OAuth redirect/callback exchange, and streaming exports.
- **Failure Behavior**: Fails fast with typed HTTP 4xx/5xx or user-friendly Telegram error messages; never blocks the Telegram event loop on scraping or browser rendering.

### Asynchronous Operations (Celery + Redis)
- **Web Scraping & Browser Rendering**: Executed in worker pools with hard task time limits and per-domain rate limits.
- **AI Multi-Source Summarization & RAG Indexing**: Executed post-scraping inside workers to prevent HTTP timeouts.
- **Gmail Dispatch & Scheduled Monitors**: Executed asynchronously with retry backoff.
- **Failure Propagation**:
  1. **Single Source Fails**: Adapter catches `TimeoutError` / `HTTPStatusError`, logs structured error in `job_metadata.source_errors`, and continues remaining sources → job completes as `PARTIALLY_COMPLETED`.
  2. **All Sources Fail**: Job transitions to `FAILED`, persists sanitized error summary, and notifies user on Telegram.
  3. **LLM Provider Outage**: `AnalysisAgent` degrades gracefully; deterministic extracted results and links are still persisted and delivered with a note that AI summarization was unavailable.
  4. **Redis/Broker Unavailability**: API catches broker connection errors, keeps job in `PENDING` with explicit failure alert, and `/ready` marks the service degraded.
  5. **Gmail API Failure**: Token/network errors do not fail the scraping job; notification status is recorded as `failed` in `notifications`, and results remain accessible via Telegram and exports.

---

## 5. Deployment Infrastructure Diagram

```mermaid
flowchart LR
    Internet((Internet)) --> RP["Reverse Proxy / TLS\n(Nginx / Caddy)"]
    RP -->|/api, /webhook| API["FastAPI Container\n(uvicorn)"]
    RP -->|/| FE["React Frontend Container\n(Nginx static build)"]

    subgraph PrivateNet["Docker Private Network"]
        API --> PG[("PostgreSQL 16 + pgvector")]
        API --> RD[("Redis 7")]
        WK["Celery Worker Container\n(+ Playwright Chromium)"] --> PG
        WK --> RD
        BT["Celery Beat Container"] --> RD
    end
```

### Infrastructure Notes
- **Local Development**: `docker-compose.yml` provisions `postgres`, `redis`, `backend` (FastAPI + Telegram polling), `worker` (Celery), `beat` (Celery Beat), and `frontend` (Vite/React).
- **Production**: Telegram switches from polling to HTTPS Webhook; secrets injected via environment/secrets manager; Playwright runs in isolated worker containers with non-root user and memory limits.
