"""One-sheet, seven-column monthly wall calendar for all technicians.

Uses the existing saved schedule; no duplicate scheduling logic or database writes.
The downloadable standalone HTML is A3-landscape print-ready.
"""
import calendar
from datetime import date
from html import escape

import pandas as pd


WEEKDAYS = ("日", "一", "二", "三", "四", "五", "六")
TECH_COLORS = {
    "A": ("#e4f1ff", "#154f92"),
    "B": ("#e4f5e7", "#27643b"),
    "C": ("#fff0d9", "#9b5700"),
    "D": ("#f2e6ff", "#70419b"),
}


def _safe(value):
    if pd.isna(value):
        return ""
    return escape(str(value).strip(), quote=True)


def _entries_by_day(df):
    grouped = {}
    if df is None or df.empty:
        return grouped
    for _, row in df.iterrows():
        day = str(row.get("日期", ""))[:10]
        try:
            date.fromisoformat(day)
        except ValueError:
            continue
        grouped.setdefault(day, []).append(row)
    for items in grouped.values():
        items.sort(key=lambda row: (str(row.get("開始", "")), str(row.get("師傅", "")),
                                    str(row.get("店家", ""))))
    return grouped


def build_month_wall_calendar(month, scheduled, pending_count=0):
    """Return self-contained UTF-8 HTML with print styles and all four technicians."""
    if isinstance(month, str):
        year, number = map(int, month[:7].split("-"))
    else:
        year, number = month.year, month.month
    entries = _entries_by_day(scheduled)
    first_weekday, day_count = calendar.monthrange(year, number)
    # calendar.monthrange uses Monday=0; wall calendar begins Sunday.
    offset = (first_weekday + 1) % 7
    cells = offset + day_count
    week_rows = (cells + 6) // 7
    total = week_rows * 7
    styles = """
:root { color-scheme: light; }
* { box-sizing: border-box; }
body { margin: 0; color: #1c2735; background: #f1f3f7;
       font-family: "Noto Sans TC", "Microsoft JhengHei", "PingFang TC", sans-serif; }
.toolbar { display: flex; align-items: center; justify-content: space-between;
           gap: 12px; padding: 12px 14px; background: white; }
.toolbar small { color: #64748b; }
.print-btn { border: 0; border-radius: 8px; padding: 10px 16px;
             background: #173c66; color: white; font-size: 14px; cursor: pointer; }
.sheet { background: white; margin: 0 auto; padding: 10mm;
         width: 420mm; max-width: none; min-height: 297mm; }
.heading { display: flex; align-items: flex-end; justify-content: space-between;
           padding-bottom: 8px; border-bottom: 3px solid #173c66; gap: 20px; }
.brand { font-size: 16px; font-weight: 800; color: #173c66; }
.month { font-size: 29px; font-weight: 900; letter-spacing: 1px; }
.sub { font-size: 10px; color: #5c697a; text-align: right; }
.legend { display: flex; gap: 14px; align-items: center; padding: 8px 0;
          font-size: 11px; color: #334155; flex-wrap: wrap; }
.legend span { display: inline-flex; align-items: center; gap: 4px; }
.swatch { display: inline-block; width: 11px; height: 11px; border-radius: 3px; }
.calendar { display: grid; grid-template-columns: repeat(7, minmax(0, 1fr));
            grid-template-rows: 11mm repeat(var(--week-rows), minmax(0, 1fr));
            border-top: 1px solid #8a98a8; border-left: 1px solid #8a98a8;
            height: 255mm; }
.week-head { background: #eaf0f7; text-align: center; padding: 7px 2px;
             border-right: 1px solid #8a98a8; border-bottom: 1px solid #8a98a8;
             font-size: 13px; font-weight: 800; }
.week-head.weekend { background: #fbe9e9; color: #a82e38; }
.day { min-width: 0; min-height: 0; overflow: hidden;
       border-right: 1px solid #8a98a8; border-bottom: 1px solid #8a98a8;
       padding: 3px 4px; }
.day.outside { background: #f6f7f9; }
.day.weekend { background: #fffafa; }
.day-number { font-size: 15px; font-weight: 800; margin-bottom: 2px; }
.day.weekend .day-number { color: #bc3440; }
.count { font-size: 8px; color: #6c7684; font-weight: 400; margin-left: 4px; }
.job { font-size: 6.6px; line-height: 1.1; padding: 1px 2px; margin: 0;
       border-left: 3px solid var(--tech-border); background: var(--tech-bg);
       border-radius: 2px; break-inside: avoid; overflow-wrap: anywhere; }
.job .when { font-weight: 800; white-space: nowrap; }
.job .name { font-weight: 600; }
.job .crew { color: #475569; font-size: 6px; }
.day.dense .job { font-size: 6px; line-height: 1.02; padding: 0 1px; }
.day.dense .job .crew { font-size: 5.5px; }
.day.very-dense .job { font-size: 5.4px; line-height: 1; padding: 0 1px; }
.day.very-dense .job .crew { font-size: 5px; }
.more { font-size: 8px; font-weight: 800; color: #a23336; padding: 2px; }
.footer { display: flex; justify-content: space-between; font-size: 9px;
          color: #6b7280; padding-top: 5px; }
@page { size: A3 landscape; margin: 0; }
@media print {
  html, body { background: white; margin: 0; padding: 0; width: 420mm; }
  .toolbar { display: none !important; }
  .sheet { width: 420mm; height: 297mm; min-height: 297mm; padding: 9mm; margin: 0;
           break-after: avoid; }
  .calendar { height: 256mm; }
  .day, .job, .week-head { -webkit-print-color-adjust: exact; print-color-adjust: exact; }
}
"""
    header = "".join(
        f'<div class="week-head{" weekend" if i in (0, 6) else ""}">星期{WEEKDAYS[i]}</div>'
        for i in range(7)
    )
    days = []
    for index in range(total):
        day_number = index - offset + 1
        is_valid = 1 <= day_number <= day_count
        is_weekend = index % 7 in (0, 6)
        if not is_valid:
            days.append('<div class="day outside"></div>')
            continue
        day_key = f"{year:04d}-{number:02d}-{day_number:02d}"
        jobs = entries.get(day_key, [])
        # All jobs are included in the downloadable file and print layout.
        # Screen view uses the same content; dense days are deliberately small.
        jobs_html = []
        for job in jobs:
            lead = str(job.get("師傅", "")).strip().upper()
            assistant = str(job.get("協作師傅", "") or "").strip().upper()
            if assistant in ("NAN", "NONE"):
                assistant = ""
            crew = "＋".join(x for x in (lead, assistant) if x)
            bg, border = TECH_COLORS.get(lead, ("#edf1f5", "#526275"))
            start = _safe(job.get("開始", ""))
            end = _safe(job.get("結束", ""))
            shop = _safe(job.get("店家", ""))
            region = _safe(job.get("區域", ""))
            title = f"{start}–{end}　{shop}　{_safe(crew)}　{region}"
            jobs_html.append(
                f'<div class="job" style="--tech-bg:{bg};--tech-border:{border}" title="{title}">'
                f'<span class="when">{start}</span> '
                f'<span class="name">{shop}</span> '
                f'<span class="crew">[{_safe(crew)}]</span></div>'
            )
        count = f'<span class="count">{len(jobs)} 趟</span>' if jobs else ""
        days.append(
            f'<div class="day{" weekend" if is_weekend else ""}'
            f'{" very-dense" if len(jobs) >= 23 else " dense" if len(jobs) >= 15 else ""}">'
            f'<div class="day-number">{day_number}{count}</div>'
            + "".join(jobs_html) + '</div>'
        )
    legend = "".join(
        f'<span><i class="swatch" style="background:{TECH_COLORS[t][1]}"></i>{t} 師傅</span>'
        for t in "ABCD"
    )
    total_jobs = sum(len(jobs) for jobs in entries.values())
    return f"""<!doctype html>
<html lang="zh-Hant"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>耘箖環衛 {year}年{number}月 月曆排班表</title>
<style>{styles}</style></head>
<body>
<div class="toolbar"><div><b>整月月曆｜四位師傅同一張</b><br>
<small>建議 A3 橫式列印；若每日案件多，請搭配原系統明細核對</small></div>
<button class="print-btn" onclick="window.print()">列印／另存 PDF</button></div>
<main class="sheet">
<div class="heading"><div><div class="brand">耘箖環衛｜施工排班月曆</div>
<div class="month">{year} 年 {number:02d} 月</div></div>
<div class="sub">四位師傅合併排班<br>已排 {total_jobs} 趟｜待排／待確認 {int(pending_count)} 項</div></div>
<div class="legend">{legend}<span>同一施工若有兩位師傅，顯示 A＋C 等組合</span></div>
<div class="calendar" style="--week-rows:{week_rows}">{header}{''.join(days)}</div>
<div class="footer"><span>依系統已儲存班表產生｜星期日～星期六</span>
<span>建議紙張 A3・橫向・100% 比例・開啟背景圖形</span></div>
</main></body></html>"""


def calendar_filename(month):
    if isinstance(month, str):
        key = month[:7]
    else:
        key = f"{month.year:04d}-{month.month:02d}"
    return f"耘箖環衛_{key}_整月排班月曆.html"
