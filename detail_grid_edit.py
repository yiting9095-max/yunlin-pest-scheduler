"""Prepare edits to the monthly detail grid without writing to storage."""
from collections import defaultdict
from datetime import date, time

import pandas as pd

from customer_constraints import customer_start_options, effective_weekdays
from route_preferences import fixed_route_weekday
from team_rules import required_staff
from quick_visit_edit import normalize_change


EDITABLE = ("店家", "日期", "開始", "結束", "師傅", "協作師傅")


def _text(value):
    return "" if pd.isna(value) else str(value).strip()


def _visit(value):
    try:
        n = float(value)
        return int(n) if n.is_integer() and n > 0 else 0
    except (ValueError, TypeError, OverflowError):
        return 0


def _identity(row):
    return (_text(row.get("店家")), _visit(row.get("第幾次")))


def _slot(row):
    helper = _text(row.get("協作師傅"))
    crew = _text(row.get("師傅")) + ("＋" + helper if helper else "")
    return f"{_text(row.get('店家'))}｜{row['日期']} {row['開始']}–{row['結束']}｜{crew}"


def prepare_detail_changes(scheduled, pending, original, edited, customers, month, end_minutes, frequency):
    if len(original) != len(edited):
        raise ValueError("班表明細已變更，請重新整理後再試。")
    candidate = scheduled.copy()
    queue = pending.to_dict("records")
    changes, targets, released = [], [], set()

    for idx, row in zip(original.index, edited.to_dict("records")):
        old = scheduled.loc[idx]
        cancel = row.get("移至待排") is True
        row = {key: _text(row.get(key)) for key in EDITABLE}
        if not cancel and all(row[key] == _text(old.get(key)) for key in EDITABLE):
            continue
        swap = row["店家"] != _text(old.get("店家"))
        if cancel and swap:
            raise ValueError("同一列請選擇改店家或移至待排，不要同時使用。")
        if cancel or swap:
            released.add(idx)
            name, number = _identity(old)
            if not any(_identity(p) == (name, number) for p in queue):
                queue.append({"店家": name, "第幾次": number or None,
                              "原因": "人工替換原排程" if swap else "人工取消原排程",
                              "建議處理": "請重新安排施工日期"})
        if cancel:
            changes.append({"修改前": _slot(old), "修改後": "移至待排"})
            continue
        try:
            row["日期"] = date.fromisoformat(row["日期"])
            row["本趟備註"] = ""
            normalized = normalize_change(row, month)
        except ValueError as exc:
            raise ValueError(f"{row['店家'] or '未選店家'}：{exc}") from exc
        targets.append((idx, old, row["店家"], normalized, swap))

    occupied = defaultdict(set)
    for idx, row in candidate.iterrows():
        if idx not in released:
            name, number = _identity(row)
            occupied[name].add(number)

    for idx, old, name, new, swap in targets:
        for key in ("日期", "開始", "結束", "師傅", "協作師傅"):
            candidate.at[idx, key] = new[key]
        if swap:
            if name not in customers:
                raise ValueError(f"{name or '這家店'}未在正式客戶名單中，請先建立客戶資料。")
            details = customers[name]
            usable = sorted({v for entry in queue for n, v in [_identity(entry)]
                             if n == name and v and v not in occupied[name]})
            max_visits = frequency(details.get("施工頻率", "")) or 0
            available = usable or [n for n in range(1, max_visits + 1) if n not in occupied[name]]
            if not available:
                raise ValueError(f"{name}沒有可安排的待排或未排趟次，避免重複施工，未接受替換。")
            number = available[0]
            weekday = date.fromisoformat(new["日期"]).weekday()
            note = _text(details.get("特殊限制／備註"))
            area = _text(details.get("區域"))
            fixed_day = fixed_route_weekday(name, area)
            if weekday not in effective_weekdays(details.get("可施工星期", ""), note) or (
                    fixed_day is not None and weekday != fixed_day):
                raise ValueError(f"{name}這天不適合施工，請確認可施工日或公休備註。")
            fixed_staff = _text(details.get("指定防治師")).upper()
            if fixed_staff in list("ABCDE") and new["師傅"] != fixed_staff:
                raise ValueError(f"{name}指定由 {fixed_staff} 師傅負責。")
            if required_staff(name, details.get("最低派工人數", "")) > 1 + bool(new["協作師傅"]):
                raise ValueError(f"{name}需要增加協作師傅。")
            start = time.fromisoformat(new["開始"])
            end = time.fromisoformat(new["結束"])
            a, b = start.hour * 60 + start.minute, end.hour * 60 + end.minute
            try:
                need = float(details.get("預估工時(分鐘)") or 0)
            except (ValueError, TypeError):
                raise ValueError(f"{name}的施工工時無法辨識，請先核對客戶資料。") from None
            if b-a < need:
                raise ValueError(f"{name}需要至少 {need:g} 分鐘，請調整結束時間。")
            if _text(details.get("建議施工時間")) or note:
                options, err = customer_start_options(details.get("建議施工時間", ""), note, b-a, end_minutes)
                if err or a not in options:
                    raise ValueError(f"{name}的時間不符合客戶施工時段，請確認客戶設定。")
            occupied[name].add(number)
            queue = [p for p in queue if _identity(p) != (name, number)]
            for key, val in {"店家": name, "第幾次": number, "區域": area,
                             "施工備註": note, "本趟備註": ""}.items():
                if key in candidate.columns or val:
                    candidate.at[idx, key] = val
        changes.append({"修改前": _slot(old), "修改後": _slot(candidate.loc[idx])})
    cancelled = released - {x[0] for x in targets}
    return candidate.drop(index=list(cancelled)), pd.DataFrame(queue, columns=None if queue else pending.columns), changes
