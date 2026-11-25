"""Company-wide excluded dates for the scheduling system.

Only confirmed holidays are configured. Other Taiwanese holidays, such as
Lunar New Year, are not assumed to follow a fixed Gregorian date.
"""


def holiday_name(day):
    """Return the holiday name for a date, or None."""
    if day.month == 1 and day.day == 1:
        return "元旦"
    return None


def is_nonworking_day(day):
    """Exclude weekends and configured public holidays."""
    return day.weekday() >= 5 or holiday_name(day) is not None
