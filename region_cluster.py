"""Conservative in-place region clustering for an already-saved schedule.

This does NOT re-run monthly allocation.  It only proposes moving (or
swapping) individual existing visits onto a technician-day that already
contains the same normalised area -- e.g. a lone Lunbei shop joins the day
that already has other Lunbei shops -- when every known customer
restriction still holds and the overall clustering score improves.

Hard rules preserved for every moved visit:
  * customer permitted weekdays / closure notes / fixed route weekday
  * customer start-time options, designated technician, week limits
  * team size (two-person jobs stay two-person), Songchuan never moves
  * leave, weekends, blocked dates, daily job limit, lunch break
  * travel buffer between consecutive jobs (same/nearby/cross-area)
  * a shop is never visited twice on one day, and visits that were at
    least a week apart stay at least a week apart
Each visit moves at most once, so the result is a small set of swaps on
top of the existing February (or any month) schedule, not a new schedule.
"""
from datetime import date, timedelta

from jan_template import jan_penalty
from customer_constraints import customer_start_options, effective_weekdays
from route_preferences import area_relation, fixed_route_weekday, normalized_area, route_pair_rank
from songchuan_group import is_songchuan
from team_rules import required_staff, team_members
from week_restrictions import BLOCKED_DATES, week_matches, week_of_month


def _minutes(value):
    try:
        h, m = map(int, str(value).strip().split(":"))
        return h * 60 + m
    except (ValueError, TypeError, AttributeError):
        return None


def _hhmm(minutes):
    return f"{minutes // 60:02d}:{minutes % 60:02d}"


def _day(row):
    try:
        return date.fromisoformat(str(row.get("日期", ""))[:10])
    except ValueError:
        return None


def _area(row):
    return normalized_area(row.get("區域", ""))


def _lunch_possible(intervals):
    cursor = 660
    for begin, finish in sorted(intervals):
        if finish <= 660 or begin >= 870:
            continue
        if max(660, begin) - cursor >= 30:
            return True
        cursor = max(cursor, min(finish, 870))
    return 870 - cursor >= 30


def _travel_buffer(left_area, right_area, travel):
    relation = area_relation(left_area, right_area)
    return max(travel, 90 if relation == 2 else 45 if relation == 1 else 0)


def _tech_day_score(day_rows):
    """Lower is better: fewer areas, fewer cross-area transitions."""
    if not day_rows:
        return 0.0
    ordered = sorted(day_rows, key=lambda r: _minutes(r["開始"]))
    areas = [_area(r) for r in ordered]
    score = 60.0 * max(0, len(set(areas)) - 1)
    for left, right in zip(areas, areas[1:]):
        rank = route_pair_rank(left, right)
        score += {0: 0, 1: 15, 2: 30}.get(rank, 80)
    # Lone far-area visits (one Chiayi shop on a Changhua day) are the
    # pattern users flag first; penalise them heavily so clustering
    # removes them whenever a same-area day can take the visit.
    from collections import Counter
    tally = Counter(a for a in areas if a)
    for area, n in tally.items():
        others = [a for a in tally if a != area]
        if n == 1 and others and all(
                route_pair_rank(area, other) >= 4 for other in others):
            score += 120.0
    for r in ordered:
        day = _day(r)
        if day:
            score += jan_penalty(r.get("店家", ""), day.weekday(), _minutes(r["開始"]))
    finish = max(_minutes(r["結束"]) for r in ordered)
    score += 0.5 * max(0, finish - 1020)          # overtime past 17:00
    work = sum(_minutes(r["結束"]) - _minutes(r["開始"]) for r in ordered)
    score += work * work / 20000.0                 # mild load balancing
    return score


class _State:
    def __init__(self, rows):
        self.rows = rows
        self.by_tech_day = {}
        self.area_days = {}
        for i, row in enumerate(rows):
            day = _day(row)
            if day is None:
                continue
            for tech in team_members(row):
                key = (day, tech)
                self.by_tech_day.setdefault(key, []).append(i)
                self.area_days.setdefault(_area(row), set()).add(key)

    def day_rows(self, key, replacements):
        result = []
        for i in self.by_tech_day.get(key, []):
            if i in replacements:
                continue
            result.append(self.rows[i])
        for i, row in replacements.items():
            if _day(row) == key[0] and key[1] in team_members(row):
                result.append(row)
        return result

    def local_score(self, replacements, keys, areas):
        """Score of only the tech-days / areas a replacement touches."""
        total = sum(_tech_day_score(self.day_rows(k, replacements)) for k in keys)
        for area in areas:
            if not area:
                continue
            days = set(self.area_days.get(area, set()))
            for key in keys:
                present = any(_area(r) == area for r in self.day_rows(key, replacements))
                if present:
                    days.add(key)
                else:
                    days.discard(key)
            total += 100.0 * len(days)   # dispersion of one area over days
        return total

    def delta(self, replacements):
        keys, areas = set(), set()
        for i, row in replacements.items():
            for source in (self.rows[i], row):
                areas.add(_area(source))
                for tech in team_members(source):
                    keys.add((_day(source), tech))
        return (self.local_score(replacements, keys, areas)
                - self.local_score({}, keys, areas))


