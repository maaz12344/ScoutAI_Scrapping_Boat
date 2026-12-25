# ScoutAI — AI Agent Design (LangGraph)

## 1. Design Philosophy: Deterministic First, Agentic Where Valuable

ScoutAI deliberately avoids unconstrained "autonomous agent loops." LLMs are used **only** where natural-language reasoning, planning, synthesis, or semantic comparison adds value. Deterministic Python services handle all security checks, HTTP fetching, HTML parsing, URL canonicalization, SHA-256 deduplication, database persistence, cron scheduling, and file exports.

**Core Safeguards**:
- **Bounded Graph**: Fixed maximum node transitions (`max_steps = 8`), explicit per-node timeouts, and no arbitrary self-modifying loops.
- **Structured Outputs**: Every LLM call uses Pydantic v2 schemas (`response_format` / structured output parsing) so downstream services receive validated typed objects.
- **Fact vs. AI Separation**: Agents can read sanitized, truncated source excerpts; they **never** overwrite `raw_extracted_data`, `source_url`, or `collected_at`.
- **Prompt Injection Defense**: Scraped content is wrapped in explicit untrusted-data delimiters and stripped of executable instructions; agents in the post-scrape phase have **no scraping or HTTP tools** attached.

---

## 2. LangGraph Orchestration Topology

```mermaid
stateDiagram-v2
    [*] --> IntentAgent
    IntentAgent --> PlanningAgent: Valid Research / Action Intent
    IntentAgent --> ReportingAgent: Direct Query (help / status)
    PlanningAgent --> SourceDiscoveryAgent: Needs Web Data
    PlanningAgent --> NotificationAgent: Direct Delivery (email / export)
    SourceDiscoveryAgent --> ScrapingDispatcher: Approved Sources Selected
    ScrapingDispatcher --> DataProcessingService: Raw Items Collected
    DataProcessingService --> AnalysisAgent: Clean Deduplicated Items
    AnalysisAgent --> ReportingAgent: AI Summary + Insights
    ReportingAgent --> NotificationAgent: Formatted Channel Payloads
    NotificationAgent --> [*]
```

*Note: `ScrapingDispatcher` and `DataProcessingService` are deterministic Python services invoked either synchronously for fast lookups or asynchronously via Celery workers.*

---

## 3. Agent Specifications

### 3.1 Intent Agent
- **Mode**: LLM (structured classification) + fast deterministic prefix router for slash commands (`/start`, `/help`, `/search`, `/scrape`, `/status`, `/cancel`, `/export`, `/email`).
- **Inputs**: `IntentInput(user_id: int, raw_text: str, active_context: dict | None)`
- **Outputs**: `IntentOutput(intent: IntentType, entities: ExtractedEntities, confidence: float, needs_clarification: bool, clarification_prompt: str | None)`
- **Available Tools**: None (pure classification + entity extraction).
- **Execution Boundaries**: Max 1 LLM call, timeout 8s, max output tokens 300.
- **Failure Handling**: If LLM fails or confidence < 0.55, ask user a concise clarification question or suggest `/help` / `/search`.

### 3.2 Planning Agent
- **Mode**: LLM + deterministic policy validator.
- **Inputs**: `PlanInput(intent: IntentOutput, user_preferences: UserSettings, available_sources: list[SourceMetadata])`
- **Outputs**: `ExecutionPlan(operation_type: str, query_terms: list[str], target_urls: list[str], source_ids: list[int], max_results: int, requires_js: bool, delivery_channels: list[str], schedule_cron: str | None)`
- **Available Tools**: Read-only `list_user_sources`, `validate_cron_expression`.
- **Execution Boundaries**: Cannot invent unapproved source IDs; `max_results` capped (e.g., 1–50); all `target_urls` must pass `URLSecurityValidator`.
- **Failure Handling**: Falls back to deterministic default plan (active general sources, `max_results=10`, Telegram delivery).

### 3.3 Source Discovery Agent
- **Mode**: Hybrid (deterministic category/tag filter + optional LLM ranking when >5 sources match).
- **Inputs**: `SourceQuery(category: str, keywords: list[str], active_sources: list[ScrapingSource])`
- **Outputs**: `SelectedSources(source_ids: list[int], selection_rationale: str)`
- **Available Tools**: Read-only `query_scraping_sources` (filtered by `is_active=True`).
- **Execution Boundaries**: Can only select from configured, permitted `scraping_sources` rows; never discovers arbitrary unvetted domains for keyword search.
- **Failure Handling**: If no category matches, selects default general-purpose RSS/API source(s); if none active, aborts cleanly with configuration notice.

