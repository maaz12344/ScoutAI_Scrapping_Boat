# ScoutAI — Database Design (PostgreSQL + pgvector)

## 1. Design Principles

- **PostgreSQL 16** with **SQLAlchemy 2.x** ORM and **Alembic** migrations.
- **Strict Tenant Isolation**: Every user-owned table (`scraping_jobs`, `scraped_results`, `user_integrations`, `scheduled_jobs`, `notifications`, `audit_logs`) carries a non-null `user_id` foreign key (except system-wide audit events where `user_id` may be nullable) and is filtered by `user_id` in the repository layer.
- **Fact vs. AI Separation**: `scraped_results` stores extracted attributes (`title`, `url`, `canonical_url`, `raw_text`, `structured_data`) separately from AI-generated summaries (`ai_summary`), preserving source attribution (`source_id`, `collected_at`).
- **Deduplication Integrity**: `content_hash` (SHA-256) and `canonical_url` enable fast duplicate detection per job and across a user's historical runs.
- **Optional Vector Extension**: `pgvector` (`vector(1536)`) column on `scraped_results` (or `result_embeddings` table introduced in Phase 10) supports semantic search and RAG without altering core Phase 3 entities.

---

## 2. Entity-Relationship Diagram

```mermaid
erDiagram
    USERS ||--o{ SCRAPING_JOBS : initiates
    USERS ||--o{ SCRAPED_RESULTS : owns
    USERS ||--o{ USER_INTEGRATIONS : connects
    USERS ||--o{ SCHEDULED_JOBS : configures
    USERS ||--o{ NOTIFICATIONS : receives
    USERS ||--o{ AUDIT_LOGS : generates

    SCRAPING_SOURCES ||--o{ SCRAPED_RESULTS : produces
    SCRAPING_SOURCES ||--o{ SCHEDULED_JOBS : targets

    SCHEDULED_JOBS ||--o{ SCRAPING_JOBS : triggers
    SCRAPING_JOBS ||--o{ SCRAPED_RESULTS : collects
    SCRAPING_JOBS ||--o{ NOTIFICATIONS : triggers

    USERS {
        bigint id PK
        bigint telegram_user_id UK
        varchar telegram_username
        varchar email
        varchar role
        boolean is_active
        jsonb settings
        timestamptz created_at
        timestamptz updated_at
    }

    SCRAPING_SOURCES {
        bigint id PK
        varchar name UK
        varchar slug UK
        varchar category
        varchar base_url
        varchar adapter_type
        boolean requires_js
        boolean is_active
        integer rate_limit_per_min
        jsonb config
        timestamptz created_at
        timestamptz updated_at
    }

    SCRAPING_JOBS {
        bigint id PK
        bigint user_id FK
        bigint scheduled_job_id FK
        varchar job_type
        varchar status
        text query_text
        varchar target_url
        jsonb execution_plan
        integer progress_pct
        integer total_found
        integer duplicates_skipped
        text ai_summary
        jsonb ai_insights
        text error_message
        timestamptz started_at
        timestamptz completed_at
        timestamptz created_at
    }

    SCRAPED_RESULTS {
        bigint id PK
        bigint job_id FK
        bigint user_id FK
        bigint source_id FK
        varchar title
        text url
        text canonical_url
        varchar content_hash
        text raw_excerpt
        jsonb structured_data
        text ai_item_summary
        timestamptz published_at
        timestamptz collected_at
        boolean is_duplicate
    }

    USER_INTEGRATIONS {
        bigint id PK
        bigint user_id FK
        varchar provider
        varchar external_account_email
        text encrypted_access_token
        text encrypted_refresh_token
        timestamptz token_expires_at
        varchar scopes
        varchar status
        timestamptz created_at
        timestamptz updated_at
    }

    SCHEDULED_JOBS {
        bigint id PK
        bigint user_id FK
        bigint source_id FK
        varchar name
        varchar job_type
        text query_or_url
        varchar cron_expression
        varchar timezone
        jsonb delivery_channels
        varchar last_content_hash
        boolean is_active
        timestamptz last_run_at
        timestamptz next_run_at
        timestamptz created_at
    }

    NOTIFICATIONS {
        bigint id PK
        bigint user_id FK
        bigint job_id FK
        varchar channel
        varchar status
        varchar recipient
        varchar subject
        text error_message
        timestamptz sent_at
        timestamptz created_at
    }

    AUDIT_LOGS {
        bigint id PK
        bigint user_id FK
        varchar actor_type
        varchar action
        varchar resource_type
        varchar resource_id
        varchar status
        jsonb details
        varchar ip_address
        timestamptz created_at
    }
```

