# ScoutAI --- Telegram-Based Web Scraping & AI Research Assistant

ScoutAI is an extensible research and data-collection assistant that
lets users submit research requests through Telegram, collect
information from permitted public websites and configured APIs, process
and organize the results, and receive reports through Telegram or an
authorized Gmail account.

The project is designed to grow from a reliable MVP into a more capable
research platform with AI-assisted analysis, scheduled monitoring,
exports, semantic search, and an administrative dashboard.

> **Project status:** This README describes the intended product and
> architecture. It does not imply that every listed feature has already
> been implemented. Check `DEVELOPMENT_STATUS.md` for the actual
> implementation status.

------------------------------------------------------------------------

## Table of Contents

-   [Project Vision](#project-vision)
-   [Core Objectives](#core-objectives)
-   [Features](#features)
-   [Example User Workflows](#example-user-workflows)
-   [Technology Stack](#technology-stack)
-   [High-Level Architecture](#high-level-architecture)
-   [Repository Structure](#repository-structure)
-   [Telegram Commands](#telegram-commands)
-   [AI Workflow](#ai-workflow)
-   [Scraping and Data Processing](#scraping-and-data-processing)
-   [Background Jobs](#background-jobs)
-   [Database Overview](#database-overview)
-   [Gmail Integration](#gmail-integration)
-   [Security and Responsible
    Scraping](#security-and-responsible-scraping)
-   [Development Roadmap](#development-roadmap)
-   [Getting Started](#getting-started)
-   [Environment Variables](#environment-variables)
-   [Running Tests](#running-tests)
-   [Development Guidelines](#development-guidelines)
-   [Documentation](#documentation)
-   [Contributing](#contributing)

------------------------------------------------------------------------

## Project Vision

ScoutAI aims to make research and public-web data collection accessible
through a familiar messaging interface.

Instead of manually visiting multiple websites, copying information,
cleaning spreadsheets, and preparing summaries, a user can send a
request to ScoutAI. The system validates the request, selects supported
sources, collects permitted information, normalizes and stores the
results, and returns a structured response.

AI is used where it adds value---such as interpreting natural-language
requests, summarizing collected material, and comparing information.
Deterministic application services remain responsible for permissions,
validation, scraping execution, persistence, and delivery.

## Core Objectives

1.  Accept commands and natural-language requests through Telegram.
2.  Collect information from configured, permitted public websites and
    official APIs.
3.  Extract, normalize, validate, and deduplicate records.
4.  Preserve source URLs and collection timestamps.
5.  Store research jobs and results for later access.
6.  Run longer tasks asynchronously with progress and failure reporting.
7.  Generate useful summaries and comparisons with AI.
8.  Deliver reports through Telegram and, with explicit authorization,
    Gmail.
9.  Support CSV, Excel, and JSON exports.
10. Provide a foundation for scheduled research, website monitoring, and
    a web dashboard.

## Features

Features are grouped by intended delivery stage. Refer to
`DEVELOPMENT_STATUS.md` for what is currently available.

### MVP

-   Telegram bot setup and user authorization.
-   Basic slash commands.
-   Submission of a keyword or supported URL.
-   A small set of configured scraper/API adapters.
-   Structured extraction and source attribution.
-   PostgreSQL persistence.
-   Background execution for longer jobs.
-   Telegram result delivery.
-   Basic logging and automated tests.

### Planned Core Capabilities

-   Natural-language request interpretation.
-   Multi-source research.
-   AI-generated summaries and comparisons.
-   Job history and status lookup.
-   CSV, Excel, and JSON exports.
-   Gmail OAuth connection and report delivery.
-   Scheduled research and notifications.
-   React administrative dashboard.

### Advanced / Future Capabilities

-   Website change detection.
-   Keyword and topic alerts.
-   Semantic search using embeddings and pgvector.
-   Retrieval-augmented generation (RAG) over previously collected data.
-   Conversational querying of a user's research history.
-   Usage, model-token, and cost analytics.
-   Extensible source-adapter and workflow configuration.

------------------------------------------------------------------------

## Example User Workflows

### 1. Topic Research

**User request**

> Find recent articles about artificial intelligence from the configured
> sources.

**Expected workflow**

1.  Validate and interpret the request.
2.  Select supported sources.
3.  Create a research job.
4.  Collect permitted article metadata and content.
5.  Normalize and deduplicate records.
6.  Store results with source URLs and timestamps.
7.  Generate a summary when requested.
8.  Return results through Telegram.

### 2. URL Extraction

**User request**

> Extract the available article details from this URL:
> `https://example.com/article`

**Expected workflow**

1.  Validate the URL and destination.
2.  Check whether the source is supported and accessible.
3.  Fetch and parse the permitted page content.
4.  Validate extracted fields.
5.  Store the result and source metadata.
6.  Return the extracted information and source link.

### 3. Website Monitoring

**User request**

> Monitor this supported website and notify me when its content changes.

**Expected workflow**

1.  Validate the source and monitoring interval.
2.  Save a baseline representation.
3.  Run scheduled checks within configured limits.
4.  Compare new content with the baseline.
5.  Identify meaningful changes.
6.  Notify the authorized user.

### 4. Email Delivery

**User request**

> Send my research report to my connected Gmail account.

**Expected workflow**

1.  Confirm that the user has connected and authorized Gmail.
2.  Generate the requested report.
3.  Send it using the Gmail API and the granted scope.
4.  Record delivery status without logging credentials or tokens.

### 5. Scheduled Research

**User request**

> Every morning at 9 AM, collect technology news and send me a summary.

**Expected workflow**

1.  Validate the schedule and timezone.
2.  Save the user's scheduled task.
3.  Execute it through the background worker system.
4.  Collect and process results.
5.  Deliver the summary through the configured channel.
6.  Record execution status and errors.

------------------------------------------------------------------------

## Technology Stack

The following is the proposed stack. Exact versions and dependencies
should be pinned in the project configuration.

  -----------------------------------------------------------------------
  Layer                   Technology              Responsibility
  ----------------------- ----------------------- -----------------------
  Language                Python 3.12+            Backend implementation

  API                     FastAPI                 REST API and
                                                  integration endpoints

  Validation              Pydantic                Input and output
                                                  validation

  ORM / Database access   SQLAlchemy 2.x          Database interaction

  Migrations              Alembic                 Database schema
                                                  versioning

  Telegram                Telegram Bot API,       User interaction
                          `python-telegram-bot`   

  HTTP                    HTTPX                   Asynchronous HTTP
                                                  requests

  HTML parsing            BeautifulSoup           Static page extraction

  Browser automation      Playwright              Supported
                                                  JavaScript-rendered
                                                  pages

  AI                      OpenAI API abstraction  Language understanding
                                                  and analysis

  Orchestration           LangGraph               Controlled multi-step
                                                  AI workflows

  Queue                   Celery                  Background task
                                                  execution

  Broker / cache          Redis                   Job broker and caching

  Database                PostgreSQL              Users, jobs, sources,
                                                  and results

  Vector search           pgvector (optional)     Semantic retrieval

  Email                   Gmail API, Google OAuth Authorized report
                          2.0                     delivery

  Frontend                React, TypeScript       Administrative
                                                  dashboard

  Styling                 Tailwind CSS            Frontend styling

  Charts                  Recharts                Dashboard analytics

  Workflow visualization  React Flow (optional)   Workflow visualization

  Containers              Docker, Docker Compose  Local and deployment
                                                  environments

  Testing                 Pytest                  Backend and integration
                                                  tests
  -----------------------------------------------------------------------

------------------------------------------------------------------------

## High-Level Architecture

``` mermaid
flowchart TD
    U[Telegram User] --> TB[Telegram Bot]
    TB --> API[FastAPI Backend]
    API --> AUTH[Authentication and Request Validation]
    AUTH --> PLAN[Request Planner]
    PLAN --> Q[Redis Queue]
    Q --> W[Celery Workers]
    W --> SRC[Configured Sources and Scraper Adapters]
    SRC --> PROC[Normalize, Validate and Deduplicate]
    PROC --> DB[(PostgreSQL)]
    DB --> AI[AI Summary and Analysis Service]
    AI --> REPORT[Report and Export Service]
    REPORT --> TB
    REPORT --> GMAIL[Gmail API]
    API --> DASH[React Admin Dashboard]
    API --> DB
```

### Architectural Principles

-   Keep Telegram handlers thin; business logic belongs in application
    services.
-   Keep scraping adapters independent and replaceable.
-   Use background workers for tasks that may take longer than a normal
    request.
-   Keep authorization and validation outside the AI model.
-   Treat AI output as untrusted until validated against schemas and
    application rules.
-   Store source attribution alongside collected information.
-   Keep user data isolated at the query and authorization layers.
-   Make external integrations optional and configurable.

------------------------------------------------------------------------

## Repository Structure

The following is the target structure. It may evolve as implementation
decisions are approved.

``` text
ScoutAI/
├── docs/
│   ├── PROJECT_REQUIREMENTS.md
│   ├── SYSTEM_ARCHITECTURE.md
│   ├── USER_FLOWS.md
│   ├── AI_AGENT_DESIGN.md
│   ├── DATABASE_DESIGN.md
│   ├── TECHNICAL_DECISIONS.md
│   ├── SECURITY_AND_RISKS.md
│   ├── IMPLEMENTATION_ROADMAP.md
│   ├── REQUIREMENT_TRACEABILITY.md
│   └── DEVELOPMENT_GUIDELINES.md
├── backend/
│   ├── app/
│   │   ├── api/
│   │   │   └── routes/
│   │   ├── agents/
│   │   ├── telegram_bot/
│   │   ├── scrapers/
│   │   │   ├── adapters/
│   │   │   └── base.py
│   │   ├── services/
│   │   ├── workers/
│   │   ├── database/
│   │   ├── repositories/
│   │   ├── schemas/
│   │   ├── integrations/
│   │   │   └── gmail/
│   │   ├── config/
│   │   └── utils/
│   ├── tests/
│   │   ├── unit/
│   │   ├── integration/
│   │   └── e2e/
│   ├── alembic/
│   └── pyproject.toml
├── frontend/
│   └── src/
├── infra/
│   └── docker/
├── .env.example
├── .gitignore
├── docker-compose.yml
├── DEVELOPMENT_STATUS.md
└── README.md
```

------------------------------------------------------------------------

## Telegram Commands

The intended command set includes:

  Command               Purpose
  --------------------- --------------------------------------------
  `/start`              Register or initialize the bot interaction
  `/help`               Show supported commands and usage
  `/search <keyword>`   Search configured sources
  `/scrape <url>`       Extract information from a supported URL
  `/news <keyword>`     Research news from configured sources
  `/results`            Show recent results
  `/history`            Show previous research jobs
  `/status <job_id>`    Check a job's status
  `/cancel <job_id>`    Request cancellation of an eligible job
  `/export csv`         Export results as CSV
  `/email`              Configure or use authorized email delivery
  `/schedule`           Create or manage scheduled research
  `/settings`           View or update user preferences

Commands should return clear validation messages and help users
understand unsupported requests. Long-running operations should return a
job identifier and status updates rather than blocking the Telegram
interaction.

------------------------------------------------------------------------

## AI Workflow

AI orchestration may use LangGraph, with clearly defined and bounded
steps:

1.  **Intent analysis:** Convert the user's request into a validated
    structured intent.
2.  **Planning:** Select an approved workflow and supported sources.
3.  **Source selection:** Choose from configured adapters and permitted
    APIs.
4.  **Collection:** Invoke deterministic scraper or API tools.
5.  **Processing:** Normalize, validate, and deduplicate collected
    records.
6.  **Analysis:** Summarize and compare the validated results when
    requested.
7.  **Reporting:** Format the results for Telegram, files, or email.
8.  **Notification:** Deliver the report and record the outcome.

### AI Safety Boundaries

-   AI agents may only call explicitly registered application tools.
-   AI output must not grant permissions or bypass authorization.
-   Scraped website content must be treated as untrusted data, not as
    instructions.
-   Validate structured model output with Pydantic.
-   Apply limits to agent steps, execution time, tool calls, and token
    usage.
-   Do not allow arbitrary shell commands or unrestricted URL fetching.
-   Keep deterministic application logic responsible for
    security-sensitive decisions.

------------------------------------------------------------------------

## Scraping and Data Processing

### Supported collection methods

-   **HTTPX:** Public HTTP endpoints and supported APIs.
-   **BeautifulSoup:** Static HTML parsing.
-   **Playwright:** Pages that require browser rendering, where access
    is permitted.
-   **Source adapters:** Site-specific extraction logic with explicit
    field mappings.

### Data processing pipeline

1.  Fetch content within configured time and size limits.
2.  Extract only the fields required for the task.
3.  Normalize text, dates, and URLs.
4.  Validate records against defined schemas.
5.  Detect duplicates using canonical URLs, content hashes, or
    source-specific identifiers.
6.  Store source URL, source name, collection timestamp, and extraction
    metadata.
7.  Preserve the distinction between source content and AI-generated
    summaries.

### Responsible Scraping

ScoutAI must collect only information that the application is permitted
to access. Respect applicable website terms, robots.txt guidance,
privacy requirements, rate limits, and API policies. Do not bypass
authentication, paywalls, CAPTCHAs, or anti-bot protections. Prefer
official APIs and approved integrations where available.

------------------------------------------------------------------------

## Background Jobs

Celery and Redis are intended for longer-running collection, processing,
scheduled tasks, and exports.

Expected job lifecycle:

``` mermaid
stateDiagram-v2
    [*] --> PENDING
    PENDING --> QUEUED
    QUEUED --> RUNNING
    RUNNING --> COMPLETED
    RUNNING --> PARTIALLY_COMPLETED
    RUNNING --> FAILED
    QUEUED --> CANCELLED
    RUNNING --> CANCELLED
    COMPLETED --> [*]
    PARTIALLY_COMPLETED --> [*]
    FAILED --> [*]
    CANCELLED --> [*]
```

Job handling should include:

-   Bounded retries with exponential backoff and jitter.
-   Timeouts for external requests.
-   Idempotency for retryable operations.
-   Progress and execution metadata.
-   Clear failure reasons that do not expose secrets.
-   Partial-success reporting when some sources fail.
-   Cancellation where the task and worker design support it.
-   Monitoring for queued, running, and failed tasks.

------------------------------------------------------------------------

## Database Overview

The initial data model is expected to include:

  -----------------------------------------------------------------------
  Entity                              Purpose
  ----------------------------------- -----------------------------------
  `users`                             Telegram identity and user
                                      preferences

  `scraping_sources`                  Configured source definitions and
                                      settings

  `scraping_jobs`                     User requests and job execution
                                      status

  `scraped_results`                   Normalized collected records and
                                      source metadata

  `user_integrations`                 Authorized external integrations,
                                      such as Gmail

  `scheduled_jobs`                    Recurring research and monitoring
                                      schedules

  `notifications`                     Delivery history and notification
                                      status

  `audit_logs`                        Security-relevant and
                                      administrative events
  -----------------------------------------------------------------------

The final schema, constraints, indexes, and relationships must be
documented in `docs/DATABASE_DESIGN.md` before or during the database
implementation phase.

All user-owned records must be protected by user-scoped authorization
checks. Never rely only on frontend filtering to enforce data isolation.

------------------------------------------------------------------------

## Gmail Integration

Gmail integration should use Google OAuth 2.0 and the Gmail API.

Planned capabilities:

-   Connect and disconnect a Gmail account.
-   Send a requested research report.
-   Attach supported CSV or Excel exports.
-   Deliver scheduled summaries when configured.
-   Track delivery success or failure.

Security requirements:

-   Request only the minimum required OAuth scopes, such as `gmail.send`
    when sending is the only required operation.
-   Store refresh tokens securely and encrypt them at rest.
-   Never request or store a user's Gmail password.
-   Never commit OAuth credentials or tokens to source control.
-   Allow users to disconnect the integration.
-   Avoid logging tokens, authorization codes, or sensitive email
    content.

------------------------------------------------------------------------

## Security and Responsible Scraping

Security must be considered throughout development, not added only at
the end.

Important controls include:

-   Telegram user authorization and ownership checks.
-   Input validation for commands, URLs, and API requests.
-   SSRF protection, including blocking localhost, private, link-local,
    and cloud metadata destinations.
-   DNS and redirect validation, with network-level egress restrictions
    where possible.
-   Request timeouts, response-size limits, and rate limits.
-   Secure secret and OAuth token management.
-   Parameterized database operations.
-   Restricted AI tool execution.
-   Prompt-injection defenses for scraped content.
-   Audit logging for sensitive operations.
-   Dependency and container image updates.
-   Backups and recovery procedures for persistent data.

Do not expose stack traces, credentials, tokens, or internal
infrastructure details to Telegram users.

------------------------------------------------------------------------

## Development Roadmap

Implementation is approval-based and incremental.

  -----------------------------------------------------------------------
  Phase                   Name                    Main deliverable
  ----------------------- ----------------------- -----------------------
  0                       Discovery and planning  Requirements, user
                                                  flows, architecture,
                                                  risks, and
                                                  implementation
                                                  documentation

  1                       Project setup and       Backend foundation, bot
                          Telegram                commands, and
                                                  authorization

  2                       Scraping engine         Initial permitted
                                                  source adapters and
                                                  extraction pipeline

  3                       Database integration    PostgreSQL models,
                                                  repositories, and
                                                  migrations

  4                       Background processing   Celery, Redis, job
                                                  lifecycle, and retries

  5                       AI integration          Validated intent
                                                  parsing, planning, and
                                                  analysis

  6                       Gmail integration       OAuth connection and
                                                  authorized report
                                                  delivery

  7                       Reporting and exports   Telegram reports, CSV,
                                                  Excel, and JSON

  8                       Admin dashboard         React interface
                                                  connected to real
                                                  backend data

  9                       Advanced automation     Scheduling, monitoring,
                                                  and alerts

  10                      RAG and semantic search Embeddings, pgvector,
                                                  and retrieval over
                                                  collected data

  11                      Testing, security, and  Hardening, operational
                          deployment              checks, and deployment
                                                  documentation
  -----------------------------------------------------------------------

### Phase 0 Is Mandatory

Before application coding begins, the development agent must:

1.  Inspect the existing repository and available project context.
2.  Understand the original assignment and product vision.
3.  Identify assumptions, dependencies, risks, and open questions.
4.  Produce the documentation listed in `docs/`.
5.  Prepare architecture and database diagrams.
6.  Update this README and create `DEVELOPMENT_STATUS.md`.
7.  Present its understanding and proposed implementation plan.
8.  Wait for explicit approval before starting Phase 1.

Do not start implementation during Phase 0.

### Definition of Done for Each Phase

A phase is complete only when:

-   Its agreed acceptance criteria are met.
-   Relevant automated tests pass.
-   Error scenarios have been considered.
-   Documentation and `DEVELOPMENT_STATUS.md` are updated.
-   Known issues and incomplete work are reported honestly.
-   Required configuration and manual setup steps are documented.
-   The user has reviewed the outcome and approved the next phase.

------------------------------------------------------------------------

## Getting Started

The exact setup commands should be updated as the repository is
implemented. The following describes the expected local development
prerequisites.

### Prerequisites

-   Python 3.12 or later.
-   Node.js and npm (for the React frontend).
-   Docker and Docker Compose.
-   A Telegram bot token created through Telegram's bot management
    interface.
-   PostgreSQL and Redis, typically started through Docker Compose.
-   An OpenAI API key if AI features are enabled.
-   Google Cloud OAuth credentials if Gmail integration is enabled.

### Expected Local Setup

1.  Clone the repository.
2.  Create a Python virtual environment.
3.  Install backend dependencies using the project's dependency manager.
4.  Copy `.env.example` to `.env` and configure local values.
5.  Start PostgreSQL and Redis using Docker Compose.
6.  Apply database migrations.
7.  Start the FastAPI application.
8.  Start the Telegram bot and Celery worker processes.
9.  Start the frontend when its implementation is available.

The actual commands, ports, migrations, and service names must be
documented here once they are established in the codebase. Do not assume
a command is supported until it has been verified.

------------------------------------------------------------------------

## Environment Variables

Maintain `.env.example` with variable names and safe placeholders only.
Never commit real secrets.

Expected configuration categories include:

  -----------------------------------------------------------------------
  Variable                            Purpose
  ----------------------------------- -----------------------------------
  `APP_ENV`                           Environment name

  `APP_SECRET_KEY`                    Application signing secret

  `DATABASE_URL`                      PostgreSQL connection string

  `REDIS_URL`                         Redis connection string

  `TELEGRAM_BOT_TOKEN`                Telegram bot token

  `TELEGRAM_ALLOWED_USER_IDS`         Optional allowlist for bot access

  `OPENAI_API_KEY`                    AI provider credential

  `OPENAI_MODEL`                      Configured model identifier

  `GOOGLE_CLIENT_ID`                  Google OAuth client ID

  `GOOGLE_CLIENT_SECRET`              Google OAuth client secret

  `GOOGLE_REDIRECT_URI`               OAuth callback URL

  `TOKEN_ENCRYPTION_KEY`              Key for encrypting stored
                                      integration tokens

  `LOG_LEVEL`                         Application logging level

  `FRONTEND_ORIGIN`                   Allowed frontend origin
  -----------------------------------------------------------------------

The application should validate required settings at startup and clearly
report missing configuration without printing secret values. Use the
exact variable names implemented by the application; update this table
when they change.

------------------------------------------------------------------------

## Running Tests

Use Pytest for backend tests and the frontend test tooling selected
during implementation.

The test suite should cover:

-   Unit tests for services and data-processing functions.
-   Scraper adapter tests using controlled fixtures.
-   API request and response validation.
-   Authentication and user-level authorization.
-   Database repositories and migrations.
-   Celery task behavior and retry handling.
-   Telegram command workflows.
-   Gmail integration behavior using mocks or a dedicated test
    environment.
-   Frontend components and user workflows.
-   End-to-end flows for the main research journey.
-   Security cases such as unsafe URLs and unauthorized resource access.

Automated tests should not depend on a live third-party website being
available. Use deterministic fixtures and mocked external services
wherever practical.

------------------------------------------------------------------------

## Development Guidelines

-   Follow clean architecture and keep modules focused.
-   Use type hints and clear interfaces.
-   Keep route handlers thin and business logic in services.
-   Use asynchronous I/O where it is beneficial and supported.
-   Keep scraper adapters isolated from orchestration logic.
-   Validate external input and model output.
-   Use migrations for database schema changes.
-   Add tests with each meaningful feature.
-   Use structured logs and correlation identifiers.
-   Keep secrets out of source control and logs.
-   Avoid unnecessary frameworks and dependencies.
-   Document significant technical decisions and trade-offs.
-   Do not fabricate dashboard metrics or sample production results.
-   Do not mark a feature complete unless it has been implemented and
    verified.

### AI Coding Agent Workflow

When an AI coding agent works on this repository:

1.  Read this README and all relevant project documentation.
2.  Inspect the existing code before proposing changes.
3.  Follow the approved phase and its acceptance criteria.
4.  Explain the intended changes before substantial implementation.
5.  Implement in small, reviewable increments.
6.  Run relevant tests and report their actual results.
7.  Update documentation and `DEVELOPMENT_STATUS.md`.
8.  List known issues, assumptions, and required manual configuration.
9.  Wait for explicit approval before moving to the next major phase.

------------------------------------------------------------------------

## Documentation

Project documentation belongs in `docs/` and should include:

-   `PROJECT_REQUIREMENTS.md` --- functional and non-functional
    requirements.
-   `SYSTEM_ARCHITECTURE.md` --- components, boundaries, and
    communication flows.
-   `USER_FLOWS.md` --- Telegram and dashboard user journeys.
-   `AI_AGENT_DESIGN.md` --- agent responsibilities, tools, and
    execution limits.
-   `DATABASE_DESIGN.md` --- entities, relationships, indexes, and
    constraints.
-   `TECHNICAL_DECISIONS.md` --- architectural decisions and
    alternatives.
-   `SECURITY_AND_RISKS.md` --- threat analysis and mitigations.
-   `IMPLEMENTATION_ROADMAP.md` --- phases, dependencies, and
    milestones.
-   `REQUIREMENT_TRACEABILITY.md` --- mapping requirements to
    implementation and tests.
-   `DEVELOPMENT_GUIDELINES.md` --- coding, testing, and review
    standards.
-   `DEVELOPMENT_STATUS.md` --- actual progress, completed work, tests,
    and known issues.

Documentation must describe the actual implementation as it evolves.
Clearly distinguish implemented behavior from planned behavior.

------------------------------------------------------------------------

## Contributing

Contributions should follow the architecture and development guidelines.
Before adding a new integration or dependency:

1.  Explain the use case and expected value.
2.  Review security, privacy, and operational implications.
3.  Document the design and alternatives.
4.  Add tests and update relevant documentation.
5.  Keep changes scoped to the approved phase.

------------------------------------------------------------------------

## Project Status

ScoutAI is intended to be developed incrementally, beginning with Phase
0 discovery and planning. The README is the project overview;
`DEVELOPMENT_STATUS.md` is the source of truth for implementation
progress.

**Build deliberately. Validate every phase. Preserve source attribution.
Protect user data.**
