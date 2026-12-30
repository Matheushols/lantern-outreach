from datetime import date, timedelta

from django.db import models


class Period(models.TextChoices):
    THIS_MONTH = "this_month", "This month"
    LAST_MONTH = "last_month", "Last month"
    THIS_QUARTER = "this_quarter", "This quarter"
    LAST_QUARTER = "last_quarter", "Last quarter"
    THIS_YEAR = "this_year", "This year"
    CUSTOM = "custom", "Between two dates"


def days_of(period: Period, today: date) -> tuple[date, date]:
    """First and last day of a period that is relative to today."""
    month = today.replace(day=1)
    quarter = date(today.year, 3 * ((today.month - 1) // 3) + 1, 1)
    match period:
        case Period.THIS_MONTH:
            return month, _end(month, 1)
        case Period.LAST_MONTH:
            before = month - timedelta(days=1)
            return before.replace(day=1), before
        case Period.THIS_QUARTER:
            return quarter, _end(quarter, 3)
        case Period.LAST_QUARTER:
            before = quarter - timedelta(days=1)
            return date(before.year, before.month - 2, 1), before
        case Period.THIS_YEAR:
            return date(today.year, 1, 1), date(today.year, 12, 31)
    raise ValueError(period)


def _end(first: date, months: int) -> date:
    """Last day of a number of months that starts on this day."""
    index = first.year * 12 + first.month - 1 + months
    return date(index // 12, index % 12 + 1, 1) - timedelta(days=1)
