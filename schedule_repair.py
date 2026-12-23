"""Conservative one-job relocation pass for the monthly scheduling heuristic.

Never evicts an existing appointment unless that appointment can be rebooked
inside its original constraints. A failed attempt restores the exact state.
"""
from week_restrictions import week_allowed, month_last_week


def _gap(area_a, area_b, travel, area_relation):
    relation = area_relation(area_a, area_b)
    return max(travel, 90 if relation == 2 else 45 if relation == 1 else 0)


def _starts(job, end_minutes=1020):
    if job.get("start_options") is not None:
        return job["start_options"]
    duration = job["duration"]
    start = job.get("open_from", 480)
    stop = min(end_minutes, job.get("open_until", end_minutes))
    return [job["pref"]] if job["pref"] is not None else range(start, stop + 1 - duration, 15)


def _fits(job, day, tech, begin, appointments, days_off, travel, limit,
          area_relation, lunch_possible, end_minutes=1020):
    finish = begin + job["duration"]
    if (not job["earliest"] <= day.day <= job["latest"]
            or not week_allowed(job, day)
            or day.weekday() not in job["permitted"]
            or tech not in job["techs"]
            or day.isoformat() in days_off.get(tech, set())
            or len(appointments) >= limit
            or begin < job.get("open_from", 480)
            or finish > min(end_minutes, job.get("open_until", end_minutes))
            or (job["pref"] is not None and begin != job["pref"])):
        return False
    for other in appointments:
        if other["job"]["name"] == job["name"]:
            return False
        gap = _gap(other["area"], job["area"], travel, area_relation)
        if not (finish + gap <= other["begin"] or begin >= other["finish"] + gap):
            return False
    return lunch_possible([(x["begin"], x["finish"]) for x in appointments]
                          + [(begin, finish)])


def _same_shop_on_day(occupied, day, name, exclude_job=None):
    """Whether any technician already visits this shop on ``day``.

    The main allocator forbids visiting one shop twice on the same day;
    rescue must apply the same rule across technicians, not only within
    the candidate technician's own appointments.
    """
    for (other_day, _tech), appointments in occupied.items():
        if other_day != day:
            continue
        for item in appointments:
            if item["job"] is exclude_job:
                continue
            if item["job"]["name"] == name:
                return True
    return False


def _new_slot(job, origin_day, dates, occupied, days_off, travel, limit,
              area_relation, lunch_possible, end_minutes=1020):
    for day in sorted(dates, key=lambda d: (abs((d - origin_day).days), d)):
        if (not job["earliest"] <= day.day <= job["latest"]
                or not week_allowed(job, day)
                or day.weekday() not in job["permitted"]
                or _same_shop_on_day(occupied, day, job["name"],
                                     exclude_job=job)):
            continue
        for tech in job["techs"]:
            if day.isoformat() in days_off.get(tech, set()):
                continue
            appointments = occupied[(day, tech)]
            if len(appointments) >= limit:
                continue
            for begin in _starts(job, end_minutes):
                if _fits(job, day, tech, begin, appointments, days_off, travel,
                         limit, area_relation, lunch_possible, end_minutes):
                    return day, tech, begin
    return None


