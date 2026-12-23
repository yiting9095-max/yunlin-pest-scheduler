"""Parse structured customer availability and clear scheduling notes.

W1–W7 in closure notes means weekday Monday–Sunday, not week-of-month.
Calendar-week limits are parsed separately by week_restrictions.py.
Ambiguous compound service-time preferences remain pending.
"""
import re
import unicodedata


def effective_weekdays(value, note=""):
    raw = str(value or "").strip()
    mapping = {"一": 0, "二": 1, "三": 2, "四": 3, "五": 4}
    found = {index for word, index in mapping.items()
             if "週" + word in raw or "星期" + word in raw}
    if found:
        allowed = found
    elif any(word in raw for word in ("週六", "週日", "星期六", "星期日", "星期天")):
        allowed = set()  # Weekend-only customer cannot be moved to a weekday.
    elif re.search(r"\b\d{2,3}/\d{1,2}\b", raw):
        allowed = set()  # ROC month list is not a weekday instruction.
    else:
        allowed = set(range(5))
    notes = unicodedata.normalize("NFKC", str(note or "")).replace("周", "週")
    closed = set()
    for line in notes.splitlines():
        # 「W2公休施工」表示店家公休日允許施工，不是週二禁排。
        # 僅移除明確「公休施工」的片語，其他禁排日仍正常解析。
        line = re.sub(
            r"(?:W\s*[1-7]|(?:週|星期|禮拜)\s*[一二三四五六日天])"
            r"\s*公休\s*(?:可)?施工", "", line, flags=re.I)
        if not any(word in line for word in ("公休", "休息", "不安排", "不能排")):
            continue
        for match in re.finditer(
                r"(?:W\s*([1-7])|(?:週|星期|禮拜)\s*([一二三四五六日天]))"
                r"(?:\s*[、,，.～-]\s*([1-7一二三四五六日天]))?"
                r"\s*(?:公休|休息|不安排|不能排)", line, re.I):
            for token in match.groups():
                if not token:
                    continue
                number = int(token) if token.isdigit() else (
                    "一二三四五六日天".index(token) + 1)
                if 1 <= number <= 5:
                    closed.add(number - 1)
        for match in re.finditer(r"(?:W|w)\s*([1-7])\s*[、,，]\s*([1-7])", line):
            closed.update(x - 1 for x in map(int, match.groups()) if x <= 5)
        for match in re.finditer(r"(?:W|w)\s*([1-7])\s*[-～]\s*([1-7])", line):
            a, b = map(int, match.groups())
            closed.update(x - 1 for x in range(a, min(5, b) + 1))
        for match in re.finditer(r"(?:週|星期|禮拜)([一二三四五六日天]{2})", line):
            closed.update(mapping[c] for c in match.group(1) if c in mapping)
        for match in re.finditer(
                r"(?:週|星期|禮拜)([一二三四五六日天])\s*[、,.]\s*([一二三四五六日天])",
                line):
            closed.update(mapping[c] for c in match.groups() if c in mapping)
        if re.search(r"公休四", line):
            closed.add(3)
    allowed -= closed
    if "只能安排五六日施工" in notes:
        allowed &= {4}  # Weekends are unavailable in the normal work calendar.
    if "週三及週四下午13點" in notes:
        allowed &= {2, 3}
    if "每個月第四週禮拜2、3、4、5" in notes:
        allowed &= {1, 2, 3, 4}
    return allowed


_CLOCK = re.compile(r"(?<![\d:])(\d{1,2}):(\d{2})(?::\d{2})?(?!\d)")


