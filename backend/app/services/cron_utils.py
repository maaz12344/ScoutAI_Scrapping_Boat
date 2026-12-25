"""Pure-stdlib 5-field cron expression validator and next-run calculator."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

CronValidationError = ValueError

_PRESETS: dict[str, str] = {
    "@hourly": "0 * * * *",
    "@daily": "0 9 * * *",
    "@weekly": "0 9 * * 1",
    "@monthly": "0 9 1 * *",
}


def _expand_field(expr: str, min_val: int, max_val: int) -> set[int]:
    values: set[int] = set()
    for part in expr.split(","):
        token = part.strip()
        if not token:
            raise ValueError(f"Empty cron segment in '{expr}'")
        if "/" in token:
            base, step_str = token.split("/", 1)
            step = int(step_str)
            if step <= 0:
                raise ValueError(f"Cron step must be > 0 in '{token}'")
        else:
            base, step = token, 1

        if base == "*":
            start, end = min_val, max_val
        elif "-" in base:
            s_str, e_str = base.split("-", 1)
            start, end = int(s_str), int(e_str)
        else:
            val = int(base)
            if not min_val <= val <= max_val:
                raise ValueError(f"Cron value {val} out of range [{min_val}, {max_val}]")
            if "/" in token:
                start, end = val, max_val
            else:
                values.add(val)
                continue

        if not (min_val <= start <= end <= max_val):
            raise ValueError(f"Cron range {start}-{end} out of bounds [{min_val}, {max_val}]")
        values.update(range(start, end + 1, step))

    if not values:
        raise ValueError(f"Cron field '{expr}' produced no valid values")
    return values


def parse_cron_expression(cron_expr: str) -> tuple[set[int], set[int], set[int], set[int], set[int]]:
    """Parse and validate a standard 5-field cron expression (min hour dom month dow)."""
    normalized = _PRESETS.get(cron_expr.strip().lower(), cron_expr.strip())
    fields = normalized.split()
    if len(fields) != 5:
        raise ValueError(
            "Cron expression must have 5 fields: '<minute> <hour> <day> <month> <weekday>' (e.g. '0 9 * * *')."
        )
    minutes = _expand_field(fields[0], 0, 59)
    hours = _expand_field(fields[1], 0, 23)
    days = _expand_field(fields[2], 1, 31)
    months = _expand_field(fields[3], 1, 12)
    weekdays = _expand_field(fields[4], 0, 6)
    return minutes, hours, days, months, weekdays


def compute_next_run(cron_expr: str, *, after: datetime | None = None) -> datetime:
    """Compute the next UTC occurrence matching cron_expr strictly after `after`."""
    minutes, hours, days, months, weekdays = parse_cron_expression(cron_expr)
    base = (after or datetime.now(timezone.utc)).astimezone(timezone.utc).replace(second=0, microsecond=0)
    candidate = base + timedelta(minutes=1)

    # Search up to 366 days ahead (1440 * 366 = 527,040 minutes, stepped smartly by day/hour)
    limit = base + timedelta(days=366)
    while candidate <= limit:
        if candidate.month not in months:
            next_month = (candidate.replace(day=1, hour=0, minute=0) + timedelta(days=32)).replace(day=1)
            candidate = next_month
            continue
        # Python weekday(): Monday=0..Sunday=6; cron Sunday=0..Saturday=6
        cron_dow = (candidate.weekday() + 1) % 7
        if candidate.day not in days or cron_dow not in weekdays:
            candidate = (candidate + timedelta(days=1)).replace(hour=0, minute=0)
            continue
        if candidate.hour not in hours:
            candidate = (candidate + timedelta(hours=1)).replace(minute=0)
            continue
        if candidate.minute in minutes:
            return candidate
        candidate += timedelta(minutes=1)

    raise ValueError(f"Could not find next occurrence within 1 year for '{cron_expr}'.")
