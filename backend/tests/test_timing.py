from datetime import date, datetime, time, timezone
from zoneinfo import ZoneInfo

from engine.timing import lead_days, lead_seconds, service_window

IST = ZoneInfo("Asia/Kolkata")
UTC = timezone.utc


def test_start_is_local_time_in_the_city_zone():
    start, end = service_window(date(2026, 12, 19), time(11, 0), None, "activity", "Asia/Bangkok")
    assert start.astimezone(UTC) == datetime(2026, 12, 19, 4, 0, tzinfo=UTC)
    assert end == start


def test_blank_time_is_midnight_local():
    start, _ = service_window(date(2026, 12, 19), None, None, "activity", "Asia/Bangkok")
    assert start.astimezone(UTC) == datetime(2026, 12, 18, 17, 0, tzinfo=UTC)


def test_visa_and_insurance_use_ist_whatever_the_city():
    for kind in ("visa", "insurance"):
        start, _ = service_window(date(2026, 12, 19), None, None, kind, "Europe/Paris")
        assert start == datetime(2026, 12, 19, 0, 0, tzinfo=IST)


def test_hotel_ends_at_checkout_date_midnight_local():
    start, end = service_window(date(2026, 12, 8), time(15, 0), 3, "hotel", "Asia/Singapore")
    assert end == datetime(2026, 12, 11, 0, 0, tzinfo=ZoneInfo("Asia/Singapore"))
    assert start < end


def test_summer_time_is_handled():  # labelled invented case: no DST date in the sample data
    paris = "Europe/Paris"
    summer, _ = service_window(date(2027, 3, 29), time(10, 0), None, "activity", paris)
    winter, _ = service_window(date(2027, 3, 27), time(9, 0), None, "activity", paris)
    assert summer.astimezone(UTC) == datetime(2027, 3, 29, 8, 0, tzinfo=UTC)  # CEST
    assert winter.astimezone(UTC) == datetime(2027, 3, 27, 8, 0, tzinfo=UTC)  # CET
    assert lead_seconds(summer, winter) == 48 * 3600


def test_lead_seconds_cr_9020_is_23_hours():
    start, _ = service_window(date(2026, 12, 19), time(11, 0), None, "activity", "Asia/Bangkok")
    requested = datetime(2026, 12, 18, 10, 30, tzinfo=IST)
    assert lead_seconds(start, requested) == 23 * 3600


def test_lead_days_counts_local_calendar_dates():
    tz = "Asia/Makassar"
    start, _ = service_window(date(2027, 1, 4), time(10, 0), None, "transfer", tz)
    day_before = datetime(2027, 1, 3, 23, 59, tzinfo=ZoneInfo(tz))
    same_day = datetime(2027, 1, 4, 0, 1, tzinfo=ZoneInfo(tz))
    assert lead_days(start, day_before, tz) == 1
    assert lead_days(start, same_day, tz) == 0