def rescue_pending(unplaced, occupied, scheduled, dates, days_off, travel, limit,
                   area_relation, lunch_possible, max_moves_per_job=40, end_minutes=1020):
    """Try moving one existing job to make room for each unplaced job.

    Mutates occupied/scheduled only after a full feasible move is found.
    Returns jobs that still could not be placed.
    """
    remaining = []
    for job in sorted(unplaced, key=lambda j: (-j["visit"], j["pref"] is None,
                                                len(j["techs"]), len(j["permitted"]), j["order"])):
        # Relocation currently supports single-technician jobs only.
        # Never create an understaffed team visit during the rescue pass.
        if job.get("min_staff", 1) > 1:
            remaining.append(job)
            continue
        placed = False
        attempts = 0
        for day in dates:
            if placed or attempts >= max_moves_per_job:
                break
            if (not job["earliest"] <= day.day <= job["latest"]
                or not week_allowed(job, day)
                or day.weekday() not in job["permitted"]):
                continue
            for tech in job["techs"]:
                if placed or attempts >= max_moves_per_job:
                    break
                if day.isoformat() in days_off.get(tech, set()):
                    continue
                appointments = occupied[(day, tech)]
                for begin in _starts(job, end_minutes):
                    if attempts >= max_moves_per_job:
                        break
                    finish = begin + job["duration"]
                    if begin < job.get("open_from", 480) or finish > min(end_minutes, job.get("open_until", end_minutes)):
                        continue
                    blockers = [x for x in appointments if not
                                (finish + _gap(x["area"], job["area"], travel, area_relation) <= x["begin"]
                                 or begin >= x["finish"] + _gap(x["area"], job["area"], travel, area_relation))]
                    if len(blockers) != 1:
                        continue
                    blocker = blockers[0]
                    # A two-person visit occupies two technicians. Moving only
                    # one of them would leave an invalid, partially booked crew.
                    if blocker["job"].get("min_staff", 1) > 1:
                        continue
                    appointments.remove(blocker)
                    if _same_shop_on_day(occupied, day, job["name"]):
                        appointments.append(blocker)
                        continue
                    if not _fits(job, day, tech, begin, appointments, days_off, travel,
                                 limit, area_relation, lunch_possible, end_minutes):
                        appointments.append(blocker)
                        continue
                    attempts += 1
                    temporary = {"begin": begin, "finish": finish, "area": job["area"], "job": job}
                    appointments.append(temporary)
                    alternate = _new_slot(blocker["job"], day, dates, occupied, days_off,
                                          travel, limit, area_relation, lunch_possible, end_minutes)
                    if alternate is None:
                        appointments.remove(temporary)
                        appointments.append(blocker)
                        continue
                    new_day, new_tech, new_begin = alternate
                    moved_row = blocker["schedule_row"]
                    moved_row.update({"日期": new_day.isoformat(), "師傅": new_tech,
                                      "開始": f"{new_begin//60:02d}:{new_begin%60:02d}",
                                      "結束": f"{(new_begin + blocker['job']['duration'])//60:02d}:{(new_begin + blocker['job']['duration'])%60:02d}"})
                    blocker["begin"] = new_begin
                    blocker["finish"] = new_begin + blocker["job"]["duration"]
                    occupied[(new_day, new_tech)].append(blocker)
                    new_row = {"日期": day.isoformat(), "師傅": tech,
                               "開始": f"{begin//60:02d}:{begin%60:02d}",
                               "結束": f"{finish//60:02d}:{finish%60:02d}",
                               "區域": job["area"], "店家": job["name"], "第幾次": job["visit"]}
                    temporary["schedule_row"] = new_row
                    scheduled.append(new_row)
                    placed = True
                    break
                if placed:
                    break
        if not placed:
            remaining.append(job)
    return remaining


def pending_reason(job, dates, occupied, days_off, limit, end_minutes=1020):
    """Give a defensible primary reason, rather than claiming a generic conflict."""
    if job.get("min_staff", 1) > 1:
        return ("需要至少兩位師傅同時施工，現有時段無法安排",
                "請確認兩位師傅共同空檔；不可改成單人施工")
    if job["duration"] > 360:
        return "施工工時過長，無法保留30分鐘午休", "請確認預估工時是否正確"
    if job["pref"] is not None and (job["pref"] < 480 or job["pref"] + job["duration"] > end_minutes):
        end_label = f"{end_minutes//60:02d}:{end_minutes%60:02d}"
        return f"指定時間超出 08:00–{end_label}", "請確認是否能調整施工時段"
    allowed = [day for day in dates if job["earliest"] <= day.day <= job["latest"]
               and week_allowed(job, day) and day.weekday() in job["permitted"]]
    if not allowed:
        if job.get("weeks"):
            if dates and len(job["weeks"]) == 1:
                required_week = next(iter(job["weeks"]))
                available_weeks = month_last_week(dates[0])
                if required_week > available_weeks:
                    return (f"本月只有{available_weeks}週，沒有第{required_week}週",
                            "若客戶要求每月月底施工，請把備註改為「限定最後一週」；不會自動移到其他週")
            return ("備註限定週次與可施工星期／施工間隔衝突",
                    "請核對備註限定週次與可施工星期；無法安排時保留待排")
        return "指定星期與施工間隔不符", "請放寬可施工星期或施工間隔"
    active = [(day, tech) for day in allowed for tech in job["techs"]
              if day.isoformat() not in days_off.get(tech, set())]
    if not active:
        return "指定師傅在可施工日休假", "請調整師傅休假或允許其他師傅"
    if all(len(occupied[(day, tech)]) >= limit for day, tech in active):
        return "每日案件數已達上限", "請增加可施工日或重新分配工作量"
    return ("施工時段、交通緩衝或午休衝突",
            "已嘗試移動一筆既有案件；仍無合適位置，請檢查固定時間與交通緩衝")