---

## 3. Table Specifications, Constraints & Indexes

### 3.1 `users`
- **Columns**: `id` (BIGSERIAL PK), `telegram_user_id` (BIGINT UNIQUE, nullable for web-only admin accounts), `telegram_username` (VARCHAR(64)), `display_name` (VARCHAR(120)), `email` (VARCHAR(255) UNIQUE nullable), `password_hash` (VARCHAR(255) nullable, for dashboard admin login), `role` (ENUM `admin`, `user`, default `user`), `is_active` (BOOLEAN default `true`), `settings` (JSONB default `{}` — stores timezone, preferred export format, max results), `created_at`, `updated_at` (TIMESTAMPTZ).
- **Indexes**: `ix_users_telegram_user_id` (unique), `ix_users_email` (unique partial where not null).

### 3.2 `scraping_sources`
- **Columns**: `id` (PK), `name` (VARCHAR(120) UNIQUE), `slug` (VARCHAR(80) UNIQUE), `category` (VARCHAR(50) — e.g. `news`, `tech`, `jobs`, `general`), `base_url` (TEXT), `adapter_type` (ENUM `api`, `bs4`, `playwright`, `rss`), `requires_js` (BOOLEAN default `false`), `is_active` (BOOLEAN default `true`), `rate_limit_per_min` (INTEGER default `20`), `config` (JSONB — CSS selectors, RSS URLs, headers), `created_at`, `updated_at`.
- **Indexes**: `ix_sources_category_active` (`category`, `is_active`).

### 3.3 `scraping_jobs`
- **Columns**: `id` (PK), `user_id` (FK → `users.id` ON DELETE CASCADE), `scheduled_job_id` (FK → `scheduled_jobs.id` ON DELETE SET NULL, nullable), `job_type` (ENUM `search`, `scrape`, `news`, `monitor`, `scheduled`), `status` (ENUM `PENDING`, `QUEUED`, `RUNNING`, `COMPLETED`, `PARTIALLY_COMPLETED`, `FAILED`, `CANCELLED`), `celery_task_id` (VARCHAR(128) nullable), `query_text` (TEXT nullable), `target_url` (TEXT nullable), `execution_plan` (JSONB), `progress_pct` (SMALLINT CHECK `0..100` default `0`), `total_found` (INTEGER default `0`), `duplicates_skipped` (INTEGER default `0`), `ai_summary` (TEXT nullable), `ai_insights` (JSONB nullable), `token_usage` (JSONB nullable), `error_message` (TEXT nullable), `started_at`, `completed_at`, `created_at` (TIMESTAMPTZ).
- **Indexes**: `ix_jobs_user_created` (`user_id`, `created_at DESC`), `ix_jobs_status` (`status`), `ix_jobs_celery_task_id`.

### 3.4 `scraped_results`
- **Columns**: `id` (PK), `job_id` (FK → `scraping_jobs.id` ON DELETE CASCADE), `user_id` (FK → `users.id` ON DELETE CASCADE), `source_id` (FK → `scraping_sources.id` ON DELETE SET NULL, nullable for ad-hoc `/scrape`), `title` (VARCHAR(500)), `url` (TEXT NOT NULL), `canonical_url` (TEXT NOT NULL), `content_hash` (CHAR(64) NOT NULL), `raw_excerpt` (TEXT), `structured_data` (JSONB default `{}`), `ai_item_summary` (TEXT nullable), `published_at` (TIMESTAMPTZ nullable), `collected_at` (TIMESTAMPTZ NOT NULL default now()), `is_duplicate` (BOOLEAN default `false`).
- **Constraints**: `uq_results_job_canonical` (`job_id`, `canonical_url`), `uq_results_job_hash` (`job_id`, `content_hash`).
- **Indexes**: `ix_results_user_collected` (`user_id`, `collected_at DESC`), `ix_results_content_hash` (`content_hash`), `ix_results_canonical_url` (`canonical_url`), `ix_results_structured_gin` (`GIN (structured_data)`).
- **Phase 10 Addition**: `result_embeddings` table (`id`, `result_id` FK UNIQUE, `user_id` FK, `chunk_index`, `chunk_text`, `embedding vector(1536)`) with `HNSW` cosine index for semantic search/RAG.

