"""Atomic fallback for twice-monthly customers limited to weeks 1 and 3.

After ordinary scheduling and the conservative rescue pass, a customer whose
original two-visit plan is still incomplete may move BOTH visits to weeks
2 and 4. If either replacement cannot be scheduled, restore the exact
previous bookings and keep the original pending visits.
"""
from week_restrictions import shifted_visit_week_limits


def shift_unplaced_pairs(jobs, remaining, occupied, scheduled, place_job, month):
    """Try 1/3 -> 2/4 only for incomplete two-visit pairs.

    The caller's place_job(job) uses the same slot, technician, leave, lunch,
    transport and daily-capacity checks as normal scheduling. It must append
    to scheduled and occupied only when a complete slot has been found.

    Returns (remaining_jobs, shifted_customer_names).
    """
    alternate = shifted_visit_week_limits({1, 3}, 2, month)
    if not alternate or not remaining:
        return remaining, []

    groups = {}
    for job in jobs:
        visit = job["visit"]
        if visit in (1, 2) and job.get("weeks") == ({1} if visit == 1 else {3}):
            groups.setdefault((job["order"], job["name"]), []).append(job)

    shifted = []
    for pair in groups.values():
        pair.sort(key=lambda job: job["visit"])
        if len(pair) != 2 or [job["visit"] for job in pair] != [1, 2]:
            continue
        pair_ids = {id(job) for job in pair}
        if not any(id(job) in pair_ids for job in remaining):
            continue

        # Save both the scheduled rows and every technician's appointments.
        # This also preserves any earlier successful rescue relocations.
        before_rows = scheduled[:]
        before_occupied = {key: appointments[:] for key, appointments in occupied.items()}
        original_weeks = [job["weeks"] for job in pair]

        def restore():
            scheduled[:] = before_rows
            for key, appointments in before_occupied.items():
                occupied[key][:] = appointments
            for job, weeks in zip(pair, original_weeks):
                job["weeks"] = weeks

        try:
            # Detach either original visit before testing the replacement
            # pair, so a week-1 booking does not block its week-2 move.
            removed_rows = {
                id(item["schedule_row"])
                for appointments in occupied.values()
                for item in appointments
                if id(item["job"]) in pair_ids
            }
            for appointments in occupied.values():
                appointments[:] = [
                    item for item in appointments if id(item["job"]) not in pair_ids
                ]
            scheduled[:] = [row for row in scheduled if id(row) not in removed_rows]

            for job, weeks in zip(pair, alternate):
                job["weeks"] = set(weeks)
            if not all(place_job(job) for job in pair):
                restore()
                continue
        except Exception:
            restore()
            raise

        remaining = [job for job in remaining if id(job) not in pair_ids]
        shifted.append(pair[0]["name"])

    return remaining, shifted



def fill_fifth_week(jobs, remaining, occupied, scheduled, place_job, month, dates):
    """Complete unrestricted pairs using week 5 without sacrificing bookings.

    First preserve visit 1 when possible; otherwise try an atomic pair
    replacement. Candidate dates retain all normal placement constraints.
    This pass only applies to the normal 1/3 or 2/4 preferred pairs.
    """
    from week_restrictions import fifth_week_pairs, week_of_month, FIFTH_WEEK_MIN_GAP

    plans = fifth_week_pairs(month, dates)
    if not plans or not remaining:
        return remaining, []
    groups = {}
    for job in jobs:
        if not job.get("explicit_weeks"):
            groups.setdefault((job["order"], job["name"]), []).append(job)
    completed = []
    for pair in groups.values():
        pair.sort(key=lambda j: j["visit"])
        if len(pair) != 2 or [j["visit"] for j in pair] != [1, 2]:
            continue
        first, second = pair
        if (first.get("weeks"), second.get("weeks")) not in (({1}, {3}), ({2}, {4})):
            continue
        ids = {id(j) for j in pair}
        pending_ids = {id(j) for j in remaining}
        if not ids & pending_ids:
            continue
        before_rows = scheduled[:]
        before_slots = {k: v[:] for k, v in occupied.items()}
        originals = [(j["weeks"], j["earliest"], j["latest"]) for j in pair]

        def restore():
            scheduled[:] = before_rows
            for k, slots in before_slots.items():
                occupied[k][:] = slots
            for j, (weeks, earliest, latest) in zip(pair, originals):
                j.update(weeks=weeks, earliest=earliest, latest=latest)

        def booked(job):
            return next((d for (d, _), slots in occupied.items()
                         if any(item["job"] is job for item in slots)), None)

        def detach_all():
            removed = {id(item["schedule_row"]) for slots in occupied.values()
                       for item in slots if id(item["job"]) in ids}
            for slots in occupied.values():
                slots[:] = [item for item in slots if id(item["job"]) not in ids]
            scheduled[:] = [r for r in scheduled if id(r) not in removed]

        def put_second(day):
            second["weeks"] = {5}
            second["earliest"] = max(originals[1][1], day.day + FIFTH_WEEK_MIN_GAP)
            return place_job(second)

        success = False
        try:
            first_day = booked(first)
            if first_day and id(second) in pending_ids and (week_of_month(first_day), 5) in plans:
                success = put_second(first_day)
                if not success:
                    restore()
            if not success:
                # Try the earlier dates one at a time, so a greedy choice
                # late in week 3 cannot hide a valid ten-day gap.
                for earlier, _ in plans:
                    for day in dates:
                        if week_of_month(day) != earlier:
                            continue
                        if not originals[0][1] <= day.day <= originals[0][2]:
                            continue
                        if not any(week_of_month(d) == 5 and
                                   (d-day).days >= FIFTH_WEEK_MIN_GAP for d in dates):
                            continue
                        restore()
                        detach_all()
                        first.update(weeks={earlier}, earliest=day.day, latest=day.day)
                        if place_job(first) and put_second(day):
                            success = True
                            first.update(earliest=originals[0][1], latest=originals[0][2])
                            break
                    if success:
                        break
            if not success:
                restore()
                continue
        except Exception:
            restore()
            raise
        remaining = [j for j in remaining if id(j) not in ids]
        completed.append(first["name"])
    return remaining, completed
