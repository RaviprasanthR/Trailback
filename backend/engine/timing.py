"""Service start/end and lead time (design doc A5.3, A5.4)."""
from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo

IST = "Asia/Kolkata"
IST_TYPES = {"visa", "insurance"}  # timed in IST, not the destination city


def service_window(service_date: date, service_time: time | None, nights: int | None,
                   item_type: str, timezone: str) -> tuple[datetime, datetime]:
    """(starts_at, ends_at), timezone-aware. Blank time = 00:00 local; hotels end at checkout 00:00."""
    zone = ZoneInfo(IST if item_type in IST_TYPES else timezone)
    starts_at = datetime.combine(service_date, service_time or time(0), zone)
    if item_type == "hotel" and nights:
        return starts_at, datetime.combine(service_date + timedelta(days=nights), time(0), zone)
    return starts_at, starts_at


def lead_seconds(starts_at: datetime, requested_at: datetime) -> int:
    """Real elapsed seconds from the request to the service start (negative once started)."""
    # via UTC: subtracting two datetimes that share a tzinfo ignores a DST change between them
    return int((starts_at.astimezone(UTC) - requested_at.astimezone(UTC)).total_seconds())


def lead_days(starts_at: datetime, requested_at: datetime, timezone: str) -> int:
    """Whole local calendar days between the request's date and the service date."""
    zone = starts_at.tzinfo if starts_at.tzinfo else ZoneInfo(timezone)
    return (starts_at.astimezone(zone).date() - requested_at.astimezone(zone).date()).days
