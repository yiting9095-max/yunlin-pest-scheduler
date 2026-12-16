"""Atomic same-day scheduling for 松川精密 campus visits.

All due Songchuan sites are handled by exactly ONE pair of technicians on the
same date. The pair works through the rooms sequentially, with five minutes
between rooms and at least 30 minutes for lunch.

The recorded 08:00-10:00 campus window is treated as a customer preference,
not confirmed access after 10:00. Tentative extensions up to 14:00 must be
clearly flagged for customer confirmation by the caller.
"""
from itertools import combinations
from week_restrictions import week_allowed


def is_songchuan(name):
    return str(name or "").strip().startswith("松川精密")


def _lunch_possible(intervals):
    """A continuous 30-minute break must exist between 11:00 and 14:30."""
    cursor = 660
    for begin, finish in sorted(intervals):
        if finish <= 660 or begin >= 870:
            continue
        if max(660, begin) - cursor >= 30:
            return True
        cursor = max(cursor, min(finish, 870))
    return 870 - cursor >= 30


def plan_songchuan_day(jobs, dates, days_off, end_minutes=1020, max_jobs=10, active_techs="ABCD"):
    """Return [(job, day, (tech1, tech2), begin, finish)] or None.

    Never allocate more than two distinct technicians across the entire group.
    If all sites cannot be placed together, return None rather than split the
    crew or the day. Only 08:00-10:00 *Songchuan* preferences may be tentatively
    extended to 14:00; the UI must warn that customer approval is still needed.
    """
    if not jobs:
        return []
    if len(jobs) > max_jobs or any(job.get("min_staff", 1) != 2 for job in jobs):
        return None

    ordered = sorted(jobs, key=lambda j: (j["open_until"], j["open_from"],
                                         -j["duration"], j["name"], j["visit"]))
    dates = sorted(dates, key=lambda day: (abs(day.day - 10), day.day))
    for day in dates:
        if any(day.weekday() not in job["permitted"] or
               not job["earliest"] <= day.day <= job["latest"] or
               not week_allowed(job, day) for job in ordered):
            continue
        available = [tech for tech in active_techs
                     if day.isoformat() not in days_off.get(tech, set())]
        # Prefer the established A+C campus crew when both are available.
        for pair in sorted(combinations(available, 2),
                           key=lambda members: (members != ("A", "C"), members)):
            if any(len(job["techs"]) == 1 and job["techs"][0] not in pair
                   for job in ordered):
                continue
            next_start = 480
            planned = []
            lunch_reserved = False
            for job in ordered:
                begin = max(next_start, job["open_from"], 480)
                if begin >= 660 and not lunch_reserved:
                    # Reserve a real 30-minute lunch, not just 5-minute room gaps.
                    previous_finish = planned[-1][4] if planned else 660
                    begin = max(begin, max(660, previous_finish) + 30)
                    lunch_reserved = True
                finish = begin + job["duration"]
                soft_end = job["open_until"]
                if job["open_from"] == 480 and job["open_until"] == 600:
                    soft_end = min(840, end_minutes)  # 14:00, tentative only
                if finish > min(soft_end, end_minutes):
                    break
                planned.append((job, day, pair, begin, finish))
                next_start = finish + 5
            if len(planned) == len(ordered) and _lunch_possible(
                    [(begin, finish) for _, _, _, begin, finish in planned]):
                return planned
    return None
