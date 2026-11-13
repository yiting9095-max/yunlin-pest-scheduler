"""Cross-month customer status helpers.

Planned months read from free-form notes are DISPLAY ONLY, never proof of
completion and never automatically used to schedule a customer.
"""
import re
from datetime import date


CHINESE_NUMBERS = {"一": 1, "二": 2, "三": 3, "四": 4, "五": 5,
                   "六": 6, "七": 7, "八": 8, "九": 9, "十": 10}


def continuous_months(value):
    """Recognize '連續三個月' and '連續六個月' as a finite monthly series."""
    text = str(value or "").replace(" ", "").replace("　", "").replace("個", "")
    match = re.search(r"連續([一二三四五六七八九十]|\d{1,2})月", text)
    if not match:
        return 0
    token = match.group(1)
    return int(token) if token.isdigit() else CHINESE_NUMBERS.get(token, 0)


def month_distance(first, target):
    try:
        year, month = (int(x) for x in str(first).split("-")[:2])
        if not 1 <= month <= 12:
            return None
        return (target.year - year) * 12 + target.month - month
    except (ValueError, TypeError, AttributeError):
        return None


def add_months(year, month, delta):
    index = year * 12 + month - 1 + delta
    return f"{index // 12:04d}-{index % 12 + 1:02d}"


def explicit_roc_months(value, year):
    """Recognize a field containing only ROC year/month lines, e.g. 115/2,115/4."""
    raw = re.sub(r"\s*[\r\n]+\s*", "、", str(value or "").strip())
    raw = re.sub(r"[ \t]+", "", raw)
    if not re.fullmatch(r"\d{2,3}/\d{1,2}(?:[、,，]\d{2,3}/\d{1,2})*", raw):
        return None
    entries = [(int(y) + 1911, int(m)) for y, m in
               re.findall(r"(\d{2,3})/(\d{1,2})", raw)]
    if not entries or any(not 1 <= month <= 12 for _, month in entries):
        return None
    return {month for entry_year, month in entries if entry_year == year}


def annual_months_from_note(note):
    """Explicit recurring calendar months, e.g. 每年2月4月6月8月10月12月.

    Unlike historical ROC lists, this is a clear annual scheduling rule.
    Return None when the note does not explicitly specify recurring months.
    """
    raw = re.sub(r"\s+", "", str(note or ""))
    match = re.search(r"每年((?:\d{1,2}月[、,，]*){2,})", raw)
    if not match:
        return None
    months = [int(value) for value in re.findall(r"(\d{1,2})月", match.group(1))]
    if not months or any(not 1 <= value <= 12 for value in months):
        return None
    return set(months)


def planned_months_from_note(note):
    """Parse *only* standalone ROC month lists such as 115/9.12.116/3.6."""
    raw = re.sub(r"\s+", "", str(note or ""))
    if not re.fullmatch(r"\d{2,3}/\d{1,2}(?:[.,、]\d{1,2})*(?:[.,、]\d{2,3}/\d{1,2}(?:[.,、]\d{1,2})*)*", raw):
        return []
    year = None
    found = []
    for part in re.split(r"[.,、]", raw):
        if "/" in part:
            roc, month = part.split("/", 1)
            year = int(roc) + 1911
        else:
            month = part
        number = int(month)
        if year is None or not 1 <= number <= 12:
            return []
        item = f"{year:04d}-{number:02d}"
        if item not in found:
            found.append(item)
    return found


def cross_month_info(record, selected_month, cycle_months):
    """Status and suggested month display, without inventing completion dates."""
    details = record.get("details") or {}
    freq = details.get("施工頻率", "")
    last = record.get("last_completed")
    first = str(details.get("_首次排班月份", "")).strip()
    continuous = continuous_months(freq)
    cycle = cycle_months(freq)
    selected = selected_month.strftime("%Y-%m")
    note_months = planned_months_from_note(details.get("特殊限制／備註", ""))
    if continuous:
        distance = month_distance(first, selected_month)
        if first and distance is not None:
            year, mo = (int(x) for x in first.split("-")[:2])
            planned = "、".join(add_months(year, mo, i).replace("-", "/")
                               for i in range(continuous))
            status = ("本月應排" if 0 <= distance < continuous
                      else "連續施工已結束" if distance >= continuous
                      else "尚未開始")
        else:
            planned = "起始月份未設定"
            status = "待確認起始月份"
    elif cycle:
        roc_months = explicit_roc_months(details.get("可施工星期", ""), selected_month.year)
        annual_months = annual_months_from_note(details.get("特殊限制／備註", ""))
        if roc_months is not None:
            planned = "民國月份名單：" + "、".join(f"{m}月" for m in sorted(roc_months))
            status = "本月應排" if selected_month.month in roc_months else "尚未到期"
        elif annual_months:
            planned = "每年 " + "、".join(f"{m}月" for m in sorted(annual_months))
            status = "本月應排" if selected_month.month in annual_months else "尚未到期"
        elif last:
            try:
                last_day = date.fromisoformat(str(last)[:10])
                distance = (selected_month.year - last_day.year) * 12 + selected_month.month - last_day.month
                planned = add_months(last_day.year, last_day.month, cycle).replace("-", "/") + " 起（依完工週期）"
                status = ("本月應排" if distance >= cycle and distance % cycle == 0
                          else "尚未到期")
            except ValueError:
                planned, status = "上次完工日期無法辨識", "待確認完工日期"
        else:
            planned = ("、".join(x.replace("-", "/") for x in note_months) +
                       "（備註月份，待確認）") if note_months else "需確認上次完工／首排月份"
            status = ("備註顯示本月可能施工，待確認" if selected in note_months
                      else "首次排班月" if first == selected
                      else "待確認完工日期")
    else:
        planned, status = "頻率未辨識", "待確認施工頻率"
    return {"預計施工月份": planned, "本月狀態": status,
            "是否本月應排": status in ("本月應排", "首次排班月")}
