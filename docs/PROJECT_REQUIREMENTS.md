# ScoutAI — Project Requirements

## 1. Project Understanding Summary

**ScoutAI** is an AI-powered, Telegram-first personal research, permitted web scraping, and structured data collection assistant. Rather than acting as a simplistic command-response bot, ScoutAI functions as a modular, extensible research platform that combines:

- **Conversational Intake**: Users interact via Telegram slash commands or natural-language prompts.
- **Controlled AI Orchestration**: A bounded LangGraph workflow interprets intent, plans tasks, selects approved sources, and synthesizes insights while keeping deterministic scraping and data normalization separate from LLM reasoning.
- **Permitted Web Scraping & Data Normalization**: Static HTML (BeautifulSoup), dynamic JS rendering (Playwright), and public API ingestion (HTTPX) with strict SSRF protections, rate limiting, canonical URL deduplication, and content hashing.
- **Asynchronous Job Execution**: Redis-backed Celery workers and Celery Beat handle long-running scrapes, scheduled research, and website change monitoring with real-time progress and partial-failure resilience.
- **Persistent Multi-Tenant Storage**: PostgreSQL (with optional `pgvector` for Phase 10 RAG) stores users, sources, jobs, deduplicated results, schedules, notifications, encrypted OAuth integrations, and audit trails with strict user-level data isolation.
- **Multi-Channel Delivery & Exports**: Results are delivered directly in Telegram, exported to CSV/Excel/JSON, or sent via user-authorized Gmail (OAuth 2.0).
- **Administrative Visibility**: A React + TypeScript + Tailwind CSS admin dashboard provides real-time operational oversight over jobs, results, sources, schedules, Gmail integrations, users, analytics, and audit logs.

---

## 2. Business Objectives

1. **Fulfill Core Assignment Reliably**: Enable users to submit keywords, URLs, or natural-language requests via Telegram, automatically collect and organize public web data, return results in Telegram, and optionally deliver reports via authorized Gmail.
2. **Eliminate Manual Research Friction**: Automate multi-source aggregation, deduplication, and AI-assisted summarization so users receive concise, source-attributed intelligence rather than raw HTML or noisy links.
3. **Ensure Trustworthy & Verifiable Outputs**: Strictly separate extracted source facts (with canonical URLs and timestamps) from AI-generated summaries and insights.
4. **Operate Safely & Legally**: Restrict scraping to permitted public sources, enforce SSRF/private-network protections, respect rate limits, and avoid bypassing authentication, CAPTCHAs, or anti-bot walls.
5. **Scale Extensibly**: Support future additions—scheduled research, website change alerts, RAG/semantic search, and new scraper adapters—without rewriting core infrastructure.

---

## 3. Requirement Classification Framework

Every requirement is assigned to one of four tiers:

| Tier | Definition | Target Phases |
|---|---|---|
| **Mandatory** | Original manager assignment requirements that must work end-to-end. | Phases 1–7 |
| **MVP** | Essential supporting capabilities needed for a secure, demonstrable, production-minded v1. | Phases 1–8 |
| **Advanced** | High-value intelligent automation, monitoring, and analytics features. | Phases 8–10 |
| **Future** | Extended capabilities planned beyond the initial release or prepared architecturally. | Phase 10–11+ |

---

## 4. Functional Requirements by Module

### Module 1: Telegram Bot

| ID | Requirement | Tier | Description |
|---|---|---|---|
| FR-TG-01 | `/start` & `/help` commands | Mandatory | Register/greet authorized users and display available commands and examples. |
| FR-TG-02 | `/search [keyword]` | Mandatory | Trigger multi-source keyword research across configured permitted sources. |
| FR-TG-03 | `/scrape [URL]` | Mandatory | Validate a user-supplied URL and extract structured content safely. |
| FR-TG-04 | `/news [keyword]` | MVP | Search configured news/RSS sources for recent articles matching keyword. |
| FR-TG-05 | `/results` & `/history` | MVP | View latest job results or paginated historical research jobs for the current user. |
| FR-TG-06 | `/status [job_id]` & `/cancel [job_id]` | MVP | Inspect job progress/status and request cooperative cancellation of queued/running jobs. |
| FR-TG-07 | `/export csv` (plus Excel/JSON) | MVP | Generate and send downloadable CSV, XLSX, or JSON files for a completed job. |
| FR-TG-08 | `/email` | Mandatory | Trigger delivery of the latest or specified job report to the user's connected Gmail. |
| FR-TG-09 | `/schedule` & `/settings` | Advanced | Create/list recurring research schedules and manage user delivery/notification preferences. |
| FR-TG-10 | Natural-language request handling | Mandatory | Accept free-form text (e.g., *"Find the latest 10 articles about AI"*) and route to AI Intent/Planning. |
| FR-TG-11 | Telegram user authorization & isolation | Mandatory | Authenticate via `telegram_user_id`, enforce allowlist/registration policy, and isolate all queries by `user_id`. |
| FR-TG-12 | Webhook (prod) & Polling (dev) modes | MVP | Support long-polling locally and webhook verification (`X-Telegram-Bot-Api-Secret-Token`) in production. |

