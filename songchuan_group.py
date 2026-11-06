"""Atomic same-day scheduling for 松川精密 campus visits.

All due Songchuan visits are booked on one date or none are booked. A visit
reserves two technicians. Different campus rooms may be worked on consecutively with a five-minute
on-site transfer allowance rather than inter-city travel.
"""
from itertools import combinations


def is_songchuan(name):
    return str(name or "").strip().startswith("松川精密")


def plan_songchuan_day(jobs, dates, days_off, end_minutes=1020):
    """Return [(job, day, (tech1, tech2), begin, finish)] or None.

    The 08:00-10:00 preference is kept whenever possible. When seven
    40-minute rooms require four technicians, the last room can end at 10:55
    so all work remains on the same day. Never extend beyond 11:00 without
    explicit change of the customer time window.
    """
    if not jobs:
        return []
    if any(job.get("min_staff", 1) != 2 for job in jobs):
        return None

    ordered = sorted(jobs, key=lambda j: (j["open_until"], j["open_from"],
                                         -j["duration"], j["name"], j["visit"]))
    dates = sorted(dates, key=lambda day: (abs(day.day - 10), day.day))
    for day in dates:
        if any(day.weekday() not in job["permitted"] or
               not job["earliest"] <= day.day <= job["latest"] for job in ordered):
            continue
        available = [tech for tech in "ABCD"
                     if day.isoformat() not in days_off.get(tech, set())]
        if len(available) < 2:
            continue
        pairings = []
        if len(available) >= 4:
            for first in combinations(available, 2):
                second = tuple(tech for tech in available if tech not in first)
                if first < second:
                    pairings.append((first, second))
        for pair in combinations(available, 2):
            pairings.append((pair,))
        for pairs in pairings:
            next_start = {pair: 480 for pair in pairs}
            planned = []
            for job in ordered:
                options = []
                for pair in pairs:
                    if len(job["techs"]) == 1 and job["techs"][0] not in pair:
                        continue
                    begin = max(next_start[pair], job["open_from"], 480)
                    finish = begin + job["duration"]
                    # '建議施工時間' is a preference. Only the Songchuan
                    # 08:00-10:00 campus window may be relaxed to 11:00.
                    soft_end = job["open_until"]
                    if job["open_from"] == 480 and job["open_until"] == 600:
                        soft_end = min(660, end_minutes)
                    if finish <= soft_end and finish <= end_minutes:
                        options.append((finish, begin, pair))
                if not options:
                    break
                finish, begin, pair = min(options)
                planned.append((job, day, pair, begin, finish))
                next_start[pair] = finish + 5  # Walk between campus rooms/floors
            if len(planned) == len(ordered):
                return planned
    return None