def cluster_score(rows):
    state = _State(rows)
    total = sum(_tech_day_score([rows[i] for i in idxs])
                for idxs in state.by_tech_day.values())
    total += 100.0 * sum(len(days) for area, days in state.area_days.items() if area)
    return total


def _customer_rules(row, customers, end_minutes):
    name = str(row.get("店家", "")).strip()
    details = customers.get(name)
    if not details:
        return None
    duration = _minutes(row["結束"]) - _minutes(row["開始"])
    options, error = customer_start_options(
        details.get("建議施工時間", ""), details.get("特殊限制／備註", ""),
        duration, end_minutes)
    permitted = effective_weekdays(
        details.get("可施工星期", ""), details.get("特殊限制／備註", ""))
    fixed = fixed_route_weekday(name, row.get("區域", ""))
    if fixed is not None:
        permitted &= {fixed}
    designated = str(details.get("指定防治師", "")).strip().upper()
    return {
        "options": set(options) if not error else None,
        "permitted": permitted,
        "designated": designated if designated in "ABCDE" else "",
    }


def _can_place(state, idx, new_row, replacements, ctx):
    """Validate new_row for visit idx; replacements holds other moves."""
    row = state.rows[idx]
    day, begin, end = _day(new_row), _minutes(new_row["開始"]), _minutes(new_row["結束"])
    if day is None or begin is None or end is None or begin < 480 or end > ctx["end_minutes"]:
        return False
    if day.weekday() >= 5 or day in BLOCKED_DATES:
        return False
    team = team_members(new_row)
    if len(team) != len(team_members(row)) or len(team) < required_staff(row.get("店家", "")):
        return False
    rules = ctx["rules"].get(idx)
    if rules:
        if day.weekday() not in rules["permitted"]:
            return False
        if rules["options"] is not None and begin not in rules["options"]:
            return False
        if rules["options"] is None and begin != _minutes(row["開始"]):
            return False
        if (rules["designated"] and rules["designated"] in team_members(row)
                and rules["designated"] not in team):
            return False
    elif begin != _minutes(row["開始"]):
        return False   # unknown customer: keep the original start time
    limits = ctx["week_limits"]
    name = str(row.get("店家", "")).strip()
    try:
        visit = int(float(row.get("第幾次", 1)))
    except (ValueError, TypeError):
        visit = 1
    allowed = limits.get((name, visit), limits.get(name))
    if allowed and not week_matches(allowed, day):
        return False
    # Monthly-twice customers move as a pair: weeks (1, 3) or (2, 4).
    # Moving only one visit into the other plan (e.g. week 2 -> week 1
    # while visit 2 stays in week 4) must never be proposed, because
    # save-time validation rejects the whole clustering batch.
    plans = ctx.get("paired_week_limits", {}).get(name)
    if plans and visit in (1, 2):
        weeks = {visit: week_of_month(day)}
        for j, other in enumerate(state.rows):
            if j == idx or str(other.get("店家", "")).strip() != name:
                continue
            try:
                other_visit = int(float(other.get("第幾次", 1)))
            except (ValueError, TypeError):
                continue
            if other_visit in (1, 2) and other_visit not in weeks:
                other_day = _day(replacements.get(j, other))
                if other_day is not None:
                    weeks[other_visit] = week_of_month(other_day)
        if 1 in weeks and 2 in weeks and (weeks[1], weeks[2]) not in plans:
            return False
    original_day = _day(row)
    for j, other in enumerate(state.rows):
        if j == idx or str(other.get("店家", "")).strip() != name:
            continue
        other_day = _day(replacements.get(j, other))
        if other_day == day:
            return False
        if (plans and other_day and
                (week_of_month(day) == 5 or week_of_month(other_day) == 5)
                and abs((day - other_day).days) < 10):
            return False
        if (original_day and _day(other)
                and abs((original_day - _day(other)).days) >= 7
                and abs((day - other_day).days) < 7):
            return False
    for tech in team:
        if day.isoformat() in ctx["leave"].get(tech, set()):
            return False
        others = [r for r in state.day_rows((day, tech), replacements)
                  if r is not new_row]
        # day_rows already includes new_row via replacements; drop duplicates
        others = [r for r in others
                  if not (r.get("店家") == new_row.get("店家")
                          and r.get("第幾次") == new_row.get("第幾次")
                          and _minutes(r["開始"]) == begin)]
        if len(others) + 1 > ctx["max_jobs"]:
            return False
        intervals = [(_minutes(r["開始"]), _minutes(r["結束"])) for r in others]
        if not _lunch_possible(intervals + [(begin, end)]):
            return False
        for other in others:
            o_begin, o_end = _minutes(other["開始"]), _minutes(other["結束"])
            if end + _travel_buffer(_area(new_row), _area(other), ctx["travel"]) <= o_begin:
                continue
            if begin >= o_end + _travel_buffer(_area(other), _area(new_row), ctx["travel"]):
                continue
            return False
    return True


