"""Parse explicit week-of-month limits from customer notes.

Weeks run Monday through Sunday. Week 1 starts on the first day of
the month and ends on the first Sunday; the final week ends on the last
day of the month. A month can have 4, 5, or 6 calendar weeks.

Only explicit restriction phrases or a note consisting solely of week
numbers count. '限定最後一週' adapts to the current month's calendar.
Casual mentions of past visits do not constrain scheduling.
"""
import calendar
import re
import unicodedata
from datetime import date, timedelta

_CHINESE = {"一": 1, "二": 2, "三": 3, "四": 4, "五": 5, "六": 6}
_NUMBER = r"(?:\d+|[一二三四五六])"
_ITEM = rf"(?:第\s*)?{_NUMBER}\s*週?"
_SEPARATOR = r"(?:[、,，/]|或|及|和|與|跟|~|～|-|至|到)"
_BODY = rf"{_ITEM}(?:\s*{_SEPARATOR}\s*{_ITEM})*"
_LIMIT = re.compile(
    rf"(?P<prefix>限定週次|限定週數|限制週次|限週次|限定|僅限|只限|只能|限制|指定|限)"
    rf"\s*(?:安排|排在|排於)?\s*(?:每月)?\s*[:：]?\s*(?P<body>{_BODY})"
)
_STANDALONE = re.compile(rf"\s*(?:每月)?\s*{_BODY}\s*")
_MONTHLY = re.compile(rf"(?:每個?月)\s*(?P<body>{_BODY})")

_LAST_WEEK = re.compile(r"(?:限定|僅限|只限|只能|限制|指定|限)\s*(?:每月)?\s*最後(?:一|1)週")
_LAST_WEEK_ONLY = re.compile(r"\s*(?:每月)?\s*最後(?:一|1)週\s*")
LAST_WEEK = 0  # Dynamic sentinel: last Monday–Sunday calendar week, 4th/5th/6th.

# Company-wide non-schedulable dates (holidays / closures). Keep this as the
# single source of truth: allocate(), region clustering and the week-pair
# decision must all agree on which dates actually exist for scheduling.
BLOCKED_DATES = {date(2027, 1, 1)} | {
    date(2027, 2, 4) + timedelta(days=i) for i in range(6)
}


def is_schedulable_day(day, blocked_dates=None):
    """Whether a date can be scheduled: Mon–Fri and not a blocked date."""
    blocked = BLOCKED_DATES if blocked_dates is None else blocked_dates
    return day.weekday() < 5 and day not in blocked


def month_schedulable_dates(month, blocked_dates=None):
    """All actually schedulable dates in the month containing ``month``."""
    last_day = calendar.monthrange(month.year, month.month)[1]
    return [
        day for day in (date(month.year, month.month, d)
                        for d in range(1, last_day + 1))
        if is_schedulable_day(day, blocked_dates)
    ]


def first_week_has_schedulable_day(month, schedulable_dates=None):
    """Whether week 1 contains at least one actually schedulable date.

    Unlike first_week_has_weekday(), holidays/closures are deducted: a
    month starting on a Friday that is itself a holiday (e.g. 2027-01-01)
    has no schedulable day in week 1 even though it contains a weekday.
    """
    dates = (month_schedulable_dates(month) if schedulable_dates is None
             else schedulable_dates)
    return any(week_of_month(day) == 1 for day in dates)


def default_twice_monthly_weeks(month, schedulable_dates=None):
    """System-default week pair for twice-monthly customers with no
    explicit week restriction.

    Normally weeks 1 and 3; when week 1 has no actually schedulable date
    the pair is decided up front as weeks 2 and 4 instead of relying on
    after-the-fact rescue. Explicit customer restrictions never use this.
    """
    if first_week_has_schedulable_day(month, schedulable_dates):
        return {1, 3}
    return {2, 4}
_TOKEN = re.compile(rf"(?:第\s*)?(?P<num>{_NUMBER})\s*週?")
_RANGE = {"~", "～", "-", "至", "到"}
_LIST = {"、", ",", "，", "/", "或", "及", "和", "與", "跟"}