### 3.5 `user_integrations`
- **Columns**: `id` (PK), `user_id` (FK → `users.id` ON DELETE CASCADE), `provider` (ENUM `gmail`), `external_account_email` (VARCHAR(255)), `encrypted_access_token` (TEXT NOT NULL), `encrypted_refresh_token` (TEXT nullable), `token_expires_at` (TIMESTAMPTZ nullable), `scopes` (TEXT NOT NULL), `status` (ENUM `active`, `expired`, `revoked`), `created_at`, `updated_at`.
- **Constraints**: `uq_user_provider` (`user_id`, `provider`).

### 3.6 `scheduled_jobs`
- **Columns**: `id` (PK), `user_id` (FK → `users.id` ON DELETE CASCADE), `source_id` (FK → `scraping_sources.id` ON DELETE SET NULL, nullable), `name` (VARCHAR(150)), `job_type` (ENUM `research`, `monitor`), `query_or_url` (TEXT NOT NULL), `cron_expression` (VARCHAR(64) NOT NULL), `timezone` (VARCHAR(64) default `'UTC'`), `delivery_channels` (JSONB default `'["telegram"]'`), `last_content_hash` (CHAR(64) nullable), `last_snapshot_excerpt` (TEXT nullable), `is_active` (BOOLEAN default `true`), `last_run_at`, `next_run_at` (TIMESTAMPTZ), `created_at`, `updated_at`.
- **Indexes**: `ix_sched_active_next_run` (`is_active`, `next_run_at`), `ix_sched_user` (`user_id`).

### 3.7 `notifications`
- **Columns**: `id` (PK), `user_id` (FK → `users.id` ON DELETE CASCADE), `job_id` (FK → `scraping_jobs.id` ON DELETE SET NULL, nullable), `channel` (ENUM `telegram`, `gmail`), `status` (ENUM `pending`, `sent`, `failed`), `recipient` (VARCHAR(255)), `subject` (VARCHAR(255) nullable), `payload_preview` (TEXT nullable), `error_message` (TEXT nullable), `sent_at` (TIMESTAMPTZ nullable), `created_at`.
- **Indexes**: `ix_notifications_user_created` (`user_id`, `created_at DESC`).

### 3.8 `audit_logs`
- **Columns**: `id` (PK), `user_id` (FK → `users.id` ON DELETE SET NULL, nullable), `actor_type` (ENUM `user`, `admin`, `system`, `worker`), `action` (VARCHAR(100) NOT NULL — e.g. `job.created`, `ssrf.blocked`, `gmail.connected`, `auth.denied`), `resource_type` (VARCHAR(64)), `resource_id` (VARCHAR(64) nullable), `status` (ENUM `success`, `denied`, `error`), `details` (JSONB default `{}` — redacted of secrets), `ip_address` (INET nullable), `created_at` (TIMESTAMPTZ NOT NULL).
- **Indexes**: `ix_audit_created` (`created_at DESC`), `ix_audit_user_action` (`user_id`, `action`).

---

## 4. Data Isolation & Migration Strategy

- **Repository Enforcement**: Every repository method accepting a user-scoped resource (`job_id`, `result_id`, `scheduled_job_id`, `integration_id`) requires `user_id` as an explicit parameter and includes `.where(Model.user_id == user_id)` unless invoked by an explicitly audited `admin` service.
- **Migrations**: Managed via `alembic/` with deterministic naming (`YYYYMMDD_HHMM_<slug>.py`), tested for both `upgrade head` and `downgrade -1` in CI.
- **Retention**: `audit_logs` are append-only at the application layer; `scraped_results` include `collected_at` for chronological auditing and optional TTL cleanup.
