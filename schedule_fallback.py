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
