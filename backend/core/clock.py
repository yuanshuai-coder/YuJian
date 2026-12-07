import calendar
from datetime import UTC, date, datetime, timedelta, timezone


local_zone = timezone(timedelta(hours=8))


def today():
    return datetime.now(local_zone).date()


def add_months(day, months):
    year, month = divmod(day.year * 12 + day.month - 1 + months, 12)
    return date(year, month + 1, min(day.day, calendar.monthrange(year, month + 1)[1]))


def utc_naive(value):
    return value.astimezone(UTC).replace(tzinfo=None)
