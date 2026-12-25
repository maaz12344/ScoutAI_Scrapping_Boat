"""Phase 7 structured reporting and export service (CSV, Excel XLSX, JSON)."""

from __future__ import annotations

import csv
from dataclasses import dataclass
from datetime import datetime, timezone
from io import BytesIO, StringIO
import json
from typing import TYPE_CHECKING, Any, Literal

if TYPE_CHECKING:
    from app.schemas.job import ScrapedResultRecord, ScrapingJobRecord

ExportFormat = Literal["csv", "xlsx", "json"]

_FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")


def neutralize_spreadsheet_formula(value: object) -> str:
    """Prevent spreadsheet formula injection on untrusted scraped text."""
    if value is None:
        return ""
    text = str(value)
    if text.startswith(_FORMULA_PREFIXES):
        return f"'{text}"
    return text


@dataclass(frozen=True)
class ExportArtifact:
    """Serialized report payload ready for HTTP download or Telegram document upload."""

    filename: str
    media_type: str
    content: bytes
    row_count: int
    format: ExportFormat


class ExportService:
    """Generates validated CSV, Excel (.xlsx), and JSON exports from user-owned job results."""

    _SUPPORTED_FORMATS: tuple[ExportFormat, ...] = ("csv", "xlsx", "json")

    def export_job(
        self,
        *,
        job: ScrapingJobRecord,
        results: list[ScrapedResultRecord],
        fmt: str,
    ) -> ExportArtifact:
        """Serialize job metadata, AI analysis, and collected records into the requested format."""
        normalized = fmt.strip().lower()
        if normalized not in self._SUPPORTED_FORMATS:
            raise ValueError(f"Unsupported export format '{fmt}'. Choose csv, xlsx, or json.")

        if normalized == "csv":
            return self._export_csv(job=job, results=results)
        if normalized == "xlsx":
            return self._export_xlsx(job=job, results=results)
        return self._export_json(job=job, results=results)

    def _export_csv(
        self,
        *,
        job: ScrapingJobRecord,
        results: list[ScrapedResultRecord],
    ) -> ExportArtifact:
        buffer = StringIO()
        fieldnames = [
            "id",
            "title",
            "url",
            "canonical_url",
            "source_name",
            "published_at",
            "collected_at",
            "raw_excerpt",
            "structured_data_json",
        ]
        writer = csv.DictWriter(buffer, fieldnames=fieldnames, lineterminator="\n")
        writer.writeheader()
        for item in results:
            writer.writerow(
                {
                    "id": item.id,
                    "title": neutralize_spreadsheet_formula(item.title),
                    "url": neutralize_spreadsheet_formula(item.url),
                    "canonical_url": neutralize_spreadsheet_formula(item.canonical_url),
                    "source_name": neutralize_spreadsheet_formula(item.source_name or "Source"),
                    "published_at": item.published_at.isoformat() if item.published_at else "",
                    "collected_at": item.collected_at.isoformat(),
                    "raw_excerpt": neutralize_spreadsheet_formula(item.raw_excerpt),
                    "structured_data_json": neutralize_spreadsheet_formula(
                        json.dumps(item.structured_data or {}, ensure_ascii=False, sort_keys=True)
                    ),
                }
            )
        return ExportArtifact(
            filename=f"scoutai_job_{job.id}.csv",
            media_type="text/csv; charset=utf-8",
            content=buffer.getvalue().encode("utf-8-sig"),
            row_count=len(results),
            format="csv",
        )

    def _export_xlsx(
        self,
        *,
        job: ScrapingJobRecord,
        results: list[ScrapedResultRecord],
    ) -> ExportArtifact:
        from openpyxl import Workbook
        from openpyxl.styles import Font, PatternFill

        wb = Workbook()
        ws = wb.active
        ws.title = "Results"
        ws.freeze_panes = "A2"

        headers = [
            "ID",
            "Title",
            "Source",
            "URL",
            "Published At (UTC)",
            "Collected At (UTC)",
            "Excerpt",
            "Structured Fields",
        ]
        ws.append(headers)
        header_fill = PatternFill(start_color="1E293B", end_color="1E293B", fill_type="solid")
        header_font = Font(bold=True, color="FFFFFF")
        for cell in ws[1]:
            cell.fill = header_fill
            cell.font = header_font

        for item in results:
            ws.append(
                [
                    item.id,
                    neutralize_spreadsheet_formula(item.title),
                    neutralize_spreadsheet_formula(item.source_name or "Source"),
                    neutralize_spreadsheet_formula(item.url),
                    item.published_at.isoformat() if item.published_at else "",
                    item.collected_at.isoformat(),
                    neutralize_spreadsheet_formula(item.raw_excerpt),
                    neutralize_spreadsheet_formula(
                        json.dumps(item.structured_data or {}, ensure_ascii=False, sort_keys=True)
                    ),
                ]
            )

        for col_cells in ws.columns:
            max_len = max(len(str(c.value or "")) for c in col_cells)
            col_letter = col_cells[0].column_letter
            ws.column_dimensions[col_letter].width = min(max(max_len + 3, 12), 55)

        summary_ws = wb.create_sheet(title="Summary")
        summary_ws.append(["Field", "Value"])
        for cell in summary_ws[1]:
            cell.fill = header_fill
            cell.font = header_font

        insights = job.ai_insights or {}
        is_ai = bool(insights.get("is_ai_generated", bool(job.ai_summary)))
        summary_rows: list[tuple[str, Any]] = [
            ("Job ID", job.id),
            ("Job Type", job.job_type.value),
            ("Status", job.status.value),
            ("Query / URL", neutralize_spreadsheet_formula(job.query_text or job.target_url or "")),
            ("Collected Records", len(results)),
            ("Duplicates Skipped", job.duplicates_skipped),
            ("Exported At (UTC)", datetime.now(timezone.utc).isoformat()),
            (
                "AI-Generated Executive Summary" if is_ai else "Collection Summary",
                neutralize_spreadsheet_formula(job.ai_summary or "No summary recorded."),
            ),
        ]
        for idx, bullet in enumerate(insights.get("key_takeaways") or [], start=1):
            summary_rows.append((f"Key Takeaway #{idx}", neutralize_spreadsheet_formula(bullet)))

        for row in summary_rows:
            summary_ws.append(list(row))

        summary_ws.column_dimensions["A"].width = 32
        summary_ws.column_dimensions["B"].width = 80

        out = BytesIO()
        wb.save(out)
        return ExportArtifact(
            filename=f"scoutai_job_{job.id}.xlsx",
            media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            content=out.getvalue(),
            row_count=len(results),
            format="xlsx",
        )

    def _export_json(
        self,
        *,
        job: ScrapingJobRecord,
        results: list[ScrapedResultRecord],
    ) -> ExportArtifact:
        insights = job.ai_insights or {}
        payload = {
            "exported_at": datetime.now(timezone.utc).isoformat(),
            "job": {
                "id": job.id,
                "job_type": job.job_type.value,
                "status": job.status.value,
                "query_text": job.query_text,
                "target_url": job.target_url,
                "total_found": job.total_found,
                "duplicates_skipped": job.duplicates_skipped,
                "created_at": job.created_at.isoformat(),
                "completed_at": job.completed_at.isoformat() if job.completed_at else None,
            },
            "ai_analysis": {
                "is_ai_generated": bool(insights.get("is_ai_generated", bool(job.ai_summary))),
                "executive_summary": job.ai_summary,
                "key_takeaways": insights.get("key_takeaways", []),
                "source_highlights": insights.get("source_highlights", []),
                "trend_notes": insights.get("trend_notes"),
            },
            "results": [
                {
                    "id": item.id,
                    "title": item.title,
                    "source_name": item.source_name,
                    "url": item.url,
                    "canonical_url": item.canonical_url,
                    "raw_excerpt": item.raw_excerpt,
                    "structured_data": item.structured_data,
                    "published_at": item.published_at.isoformat() if item.published_at else None,
                    "collected_at": item.collected_at.isoformat(),
                }
                for item in results
            ],
        }
        raw_bytes = json.dumps(payload, indent=2, ensure_ascii=False).encode("utf-8")
        return ExportArtifact(
            filename=f"scoutai_job_{job.id}.json",
            media_type="application/json; charset=utf-8",
            content=raw_bytes,
            row_count=len(results),
            format="json",
        )
