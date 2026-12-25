"""Telegram command and natural-language handlers for Phases 1-10."""

from __future__ import annotations

from io import BytesIO
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from telegram import Update
from telegram.ext import ContextTypes

from app.agents.graph import ScoutAIAgentOrchestrator
from app.agents.nodes import ReportingAgent
from app.config.logging import get_logger
from app.config.settings import Settings
from app.database.models import JobType, ScheduledJobType
from app.repositories.schedule_repository import ScheduleRepositoryProtocol
from app.schemas.schedule import ScheduleCreateRequest
from app.scrapers.url_validator import SSRFBlockedError, URLSecurityValidator
from app.services.auth_service import TelegramAuthService
from app.services.export_service import ExportService
from app.services.job_service import JobService
from app.services.rag_service import RagService
from app.telegram_bot.auth import enforce_telegram_auth

logger = get_logger(__name__)

_UPCOMING_COMMAND_PHASES: dict[str, tuple[str, str]] = {
    "/email": ("Phase 6 (Bypassed)", "Send research reports to connected Gmail (currently disabled)"),
}

_URL_VALIDATOR = URLSecurityValidator()


class TelegramCommandHandlers:
    """Encapsulates Telegram bot command and message handlers with DI."""

    def __init__(
        self,
        auth_service: TelegramAuthService,
        job_service: JobService | None = None,
        settings: Settings | None = None,
        orchestrator: ScoutAIAgentOrchestrator | None = None,
        export_service: ExportService | None = None,
        schedule_repo: ScheduleRepositoryProtocol | None = None,
        rag_service: RagService | None = None,
    ) -> None:
        self._auth_service = auth_service
        self._job_service = job_service
        self._settings = settings
        self._orchestrator = orchestrator
        self._export_service = export_service or ExportService()
        self._schedule_repo = schedule_repo
        self._rag_service = rag_service

    async def start(self, update: Update, _context: ContextTypes.DEFAULT_TYPE) -> None:
        auth = await enforce_telegram_auth(update, self._auth_service)
        if not auth.authorized or auth.user is None or update.effective_message is None:
            return

        await update.effective_message.reply_text(
            f"Welcome to ScoutAI, {auth.user.display_name}!\n\n"
            f"Account Role: {auth.user.role.value}\n"
            f"Telegram ID: {auth.user.telegram_user_id}\n\n"
            "Active commands: /search, /scrape, /news, /status, /results, /export, "
            "/schedule, /semantic, /ask, /history, /cancel, and /settings.\n"
            "Use /help for full usage examples."
        )

    async def help(self, update: Update, _context: ContextTypes.DEFAULT_TYPE) -> None:
        auth = await enforce_telegram_auth(update, self._auth_service)
        if not auth.authorized or update.effective_message is None:
            return

        lines = [
            "ScoutAI Command Reference",
            "",
            "Active Commands:",
            "/start - Register or verify your authorized account",
            "/help - Show this command list",
            "/search <keyword> - Search permitted sources asynchronously",
            "/news <keyword> - Search configured news/RSS sources",
            "/scrape <url> - Scrape a permitted public URL (SSRF-protected)",
            "/status <job_id> - Check background job status and progress",
            "/results [job_id] - View collected results (latest job if omitted)",
            "/export [csv|xlsx|json] [job_id] - Export results file (CSV, Excel, JSON)",
            "/schedule list | daily <query> | monitor <url> | pause <id> | resume <id>",
            "/semantic <query> - Vector similarity search over your saved results",
            "/ask <question> - Ask a RAG question grounded in your saved results",
            "/history - List your recent scraping jobs",
            "/cancel <job_id> - Cancel a queued or running job",
            "/settings - View or update preferences (timezone, export, limit)",
            "",
            "Optional / Bypassed:",
            "/email (Phase 6) - Currently bypassed (GMAIL_ENABLED=false)",
        ]
        await update.effective_message.reply_text("\n".join(lines))

    async def search(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        await self._handle_keyword_job(update, context, category=None, job_type=JobType.SEARCH)

    async def news(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        await self._handle_keyword_job(update, context, category="news", job_type=JobType.NEWS)

    async def _handle_keyword_job(
        self,
        update: Update,
        context: ContextTypes.DEFAULT_TYPE,
        *,
        category: str | None,
        job_type: JobType,
    ) -> None:
        auth = await enforce_telegram_auth(update, self._auth_service)
        if not auth.authorized or auth.user is None or update.effective_message is None:
            return
        if self._job_service is None:
            await update.effective_message.reply_text("Job service is not initialized.")
            return

        keywords = " ".join(context.args or []).strip()
        if not keywords:
            cmd_name = "/news" if job_type == JobType.NEWS else "/search"
            await update.effective_message.reply_text(
                f"Usage: {cmd_name} <keywords>\nExample: {cmd_name} artificial intelligence"
            )
            return

        job = self._job_service.submit_search_job(
            auth.user,
            keywords=keywords,
            category=category,
            job_type=job_type,
        )
        await update.effective_message.reply_text(
            f"Queued Job #{job.id} ({job.status.value}) for '{keywords}'.\n"
            f"Check progress anytime with /status {job.id} or cancel with /cancel {job.id}."
        )

    async def scrape(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        auth = await enforce_telegram_auth(update, self._auth_service)
        if not auth.authorized or auth.user is None or update.effective_message is None:
            return
        if self._job_service is None:
            await update.effective_message.reply_text("Job service is not initialized.")
            return

        args = context.args or []
        if not args:
            await update.effective_message.reply_text(
                "Usage: /scrape <https://example.com/article>"
            )
            return

        raw_url = args[0].strip()
        try:
            job = self._job_service.submit_scrape_url_job(auth.user, url=raw_url)
        except SSRFBlockedError as exc:
            await update.effective_message.reply_text(f"URL rejected by security policy: {exc}")
            return

        await update.effective_message.reply_text(
            f"Queued URL Scrape Job #{job.id} ({job.status.value}) for:\n{job.target_url}\n"
            f"Check status with /status {job.id}."
        )

    async def status(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        auth = await enforce_telegram_auth(update, self._auth_service)
        if not auth.authorized or auth.user is None or update.effective_message is None:
            return
        if self._job_service is None:
            await update.effective_message.reply_text("Job service is not initialized.")
            return

        args = context.args or []
        if not args:
            await update.effective_message.reply_text("Usage: /status <job_id>")
            return

        try:
            job_id = int(args[0])
            job = self._job_service.get_job_for_user(auth.user.id, job_id)
        except ValueError:
            await update.effective_message.reply_text("Job ID must be an integer.")
            return
        except LookupError as exc:
            await update.effective_message.reply_text(str(exc))
            return

        lines = [
            f"Job #{job.id} Status: {job.status.value}",
            f"Type: {job.job_type.value} | Progress: {job.progress_pct}%",
            f"Results: {job.total_found} | Duplicates skipped: {job.duplicates_skipped}",
        ]
        if job.query_text:
            lines.append(f"Query: {job.query_text}")
        if job.target_url:
            lines.append(f"URL: {job.target_url}")
        if job.error_message:
            lines.append(f"Notice: {job.error_message}")
        await update.effective_message.reply_text("\n".join(lines))

    async def cancel(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        auth = await enforce_telegram_auth(update, self._auth_service)
        if not auth.authorized or auth.user is None or update.effective_message is None:
            return
        if self._job_service is None:
            await update.effective_message.reply_text("Job service is not initialized.")
            return

        args = context.args or []
        if not args:
            await update.effective_message.reply_text("Usage: /cancel <job_id>")
            return

        try:
            job_id = int(args[0])
            job = self._job_service.cancel_job_for_user(auth.user.id, job_id)
        except ValueError:
            await update.effective_message.reply_text("Job ID must be an integer.")
            return
        except LookupError as exc:
            await update.effective_message.reply_text(str(exc))
            return

        await update.effective_message.reply_text(
            f"Job #{job.id} is now {job.status.value}."
        )

    async def results(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        auth = await enforce_telegram_auth(update, self._auth_service)
        if not auth.authorized or auth.user is None or update.effective_message is None:
            return
        if self._job_service is None:
            await update.effective_message.reply_text("Job service is not initialized.")
            return

        args = context.args or []
        job_id: int | None = None
        if args:
            try:
                job_id = int(args[0])
            except ValueError:
                await update.effective_message.reply_text("Job ID must be an integer.")
                return

        try:
            job, items = self._job_service.get_results_for_user(auth.user.id, job_id=job_id, limit=10)
        except LookupError as exc:
            await update.effective_message.reply_text(str(exc))
            return

        if not items:
            await update.effective_message.reply_text(
                f"Job #{job.id} ({job.status.value}) currently has 0 collected results."
            )
            return

        chunks = ReportingAgent.format_telegram_report(job=job, results=items)
        for chunk in chunks:
            await update.effective_message.reply_text(chunk)

    async def export(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        """Export user-owned job results to CSV, Excel (.xlsx), or JSON as a Telegram file."""
        auth = await enforce_telegram_auth(update, self._auth_service)
        if not auth.authorized or auth.user is None or update.effective_message is None:
            return
        if self._job_service is None:
            await update.effective_message.reply_text("Job service is not initialized.")
            return

        fmt = auth.user.preferences.preferred_export_format
        job_id: int | None = None
        for token in context.args or []:
            cleaned = token.strip().lower()
            if cleaned in {"csv", "xlsx", "json"}:
                fmt = cleaned  # type: ignore[assignment]
            else:
                try:
                    job_id = int(cleaned)
                except ValueError:
                    await update.effective_message.reply_text(
                        "Usage: /export [csv|xlsx|json] [job_id]\nExample: /export csv or /export xlsx 12"
                    )
                    return

        try:
            job, items = self._job_service.get_results_for_user(
                auth.user.id,
                job_id=job_id,
                limit=500,
            )
        except LookupError as exc:
            await update.effective_message.reply_text(str(exc))
            return

        if not items:
            await update.effective_message.reply_text(
                f"Job #{job.id} ({job.status.value}) currently has 0 collected results to export."
            )
            return

        artifact = self._export_service.export_job(job=job, results=items, fmt=fmt)
        doc_stream = BytesIO(artifact.content)
        doc_stream.name = artifact.filename
        await update.effective_message.reply_document(
            document=doc_stream,
            filename=artifact.filename,
            caption=f"ScoutAI Job #{job.id} export ({artifact.format.upper()}, {artifact.row_count} record(s)).",
        )

    async def schedule(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        """Manage recurring research and website monitor schedules via Telegram."""
        auth = await enforce_telegram_auth(update, self._auth_service)
        if not auth.authorized or auth.user is None or update.effective_message is None:
            return
        if self._schedule_repo is None:
            await update.effective_message.reply_text("Schedule service is not initialized.")
            return

        args = context.args or []
        sub = args[0].lower() if args else "list"

        if sub == "list":
            rows = self._schedule_repo.list_schedules(user_id=auth.user.id)
            if not rows:
                await update.effective_message.reply_text(
                    "No active schedules yet.\n"
                    "Try:\n"
                    "/schedule daily AI developer news\n"
                    "/schedule monitor https://example.com"
                )
                return
            lines = ["Your ScoutAI Schedules:", ""]
            for s in rows[:15]:
                state = "active" if s.is_active else "paused"
                lines.append(f"#{s.id} [{state}] {s.name} ({s.job_type.value}) · {s.cron_expression}")
            await update.effective_message.reply_text("\n".join(lines))
            return

        if sub == "daily":
            query = " ".join(args[1:]).strip()
            if len(query) < 2:
                await update.effective_message.reply_text("Usage: /schedule daily <research query>")
                return
            rec = self._schedule_repo.create_schedule(
                auth.user.id,
                ScheduleCreateRequest(
                    name=f"Daily: {query[:40]}",
                    job_type=ScheduledJobType.RESEARCH,
                    query_or_url=query,
                    cron_expression="0 9 * * *",
                    timezone=auth.user.preferences.timezone,
                ),
            )
            await update.effective_message.reply_text(
                f"Created recurring daily schedule #{rec.id} for '{query}' (0 9 * * *)."
            )
            return

        if sub == "monitor":
            if len(args) < 2:
                await update.effective_message.reply_text("Usage: /schedule monitor <https://example.com>")
                return
            try:
                safe_url = _URL_VALIDATOR.validate(args[1])
            except SSRFBlockedError as exc:
                await update.effective_message.reply_text(f"Monitor URL rejected: {exc}")
                return
            rec = self._schedule_repo.create_schedule(
                auth.user.id,
                ScheduleCreateRequest(
                    name=f"Monitor: {safe_url[:45]}",
                    job_type=ScheduledJobType.MONITOR,
                    query_or_url=safe_url,
                    cron_expression="@hourly",
                    timezone=auth.user.preferences.timezone,
                ),
            )
            await update.effective_message.reply_text(
                f"Created hourly website monitor #{rec.id} for:\n{safe_url}"
            )
            return

        if sub in {"pause", "resume"}:
            if len(args) < 2:
                await update.effective_message.reply_text(f"Usage: /schedule {sub} <schedule_id>")
                return
            try:
                sched_id = int(args[1])
            except ValueError:
                await update.effective_message.reply_text("Schedule ID must be an integer.")
                return
            existing = self._schedule_repo.get_schedule(sched_id, user_id=auth.user.id)
            if existing is None:
                await update.effective_message.reply_text(f"Schedule #{sched_id} was not found.")
                return
            want_active = sub == "resume"
            if existing.is_active != want_active:
                existing = self._schedule_repo.toggle_schedule(sched_id, user_id=auth.user.id) or existing
            state = "active" if existing.is_active else "paused"
            await update.effective_message.reply_text(f"Schedule #{existing.id} is now {state}.")
            return

        await update.effective_message.reply_text(
            "Usage: /schedule list | daily <query> | monitor <url> | pause <id> | resume <id>"
        )

    async def semantic(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        """Run semantic similarity search across the user's saved research records."""
        auth = await enforce_telegram_auth(update, self._auth_service)
        if not auth.authorized or auth.user is None or update.effective_message is None:
            return
        if self._rag_service is None:
            await update.effective_message.reply_text("Semantic search service is not initialized.")
            return

        query = " ".join(context.args or []).strip()
        if len(query) < 2:
            await update.effective_message.reply_text("Usage: /semantic <search query>")
            return

        hits = await self._rag_service.semantic_search(user_id=auth.user.id, query=query, top_k=5)
        if not hits:
            await update.effective_message.reply_text("No indexed results found yet. Run /search first.")
            return

        lines = [f"Semantic Matches for '{query}':", ""]
        for idx, hit in enumerate(hits, start=1):
            lines.append(f"{idx}. {hit.title} ({round(hit.similarity * 100)}%)\n   {hit.url}")
        await update.effective_message.reply_text("\n".join(lines)[:4000])

    async def ask(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        """Answer natural questions grounded in retrieved pgvector research with citations."""
        auth = await enforce_telegram_auth(update, self._auth_service)
        if not auth.authorized or auth.user is None or update.effective_message is None:
            return
        if self._rag_service is None:
            await update.effective_message.reply_text("RAG Q&A service is not initialized.")
            return

        question = " ".join(context.args or []).strip()
        if len(question) < 3:
            await update.effective_message.reply_text("Usage: /ask <question about your saved research>")
            return

        res = await self._rag_service.answer_question(user_id=auth.user.id, question=question, top_k=5)
        lines = [res.answer]
        if res.citations:
            lines.append("")
            lines.append("Sources:")
            for c in res.citations:
                lines.append(f"[{c.index}] {c.title} — {c.url}")
        await update.effective_message.reply_text("\n".join(lines)[:4000])

    async def history(self, update: Update, _context: ContextTypes.DEFAULT_TYPE) -> None:
        auth = await enforce_telegram_auth(update, self._auth_service)
        if not auth.authorized or auth.user is None or update.effective_message is None:
            return
        if self._job_service is None:
            await update.effective_message.reply_text("Job service is not initialized.")
            return

        jobs = self._job_service.list_user_history(auth.user.id, limit=10)
        if not jobs:
            await update.effective_message.reply_text("No research jobs recorded yet. Try /search AI.")
            return

        lines = ["Your Recent ScoutAI Jobs:", ""]
        for job in jobs:
            target = job.query_text or job.target_url or "-"
            lines.append(
                f"#{job.id} [{job.status.value}] {job.job_type.value}: {target[:60]} ({job.total_found} items)"
            )
        await update.effective_message.reply_text("\n".join(lines))

    async def settings(self, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
        auth = await enforce_telegram_auth(update, self._auth_service)
        if not auth.authorized or auth.user is None or update.effective_message is None:
            return

        args = context.args or []
        prefs = auth.user.preferences.model_copy()

        if len(args) >= 2:
            key = args[0].strip().lower()
            value = args[1].strip()
            if key == "timezone":
                try:
                    ZoneInfo(value)
                except ZoneInfoNotFoundError:
                    await update.effective_message.reply_text(
                        f"Invalid timezone '{value}'. Example: UTC, Asia/Kolkata, America/New_York."
                    )
                    return
                prefs.timezone = value
            elif key == "export":
                lowered = value.lower()
                if lowered not in ("csv", "xlsx", "json"):
                    await update.effective_message.reply_text(
                        "Invalid export format. Choose one of: csv, xlsx, json."
                    )
                    return
                prefs.preferred_export_format = lowered  # type: ignore[assignment]
            elif key == "limit":
                try:
                    limit_val = int(value)
                except ValueError:
                    await update.effective_message.reply_text("Limit must be an integer between 1 and 50.")
                    return
                if not 1 <= limit_val <= 50:
                    await update.effective_message.reply_text("Limit must be between 1 and 50.")
                    return
                prefs.default_max_results = limit_val
            else:
                await update.effective_message.reply_text(
                    "Unknown setting key. Supported keys: timezone, export, limit."
                )
                return

            updated = self._auth_service.update_user_preferences(auth.user, auth.user.id, prefs)
            await update.effective_message.reply_text(
                f"Settings updated:\n"
                f"- Timezone: {updated.preferences.timezone}\n"
                f"- Preferred Export: {updated.preferences.preferred_export_format}\n"
                f"- Default Max Results: {updated.preferences.default_max_results}"
            )
            return

        await update.effective_message.reply_text(
            "Current ScoutAI Settings:\n"
            f"- Timezone: {prefs.timezone}\n"
            f"- Preferred Export: {prefs.preferred_export_format}\n"
            f"- Default Max Results: {prefs.default_max_results}\n\n"
            "Update with:\n"
            "/settings timezone Asia/Kolkata\n"
            "/settings export xlsx\n"
            "/settings limit 15"
        )

    async def upcoming_command(self, update: Update, _context: ContextTypes.DEFAULT_TYPE) -> None:
        """Honest handler for optional or bypassed commands."""
        auth = await enforce_telegram_auth(update, self._auth_service)
        if not auth.authorized or update.effective_message is None:
            return

        text = (update.effective_message.text or "").strip()
        cmd = text.split()[0].split("@")[0].lower() if text else ""
        if cmd == "/email" and self._settings is not None and not self._settings.gmail_enabled:
            await update.effective_message.reply_text(
                "Gmail integration is currently bypassed (GMAIL_ENABLED=false). "
                "Use /results or /export to view and download reports in Telegram."
            )
            return
        phase, desc = _UPCOMING_COMMAND_PHASES.get(cmd, ("an upcoming phase", "This capability"))
        await update.effective_message.reply_text(
            f"{cmd or 'This command'} ({desc}) is planned for {phase} and is not enabled yet. "
            "Use /help to see active commands."
        )

    async def natural_language(self, update: Update, _context: ContextTypes.DEFAULT_TYPE) -> None:
        """Route natural-language messages through LangGraph + Gemini orchestration."""
        auth = await enforce_telegram_auth(update, self._auth_service)
        if not auth.authorized or auth.user is None or update.effective_message is None:
            return

        text = (update.effective_message.text or "").strip()
        if self._job_service is None or self._orchestrator is None:
            await update.effective_message.reply_text(
                "AI orchestrator is not initialized. Try /search <keywords> or /scrape <url>."
            )
            return

        logger.info("telegram_nl_routing", user_id=auth.user.id)
        _job, reply = await self._job_service.submit_natural_language_request(
            auth.user,
            text=text,
            orchestrator=self._orchestrator,
        )
        await update.effective_message.reply_text(reply[:4000])
