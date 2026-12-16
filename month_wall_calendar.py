"""One printable monthly calendar with every technician on a separate row.

The seven weekday columns remain aligned by date. Each calendar week contains
one row per technician (A, B, C, D), showing all that person's visits on each
date. Collaborative visits appear in both participants' rows. The saved
schedule is read-only: this module never updates the database.
"""
import calendar
from datetime import date
from html import escape

import pandas as pd


WEEKDAYS = ("日", "一", "二", "三", "四", "五", "六")
TECH_COLORS = {
    "A": ("#e7f1ff", "#1e5797"),
    "B": ("#e7f5e8", "#2b7548"),
    "C": ("#fff1dc", "#a05b12"),
    "D": ("#f2e8ff", "#74469b"),
    "E": ("#ffe6e6", "#a83248"),
}
TECHNICIANS = ("A", "B", "C", "D")


def _safe(value):
    if value is None or pd.isna(value):
        return ""
    return escape(str(value).strip(), quote=True)


def _tech_code(value):
    if value is None or pd.isna(value):
        return ""
    text = str(value).strip().upper()
    return "" if text in ("NAN", "NONE") else text


def _entries_by_day(df, technician=None):
    grouped = {}
    if df is None or df.empty:
        return grouped
    for _, row in df.iterrows():
        lead = _tech_code(row.get("師傅"))
        assistant = _tech_code(row.get("協作師傅"))
        if technician and technician != "全部" and technician not in (lead, assistant):
            continue
        day = str(row.get("日期", ""))[:10]
        try:
            date.fromisoformat(day)
        except ValueError:
            continue
        grouped.setdefault(day, []).append(row)
    for items in grouped.values():
        items.sort(key=lambda row: (
            str(row.get("開始", "")),
            _tech_code(row.get("師傅")),
            str(row.get("店家", "")),
        ))
    return grouped


def _technician_rows(entries, selected=None):
    if selected:
        return [selected]
    found = set()
    has_unassigned = False
    for items in entries.values():
        for job in items:
            lead = _tech_code(job.get("師傅"))
            assistant = _tech_code(job.get("協作師傅"))
            found.update(x for x in (lead, assistant) if x)
            if not lead and not assistant:
                has_unassigned = True
    result = list(TECHNICIANS)
    result.extend(sorted(found - set(TECHNICIANS)))
    if has_unassigned:
        result.append("未指定")
    return result


def _jobs_for_technician(jobs, technician):
    if technician == "未指定":
        return [job for job in jobs if not _tech_code(job.get("師傅"))
                and not _tech_code(job.get("協作師傅"))]
    return [job for job in jobs if technician in (
        _tech_code(job.get("師傅")), _tech_code(job.get("協作師傅")))]


def _job_html(job, technician):
    lead = _tech_code(job.get("師傅"))
    assistant = _tech_code(job.get("協作師傅"))
    crew = "＋".join(x for x in dict.fromkeys((lead, assistant)) if x)
    start = _safe(job.get("開始"))
    end = _safe(job.get("結束"))
    shop = _safe(job.get("店家"))
    region = _safe(job.get("區域"))
    bg, border = TECH_COLORS.get(technician, ("#eef1f5", "#566275"))
    return (
        f'<div class="job" style="--job-bg:{bg};--job-border:{border}" '
        f'title="{start}–{end}　{shop}　{_safe(crew)}　{region}">'
        f'<span class="when">{start}</span> '
        f'<span class="name">{shop}</span>'
        f'<span class="crew"> [{_safe(crew)}]</span></div>'
    )