def _team_for(row, lead):
    team = team_members(row)
    if len(team) == 1:
        return [lead]
    assistant = next((t for t in team if t != lead), team[0])
    return [lead, assistant]


def _start_candidates(state, idx, day, lead, ctx):
    row = state.rows[idx]
    duration = _minutes(row["結束"]) - _minutes(row["開始"])
    rules = ctx["rules"].get(idx)
    options = sorted(rules["options"]) if rules and rules["options"] else [_minutes(row["開始"])]
    wanted = {_minutes(row["開始"]), 480, 780}
    for i in state.by_tech_day.get((day, lead), []):
        if i == idx:
            continue
        other = state.rows[i]
        buffer = _travel_buffer(_area(other), _area(row), ctx["travel"])
        wanted.add(_minutes(other["結束"]) + buffer)
        wanted.add(_minutes(other["開始"]) - duration - buffer)
    starts = set()
    for target in wanted:
        at_or_after = [o for o in options if o >= target]
        at_or_before = [o for o in options if o <= target]
        if at_or_after:
            starts.add(at_or_after[0])
        if at_or_before:
            starts.add(at_or_before[-1])
    return sorted(s for s in starts if s >= 480 and s + duration <= ctx["end_minutes"])


def _moved_row(row, day, lead, begin):
    duration = _minutes(row["結束"]) - _minutes(row["開始"])
    team = _team_for(row, lead)
    new = dict(row)
    new.update({
        "日期": day.isoformat(), "師傅": team[0],
        "協作師傅": team[1] if len(team) > 1 else "",
        "開始": _hhmm(begin), "結束": _hhmm(begin + duration),
    })
    return new


def _movable(row):
    if is_songchuan(str(row.get("店家", ""))):
        return False
    begin, end = _minutes(row.get("開始", "")), _minutes(row.get("結束", ""))
    return begin is not None and end is not None and begin >= 480 and end > begin \
        and _day(row) is not None and bool(_area(row)) and bool(team_members(row))


def _lone_far_target(rows, idxs, area, exclude):
    """True when `area` is a lone far minority on the target tech-day.

    Joining such a day only pads the count (e.g. a second Chiayi shop on
    a Changhua day that already has one stranded Chiayi shop); the day
    stays mixed, which is exactly the pattern users reject.
    """
    areas = [_area(rows[j]) for j in idxs if j != exclude]
    same = sum(1 for a in areas if a == area)
    others = {a for a in areas if a and a != area}
    return (same == 1 and bool(others)
            and all(route_pair_rank(area, other) >= 4 for other in others))


