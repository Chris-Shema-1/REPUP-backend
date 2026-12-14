from datetime import date, datetime, timedelta, timezone

from zoneinfo import ZoneInfo


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def to_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def week_bounds_utc(moment: datetime | None = None) -> tuple[datetime, datetime]:
    """Return [start, end) half-open interval for the competition week containing moment.

    Competition week is Monday 00:00 UTC through the following Monday 00:00 UTC.
    """
    now = to_utc(moment or utcnow())
    weekday = now.weekday()
    start = datetime(now.year, now.month, now.day, tzinfo=timezone.utc) - timedelta(days=weekday)
    end = start + timedelta(days=7)
    return start, end


def local_date_for(moment: datetime, tz_name: str) -> date:
    try:
        tz = ZoneInfo(tz_name)
    except Exception:
        tz = timezone.utc
    return to_utc(moment).astimezone(tz).date()