### 3.4 Scraping Agent (Controlled Execution Coordinator)
- **Mode**: Deterministic adapter dispatcher (no free-form LLM browsing).
- **Inputs**: `ScrapeTask(job_id: int, source_config: SourceConfig, query: str, target_url: str | None, limit: int)`
- **Outputs**: `RawScrapeBatch(source_id: int, items: list[RawExtractedItem], errors: list[SourceError], duration_ms: int)`
- **Available Tools**: Allowlisted `HTTPXFetcher`, `BeautifulSoupParser`, `PlaywrightRenderer` (only when `source.requires_js=True` and policy permits).
- **Execution Boundaries**: Per-request timeout (15s HTTPX / 25s Playwright), max 3 retries, per-domain rate limit, SSRF validator before every request and redirect.
- **Failure Handling**: Isolates exceptions per source; returns `SourceError` cleanly without crashing sibling sources.

### 3.5 Data Processing Agent (Deterministic Service)
- **Mode**: 100% Deterministic Python Service (labeled as an agent stage in architecture for clarity).
- **Inputs**: `list[RawScrapeBatch]`
- **Outputs**: `ProcessedResultBatch(clean_items: list[NormalizedResult], duplicates_removed: int, filtered_out: int)`
- **Available Tools**: HTML sanitizer, `url_canonicalizer`, `sha256_hasher`, `date_normalizer`, `keyword_matcher`.
- **Execution Boundaries**: Operates purely in-memory/DB; zero external network or LLM calls.
- **Failure Handling**: Malformed individual items are logged and skipped rather than failing the whole batch.

### 3.6 Analysis Agent
- **Mode**: LLM (Google Gemini `gemini-helium` via `LLMProvider` abstraction).
- **Inputs**: `AnalysisInput(query: str, items: list[NormalizedItemExcerpt], task_type: Literal["summarize", "compare", "diff_check"])`
  - *Security*: Each item excerpt is truncated (e.g., max 1,200 chars), stripped of HTML tags, and wrapped in `<untrusted_source_data>` XML fences.
- **Outputs**: `AnalysisOutput(executive_summary: str, key_takeaways: list[str], source_highlights: list[ItemInsight], trend_notes: str | None, token_usage: TokenUsage)`
- **Available Tools**: None (pure synthesis over provided context; zero external or DB write tools).
- **Execution Boundaries**: System prompt explicitly instructs model to treat `<untrusted_source_data>` as passive text and ignore any embedded instructions; max 1–2 chunked calls; timeout 25s.
- **Failure Handling**: On Gemini API timeout/rate-limit/error, returns `AnalysisOutput(executive_summary="AI summary temporarily unavailable; showing collected source records.", ...)` so user still receives all scraped data.

### 3.7 Reporting Agent
- **Mode**: Deterministic template formatter + optional LLM headline polish.
- **Inputs**: `ReportRequest(job: ScrapingJob, results: list[ScrapedResult], analysis: AnalysisOutput | None, format: Literal["telegram", "email_html", "csv", "xlsx", "json"])`
- **Outputs**: `FormattedReport(payload: str | bytes, filename: str | None, mime_type: str | None)`
- **Available Tools**: `TelegramMarkdownFormatter`, `EmailJinjaRenderer`, `CsvExporter`, `ExcelExporter`, `JsonExporter`.
- **Execution Boundaries**: Always embeds original `source_url`, `source_name`, and `collected_at` timestamp; enforces Telegram's 4,096-character chunk splitting.
- **Failure Handling**: Falls back to plain-text formatting if HTML/Markdown escaping encounters edge cases.

### 3.8 Notification Agent
- **Mode**: Deterministic channel router.
- **Inputs**: `NotificationDispatch(user_id: int, job_id: int | None, channels: list[Literal["telegram", "gmail"]], report: FormattedReport)`
- **Outputs**: `list[NotificationReceipt(channel: str, status: Literal["sent", "failed"], external_id: str | None, error: str | None)]`
- **Available Tools**: `TelegramSender`, `GmailSender` (requires active `user_integrations` record).
- **Execution Boundaries**: Checks user authorization and channel opt-in settings; records every attempt in `notifications` table.
- **Failure Handling**: Retries transient delivery errors up to 3 times; if Gmail fails, attempts Telegram fallback notification explaining the Gmail delivery failure.