def propose_region_clustering(rows, customers=None, leave=None, travel=30,
                              max_jobs=10, end_minutes=1140, week_limits=None,
                              paired_week_limits=None, max_moves=60):
    """Return (new_rows, changes, score_before, score_after).

    rows/customers use the saved-schedule / customer-detail dict shapes.
    changes lists every moved visit with before/after date, tech and time.
    The input is not mutated and pending visits are untouched (they are
    simply not part of ``rows``).
    """
    rows = [dict(r) for r in rows]
    ctx = {
        "leave": leave or {}, "travel": travel, "max_jobs": max_jobs,
        "end_minutes": end_minutes, "week_limits": week_limits or {},
        "paired_week_limits": paired_week_limits or {},
        "rules": {i: _customer_rules(r, customers or {}, end_minutes)
                  for i, r in enumerate(rows)},
    }
    score_before = cluster_score(rows)
    moved, changes = set(), []

    def record(idx, before, after):
        changes.append({
            "店家": before.get("店家", ""), "區域": before.get("區域", ""),
            "第幾次": before.get("第幾次", ""),
            "原日期": before.get("日期", ""), "原師傅": before.get("師傅", ""),
            "原時間": f"{before.get('開始', '')}–{before.get('結束', '')}",
            "新日期": after.get("日期", ""), "新師傅": after.get("師傅", ""),
            "新時間": f"{after.get('開始', '')}–{after.get('結束', '')}",
        })
        moved.add(idx)

    for _pass in range(3):
        improved = False
        # Loneliest visits first: alone in their area that tech-day, while
        # the same area exists on other tech-days to join.
        state = _State(rows)
        order = []
        for i, row in enumerate(rows):
            if i in moved or not _movable(row):
                continue
            day, lead = _day(row), team_members(row)[0]
            same = sum(1 for j in state.by_tech_day.get((day, lead), [])
                       if _area(rows[j]) == _area(row))
            elsewhere = len(state.area_days.get(_area(row), set())) - 1
            if elsewhere > 0:
                order.append((same, -elsewhere, i))
        for _, _, idx in sorted(order):
            if len(moved) >= max_moves:
                break
            state = _State(rows)
            row, area = rows[idx], _area(rows[idx])
            origin = (_day(row), team_members(row)[0])
            best = None
            for (day, lead), idxs in state.by_tech_day.items():
                if (day, lead) == origin:
                    continue
                if day == origin[0] and lead in team_members(row):
                    continue
                if not any(_area(rows[j]) == area for j in idxs if j != idx) \
                        and jan_penalty(row.get("店家", ""), day.weekday(),
                                        _minutes(row["開始"])) >= 90:
                    continue
                if _lone_far_target(rows, idxs, area, idx):
                    continue
                for begin in _start_candidates(state, idx, day, lead, ctx):
                    candidate = _moved_row(row, day, lead, begin)
                    replacements = {idx: candidate}
                    if not _can_place(state, idx, candidate, replacements, ctx):
                        continue
                    delta = state.delta(replacements)
                    tie = (abs((day - origin[0]).days),
                           abs(begin - _minutes(row["開始"])))
                    if delta < -20 and (best is None or (delta, tie) < best[:2]):
                        best = (delta, tie, candidate)
            if best:
                before = dict(rows[idx])
                rows[idx] = best[2]
                record(idx, before, best[2])
                improved = True
        if len(moved) < max_moves:
            improved = _swap_pass(rows, ctx, moved, record, max_moves) or improved
        if not improved:
            break
    return rows, changes, score_before, cluster_score(rows)


def _swap_pass(rows, ctx, moved, record, max_moves):
    """Swap pairs that each join their own area on the other's day."""
    improved_any = False
    state = _State(rows)
    candidates = [i for i, r in enumerate(rows) if i not in moved and _movable(r)]
    for pos, a in enumerate(candidates):
        if a in moved or len(moved) + 2 > max_moves:
            continue
        for b in candidates[pos + 1:]:
            if b in moved:
                continue
            row_a, row_b = rows[a], rows[b]
            if _area(row_a) == _area(row_b):
                continue
            day_a, lead_a = _day(row_a), team_members(row_a)[0]
            day_b, lead_b = _day(row_b), team_members(row_b)[0]
            if (day_a, lead_a) == (day_b, lead_b):
                continue
            areas_a = {_area(rows[j]) for j in state.by_tech_day.get((day_a, lead_a), []) if j != a}
            areas_b = {_area(rows[j]) for j in state.by_tech_day.get((day_b, lead_b), []) if j != b}
            if _area(row_a) not in areas_b or _area(row_b) not in areas_a:
                continue
            if (_lone_far_target(rows, state.by_tech_day.get((day_b, lead_b), []),
                                 _area(row_a), a)
                    or _lone_far_target(rows, state.by_tech_day.get((day_a, lead_a), []),
                                        _area(row_b), b)):
                continue
            best = None
            for begin_a in {_minutes(row_a["開始"]), _minutes(row_b["開始"])}:
                for begin_b in {_minutes(row_b["開始"]), _minutes(row_a["開始"])}:
                    new_a = _moved_row(row_a, day_b, lead_b, begin_a)
                    new_b = _moved_row(row_b, day_a, lead_a, begin_b)
                    replacements = {a: new_a, b: new_b}
                    if not (_can_place(state, a, new_a, replacements, ctx)
                            and _can_place(state, b, new_b, replacements, ctx)):
                        continue
                    delta = state.delta(replacements)
                    if delta < -20 and (best is None or delta < best[0]):
                        best = (delta, new_a, new_b)
            if best:
                before_a, before_b = dict(rows[a]), dict(rows[b])
                rows[a], rows[b] = best[1], best[2]
                record(a, before_a, best[1])
                record(b, before_b, best[2])
                improved_any = True
                state = _State(rows)
                break
    return improved_any