def week_of_month(day):
    """Return 1–6 with Monday–Sunday weeks, week 1 containing month day 1."""
    first_weekday = calendar.monthrange(day.year, day.month)[0]  # Monday=0
    return (first_weekday + day.day - 1) // 7 + 1


def _decode(body):
    matches = list(_TOKEN.finditer(body))
    if not matches:
        return None, "請填「限定第2週」或「限定第1、3週」"
    result = set()
    previous = None
    for index, match in enumerate(matches):
        raw = match.group("num")
        number = int(raw) if raw.isdigit() else _CHINESE.get(raw, 0)
        if number not in range(1, 7):
            return None, "限定週次只能填第1至第6週"
        if index:
            separator = body[matches[index - 1].end():match.start()].strip()
            if separator in _RANGE:
                if number < previous:
                    return None, "限定週次範圍起訖順序錯誤"
                result.update(range(previous, number + 1))
            elif separator not in _LIST:
                return None, "限定週次格式無法辨識，請用「限定第1、3週」"
        result.add(number)
        previous = number
    if body[:matches[0].start()].strip() or body[matches[-1].end():].strip():
        return None, "限定週次格式無法辨識，請用「限定第1、3週」"
    return result, None


def parse_limited_weeks(note):
    """Return (allowed_weeks or None, error or None).

    None means no explicit week restriction. Invalid explicit limits
    produce an error so the scheduler can leave the visit pending.
    """
    raw = unicodedata.normalize("NFKC", str(note or "")).replace("周", "週")
    if not raw.strip() or raw.strip().lower() in ("nan", "none"):
        return None, None
    found = set()
    matched = False
    for match in _LIMIT.finditer(raw):
        prefix = match.group("prefix")
        body = match.group("body")
        if "週" not in body and not prefix.endswith(("週次", "週數")):
            continue
        matched = True
        tail = raw[match.end():].lstrip()
        # Do not silently discard a second shorthand week such as
        # "限定第一週w4"; the meaning must be confirmed by the customer.
        if re.match(r"(?i:w\s*[1-6])\b", tail):
            return None, "備註同時有 W 週次，請改寫成明確格式，例如「限定第1、4週」"
        if re.match(r"(?:以後|之後|以內|以前|之前|起(?!\w))", tail):
            return None, "「第幾週以後／以前」尚不支援，請改寫成明確週次，例如「限定第2～4週」"
        weeks, error = _decode(body)
        if error:
            return None, error
        found.update(weeks)
    if _LAST_WEEK.search(raw) or _LAST_WEEK_ONLY.fullmatch(raw.strip()):
        found.add(LAST_WEEK)
        matched = True
    # A separate line or comma-delimited clause consisting only of a week
    # list is an explicit instruction, even if the rest of the note describes
    # closures or service details. Do not treat historical W2/W4 mentions
    # ("之前固定W4") as calendar-week limits.
    for line in re.split(r"[\n;；]", raw):
        for clause in re.split(r"(?<![\d])[，,](?![\d])", line):
            part = clause.strip()
            if "週" in part and _STANDALONE.fullmatch(part):
                weeks, error = _decode(part.removeprefix("每月").strip())
                if error:
                    return None, error
                found.update(weeks)
                matched = True
    # "每個月第四週禮拜二施工" also specifies a recurring calendar week.
    for month_match in _MONTHLY.finditer(raw):
        weeks, error = _decode(month_match.group("body"))
        if error:
            return None, error
        found.update(weeks)
        matched = True
    if matched:
        return found, None
    # A note consisting *only* of a week list may omit the prefix.
    stripped = raw.strip()
    if _STANDALONE.fullmatch(stripped) and "週" in stripped:
        return _decode(stripped.removeprefix("每月").strip())
    # Explicit but malformed restrictions must not be silently ignored.
    if re.search(r"(?:限定週次|限定週數|限制週次|限週次)", raw):
        return None, "限定週次格式無法辨識，請用「限定第2週」或「限定第1、3週」"
    if re.search(r"(?:限定|僅限|只限|只能|限制|指定|限)\s*(?:每月)?\s*第?\s*\d+\s*週", raw):
        return None, "限定週次格式無法辨識，請用「限定第2週」或「限定第1、3週」"
    return None, None


