"""Overwrite protection for regenerated monthly schedules.

Regenerating a month must never silently replace a good saved schedule
with a much worse one (for example after a logic change or a wrong
parameter). The UI compares the new scheduled-visit count with the
currently saved one and requires an explicit confirmation when the new
result is materially worse.
"""
import math

# A drop larger than this is treated as "materially worse".
ABSOLUTE_DROP_LIMIT = 10
RELATIVE_DROP_LIMIT = 0.10


def overwrite_decision(existing_scheduled, new_scheduled):
    """Return (allowed, reason) for saving a regenerated schedule.

    ``allowed`` is False when a saved schedule exists and the new result
    schedules materially fewer visits: more than ABSOLUTE_DROP_LIMIT
    visits and more than RELATIVE_DROP_LIMIT of the existing count.
    First-time saves and comparable-or-better results are allowed.
    """
    existing = int(existing_scheduled or 0)
    new = int(new_scheduled or 0)
    if existing <= 0:
        return True, ""
    drop = existing - new
    threshold = max(ABSOLUTE_DROP_LIMIT,
                    math.ceil(existing * RELATIVE_DROP_LIMIT))
    if drop > threshold:
        return False, (
            f"新排班已排 {new} 趟，比目前已儲存的 {existing} 趟少 {drop} 趟，"
            "差距過大，未直接覆蓋。請確認排班設定與客戶資料；"
            "若確定要覆蓋，請按下方確認按鈕。")
    return True, ""
