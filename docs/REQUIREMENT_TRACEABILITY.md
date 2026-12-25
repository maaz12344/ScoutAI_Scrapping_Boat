# ScoutAI — Requirement Traceability Matrix

This matrix maps every assignment requirement, functional module, user scenario, and intelligent feature to its priority tier, system component, database table(s), implementation phase, and verification method.

---

## 1. Original Assignment & Core Scenarios Traceability

| Req ID | Requirement / Scenario | Tier | Primary Component(s) | Database Table(s) | Phase | Verification Method |
|---|---|---|---|---|---|---|
| REQ-ORIG-01 | Receive commands, keywords & NL requests via Telegram | Mandatory | `telegram_bot`, `IntentAgent` | `users`, `audit_logs` | Phase 1, 5 | Telegram integration tests + NL intent unit tests |
| REQ-ORIG-02 | Collect info automatically from permitted websites/platforms | Mandatory | `scrapers`, `workers` | `scraping_sources`, `scraping_jobs` | Phase 2, 4 | Adapter unit tests (mocked HTML/JSON) + SSRF tests |
| REQ-ORIG-03 | Process, clean, deduplicate & organize collected data | Mandatory | `services/processing` | `scraped_results` | Phase 2, 3 | Normalization, canonicalization & dedup unit tests |
| REQ-ORIG-04 | Return formatted results & summaries through Telegram | Mandatory | `ReportingAgent`, `NotificationAgent`, `telegram_bot` | `scraping_jobs`, `notifications` | Phase 1, 5, 7 | End-to-end job dispatch & Telegram message formatting tests |
| REQ-ORIG-05 | Authorized Gmail OAuth delivery | Mandatory | `integrations/gmail`, `api/integrations` | `user_integrations`, `notifications` | Phase 6 | OAuth state/encryption tests + mocked Gmail API tests |
| SCEN-01 | General research ("latest 10 AI articles") | Mandatory | `agents`, `scrapers`, `workers` | `scraping_jobs`, `scraped_results` | Phase 5 | E2E scenario test with 2+ starter adapters |
| SCEN-02 | Job research ("Python developer jobs in India") | Mandatory | `agents`, `scrapers/jobs_adapter` | `scraping_jobs`, `scraped_results` | Phase 2, 5 | Structured job extraction & filtering tests |
| SCEN-03 | Website monitoring & change notifications | Advanced | `workers/beat`, `services/monitoring` | `scheduled_jobs`, `notifications` | Phase 9 | Hash diffing & meaningful-change alert tests |
| SCEN-04 | Send research results to connected Gmail | Mandatory | `integrations/gmail`, `services/reporting` | `user_integrations`, `notifications` | Phase 6, 7 | Gmail delivery + attachment integration test |
| SCEN-05 | Scheduled morning research & summary | Advanced | `IntentAgent`, `workers/beat` | `scheduled_jobs`, `scraping_jobs` | Phase 9 | Cron validation & scheduled trigger tests |

---

## 2. Module-by-Module Functional Traceability

| Req ID | Description | Tier | Component(s) | Database Table(s) | Phase | Verification |
|---|---|---|---|---|---|---|
| FR-TG-01..03 | `/start`, `/help`, `/search`, `/scrape` | Mandatory | `telegram_bot/handlers` | `users`, `scraping_jobs` | Phase 1, 2 | Command handler unit & mock-bot tests |
| FR-TG-04..07 | `/news`, `/results`, `/history`, `/status`, `/cancel`, `/export` | MVP | `telegram_bot/handlers`, `services/export` | `scraping_jobs`, `scraped_results` | Phase 1, 4, 7 | Ownership, cancellation & export file tests |
| FR-TG-08..09 | `/email`, `/schedule`, `/settings` | Mandatory / Adv | `telegram_bot/handlers` | `user_integrations`, `scheduled_jobs`, `users` | Phase 6, 9 | Preference persistence & auth checks |
| FR-TG-11 | Telegram user authorization & tenant isolation | Mandatory | `telegram_bot/middleware`, `repositories` | `users`, `audit_logs` | Phase 1, 3 | Cross-user access denial integration tests |
| FR-AI-01..06 | LangGraph bounded agents, structured JSON, provider abstraction | Mandatory / MVP | `agents/*`, `services/llm` | `scraping_jobs`, `audit_logs` | Phase 5 | Pydantic schema & prompt-injection guard tests |
| FR-SC-01..07 | BS4, Playwright, HTTPX, adapters, SSRF, rate limits | Mandatory / MVP | `scrapers/*`, `services/security` | `scraping_sources` | Phase 2 | Private-IP/redirect SSRF test suite + rate limit tests |
| FR-DP-01..05 | HTML cleanup, canonical URL, SHA-256 hash, fact vs AI split | Mandatory / MVP | `services/processing` | `scraped_results` | Phase 2, 3 | Deduplication & schema separation assertions |
| FR-BG-01..05 | Celery/Redis job states, progress, retries, partial fail, cancel | MVP | `workers/*`, `services/jobs` | `scraping_jobs`, `notifications` | Phase 4 | Worker state transition & partial failure tests |
| FR-DB-01..03 | 8 core PostgreSQL models, Alembic migrations, isolation | MVP | `database/*`, `repositories/*` | All 8 core tables | Phase 3 | Migration up/down tests + repository isolation tests |
| FR-GM-01..05 | Google OAuth 2.0, Fernet encryption, email + attachments, revoke | Mandatory / MVP | `integrations/gmail` | `user_integrations`, `notifications` | Phase 6 | Token encryption round-trip & revoke tests |
| FR-RP-01..04 | Telegram, CSV, Excel, JSON reporting | Mandatory / MVP | `services/reporting`, `services/export` | `scraped_results`, `scraping_jobs` | Phase 7 | Export parser validation (CSV/XLSX/JSON) |
| FR-UI-01..03 | React Admin Dashboard (10 pages, live backend data, RBAC) | MVP / Adv | `frontend/src/*`, `api/admin` | All tables | Phase 8 | API contract tests + frontend build & component tests |
| FR-EX-01..04 | Scheduling, change detection, keyword alerts, cost tracking | Advanced | `workers/beat`, `services/monitoring` | `scheduled_jobs`, `audit_logs` | Phase 9 | Beat trigger, diffing & token accounting tests |
| FR-EX-05..07 | `pgvector` embeddings, semantic search, RAG chat, comparisons | Future | `services/rag`, `agents/rag` | `scraped_results` / embeddings | Phase 10 | Vector similarity & grounded RAG citation tests |

---

## 3. Security & Non-Functional Traceability

| Security Control | Threat Mitigated | Component | Verification |
|---|---|---|---|
| Telegram ID allowlist + RBAC | Unauthorized Telegram access | `telegram_bot/middleware` | Unauthorized ID test |
| DNS + CIDR IP block + hop re-check | SSRF & malicious redirects | `services/url_validator.py` | Loopback, RFC1918, `169.254.169.254` tests |
| Untrusted content fencing + strict schemas | Prompt injection via scraped HTML | `agents/prompts.py`, `schemas/` | Adversarial HTML injection test |
| Fernet encrypted OAuth tokens | OAuth token exposure | `services/crypto.py` | Ciphertext verification in DB |
| Mandatory `user_id` repository filter | Cross-tenant DB access | `repositories/base.py` | Cross-user query returns 404/403 |
| Per-domain rate limiter + Playwright pool caps | DoS / resource exhaustion | `scrapers/rate_limiter.py` | Concurrency & timeout tests |
