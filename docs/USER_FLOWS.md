# ScoutAI — User Flows & Scenario Journeys

This document details the end-to-end user journeys for the five core scenarios plus supporting operational and error flows.

---

## 1. Scenario 1: General Research

**User Prompt (Telegram)**: *"Find the latest 10 articles about artificial intelligence."*

### Flow Steps
1. **Auth & Intake**: Telegram update arrives via polling/webhook. `TelegramAuthMiddleware` verifies `telegram_user_id` against `users` table (rejecting unauthorized users or creating pending/allowed user per policy).
2. **Intent & Planning**: Because input is natural language, the `Intent Agent` classifies intent as `research_search` (`topic="artificial intelligence"`, `limit=10`, `category="articles"`). The `Planning Agent` selects approved general/tech news sources (e.g., Hacker News API, configured AI/Tech RSS feeds).
3. **Job Dispatch**: FastAPI/Service layer creates a `scraping_jobs` record (`status=PENDING`), enqueues a Celery task (`status=QUEUED`), and replies immediately on Telegram: *"Started research job `#42` for 'artificial intelligence' across 2 sources..."*.
4. **Scraping & Processing**: Celery worker (`status=RUNNING`) runs adapters via `HTTPX`/`BeautifulSoup`, validates URLs, strips HTML, normalizes dates, computes `canonical_url` and `content_hash`, removes duplicates, and persists top items into `scraped_results`.
5. **Analysis & Reporting**: `Analysis Agent` summarizes the collected articles (clearly separating extracted facts from AI commentary). `Reporting Agent` formats a Telegram summary (title, source, link, brief summary, timestamp) + inline action buttons (`Export CSV`, `Send to Gmail`).
6. **Delivery & Audit**: `Notification Agent` sends the message to the user's Telegram chat, marks job `COMPLETED`, and writes an `audit_logs` entry.

```mermaid
sequenceDiagram
    actor U as User (Telegram)
    participant B as Telegram Bot
    participant A as AI Orchestrator (LangGraph)
    participant Q as Celery / Redis
    participant S as Scraper Engine + Processor
    participant DB as PostgreSQL

    U->>B: "Find the latest 10 articles about artificial intelligence."
    B->>DB: Verify telegram_user_id & create audit log
    B->>A: Classify intent & build execution plan
    A-->>B: Plan(intent=search, query="artificial intelligence", limit=10)
    B->>DB: Insert scraping_job (PENDING)
    B->>Q: Enqueue run_scraping_job(job_id)
    B-->>U: "Job #42 queued — searching approved sources..."
    Q->>DB: Update status = RUNNING
    Q->>S: Fetch & parse permitted sources
    S->>S: Normalize, canonicalize URL, deduplicate (SHA-256)
    S->>DB: Save scraped_results
    Q->>A: Summarize collected records (read-only context)
    A-->>Q: Structured AI summary + key insights
    Q->>DB: Update job (COMPLETED) + store summary
    Q-->>U: Send formatted results + source links + export buttons
```

---

## 2. Scenario 2: Job Research

**User Prompt (Telegram)**: *"Find Python developer jobs in India."* (or `/search Python developer jobs India`)

### Flow Steps
1. **Intent Extraction**: `Intent Agent` extracts `domain="jobs"`, `keywords=["Python", "developer"]`, `location="India"`.
2. **Source Selection**: `Source Discovery Agent` queries `scraping_sources` where `category='jobs'` and `is_active=True` (e.g., permitted public job APIs / RSS job feeds such as Remotive/Arbeitnow or configured public boards).
3. **Structured Extraction**: Scraping adapters extract structured job attributes into `structured_data` JSONB:
   - `company`, `position`, `location`, `experience_level`, `employment_type`, `salary_range` (if listed), `application_url`, `posted_at`.
4. **Filtering & Deduplication**: Deterministic processor filters by keyword/location relevance and deduplicates cross-posted listings by `canonical_url` and normalized `(company, title)` hash.
5. **Summary & Delivery**: `Analysis Agent` highlights skill trends and role breakdown; `Reporting Agent` returns clean job cards with direct application links and offers CSV/Excel export for tracking applications.

---

## 3. Scenario 3: Website Monitoring

**User Prompt (Telegram)**: *"Monitor this website and notify me when its content changes."* (with URL or follow-up URL prompt)

### Flow Steps
1. **URL Intake & SSRF Validation**: If no URL is provided in the message, the bot prompts the user for the URL. Once supplied, the URL Security Validator enforces `http`/`https`, resolves DNS, blocks private/internal IPs, and checks `scraping_sources` / allowlist rules.
2. **Baseline Capture**: System runs an initial scrape of the URL, extracts clean main text (excluding volatile timestamps/ads/CSRF tokens where configured), computes `baseline_content_hash`, and stores a `scheduled_jobs` entry (`job_type='monitor'`, `cron_expression` e.g. every 1 hour, `last_content_hash`).
3. **Periodic Execution**: Celery Beat triggers the monitor task on schedule. Worker fetches current content, normalizes text, and computes `new_content_hash`.
4. **Meaningful Diff Detection**:
   - If `new_content_hash == last_content_hash`: record check timestamp, send no alert.
   - If changed: compute text diff (`difflib`) and pass diff snippet to `Analysis Agent` to determine if the change is meaningful (ignoring trivial whitespace/cookie banner noise) and summarize what changed.
