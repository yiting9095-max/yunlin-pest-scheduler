"""Permanent staffing rules for special customer sites.

Each schedule row represents one service visit. 協作師傅 reserves a second
technician for the *same* date and time; it is not a second service visit.
"""

def required_staff(name, explicit=None):
    """Return the minimum crew size for a customer, including legacy Excel rows."""
    name = str(name or "").strip()
    try:
        count = int(float(explicit))
    except (TypeError, ValueError, OverflowError):
        count = 1
    if name.startswith(("益壽", "松川精密")):
        count = max(count, 2)
    return max(1, count)


def team_members(record):
    """Read distinct primary and assisting technicians from a schedule record."""
    primary = str(record.get("師傅", "") or "").strip().upper()
    assistant = str(record.get("協作師傅", "") or "").strip().upper()
    members = [primary] if primary not in ("", "NAN", "NONE") else []
    if assistant not in ("", "NAN", "NONE") and assistant not in members:
        members.append(assistant)
    return members