### Module 2: AI Research Agent (LangGraph)

| ID | Requirement | Tier | Description |
|---|---|---|---|
| FR-AI-01 | Intent classification | Mandatory | Parse Telegram messages into structured intent (`search`, `scrape`, `news`, `monitor`, `schedule`, `email`, `export`, `status`, `rag_chat`). |
| FR-AI-02 | Execution planning | MVP | Select target sources, extraction strategy, result limits, and output format using Pydantic-validated JSON plans. |
| FR-AI-03 | Deterministic vs. agentic split | MVP | Use LLMs for intent, planning, and synthesis; use deterministic Python services for HTTP fetching, parsing, hashing, and DB writes. |
| FR-AI-04 | Structured AI summarization | Mandatory | Generate concise summaries, key takeaways, and cross-source insights clearly labeled as AI-generated. |
| FR-AI-05 | Bounded execution & validation | MVP | Enforce step caps, token budgets, strict Pydantic schemas, and read-only/allowlisted tool invocation. |
| FR-AI-06 | Provider abstraction | MVP | Abstract Google Gemini (`gemini-helium` free-tier supported, `GEMINI_API_KEY`) behind an interface supporting model switching, usage tracking, and deterministic fallback if LLM API fails. |
| FR-AI-07 | Multi-source comparison | Advanced | Compare overlapping findings across sources and highlight consensus or discrepancies. |

### Module 3: Web Scraping Engine

| ID | Requirement | Tier | Description |
|---|---|---|---|
| FR-SC-01 | Static HTML extraction | Mandatory | Extract structured fields from static pages via `HTTPX` + `BeautifulSoup`. |
| FR-SC-02 | Public API ingestion | Mandatory | Query permitted public JSON/RSS/Atom endpoints via `HTTPX`. |
| FR-SC-03 | JS-rendered extraction | MVP | Render dynamic pages selectively using headless `Playwright` with strict resource/time caps. |
| FR-SC-04 | Adapter registry (2–3 starter sources) | Mandatory | Implement pluggable source-specific adapters starting with 2–3 permitted public sources (e.g., Hacker News API, RSS/Atom News Feeds, Public Job Board APIs). |
| FR-SC-05 | SSRF & URL security gate | Mandatory | Validate scheme (`http`/`https`), resolve DNS, block loopback/private/link-local/metadata IPs, and re-validate every redirect hop. |
| FR-SC-06 | Rate limiting, timeouts & retries | MVP | Enforce per-domain token buckets, connect/read timeouts, and exponential backoff on transient 429/5xx responses. |
| FR-SC-07 | Ethical scraping boundaries | Mandatory | Never bypass login walls, CAPTCHAs, paywalls, or anti-bot defenses; respect `robots.txt` policies for configured domains. |

### Module 4: Data Processing & Deduplication

| ID | Requirement | Tier | Description |
|---|---|---|---|
| FR-DP-01 | HTML cleanup & text normalization | Mandatory | Strip scripts/styles/boilerplate, decode entities, normalize whitespace and encoding. |
| FR-DP-02 | Canonical URL & content hashing | MVP | Strip tracking query parameters (`utm_*`, `fbclid`, etc.) to build `canonical_url` and compute SHA-256 `content_hash`. |
| FR-DP-03 | Duplicate detection | Mandatory | Deduplicate records within a job and across historical runs for the same user/job context using `canonical_url` and `content_hash`. |
| FR-DP-04 | Keyword filtering & date normalization | MVP | Filter extracted items by query relevance and normalize publication/collection timestamps to UTC ISO-8601. |
| FR-DP-05 | Fact vs. AI separation | Mandatory | Persist `raw_extracted_data` / structured source fields separately from `ai_summary` / `ai_insights` with mandatory `source_url` and `collected_at`. |

### Module 5: Background Processing (Celery & Redis)

| ID | Requirement | Tier | Description |
|---|---|---|---|
| FR-BG-01 | Asynchronous job lifecycle | MVP | Support statuses `PENDING`, `QUEUED`, `RUNNING`, `COMPLETED`, `PARTIALLY_COMPLETED`, `FAILED`, `CANCELLED`. |
| FR-BG-02 | Progress tracking | MVP | Update job progress percentage and per-source execution telemetry in PostgreSQL/Redis. |
| FR-BG-03 | Retries & partial failure handling | MVP | Retry transient source failures independently so one failing source yields `PARTIALLY_COMPLETED` instead of losing successful results. |
| FR-BG-04 | Cooperative cancellation | MVP | Allow `/cancel [job_id]` to revoke queued tasks and signal running workers to abort gracefully. |
| FR-BG-05 | Completion notifications | Mandatory | Push Telegram (and optional Gmail) notifications when background jobs reach terminal state. |

