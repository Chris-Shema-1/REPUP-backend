from datetime import datetime, timezone

from app.core.time import local_date_for, week_bounds_utc


def test_week_bounds_monday_start():
    # 2026-12-15 is a Tuesday
    tue = datetime(2026, 12, 15, 10, 30, tzinfo=timezone.utc)
    start, end = week_bounds_utc(tue)
    assert start == datetime(2026, 12, 14, 0, 0, tzinfo=timezone.utc)
    assert end == datetime(2026, 12, 21, 0, 0, tzinfo=timezone.utc)
    assert (end - start).days == 7


def test_week_bounds_on_sunday():
    sun = datetime(2026, 12, 20, 23, 59, tzinfo=timezone.utc)
    start, end = week_bounds_utc(sun)
    assert start == datetime(2026, 12, 14, 0, 0, tzinfo=timezone.utc)
    assert end == datetime(2026, 12, 21, 0, 0, tzinfo=timezone.utc)


def test_week_bounds_on_monday():
    mon = datetime(2026, 12, 14, 0, 0, tzinfo=timezone.utc)
    start, end = week_bounds_utc(mon)
    assert start == mon


def test_local_date_for_timezone_conversion():
    # 23:00 UTC on 2026-12-15 is 01:00 next day in Africa/Kigali (UTC+2)
    moment = datetime(2026, 12, 15, 23, 0, tzinfo=timezone.utc)
    local = local_date_for(moment, "Africa/Kigali")
    assert local.isoformat() == "2026-12-16"