5. **Alerting**: If meaningful, `Notification Agent` sends a Telegram (and optional Gmail) alert containing the URL, timestamp, change summary, and diff excerpt, then updates `last_content_hash`.

```mermaid
flowchart TD
    A[User requests website monitoring] --> B[Validate URL & SSRF check]
    B -->|Blocked| X[Reject with safe error & log audit event]
    B -->|Valid| C[Fetch baseline content & compute SHA-256 hash]
    C --> D[Create scheduled_job record in PostgreSQL]
    D --> E[Celery Beat triggers periodic check]
    E --> F[Fetch & normalize current page content]
    F --> G{Hash changed?}
    G -->|No| H[Update last_checked_at; stay silent]
    G -->|Yes| I[Compute diff & AI meaningful-change summary]
    I --> J{Meaningful change?}
    J -->|No| K[Update baseline hash; stay silent]
    J -->|Yes| L[Send Telegram / Gmail alert & update baseline hash]
```

---

## 4. Scenario 4: Gmail Integration

**User Prompt (Telegram)**: *"Send my research results to Gmail."* (or `/email [job_id]`)

### Flow Steps
1. **Authorization Check**: Service checks `user_integrations` for `provider='gmail'` and `status='active'` belonging to the requesting `user_id`.
2. **Unconnected Flow**:
   - Bot replies with a single-use, state-bound Google OAuth 2.0 authorization link hosted by the FastAPI backend (`/api/v1/integrations/gmail/authorize`).
   - User signs into Google consent screen (requesting minimal scope `https://www.googleapis.com/auth/gmail.send` + email identity), Google redirects to `/api/v1/integrations/gmail/callback`, backend verifies CSRF `state`, exchanges code for tokens, encrypts tokens with Fernet, stores in `user_integrations`, and notifies the user on Telegram that Gmail is connected.
3. **Connected Flow**:
   - System fetches the user's specified job (or most recent completed job), verifies ownership (`job.user_id == current_user.id`).
   - `Reporting Agent` generates an HTML + plain-text email digest plus optional CSV/Excel attachment.
   - Gmail service refreshes the access token if expired, dispatches the email via Gmail API, logs an entry in `notifications` and `audit_logs`, and confirms delivery in Telegram.

---

## 5. Scenario 5: Scheduled Research

**User Prompt (Telegram)**: *"Every morning at 9 AM, collect technology news and send me a summary."* (or `/schedule`)

### Flow Steps
1. **Schedule Parsing**: `Intent Agent` extracts `topic="technology news"`, `schedule="daily at 09:00"`, `timezone` (from user's `/settings` profile, defaulting to UTC with explicit confirmation), and `delivery_channels=["telegram"]` (plus `"gmail"` if requested).
2. **Cron Validation & Confirmation**: Deterministic service translates the parsed cadence into a validated 5-field cron expression (`0 9 * * *`) and presents a confirmation summary in Telegram (`Confirm` / `Edit` / `Cancel`).
3. **Persistence**: Upon confirmation, row is inserted into `scheduled_jobs` (`is_active=True`, `next_run_at` computed).
4. **Automated Execution**: Celery Beat checks due schedules, enqueues a `scraping_jobs` run linked via `scheduled_job_id`, executes scraping + deduplication + AI summarization, and delivers the report via Telegram (and Gmail if configured).
5. **Management**: Users can list, pause, resume, or delete schedules via `/schedule` or the React Admin Dashboard's Scheduled Tasks page.

---

## 6. Direct URL Scraping, Export & Error Flows

### Direct URL Scraping (`/scrape [URL]`)
1. User sends `/scrape https://example.com/article`.
2. URL validator verifies syntax, protocol, DNS resolution, and non-private IP before queueing.
3. Worker selects `HTTPX` + `BeautifulSoup` first, falling back to `Playwright` only if the domain policy permits JS rendering and static HTML lacks main content.
4. Extracted title, body text, metadata, canonical URL, and AI summary are persisted and sent back.

### Exports (`/export csv`, Excel, JSON)
1. User sends `/export csv [job_id]` (or clicks inline export button).
2. Service verifies `job.user_id == current_user.id`, streams results from `scraped_results` into CSV/XLSX/JSON in temporary memory/file buffer, uploads via Telegram `send_document`, and cleans up temporary buffers.

### Error & Edge-Case Flows
- **Unauthorized Telegram User**: Ignored or receives minimal access-denied message; attempt logged to `audit_logs`.
- **SSRF / Internal URL**: Immediately rejected pre-queue with clear policy message; logged as security event.
- **Partial Source Failure**: If 2 of 3 sources succeed and 1 times out, job finishes as `PARTIALLY_COMPLETED`, returning collected results plus a transparent notice of which source failed.
- **Job Cancellation (`/cancel [job_id]`)**: Verifies ownership, revokes Celery task if queued, sets cooperative cancellation flag in Redis/DB, and marks job `CANCELLED`.
- **Revoked Gmail Token**: Marks `user_integrations.status = 'revoked'`, falls back to Telegram delivery, and prompts user to reconnect Gmail.