def month_last_week(day):
    """Number of Monday–Sunday calendar weeks touched by this month."""
    first_weekday, last_day = calendar.monthrange(day.year, day.month)
    return (first_weekday + last_day - 1) // 7 + 1


def month_week_ranges(month):
    """Return (week_number, first_day, last_day) for each calendar week."""
    first_weekday, last_day = calendar.monthrange(month.year, month.month)
    return [
        (week, max(1, 1 + (week - 1) * 7 - first_weekday),
         min(last_day, week * 7 - first_weekday))
        for week in range(1, month_last_week(month) + 1)
    ]


def first_week_has_weekday(month):
    """Whether the first calendar week contains at least one Mon–Fri date.

    The first week begins on month day 1 and ends on its first Sunday.
    A Saturday or Sunday start means that week has no schedulable weekday.
    """
    return calendar.monthrange(month.year, month.month)[0] < 5


def visit_week_limits(weeks, count, month, explicit=False,
                      schedulable_dates=None):
    """Assign monthly visits to designated Monday–Sunday calendar weeks.

    For exactly two visits on the system-default weeks 1 and 3, shift BOTH
    visits one calendar week later (weeks 2 and 4) if week 1 has no
    actually schedulable date (weekends and holidays/closures deducted).
    Explicit customer restrictions (``explicit=True``) are never shifted
    automatically: if week 1 cannot be scheduled the visit stays pending
    for manual confirmation instead of silently moving to another week.
    When week 1 is schedulable, start with weeks 1 and 3; the caller may
    try shifted_visit_week_limits() if the original pair cannot fit.
    """
    if not weeks:
        return [None for _ in range(count)]
    resolved = {
        month_last_week(month) if week == LAST_WEEK else week
        for week in weeks
    }
    if (count == 2 and resolved == {1, 3} and not explicit
            and not first_week_has_schedulable_day(month, schedulable_dates)):
        return [{2}, {4}]
    if count > 1 and len(resolved) == count:
        return [{week} for week in sorted(resolved)]
    return [set(weeks) for _ in range(count)]


def shifted_visit_week_limits(weeks, count, month, explicit=False,
                              schedulable_dates=None):
    """Return the optional paired fallback for monthly week-1/week-3 visits.

    The normal plan is weeks 1 and 3. If it cannot be completed because of
    leave, customer weekday/time restrictions, capacity or conflicts, BOTH
    visits may instead use weeks 2 and 4. Never mix the two plans.

    This fallback only applies to the system-default preference. Explicit
    customer restrictions are never shifted automatically. When week 1 has
    no schedulable date, visit_week_limits() already chooses 2/4 for the
    default preference, so there is no second fallback to attempt.
    """
    if explicit:
        return None
    if (count == 2 and weeks == {1, 3}
            and first_week_has_schedulable_day(month, schedulable_dates)):
        return [{2}, {4}]
    return None


def week_matches(weeks, day):
    """Whether a date meets fixed week numbers or the dynamic last-week rule."""
    return (not weeks or week_of_month(day) in weeks
            or (LAST_WEEK in weeks and week_of_month(day) == month_last_week(day)))


def describe_weeks(weeks):
    """Human-readable restriction for validation messages."""
    return "、".join(["最後一週" if week == LAST_WEEK else f"第{week}週"
                     for week in sorted(weeks or set())])


def week_allowed(job, day):
    return week_matches(job.get("weeks"), day)


# Fifth-week rescue is a soft preference for unrestricted two-visit customers.
FIFTH_WEEK_MIN_GAP = 10


def fifth_week_pairs(month, schedulable_dates=None):
    """Return feasible earlier-week/5th-week pairs, in preference order."""
    dates = list(month_schedulable_dates(month) if schedulable_dates is None
                 else schedulable_dates)
    fifth = [d for d in dates if week_of_month(d) == 5]
    if not fifth:
        return []
    return [(w, 5) for w in (2, 3, 1)
            if any(week_of_month(d) == w and
                   (max(fifth) - d).days >= FIFTH_WEEK_MIN_GAP for d in dates)]