def build_month_wall_calendar(month, scheduled, pending_count=0, technician=None):
    """Render one A3 sheet, with dates as columns and technicians as rows.

    By default every technician appears together, not in separate calendars.
    The optional technician argument is retained for compatibility with callers.
    """
    if technician is not None:
        technician = str(technician).strip().upper()
        if technician not in (*TECHNICIANS, "E", "全部"):
            raise ValueError("師傅必須是 A、B、C、D、E 或全部")
    selected = technician if technician in (*TECHNICIANS, "E") else None
    if isinstance(month, str):
        year, number = map(int, month[:7].split("-"))
    else:
        year, number = month.year, month.month

    entries = _entries_by_day(scheduled, selected)
    technicians = _technician_rows(entries, selected)
    first_weekday, day_count = calendar.monthrange(year, number)
    offset = (first_weekday + 1) % 7  # Sunday-first calendar
    week_rows = (offset + day_count + 6) // 7
    total_jobs = sum(len(items) for items in entries.values())

    header = '<div class="week-head corner">師傅</div>' + "".join(
        f'<div class="week-head{" weekend" if index in (0, 6) else ""}">'
        f'星期{weekday}</div>'
        for index, weekday in enumerate(WEEKDAYS)
    )

    weeks_html = []
    for week_index in range(week_rows):
        dates = []
        date_headers = [
            f'<div class="date-head corner">第 {week_index + 1} 週</div>'
        ]
        for weekday in range(7):
            day_number = week_index * 7 + weekday - offset + 1
            valid = 1 <= day_number <= day_count
            day_key = f"{year:04d}-{number:02d}-{day_number:02d}" if valid else None
            dates.append(day_key)
            if valid:
                date_headers.append(
                    f'<div class="day-number{" weekend" if weekday in (0, 6) else ""}">'
                    f'{day_number}<span class="day-count">'
                    f'{len(entries.get(day_key, []))} 趟</span></div>'
                )
            else:
                date_headers.append('<div class="day outside"></div>')

        week_technicians = [tech for tech in technicians if tech != "E" or selected == "E"
                            or any(_jobs_for_technician(entries.get(day, []), "E") for day in dates if day)]
        rows_html = []
        for technician_name in week_technicians:
            bg, border = TECH_COLORS.get(technician_name, ("#eef1f5", "#566275"))
            rows_html.append(
                f'<div class="tech-label" style="--job-bg:{bg};--job-border:{border}">'
                f'{_safe(technician_name)}</div>'
            )
            for weekday, day_key in enumerate(dates):
                if day_key is None:
                    rows_html.append('<div class="tech-cell outside"></div>')
                    continue
                jobs = _jobs_for_technician(entries.get(day_key, []), technician_name)
                density = " very-dense" if len(jobs) >= 9 else (
                    " dense" if len(jobs) >= 5 else "")
                weekend = " weekend" if weekday in (0, 6) else ""
                rows_html.append(
                    f'<div class="tech-cell{density}{weekend}" '
                    f'data-day="{day_key}" data-tech="{_safe(technician_name)}">'
                    + "".join(_job_html(job, technician_name) for job in jobs)
                    + '</div>'
                )
        weeks_html.append(
            f'<section class="week" style="--tech-rows:{len(week_technicians)}">'
            + "".join(date_headers) + "".join(rows_html) + '</section>'
        )

    view_name = f"{selected} 師傅月曆" if selected else "全體師傅｜每人一列"
    legend = "".join(
        f'<span><i class="swatch" style="background:{TECH_COLORS[tech][1]}"></i>'
        f'{tech} 師傅</span>'
        for tech in (*TECHNICIANS, "E") if tech in technicians
    )
    styles = """
:root { color-scheme: light; }
* { box-sizing: border-box; }
body { margin: 0; background: #eef1f5; color: #1d2939;
       font-family: "Noto Sans TC", "Microsoft JhengHei", "PingFang TC", sans-serif; }
.toolbar { display: flex; align-items: center; justify-content: space-between;
           gap: 10px; padding: 12px 16px; background: white; }
.toolbar small { color: #64748b; }
.print-btn { border: 0; border-radius: 8px; padding: 10px 16px;
             background: #173c66; color: white; cursor: pointer; }
.sheet { width: 420mm; min-height: 297mm; padding: 9mm; margin: 0 auto;
         background: white; }
.heading { display: flex; align-items: flex-end; justify-content: space-between;
           padding-bottom: 5px; border-bottom: 3px solid #173c66; }
.brand { font-size: 14px; font-weight: 800; color: #173c66; }
.month { font-size: 24px; font-weight: 900; }
.sub { font-size: 10px; color: #59677b; text-align: right; }
.legend { display: flex; gap: 12px; padding: 5px 0; font-size: 10px;
          align-items: center; flex-wrap: wrap; }
.legend span { display: inline-flex; gap: 4px; align-items: center; }
.swatch { width: 10px; height: 10px; border-radius: 2px; }
.calendar { display: flex; flex-direction: column; height: 249mm;
            border-top: 1px solid #8594a7; border-left: 1px solid #8594a7; }
.weekday-header { display: grid; grid-template-columns: 13mm repeat(7, minmax(0, 1fr));
                  height: 8mm; flex: 0 0 8mm; }
.week-head { padding: 4px 2px; text-align: center; font-size: 12px;
             font-weight: 800; background: #e9eff6;
             border-right: 1px solid #8594a7; border-bottom: 1px solid #8594a7; }
.week-head.weekend { color: #a82e38; background: #fbe9e9; }
.week { display: grid; grid-template-columns: 13mm repeat(7, minmax(0, 1fr));
        grid-template-rows: 5.5mm repeat(var(--tech-rows), minmax(0, 1fr));
        flex: 1 1 0; min-height: 0; }
.week + .week { border-top: 2px solid #6e7d90; }
.date-head, .day-number, .day.outside { border-right: 1px solid #8594a7;
                                       border-bottom: 1px solid #8594a7; }
.date-head { padding: 1px 3px; font-size: 8px; font-weight: 800;
             background: #e7edf5; text-align: center; }
.day-number { padding: 1px 4px; font-size: 11px; font-weight: 800;
              background: #f1f5fa; }
.day-number.weekend { background: #fff0f0; color: #a82e38; }
.day-count { font-size: 7px; font-weight: 400; margin-left: 4px; color: #667588; }
.day.outside, .tech-cell.outside { background: #f3f4f6; }
.tech-label { display: flex; align-items: center; justify-content: center;
              background: var(--job-bg); border-left: 4px solid var(--job-border);
              border-right: 1px solid #8594a7; border-bottom: 1px solid #a6b2c1;
              font-size: 14px; font-weight: 900; }
.tech-cell { min-width: 0; min-height: 0; overflow: hidden;
             border-right: 1px solid #8594a7; border-bottom: 1px solid #a6b2c1;
             padding: 1px 2px; }
.tech-cell.weekend { background: #fffafa; }
.job { display: block; min-width: 0; padding: 1px 2px; margin-bottom: 1px;
       font-size: 7.3px; line-height: 1.08; white-space: nowrap;
       overflow: hidden; text-overflow: ellipsis;
       background: var(--job-bg); border-left: 2px solid var(--job-border); }
.job .when { font-weight: 800; }
.job .name { font-weight: 600; }
.job .crew { color: #4a5567; font-size: 6.2px; }
.tech-cell.dense { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr));
                   align-content: start; column-gap: 2px; }
.tech-cell.dense .job { font-size: 6.7px; line-height: 1.05; padding: 0 1px; }
.tech-cell.very-dense { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr));
                        align-content: start; column-gap: 1px; }
.tech-cell.very-dense .job { font-size: 5.8px; line-height: 1; padding: 0 1px; margin: 0; }
.tech-cell.very-dense .job .crew { font-size: 5px; }
.calendar.weeks-6 .job { font-size: 6.7px; padding-top: 0; padding-bottom: 0; }
.calendar.weeks-6 .tech-cell.dense .job { font-size: 5.8px; }
.calendar.weeks-6 .tech-cell.very-dense .job { font-size: 5.2px; }
.footer { display: flex; justify-content: space-between; padding-top: 5px;
          font-size: 9px; color: #64748b; }
@page { size: A3 landscape; margin: 0; }
@media print {
  html, body { width: 420mm; margin: 0; background: white; }
  .toolbar { display: none !important; }
  .sheet { width: 420mm; height: 297mm; min-height: 297mm; padding: 9mm;
           break-after: avoid; }
  .calendar { height: 249mm; }
  .tech-label, .tech-cell, .job, .day-number, .week-head {
    -webkit-print-color-adjust: exact; print-color-adjust: exact;
  }
}
/* On-screen view is intentionally larger than the A3 print layout.
   Dense cells scroll so that every appointment remains accessible. */
@media screen {
  .sheet { width: 100%; min-width: 1220px; padding: 16px 20px; }
  .brand { font-size: 18px; }
  .month { font-size: 30px; }
  .sub, .legend { font-size: 13px; }
  .legend { gap: 16px; padding: 10px 0; }
  .swatch { width: 13px; height: 13px; }
  .calendar { height: 1600px; }
  .weekday-header { height: 38px; flex-basis: 38px; }
  .weekday-header, .week {
    grid-template-columns: 58px repeat(7, minmax(0, 1fr));
  }
  .week { grid-template-rows: 28px repeat(var(--tech-rows), minmax(0, 1fr)); }
  .week-head { font-size: 15px; padding: 8px 3px; }
  .date-head { font-size: 11px; padding: 5px 2px; }
  .day-number { font-size: 16px; padding: 3px 6px; }
  .day-count { font-size: 10px; }
  .tech-label { font-size: 18px; }
  .tech-cell, .tech-cell.dense, .tech-cell.very-dense {
    display: block;
    overflow-y: auto;
    overflow-x: hidden;
    padding: 3px;
  }
  .job, .tech-cell.dense .job, .tech-cell.very-dense .job,
  .calendar.weeks-6 .job, .calendar.weeks-6 .tech-cell.dense .job,
  .calendar.weeks-6 .tech-cell.very-dense .job {
    display: block;
    font-size: 11.5px;
    line-height: 1.25;
    padding: 2px 3px;
    margin-bottom: 2px;
    white-space: normal;
    overflow: visible;
    overflow-wrap: anywhere;
    text-overflow: clip;
  }
  .job .crew, .tech-cell.very-dense .job .crew { font-size: 10px; }
  .footer { font-size: 11px; }
}
"""
    return f"""<!doctype html>
<html lang="zh-Hant"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>耘箖環衛 {year}年{number}月 {view_name}</title>
<style>{styles}</style></head>
<body>
<div class="toolbar"><div><b>整月月曆｜{view_name}</b><br>
<small>放大檢視每週 A、B、C、D 各列，E 有施工才顯示；工作較多時可在格內上下捲動。列印仍使用 A3 橫式。</small></div>
<button class="print-btn" onclick="window.print()">列印／另存 PDF</button></div>
<main class="sheet">
<div class="heading"><div><div class="brand">耘箖環衛｜施工排班月曆</div>
<div class="month">{year} 年 {number:02d} 月｜{view_name}</div></div>
<div class="sub">已排 {total_jobs} 趟｜待排／待確認 {int(pending_count)} 項<br>
雙人施工在兩位師傅的列上都會顯示</div></div>
<div class="legend">{legend}<span>日期為欄、師傅為列；每列按時間排序</span></div>
<div class="calendar weeks-{week_rows}" style="--week-rows:{week_rows}">
<div class="weekday-header">{header}</div>{''.join(weeks_html)}</div>
<div class="footer"><span>依系統已儲存班表產生｜每週按師傅分列</span>
<span>A3 橫式・100% 比例・開啟背景圖形</span></div>
</main></body></html>"""


def calendar_filename(month, technician=None):
    if isinstance(month, str):
        key = month[:7]
    else:
        key = f"{month.year:04d}-{month.month:02d}"
    selected = str(technician or "").strip().upper()
    suffix = f"{selected}師傅" if selected in (*TECHNICIANS, "E") else "全體師傅_每人一列"
    return f"耘箖環衛_{key}_{suffix}_整月排班月曆.html"