### Module 6: Database & Persistence

| ID | Requirement | Tier | Description |
|---|---|---|---|
| FR-DB-01 | Core relational schema | MVP | Persist `users`, `scraping_sources`, `scraping_jobs`, `scraped_results`, `user_integrations`, `scheduled_jobs`, `notifications`, and `audit_logs`. |
| FR-DB-02 | Alembic migrations | MVP | Manage all schema evolutions via versioned, reversible Alembic migrations. |
| FR-DB-03 | User-level data isolation | Mandatory | Enforce `user_id` ownership checks at service and repository layers for every user-scoped query/mutation. |
| FR-DB-04 | `pgvector` embeddings storage | Future (Phase 10) | Store chunk embeddings for semantic search and RAG chat over historical research. |

### Module 7: Gmail Integration

| ID | Requirement | Tier | Description |
|---|---|---|---|
| FR-GM-01 | Google OAuth 2.0 flow | Mandatory | Provide consent URL generation and secure callback handling using minimal scopes (`gmail.send` / `userinfo.email`). Never ask for Gmail passwords. |
| FR-GM-02 | Encrypted token storage | Mandatory | Encrypt OAuth access/refresh tokens at rest using Fernet symmetric encryption before persisting to `user_integrations`. |
| FR-GM-03 | Email report delivery | Mandatory | Send HTML + plain-text formatted research summaries via Gmail API on demand (`/email`) or automatically for jobs/schedules. |
| FR-GM-04 | Report attachments | MVP | Attach generated CSV or Excel (`.xlsx`) files to outgoing Gmail reports. |
| FR-GM-05 | Disconnect / revoke Gmail | MVP | Allow users to revoke OAuth tokens and delete stored credentials via Telegram `/settings` or dashboard. |

### Module 8: Reporting & Exports

| ID | Requirement | Tier | Description |
|---|---|---|---|
| FR-RP-01 | Telegram formatted summaries | Mandatory | Deliver readable, chunked Markdown/HTML summaries respecting Telegram's 4,096-char message limit with source links and timestamps. |
| FR-RP-02 | CSV export | MVP | Generate RFC-4180 CSV exports with UTF-8 BOM compatibility. |
| FR-RP-03 | Excel (`.xlsx`) export | MVP | Generate styled multi-sheet Excel workbooks (Summary + Results) via `openpyxl`. |
| FR-RP-04 | JSON export | MVP | Generate structured JSON exports separating metadata, source items, and AI analysis. |

### Module 9: React Admin Dashboard

| ID | Requirement | Tier | Description |
|---|---|---|---|
| FR-UI-01 | 10-page operational console | MVP → Advanced | Implement Dashboard Overview, Scraping Jobs, Collected Results, Configured Sources, Scheduled Tasks, Gmail Integrations, User Management, Analytics, Audit Logs, and Settings. |
| FR-UI-02 | Real backend telemetry | MVP | Display live PostgreSQL/API metrics, Recharts visualizations, and React Flow workflow graphs without fabricated mock statistics. |
| FR-UI-03 | Admin authentication & RBAC | MVP | Protect dashboard endpoints with JWT/session auth and role checks (`admin` vs. `user`). |

### Additional Intelligent Features

| ID | Feature | Tier | Target Phase |
|---|---|---|---|
| FR-EX-01 | Scheduled recurring research (Celery Beat) | Advanced | Phase 9 |
| FR-EX-02 | Website change detection & baseline diffing | Advanced | Phase 9 |
| FR-EX-03 | Keyword alerts on new matching items | Advanced | Phase 9 |
| FR-EX-04 | Usage & LLM token/cost tracking | Advanced | Phase 8 / 9 |
| FR-EX-05 | Semantic search across historical results | Future | Phase 10 |
| FR-EX-06 | Conversational RAG chat with collected data | Future | Phase 10 |
| FR-EX-07 | Historical research trend comparison | Future | Phase 10 |

---

## 5. Non-Functional Requirements

| Category | Target / Standard |
|---|---|
| **Responsiveness** | Telegram webhook/polling acknowledgement < 1.5s; long-running scrapes offloaded immediately to Celery. |
| **Reliability** | Partial-source isolation; transient network retries (max 3 with exponential backoff); idempotent result persistence. |
| **Security** | Zero hardcoded secrets; encrypted OAuth tokens; strict SSRF blocking; prompt-injection isolation; user-level tenant isolation; structured audit logging. |
| **Observability** | Structured JSON logs with `correlation_id`, `user_id`, and `job_id`; secret redaction; `/health` and `/ready` endpoints. |
| **Maintainability** | Clean architecture (API/Bot → Services → Repositories → DB); typed Python 3.12+ with Pydantic v2; ≥ 80% test coverage on core services and security validators. |
| **Compliance & Ethics** | Publicly accessible, permitted sources only; clear source attribution and collection timestamps on every record. |
