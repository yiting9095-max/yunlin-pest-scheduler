"""One-sheet monthly wall calendar, selectable by technician.

A two-technician job appears in both technicians' individual calendars.
Uses existing saved schedules; never modifies the scheduling database.
The standalone HTML is A3-landscape print-ready.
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


def _tech_code(value):
    """Normalize empty/missing staff labels and avoid treating NaN as a technician."""
    if value is None or pd.isna(value):
        return ""
    return str(value).strip().upper()


def _entries_by_day(df, technician=None):
    grouped = {}
    if df is None or df.empty:
        return grouped
    for _, row in df.iterrows():
        if technician and technician != "全部":
            lead = _tech_code(row.get("師傅"))
            assistant = _tech_code(row.get("協作師傅"))
            if technician not in (lead, assistant):
                continue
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


def build_month_wall_calendar(month, scheduled, pending_count=0, technician=None):
    """Build a single monthly sheet for A/B/C/D, or all staff when None/全部.

    A technician is counted for collaborative jobs whether listed as the
    primary or the assisting technician. Each job appears only once per sheet.
    """
    if technician is not None:
        technician = str(technician).strip().upper()
        if technician not in ("A", "B", "C", "D", "全部"):
            raise ValueError("師傅必須是 A、B、C、D 或全部")
    selected_tech = technician if technician in ("A", "B", "C", "D") else None
    if isinstance(month, str):
        year, number = map(int, month[:7].split("-"))
    else:
        year, number = month.year, month.month
    entries = _entries_by_day(scheduled, selected_tech)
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
            height: 245mm; }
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
.sheet.tech-specific .job { font-size: 9.5px; line-height: 1.22; padding: 2px 3px;
                            margin: 1px 0; }
.sheet.tech-specific .job .crew { font-size: 8px; }
.sheet.tech-specific .day.dense .job { font-size: 8px; }
.sheet.tech-specific .day.very-dense .job { font-size: 7px; }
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
  .calendar { height: 245mm; }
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
            lead = _tech_code(job.get("師傅"))
            assistant = _tech_code(job.get("協作師傅"))
            crew = "＋".join(x for x in (lead, assistant) if x)
            bg, border = TECH_COLORS.get(selected_tech or lead,
                                         ("#edf1f5", "#526275"))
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
        for t in ([selected_tech] if selected_tech else "ABCD")
    )
    total_jobs = sum(len(jobs) for jobs in entries.values())
    view_name = f"{selected_tech} 師傅專屬月曆" if selected_tech else "全體師傅合併月曆"
    crew_note = ("包含這位師傅擔任協作人員的施工；每趟只列一次"
                 if selected_tech else "雙人施工顯示 A＋C 等組合")
    sheet_class = "sheet tech-specific" if selected_tech else "sheet"
    return f"""<!doctype html>
<html lang="zh-Hant"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>耘箖環衛 {year}年{number}月 {view_name}</title>
<style>{styles}</style></head>
<body>
<div class="toolbar"><div><b>整月月曆｜{view_name}</b><br>
<small>建議 A3 橫式列印；若每日案件多，請搭配原系統明細核對</small></div>
<button class="print-btn" onclick="window.print()">列印／另存 PDF</button></div>
<main class="{sheet_class}">
<div class="heading"><div><div class="brand">耘箖環衛｜施工排班月曆</div>
<div class="month">{year} 年 {number:02d} 月｜{view_name}</div></div>
<div class="sub">本頁已排 {total_jobs} 趟<br>全體待排／待確認 {int(pending_count)} 項</div></div>
<div class="legend">{legend}<span>{crew_note}</span></div>
<div class="calendar" style="--week-rows:{week_rows}">{header}{''.join(days)}</div>
<div class="footer"><span>依系統已儲存班表產生｜星期日～星期六</span>
<span>建議紙張 A3・橫向・100% 比例・開啟背景圖形</span></div>
</main></body></html>"""


def calendar_filename(month, technician=None):
    if isinstance(month, str):
        key = month[:7]
    else:
        key = f"{month.year:04d}-{month.month:02d}"
    selected = str(technician or "").strip().upper()
    suffix = f"{selected}師傅" if selected in ("A", "B", "C", "D") else "全體師傅"
    return f"耘箖環衛_{key}_{suffix}_整月排班月曆.html"