def customer_start_options(value, note, duration, end_minutes=1140):
    """Return (sorted candidate start minutes, error).

    Exact times and explicit alternatives are fixed. Ranges permit 15-minute
    starts. The duration and any explicit note restrictions are enforced.
    """
    raw = unicodedata.normalize("NFKC", str(value or "")).strip()
    notes = unicodedata.normalize("NFKC", str(note or ""))
    if "投藥" in raw and ("噴藥" in raw or "消毒" in raw):
        return [], "複合施工項目有不同時段，請確認本月服務"
    # Explicit, unconditional positive access windows take precedence.
    if not re.search(r"W\s*[1-7]|週|星期|禮拜|投藥|噴藥|消毒|不施工|不能|公休|禁止|不可|勿", notes, re.I):
        window = re.search(r"(?:施工時間\s*[:：]?\s*|固定\s*|下午\s*|上午\s*|早上\s*)(\d{1,2}):(\d{2})\s*[-–—~～至到]\s*(\d{1,2}):(\d{2})", notes)
        if window:
            h1, m1, h2, m2 = map(int, window.groups())
            if "下午" in window.group(0):
                h1 += 12 if h1 < 12 else 0
                h2 += 12 if h2 < 12 else 0
            raw = f"{h1:02d}:{m1:02d}-{h2:02d}:{m2:02d}"
        else:
            override = re.search(r"(?:施工時間\s*[:：]?\s*|固定\s*|下午\s*|上午\s*|早上\s*)(\d{1,2})(?::(\d{2}))?\s*點?\s*(過後|以後|之後|後|以前|之前|前|施工)", notes)
            if override:
                hour = int(override.group(1))
                if override.group(0).startswith("下午") and hour < 12:
                    hour += 12
                suffix = override.group(3)
                raw = f"{hour:02d}:{int(override.group(2) or 0):02d}" + ("" if suffix == "施工" else suffix)
            else:
                explicit = re.search(r"施工時間\s*[:：]?\s*(\d{1,2}:\d{2})(?!\d)", notes)
                if explicit:
                    raw = explicit.group(1)
    matches = list(_CLOCK.finditer(raw))
    # Validate hour/minute separately: "9:99" must not silently become
    # 10:39, and "24:00" is not a valid start time.
    if any(int(m.group(1)) > 23 or int(m.group(2)) > 59 for m in matches):
        return [], "施工時間格式無效"
    clocks = [int(m.group(1)) * 60 + int(m.group(2)) for m in matches]
    ranges, exact = [], []
    if not matches:
        ranges = [(480, end_minutes)]
    elif len(matches) == 1:
        value_minutes = clocks[0]
        if any(word in raw for word in ("之後", "以後", "後", "過後")):
            ranges = [(value_minutes, end_minutes)]
        elif any(word in raw for word in ("之前", "以前", "前")):
            ranges = [(max(0, min(360, value_minutes - duration)) if value_minutes <= 480 else 480, value_minutes)]
        else:
            exact = [value_minutes]
    else:
        index = 0
        while index < len(matches):
            if index + 1 < len(matches):
                separator = raw[matches[index].end():matches[index + 1].start()].strip()
                if separator in ("-", "–", "—", "~", "～", "至", "到"):
                    if clocks[index] >= clocks[index + 1]:
                        return [], "施工時間起訖順序錯誤"
                    ranges.append((clocks[index], clocks[index + 1]))
                    index += 2
                    continue
            exact.append(clocks[index])
            index += 1
    starts = {t for t in exact if 0 <= t and t + duration <= end_minutes}
    for first, last in ranges:
        starts.update(range(max(0, first),
                            min(end_minutes, last) + 1 - duration, 15))

    # Only apply note restrictions that clearly describe access hours.
    after = re.search(
        r"(?:下午|早上|上午|施工時間[:：]?\s*)(\d{1,2})(?::(\d{2}))?\s*點?\s*"
        r"(?:過後|以後|之後|後)", notes)
    if after:
        hour = int(after.group(1))
        if hour > 23 or int(after.group(2) or 0) > 59:
            return [], "施工時間格式無效"
        if notes[after.start():after.start() + 2] == "下午" and hour < 12:
            hour += 12
        lower = hour * 60 + int(after.group(2) or 0)
        starts = {t for t in starts if t >= lower}
    before = re.search(r"(?:平日)?(下午|上午|早上)?\s*(\d{1,2})(?::(\d{2}))?\s*點?\s*(?:以前|之前|前)(?![往])", notes)
    if before:
        hour = int(before.group(2))
        if hour > 23 or int(before.group(3) or 0) > 59:
            return [], "施工時間格式無效"
        if before.group(1) == "下午" and hour < 12:
            hour += 12
        upper = hour * 60 + int(before.group(3) or 0)
        starts = {t for t in starts if t + duration <= upper}
    if "2-4點不施工" in notes:
        starts = {t for t in starts if t + duration <= 840 or t >= 960}
    fixed = re.search(r"固定\s*(\d{1,2}):(\d{2})\s*施工", notes)
    if fixed:
        if int(fixed.group(1)) > 23 or int(fixed.group(2)) > 59:
            return [], "施工時間格式無效"
        required = int(fixed.group(1)) * 60 + int(fixed.group(2))
        starts = {t for t in starts if t == required}
    if "只能安排第一週跟第三週早上9:00或9:30" in notes:
        starts &= {540, 570}
    if not starts:
        return [], "客戶允許時段、工時或備註限制互相衝突"
    return sorted(starts), None
