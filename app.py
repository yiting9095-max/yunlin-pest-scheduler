from datetime import date, datetime, timedelta, time
from calendar import monthrange
import io
import os
from itertools import combinations
import pandas as pd
import streamlit as st
from calendar_view import validate_schedule, show_calendar
from detail_grid_edit import EDITABLE as DETAIL_EDITABLE, prepare_detail_changes
from quick_visit_edit import matches_saved_snapshot, show_quick_visit_editor, show_quick_visit_receipt
from schedule_store import configured, load_month, save_month, list_months, load_customers, upsert_customers, api
from schedule_repair import rescue_pending, pending_reason
from region_cluster import propose_region_clustering
from schedule_fallback import shift_unplaced_pairs, fill_fifth_week
from team_rules import required_staff
from customer_constraints import effective_weekdays, customer_start_options
from month_wall_calendar import build_month_wall_calendar, calendar_filename
from schedule_ai_advisor import build_advice_context, request_schedule_advice
from route_preferences import (normalized_area, area_relation, route_fit,
                               route_day_preference, fixed_route_weekday,
                               route_guidance_rows, lone_far_visits)
from cross_month import (continuous_months, month_distance, cross_month_info,
                         annual_months_from_note, explicit_roc_months)
from songchuan_group import is_songchuan, plan_songchuan_day
from week_restrictions import (parse_limited_weeks, week_allowed, visit_week_limits,
                               shifted_visit_week_limits, month_week_ranges,
                               default_twice_monthly_weeks,
                               month_schedulable_dates, fifth_week_pairs)
from schedule_guard import overwrite_decision

st.set_page_config(
    page_title="耘箖環衛｜智慧排班",
    page_icon="🌿",
    layout="wide",
    initial_sidebar_state="collapsed",
)

# 純視覺樣式：不改動排班邏輯、資料庫操作或任何控制項的 key。
st.markdown("""<style>
:root {
  --yl-ink: #20332F;
  --yl-muted: #667B75;
  --yl-green: #157566;
  --yl-border: #E1E9E5;
  --yl-surface: #FFFFFF;
  --yl-bg: #F6F9F7;
}
html, body, [data-testid="stApp"] {
  font-family: "Noto Sans TC", "Microsoft JhengHei", -apple-system, BlinkMacSystemFont, sans-serif;
  color: var(--yl-ink);
}
[data-testid="stAppViewContainer"] {background: var(--yl-bg);}
[data-testid="stHeader"] {background: rgba(246, 249, 247, 0.95);}
.block-container {max-width: 1600px; padding-top: 1.1rem; padding-bottom: 3rem;}
section[data-testid="stSidebar"] {
  background: #FFFFFF;
  border-right: 1px solid var(--yl-border);
}
section[data-testid="stSidebar"] > div {background: #FFFFFF;}
h1, h2, h3 {letter-spacing: -.025em; color: var(--yl-ink);}
h2, h3 {font-weight: 700;}
[data-testid="stWidgetLabel"] label {font-weight: 600; color: #354A44;}
[data-testid="stCaptionContainer"] {color: var(--yl-muted);}
[data-testid="stExpander"] {
  background: var(--yl-surface);
  border: 1px solid var(--yl-border);
  border-radius: 14px;
  overflow: hidden;
}
[data-testid="stMetric"] {
  background: var(--yl-surface);
  border: 1px solid var(--yl-border);
  border-radius: 16px;
  padding: 18px 20px;
  box-shadow: 0 3px 14px rgba(24, 63, 48, .035);
}
[data-testid="stMetricLabel"] {color: var(--yl-muted);}
[data-testid="stMetricValue"] {color: var(--yl-ink); font-weight: 750;}
[data-testid="stDataFrame"], [data-testid="stDataEditor"] {
  border: 1px solid var(--yl-border);
  border-radius: 12px;
  overflow: hidden;
}
[data-testid="stFileUploader"] section {
  background: #FBFDFC;
  border: 1px dashed #AFC9BF;
  border-radius: 12px;
}
div.stButton > button, div.stDownloadButton > button, [data-testid="stFormSubmitButton"] button {
  border-radius: 10px;
  font-weight: 650;
  min-height: 2.65rem;
  transition: background .15s ease, border-color .15s ease;
}
div.stButton > button[kind="primary"], [data-testid="stFormSubmitButton"] button[kind="primary"] {
  background: var(--yl-green);
  border-color: var(--yl-green);
  color: #FFFFFF;
}
div.stButton > button[kind="primary"]:hover,
[data-testid="stFormSubmitButton"] button[kind="primary"]:hover {
  background: #105E52;
  border-color: #105E52;
}
[data-testid="stAlert"] {border-radius: 12px;}
[data-testid="stTextInput"] input, [data-testid="stNumberInput"] input {
  border-radius: 9px;
}
.yl-hero {
  background: transparent;
  border: 0;
  border-radius: 0;
  padding: 0;
  margin-bottom: 20px;
  box-shadow: none;
}
.yl-eyebrow {
  font-size: .74rem; font-weight: 800; letter-spacing: .14em;
  color: #418574; margin-bottom: 10px;
}
.yl-hero h1 {
  font-size: clamp(1.6rem, 2.5vw, 2.05rem);
  line-height: 1.3; margin: 0 0 9px; font-weight: 800;
}
.yl-hero p {font-size: .95rem; color: #62776E; margin: 0; line-height: 1.75;}
.yl-section-label {
  font-size: 1.12rem; font-weight: 800; color: var(--yl-ink);
  margin: 28px 0 14px; padding-bottom: 10px;
  border-bottom: 1px solid var(--yl-border);
}
.yl-section-label span {
  display: inline-block; margin-right: 10px; color: var(--yl-green);
  font-size: .85rem; letter-spacing: .08em;
}
@media (max-width: 700px) {
  .block-container {padding: 1rem .9rem 3rem;}
  .yl-hero {padding: 0; border-radius: 0; margin-bottom: 15px;}
  .yl-section-label {margin-top: 20px;}
  [data-testid="stMetric"] {padding: 12px;}
}
</style>""", unsafe_allow_html=True)

st.markdown("""
<div class="yl-hero">
  <h1>耘箖環衛排班</h1>
  <p>選月份、看班表、找客戶。進階功能都收在分頁裡。</p>
</div>
""", unsafe_allow_html=True)

if "selected_month_date" not in st.session_state:
    # 首次開啟優先顯示最近儲存的月份，避免找不到既有班表。
    default_month = date.today().replace(day=1)
    if configured():
        try:
            available_months = [
                str(item["month"]) for item in list_months()
                if len(str(item.get("month", ""))) == 7
            ]
            if available_months:
                default_month = date.fromisoformat(max(available_months) + "-01")
        except Exception:
            pass
    st.session_state["selected_month_date"] = default_month
with st.sidebar:
    st.header("歷史班表")
    if configured():
        try:
            history = list_months()
            with st.expander(f"已儲存月份（{len(history)}）", expanded=False):
                if history:
                    for entry in history:
                        saved_month = entry["month"]
                        if st.button("查看 " + saved_month, key="history_" + saved_month, use_container_width=True):
                            st.session_state["selected_month_date"] = date.fromisoformat(saved_month + "-01")
                            st.rerun()
                else:
                    st.caption("目前沒有歷史班表。")
        except Exception as exc:
            st.warning("歷史月份讀取失敗：" + str(exc))
    else:
        st.caption("尚未設定資料庫連線。")
    st.caption("重新排班會覆蓋該月原班表；若新結果已排趟數明顯少於現行版，會先擋下並要求確認，不會直接覆蓋。")

# 月份切換保留原本的 session_state key，避免影響歷史班表載入。
st.caption("選擇月份")
month_prev_col, month_date_col, month_next_col = st.columns([1, 1.8, 1])
with month_prev_col:
    if st.button("◀ 上個月", key="month_prev", use_container_width=True):
        current = st.session_state["selected_month_date"].replace(day=1)
        st.session_state["selected_month_date"] = (current - timedelta(days=1)).replace(day=1)
        st.rerun()
with month_next_col:
    if st.button("下個月 ▶", key="month_next", use_container_width=True):
        current = st.session_state["selected_month_date"].replace(day=1)
        st.session_state["selected_month_date"] = (current.replace(day=28) + timedelta(days=4)).replace(day=1)
        st.rerun()
# 必須先處理月份按鈕，再建立 date_input，避免修改已建立的 widget key。
with month_date_col:
    month = st.date_input("排程月份", key="selected_month_date",
                          help="可選擇任何月份，例如 2026/12/01；不必先在左側找到該月份。")

month = month.replace(day=1)
staff_month = month.strftime("%Y-%m")
staff_key = "include_e_" + staff_month
staff_cache = st.session_state.setdefault("monthly_staff_preferences", {})
if staff_month not in staff_cache:
    staff_cache[staff_month] = staff_month == "2027-02"
    if configured():
        try:
            settings = api("GET", "monthly_staff_settings?month=eq." + staff_month + "&select=include_e")
            if settings:
                staff_cache[staff_month] = bool(settings[0]["include_e"])
        except Exception as exc:
            st.warning("E 師傅設定讀取失敗：" + str(exc))
if staff_key not in st.session_state:
    st.session_state[staff_key] = staff_cache[staff_month]
def save_e_preference():
    selected = bool(st.session_state[staff_key])
    if configured():
        try:
            api("POST", "monthly_staff_settings?on_conflict=month",
                [{"month": staff_month, "include_e": selected}],
                "resolution=merge-duplicates,return=minimal")
        except Exception as exc:
            st.session_state[staff_key] = staff_cache[staff_month]
            st.session_state["staff_setting_error"] = str(exc)
            return
    staff_cache[staff_month] = selected
include_e = st.checkbox(f"{staff_month}｜E 師傅（老闆）參與自動排班",
                        key=staff_key, on_change=save_e_preference)
if st.session_state.get("staff_setting_error"):
    st.error("E 師傅設定儲存失敗：" + st.session_state.pop("staff_setting_error"))
st.caption("本月自動排班人員：" + ("A、B、C、D、E" if include_e else "A、B、C、D") +
           "。勾選不會立即改動已儲存班表；重新排班時生效。")

with st.expander("⚙️ 排班設定（平常不用調整）", expanded=False):
    monthly_only = st.checkbox("本次只排每月固定客戶（不含跨月／連續施工）", value=False,
                               help="預設包含本月到期的跨月與連續施工客戶；如只排每月固定客戶可勾選。")
    end_of_day = st.time_input(
        "加班最晚完工時間（盡量 17:00 前下班）",
        value=time(19, 0),
        step=1800,
        key="end_of_day",
        help="以完成應排案件為優先，盡量讓多數師傅 17:00 前完工；必要時可加班，最晚不得超過 19:00。"
    )
    day_end_minutes = min(1140, max(480, end_of_day.hour * 60 + end_of_day.minute))
    settings_left, settings_right = st.columns(2)
    with settings_left:
        buffer = st.number_input("兩案間交通緩衝（分鐘）", min_value=0, max_value=180, value=30, step=5, help="只計算案場與案場之間的交通；第一個案場預設 08:00，依客戶指定時間可提早施工，不加出發通勤緩衝。")
    with settings_right:
        max_jobs = st.number_input("每位師傅每日最多案數", min_value=1, max_value=10, value=10)
    st.caption("師傅休假日請以 YYYY-MM-DD 填寫，多個日期用逗號分隔。")
    leave = {}
    cols = st.columns(5)
    for i, tech in enumerate("ABCDE"):
        raw = cols[i].text_input(f"{tech} 師傅休假日", placeholder="2026-11-12,2026-11-20")
        leave[tech] = {x.strip() for x in raw.split(",") if x.strip()}

def allowed_days(value):
    text = str(value).strip()
    if not text or text in ("nan", "不限", "皆可", "每天"):
        return set(range(5))
    mapping = {"一": 0, "二": 1, "三": 2, "四": 3, "五": 4}
    found = {v for k, v in mapping.items() if ("週" + k) in text or ("星期" + k) in text}
    return found if found else set(range(5))

def minutes(value):
    """Parse a single 24-hour clock time. Text ranges are not single time values."""
    import re
    text = str(value).strip()
    match = re.fullmatch(r"(\d{1,2}):(\d{2})(?::\d{2})?", text)
    if not match:
        return None
    hour, minute = int(match.group(1)), int(match.group(2))
    return hour * 60 + minute if hour < 24 and minute < 60 else None

def time_bounds(value, duration, end_minutes):
    """保守辨識單一時間、時間範圍及「某時後」；不明確者不擅自假定可施工。"""
    import re
    raw = str(value or "").strip()
    if not raw or raw in ("彈性", "不限", "不指定", "nan", "None"):
        return 480, end_minutes, ""
    if "投藥" in raw and ("噴藥" in raw or "消毒" in raw):
        # 每月投藥與隔月噴藥是不同服務，不能讓單次排班偷選其中一個時間。
        return None, None, "複合施工項目有不同時段，請確認本次應安排哪個時段"
    pattern = r"(?<![\d:])(\d{1,2}):(\d{2})(?::\d{2})?(?!\d)"
    clock_values = []
    for match in re.finditer(pattern, raw):
        hour, minute = int(match.group(1)), int(match.group(2))
        if hour > 23 or minute > 59:
            return None, None, "施工時段格式無法辨識"
        clock_values.append(hour * 60 + minute)
    if not clock_values:
        return 480, end_minutes, ""
    if len(clock_values) > 2:
        return None, None, "有多組施工時段，需人工確認"
    if len(clock_values) == 1:
        value_minutes = clock_values[0]
        if any(part in raw for part in ("後", "以後", "之後")):
            return value_minutes, end_minutes, ""
        if "前" in raw:
            return 480, value_minutes, ""
        if minutes(raw) is not None:
            return value_minutes, value_minutes + duration, ""
        return None, None, "施工時段的文字備註需人工確認"
    first, last = clock_values
    if first > last:
        return None, None, "施工時段起訖順序有誤"
    # 多組時段不連續，不能把中間不能施工的時間視為可用。
    if "\n" in raw or "，" in raw or "," in raw:
        return None, None, "有多組可施工時段，需人工確認"
    return first, last, ""


def normalized_frequency(value):
    s = str(value).strip().replace(" ", "").replace("　", "").replace("個", "")
    for old, new in (("壹", "一"), ("貳", "二"), ("參", "三"), ("兩", "二"), ("１", "1"), ("２", "2"), ("３", "3"), ("６", "6")):
        s = s.replace(old, new)
    return s

def cycle_months(value):
    s = normalized_frequency(value)
    # 先辨識每半年兩次，避免誤判為每半年一次。
    if any(x in s for x in ("每半年二次", "半年二次", "每半年2次", "半年2次")):
        return 3
    if any(x in s for x in ("一年共六次", "一年6次", "每年六次", "每年6次", "每一年六次", "每一年6次")):
        return 2
    if any(x in s for x in ("每一年二次", "每一年2次", "每年二次", "每年2次", "一年二次", "一年2次")):
        return 6
    if any(x in s for x in ("每半年一次", "半年一次", "每六月一次", "每6月一次")):
        return 6
    if any(x in s for x in ("每一年一次", "每年一次", "一年一次", "一年一次巡視", "每12月一次")):
        return 12
    if any(x in s for x in ("每二月", "每2月", "二月一次", "2月一次", "雙月")):
        return 2
    if any(x in s for x in ("每四月", "每4月", "四月一次", "4月一次")):
        return 4
    if any(x in s for x in ("每三月", "每3月", "三月一次", "3月一次", "每季", "每季度", "一季一次")):
        return 3
    return 0

def parse_date(value):
    """空白、NaT、nan 或無效日期一律視為未填，避免傳入 Supabase date 欄位。"""
    if value is None or pd.isna(value):
        return None
    if str(value).strip().lower() in ("", "nat", "nan", "none", "null"):
        return None
    try:
        parsed = pd.to_datetime(value, errors="coerce")
        return None if pd.isna(parsed) else parsed.date()
    except (ValueError, TypeError, OverflowError):
        return None

def elapsed_months(a, b):
    return (b.year - a.year) * 12 + b.month - a.month

def customer_key(row):
    return str(row.get("客戶編號", "")).strip() or str(row.get("客戶／案場", "")).strip()

def frequency(value):
    s = normalized_frequency(value)
    if s in ("每月", "每月一次", "每月1次", "每一月一次", "一月一次", "一月1次"): return 1
    if any(x in s for x in ("每月三次", "每月3次", "一月三次", "一月3次")): return 3
    if any(x in s for x in ("每月二次", "每月2次", "一月二次", "一月2次")): return 2
    if any(x in s for x in ("每月一次", "每月1次", "一月一次", "一月1次")): return 1
    # 例如「投藥每個月一次、消毒二個月一次」，月度工作不能被混合頻率漏排。
    if any(x in s for x in ("每月", "每一月", "一月一次")): return 1
    return 0

# 區域名稱、優先配線與保守交通級距集中於 route_preferences.py。
# 此處保留 area_relation 匯入，讓主排班及補排使用相同規則。

def address_route_key(value):
    """Street-level clustering only; not a measured driving distance."""
    import re
    raw = str(value or "").strip().replace("臺", "台")
    raw = re.sub(r"\s+", "", raw)
    match = re.search(r"^(.+?(?:路|街|大道)(?:[一二三四五六七八九十0-9]+段)?)", raw)
    if not match:
        match = re.search(r"^(.+?(?:村|里))", raw)
    if not match:
        return "", None
    key = match.group(1)
    number = re.search(r"(\d+)號", raw[len(key):])
    return key, int(number.group(1)) if number else None


def same_site_gap(job, appointments, begin, finish):
    """Prefer consecutive tasks at the exact same recorded address, without relaxing constraints."""
    address = job.get("full_address", "")
    if not address or not appointments:
        return (1, 0)
    ordered = sorted(appointments, key=lambda x: x["begin"])
    before = [x for x in ordered if x["finish"] <= begin]
    after = [x for x in ordered if x["begin"] >= finish]
    gaps = [begin - x["finish"] for x in before[-1:]
            if x.get("job", {}).get("full_address") == address]
    gaps += [x["begin"] - finish for x in after[:1]
             if x.get("job", {}).get("full_address") == address]
    return (0, min(gaps)) if gaps else (1, 0)


def address_route_score(job, appointments, begin):
    key, number = job.get("address_key", ("", None))
    if not key or not appointments:
        return (1, 0)
    ordered = sorted(appointments, key=lambda x: x["begin"])
    before = [x for x in ordered if x["begin"] <= begin]
    after = [x for x in ordered if x["begin"] > begin]
    neighbors = before[-1:] + after[:1]
    matches = []
    for item in neighbors:
        other, other_number = item.get("job", {}).get("address_key", ("", None))
        if other == key:
            matches.append(abs(number - other_number) if number is not None and other_number is not None else 0)
    return (0, min(matches)) if matches else (1, 0)


def allocate(df, start, travel, limit, days_off, end_minutes=1140, include_e=False):
    best = None
    for strategy in range(3 if start.month == 2 else 1):
        result = _allocate_once(df, start, travel, limit, days_off, end_minutes, strategy, include_e)
        def quality(item):
            rows = item[0].to_dict("records") if not item[0].empty else []
            return (len(item[1]), lone_far_visits(rows), -len(item[0]))
        if best is None or quality(result) < quality(best):
            best = result
    return best


def _allocate_once(df, start, travel, limit, days_off, end_minutes=1140, strategy=0, include_e=False):
    """每日低工時優先補足；同區域優先，跨區保守緩衝，保留午休。"""
    end = monthrange(start.year, start.month)[1]
    # Actually schedulable dates: Mon–Fri minus holidays/closures. The
    # week-pair decision below uses this same set, so a month whose first
    # week contains only a holiday weekday is handled correctly.
    dates = month_schedulable_dates(start)
    active_techs = "ABCDE" if include_e else "ABCD"
    occupied = {(d, t): [] for d in dates for t in active_techs}
    scheduled, pending, unplaced = [], [], []
    jobs = []
    for order, (_, row) in enumerate(df.iterrows()):
        name = str(row.get("客戶／案場", "")).strip()
        if not name:
            continue
        count = frequency(row.get("施工頻率", ""))
        cycle = cycle_months(row.get("施工頻率", ""))
        continuous = continuous_months(row.get("施工頻率", ""))
        if continuous:
            first_month = str(row.get("_首次排班月份", "")).strip()
            distance = month_distance(first_month, start)
            if distance is None:
                pending.append({"店家": name, "原因": "連續施工未設定起始月份",
                                "建議處理": "請在永久客戶資料中確認首次排班月份"})
                continue
            if not 0 <= distance < continuous:
                continue
            count = 1
        # 複合頻率例如「投藥每個月一次、消毒二個月一次」，
        # 至少要保留每月固定施工，不能被跨月週期整筆排除。
        if cycle and count == 0:
            last = parse_date(row.get("上次施工日期", ""))
            if last is None:
                first_month = str(row.get("_首次排班月份", "")).strip() or start.strftime("%Y-%m")
                if first_month != start.strftime("%Y-%m"):
                    continue
                count = 1
            else:
                months = elapsed_months(last, start)
                if months < cycle or months % cycle:
                    continue
                count = 1
        if count == 0:
            pending.append({"店家": name, "施工頻率原文": str(row.get("施工頻率", "")), "原因": "無法辨識施工頻率，請檢查原始文字"})
            continue
        try:
            duration = int(float(row.get("預估工時(分鐘)", 60) or 60))
            if duration <= 0:
                raise ValueError
        except (ValueError, TypeError):
            pending.append({"店家": name, "原因": "施工工時無效"})
            continue
        area = str(row.get("區域", "")).strip()
        weeks, week_error = parse_limited_weeks(row.get("特殊限制／備註", ""))
        explicit_weeks = bool(weeks)
        if count == 2 and not weeks and not week_error and start.month != 2:
            # System-default preference only (never an explicit customer
            # restriction): weeks 1/3 normally, but weeks 2/4 decided up
            # front when week 1 has no actually schedulable date.
            weeks = default_twice_monthly_weeks(start, dates)
        if week_error:
            pending.append({"店家": name, "原因": "限定週次備註有誤", "建議處理": week_error})
            continue
        min_staff = required_staff(name, row.get("最低派工人數", ""))
        if min_staff > 2:
            pending.append({"店家": name, "原因": f"需要 {min_staff} 人，但目前系統最多支援雙人施工",
                            "建議處理": "請人工安排並確認派工人數"})
            continue
        start_options, time_note = customer_start_options(
            row.get("建議施工時間", ""), row.get("特殊限制／備註", ""),
            duration, end_minutes)
        if time_note:
            pending.append({"店家": name, "原因": time_note,
                            "建議處理": str(row.get("建議施工時間", ""))})
            continue
        pref = minutes(row.get("建議施工時間", ""))
        if pref not in start_options:
            pref = None
        if is_songchuan(name):
            # The campus uses the original 08:00–10:00 window as a soft
            # boundary, with tentative extension up to 14:00.
            open_from, open_until, time_note = time_bounds(
                row.get("建議施工時間", ""), duration, end_minutes)
            if time_note:
                pending.append({"店家": name, "原因": time_note})
                continue
        else:
            open_from = min(start_options)
            open_until = max(start_options) + duration
        permitted = effective_weekdays(
            row.get("可施工星期", ""), row.get("特殊限制／備註", ""))
        fixed_weekday = fixed_route_weekday(name, area)
        if fixed_weekday is not None:
            # 北港鬥牛牛排館週二施工；與客戶既有可施工日取交集，
            # 不因路線建議而強行覆蓋原有禁排日。
            permitted = set(permitted) & {fixed_weekday}
            if not permitted:
                pending.append({
                    "店家": name,
                    "原因": "北港鬥牛牛排館固定週二，但客戶可施工星期／公休備註不允許週二",
                    "建議處理": "請向客戶確認週二是否可施工，未確認前保留待排",
                })
                continue
        if not permitted:
            pending.append({"店家": name, "原因": "客戶可施工星期與平日排班規則衝突",
                            "建議處理": "請確認星期、公休備註及週一至週五排班規則"})
            continue
        fixed_tech = str(row.get("指定防治師", "")).strip().upper()
        techs = [fixed_tech] if fixed_tech in "ABCD" and fixed_tech else list(active_techs)
        # Explicit "限定第1、3週" is never shifted automatically. Only the
        # system-default preference may move as a pair to weeks 2 and 4.
        per_visit_weeks = visit_week_limits(
            weeks, count, start, explicit=explicit_weeks,
            schedulable_dates=dates)
        for visit in range(count):
            if weeks:
                # Explicit calendar-week limits take precedence over the
                # approximate date-of-month spacing heuristic.
                earliest, latest = 1, end
            else:
                earliest = 1 + visit * (end // count)
                latest = end if visit == count - 1 else (visit + 1) * (end // count) + 5
            jobs.append({
                "name": name, "area": area, "duration": duration,
                "full_address": "".join(str(row.get("完整地址", "") or row.get("地址", "") or "").replace("臺", "台").split()) if str(row.get("完整地址", "") or row.get("地址", "") or "").strip().lower() not in ("nan", "none", "") else "",
                "address_key": address_route_key(row.get("完整地址", "") or row.get("地址", "")),
                "pref": pref, "open_from": open_from, "open_until": open_until,
                "start_options": start_options,
                "permitted": permitted, "techs": techs, "min_staff": min_staff,
                "weeks": per_visit_weeks[visit],
                "explicit_weeks": explicit_weeks,
                "visit": visit + 1, "earliest": earliest, "latest": latest,
                "order": order,
            })

    def lunch_possible(intervals):
        """11:00–14:30 之間必須留有連續 30 分鐘午休。"""
        busy = sorted(intervals)
        cursor = 660
        for begin, finish in busy:
            if finish <= 660 or begin >= 870:
                continue
            if max(660, begin) - cursor >= 30:
                return True
            cursor = max(cursor, min(finish, 870))
        return 870 - cursor >= 30

    def available_slots(appointments, duration, pref, open_from, open_until,
                        start_options=None):
        slots = start_options if start_options is not None else (
            [pref] if pref is not None else
            range(open_from, min(end_minutes, open_until) + 1 - duration, 15))
        for begin in slots:
            finish = begin + duration
            if begin < open_from or finish > min(end_minutes, open_until):
                continue
            if any(not (finish + travel <= item["begin"] or
                        begin >= item["finish"] + travel) for item in appointments):
                continue
            if not lunch_possible([(x["begin"], x["finish"]) for x in appointments] +
                                  [(begin, finish)]):
                continue
            yield begin, finish

    # 先安排受限較多的工作，降低指定時段及指定師傅的漏排率。
    jobs.sort(key=lambda j: (
        sum(1 for d in dates if j["earliest"] <= d.day <= j["latest"]
            and week_allowed(j, d) and d.weekday() in j["permitted"]),
        -j["duration"] if strategy == 1 else len(j["start_options"]),
        j["area"] if strategy == 2 else "",
        j["pref"] is None,
        -j["min_staff"],
        len(j["techs"]),
        len(j["permitted"]),
        len(j["weeks"]) if j.get("weeks") else 5,
        j["latest"] - j["earliest"],
        -j["duration"],
        j["order"],
        j["visit"],
    ))
    # 松川精密同廠區所有當月施工須原子化排在同一天。
    # 先為同一組兩位師傅保留整段施工，避免被其他客戶分割。
    songchuan_jobs = [job for job in jobs if is_songchuan(job["name"])]
    if songchuan_jobs:
        group_plan = plan_songchuan_day(songchuan_jobs, dates, days_off, end_minutes, limit, active_techs)
        if group_plan is None:
            for job in songchuan_jobs:
                pending.append({"店家": job["name"], "第幾次": job["visit"],
                                "原因": "松川所有據點須同一天、僅同一組兩位師傅，限定週次／時段／每日案數無法全部符合",
                                "建議處理": "請確認各據點備註限定週次有共同可施工日，以及兩位師傅共同空檔；不可拆成四人或分散日期"})
        else:
            extended = []
            for job, d, team, begin, finish in group_plan:
                record = {
                    "日期": d.isoformat(), "師傅": team[0], "協作師傅": team[1],
                    "開始": f"{begin//60:02d}:{begin%60:02d}",
                    "結束": f"{finish//60:02d}:{finish%60:02d}",
                    "區域": job["area"], "店家": job["name"], "第幾次": job["visit"]
                }
                if finish > job["open_until"]:
                    record["施工備註"] = "松川同日兩人施工；超過原建議 08:00–10:00，尚須客戶確認延長時段"
                    extended.append(job["name"])
                for tech in team:
                    occupied[(d, tech)].append({
                        "begin": begin, "finish": finish, "area": job["area"],
                        "job": job, "schedule_row": record
                    })
                scheduled.append(record)
            st.info(f"松川精密已集中安排在 {group_plan[0][1]:%Y/%m/%d}："
                    f"{len(group_plan)} 處施工，全程由同一組 {group_plan[0][2][0]}＋{group_plan[0][2][1]} 兩位師傅完成。")
            if extended:
                st.warning("松川僅由兩位師傅同日完成，部分施工暫排超過客戶原建議 08:00–10:00（最晚 14:00）；"
                           "延長時段尚未獲客戶確認，請先確認：" + "、".join(extended))
        jobs = [job for job in jobs if not is_songchuan(job["name"])]

    # 17:00 前優先；雙人案件必須讓兩位師傅在同一時段都有空檔。
    # 每一趟施工只存一筆紀錄，協作師傅也會占用相同時間與每日案數。
    def place_job(job):
        candidates = []
        if job["min_staff"] == 2:
            if len(job["techs"]) == 1:
                fixed = job["techs"][0]
                teams = [(fixed, other) for other in active_techs if other != fixed]
            else:
                teams = list(combinations(active_techs, 2))
        else:
            teams = [(tech,) for tech in job["techs"]]

        for d in dates:
            if (not job["earliest"] <= d.day <= job["latest"]
                    or not week_allowed(job, d)
                    or d.weekday() not in job["permitted"]):
                continue
            # A customer requiring multiple monthly visits should not be
            # visited twice on the same day by different technicians.
            if any(item["店家"] == job["name"] and item["日期"] == d.isoformat()
                   for item in scheduled):
                continue
            for team in teams:
                if any(d.isoformat() in days_off[tech] or
                       len(occupied[(d, tech)]) >= limit for tech in team):
                    continue
                lead_appointments = occupied[(d, team[0])]
                for begin, finish in available_slots(
                        [], job["duration"], job["pref"],
                        job["open_from"], job["open_until"],
                        job.get("start_options")):
                    workloads, relations, internal_gaps = [], [], 0
                    valid = True
                    for tech in team:
                        appointments = occupied[(d, tech)]
                        # Only consecutive appointments require travel; identical verified addresses need no drive.
                        ordered_route = sorted(appointments + [{"begin": begin, "finish": finish,
                            "area": job["area"], "job": job}], key=lambda x: x["begin"])
                        def route_buffer(left, right):
                            addr = left.get("job", {}).get("full_address", "")
                            if addr and addr == right.get("job", {}).get("full_address", ""):
                                return 0
                            relation = area_relation(left["area"], right["area"])
                            return max(travel, 90 if relation == 2 else 45 if relation == 1 else 0)
                        if any(left["finish"] + route_buffer(left, right) > right["begin"]
                               for left, right in zip(ordered_route, ordered_route[1:])):
                            valid = False
                            break
                        if not lunch_possible([(x["begin"], x["finish"]) for x in appointments] +
                                              [(begin, finish)]):
                            valid = False
                            break
                        ordered = sorted(
                            appointments + [{"begin": begin, "finish": finish, "area": job["area"]}],
                            key=lambda x: x["begin"])
                        internal_gaps += sum(
                            max(0, nxt["begin"] - cur["finish"] -
                                max(travel,
                                    45 if area_relation(cur["area"], nxt["area"]) == 1
                                    else 90 if area_relation(cur["area"], nxt["area"]) == 2
                                    else 0))
                            for cur, nxt in zip(ordered, ordered[1:]))
                        relations.extend(area_relation(x["area"], job["area"]) for x in appointments)
                        workloads.append(sum(x["finish"] - x["begin"] for x in appointments))
                    if not valid:
                        continue
                    route_scores = [
                        route_fit(job["area"], occupied[(d, tech)], begin, finish)
                        for tech in team
                    ]
                    score = (
                        sum(1 for tech in team if finish > 1020 and not any(x['finish'] > 1020 for x in occupied[(d, tech)])),
                        max(0, finish - 1020),
                        route_day_preference(job["area"], d, job["name"]),
                        sum(same_site_gap(job, occupied[(d, tech)], begin, finish)[0] for tech in team),
                        sum(same_site_gap(job, occupied[(d, tech)], begin, finish)[1] for tech in team),
                        max(r[0] for r in route_scores),
                        sum(r[0] for r in route_scores),
                        sum(address_route_score(job, occupied[(d, tech)], begin)[0] for tech in team),
                        sum(address_route_score(job, occupied[(d, tech)], begin)[1] for tech in team),
                        sum(r[1] for r in route_scores),
                        sum(r[2] for r in route_scores),
                        0 if min(workloads) < 240 else 1,
                        min(workloads),
                        sum(workloads),
                        min(relations, default=0),
                        internal_gaps,
                        d,
                        begin,
                        team,
                    )
                    candidates.append((score, d, team, begin, finish))
        if not candidates:
            return False
        _, d, team, begin, finish = min(candidates, key=lambda item: item[0])
        record = {
            "日期": d.isoformat(), "師傅": team[0],
            "協作師傅": team[1] if len(team) > 1 else "",
            "開始": f"{begin//60:02d}:{begin%60:02d}",
            "結束": f"{finish//60:02d}:{finish%60:02d}",
            "區域": job["area"], "店家": job["name"], "第幾次": job["visit"]
        }
        for tech in team:
            occupied[(d, tech)].append({
                "begin": begin, "finish": finish, "area": job["area"],
                "job": job, "schedule_row": record
            })
        scheduled.append(record)
        return True

    for job in jobs:
        if not place_job(job):
            unplaced.append(job)
    if unplaced:
        remaining = rescue_pending(unplaced, occupied, scheduled, dates, days_off,
                                   travel, limit, area_relation, lunch_possible,
                                   end_minutes=end_minutes)
        rescued_count = len(unplaced) - len(remaining)
        if rescued_count:
            st.success(f"自動補排成功 {rescued_count} 趟：已調整其他案件日期或時段，且保留既有施工限制。")
        # If a 1/3-week pair remains incomplete after rescue, retry the
        # whole pair in weeks 2/4. The helper rolls back both visits unless
        # both replacements fit every normal scheduling restriction.
        remaining, shifted_names = shift_unplaced_pairs(
            [j for j in jobs if not j["explicit_weeks"]],
            remaining, occupied, scheduled, place_job, start)
        if shifted_names:
            st.info(f"已將 {len(shifted_names)} 家每月兩次客戶整組順延："
                    + "、".join(shifted_names[:12])
                    + ("等" if len(shifted_names) > 12 else "")
                    + "（第1、3週 → 第2、4週）。")
        remaining, fifth_names = fill_fifth_week(
            jobs, remaining, occupied, scheduled, place_job, start, dates)
        if fifth_names:
            st.info(f"第五週彈性補排完成 {len(fifth_names)} 家每月兩次客戶（施工間隔至少10天）。")
        # Transactional relocation: remove one existing booking, fit the pending
        # visit, then reinsert the displaced visit using the normal constraints.
        if start.month == 2:
            still_pending = []
            for job in remaining:
                if place_job(job):
                    continue
                moved = False
                blockers = {}
                for (d, tech), appointments in occupied.items():
                    if not (job["earliest"] <= d.day <= job["latest"]
                            and week_allowed(job, d) and d.weekday() in job["permitted"]
                            and tech in job["techs"]):
                        continue
                    for item in appointments:
                        other = item["job"]
                        if not is_songchuan(other["name"]):
                            blockers[id(other)] = other
                for other in list(blockers.values())[:12]:
                    rows_before = scheduled[:]
                    occupied_before = {key: items[:] for key, items in occupied.items()}
                    removed = {id(item["schedule_row"]) for items in occupied.values()
                               for item in items if item["job"] is other}
                    for items in occupied.values():
                        items[:] = [item for item in items if item["job"] is not other]
                    scheduled[:] = [row for row in scheduled if id(row) not in removed]
                    if place_job(job) and place_job(other):
                        moved = True
                        break
                    scheduled[:] = rows_before
                    for key, items in occupied_before.items():
                        occupied[key][:] = items
                if not moved:
                    still_pending.append(job)
            remaining = still_pending
        for job in remaining:
            reason, suggestion = pending_reason(job, dates, occupied, days_off, limit, end_minutes)
            pending.append({"店家": job["name"], "第幾次": job["visit"],
                            "原因": reason, "建議處理": suggestion})
    scheduled.sort(key=lambda x: (x["日期"], x["師傅"], x["開始"]))
    return pd.DataFrame(scheduled), pd.DataFrame(pending)

def normalize_shop_search(value):
    """店家搜尋忽略全半形、空白、常見標點差異。"""
    import unicodedata
    normalized = unicodedata.normalize("NFKC", str(value or "")).casefold()
    # 原始客戶名「崙背山侖壽司」與常見搜尋字「山崙壽司」需視為同一家。
    # 只在搜尋比對時統一異體／誤植字，不修改資料庫中的正式店名。
    normalized = normalized.translate(str.maketrans({"崙": "侖", "崘": "侖"}))
    return "".join(ch for ch in normalized if not ch.isspace() and ch not in "／/-_.,，。()（）·•")


def find_shop_rows(frame, keyword):
    if frame is None or frame.empty or "店家" not in frame.columns:
        return pd.DataFrame()
    target = normalize_shop_search(keyword)
    if not target:
        return frame.iloc[0:0].copy()
    matched = frame["店家"].fillna("").astype(str).map(
        lambda name: target in normalize_shop_search(name))
    return frame.loc[matched].copy()


def _valid_customer_date(value):
    """Validate optional manually entered ISO date without silently coercing it."""
    try:
        return date.fromisoformat(value).isoformat() == value
    except (ValueError, TypeError):
        return False


month_key = month.strftime("%Y-%m")
if st.session_state.get("active_month") != month_key:
    st.session_state["active_month"] = month_key
    st.session_state.pop("calendar_editor", None)
    st.session_state.pop("schedule_result", None)
    if configured():
        try:
            old = load_month(month_key)
            if old is not None:
                st.session_state["schedule_result"] = (pd.DataFrame(old["scheduled"]), pd.DataFrame(old["pending"]))
                st.success("已載入歷史月份：" + month_key)
        except Exception as exc:
            st.error(f"讀取歷史班表失敗：{exc}")
if not configured():
    st.warning("尚未連接 Supabase；目前班表不會永久保存。")
saved_customers = []
if configured():
    try:
        saved_customers = load_customers()
    except Exception as exc:
        st.warning("跨月資料庫尚未啟用，請建立 customer_cycles 資料表：" + str(exc))

# 每月固定客戶與跨月到期客戶都應列入「本月應排」；
# 客戶管理只顯示永久資料庫、未排班店家、跨月客戶三項功能。
monthly_customers = []
due = []
missing_dates = []
unrecognized_customers = []
for record in saved_customers:
    details = dict(record.get("details") or {})
    if not str(details.get("客戶／案場", "")).strip():
        continue
    monthly_visits = frequency(details.get("施工頻率", ""))
    if monthly_visits:
        monthly_customers.append(details)
        continue
    continuous = continuous_months(details.get("施工頻率", ""))
    if continuous:
        distance = month_distance(details.get("_首次排班月份", ""), month)
        if distance is not None and 0 <= distance < continuous:
            due.append(details)
        elif distance is None:
            missing_dates.append(record["customer_key"])
        continue
    cycle = cycle_months(details.get("施工頻率", ""))
    if not cycle:
        unrecognized_customers.append(details)
        continue
    roc_months = explicit_roc_months(details.get("可施工星期", ""), month.year)
    if roc_months is not None:
        if month.month in roc_months:
            due.append(details)
        continue
    annual_months = annual_months_from_note(details.get("特殊限制／備註", ""))
    if annual_months is not None:
        if month.month in annual_months:
            due.append(details)
        continue
    last = parse_date(record.get("last_completed"))
    if last is None:
        if details.get("_首次排班月份") == month_key:
            due.append(details)
        else:
            missing_dates.append(record["customer_key"])
    elif elapsed_months(last, month) >= cycle and elapsed_months(last, month) % cycle == 0:
        details["上次施工日期"] = last.isoformat()
        due.append(details)
monthly_visits_total = sum(frequency(r.get("施工頻率", "")) for r in monthly_customers)
# 獨立跨月名冊：所有非每月固定客戶都看得見，包含尚未到期與未排班者。
cross_month_records = [
    r for r in saved_customers
    if not frequency((r.get("details") or {}).get("施工頻率", ""))
]

tab_schedule, tab_search, tab_generate, tab_customers = st.tabs(
    ["📅 看班表", "🔍 找店家", "➕ 重新排班", "👥 客戶管理"]
)

with tab_customers:
    st.subheader("客戶管理")
    customer_database_tab, unscheduled_tab, cross_month_tab = st.tabs(
        ["① 永久客戶資料庫", "② 未排班店家列表", "③ 跨月客戶列表"]
    )

    with customer_database_tab:
        st.caption(f"永久保存 {len(saved_customers)} 家客戶。可直接手動新增或修改，不必上傳 Excel。")
        if not configured():
            st.warning("請先連接 Supabase，才能新增或修改永久客戶。")
        else:
            if st.session_state.get("customer_flash"):
                st.success(st.session_state.pop("customer_flash"))
            customer_mode = st.radio(
                "要做什麼？", ["新增客戶", "修改客戶"],
                horizontal=True, key="manual_customer_mode"
            )
            selected_record = None
            if customer_mode == "修改客戶":
                if not saved_customers:
                    st.info("資料庫尚無客戶，請先選擇「新增客戶」。")
                else:
                    edit_search = st.text_input(
                        "搜尋要修改的店家", key="manual_customer_search",
                        placeholder="輸入店名或客戶編號"
                    )
                    matches = [
                        record for record in saved_customers
                        if normalize_shop_search(edit_search) in normalize_shop_search(record["customer_key"])
                        or normalize_shop_search(edit_search) in normalize_shop_search(
                            (record.get("details") or {}).get("客戶／案場", ""))
                    ]
                    if matches:
                        selected_key = st.selectbox(
                            "選擇客戶", [r["customer_key"] for r in matches],
                            format_func=lambda key: next(
                                (str((r.get("details") or {}).get("客戶／案場") or key)
                                 + (f"（編號 {key}）" if key != str((r.get("details") or {}).get("客戶／案場") or key) else "")
                                 for r in matches if r["customer_key"] == key), str(key)),
                            key="manual_customer_selected"
                        )
                        selected_record = next(r for r in matches if r["customer_key"] == selected_key)
                    else:
                        st.info("找不到符合的客戶，請換個關鍵字。")

            if customer_mode == "新增客戶" or selected_record is not None:
                original = dict(selected_record.get("details") or {}) if selected_record else {}
                record_key = selected_record["customer_key"] if selected_record else ""
                form_prefix = "manual_edit_" + record_key if selected_record else "manual_add"
                if st.session_state.pop("customer_reset_form", None) == form_prefix:
                    for suffix in ("name", "area", "frequency", "duration", "time", "staff", "address", "service", "weekdays", "tech", "first_month", "last_completed", "notes"):
                        st.session_state.pop(form_prefix + "_" + suffix, None)
                def existing_int(field, default):
                    try:
                        return max(5 if field == "預估工時(分鐘)" else 1,
                                   min(600 if field == "預估工時(分鐘)" else 4,
                                       int(float(original.get(field, default)))))
                    except (ValueError, TypeError, OverflowError):
                        return default

                with st.form("customer_form_" + form_prefix):
                    left, right = st.columns(2)
                    with left:
                        shop_name = st.text_input(
                            "店家名稱 *", value=str(original.get("客戶／案場", record_key)),
                            key=form_prefix + "_name"
                        )
                        area = st.text_input(
                            "區域 *", value=str(original.get("區域", "")),
                            placeholder="例如：斗六、嘉義", key=form_prefix + "_area"
                        )
                        frequency_text = st.text_input(
                            "施工頻率 *", value=str(original.get("施工頻率", "每月一次")),
                            placeholder="例如：每月一次、每三個月一次、連續六個月",
                            key=form_prefix + "_frequency"
                        )
                    with right:
                        duration = st.number_input(
                            "每次工時（分鐘）", min_value=5, max_value=600, step=5,
                            value=existing_int("預估工時(分鐘)", 40),
                            key=form_prefix + "_duration"
                        )
                        time_preference = st.text_input(
                            "建議施工時間", value=str(original.get("建議施工時間", "")),
                            placeholder="例如：08:00 或 08:00-10:00",
                            key=form_prefix + "_time"
                        )
                        staff = st.number_input(
                            "每次施工人數", min_value=1, max_value=4, step=1,
                            value=existing_int("最低派工人數", 1),
                            key=form_prefix + "_staff"
                        )
                    with st.expander("其他資料（選填）", expanded=False):
                        address = st.text_input(
                            "地址", value=str(original.get("地址", "")),
                            key=form_prefix + "_address"
                        )
                        service = st.text_input(
                            "防治項目", value=str(original.get("防治項目", "")),
                            key=form_prefix + "_service"
                        )
                        weekdays = st.text_input(
                            "可施工星期",
                            value=str(original.get("可施工星期", "週一、週二、週三、週四、週五")),
                            key=form_prefix + "_weekdays"
                        )
                        fixed_tech = st.text_input(
                            "指定防治師（A／B／C／D，留空為不限）",
                            value=str(original.get("指定防治師", "")),
                            key=form_prefix + "_tech"
                        )
                        first_month = st.text_input(
                            "首次排班月份（YYYY-MM）",
                            value=str((original.get("_首次排班月份") or "") if selected_record else month_key),
                            key=form_prefix + "_first_month"
                        )
                        last_completed_text = st.text_input(
                            "上次完工日期（YYYY-MM-DD，留空表示未登記）",
                            value=str(selected_record.get("last_completed") or "") if selected_record else "",
                            key=form_prefix + "_last_completed"
                        )
                        notes = st.text_area(
                            "特殊限制／備註",
                            value=str(original.get("特殊限制／備註", "")),
                            key=form_prefix + "_notes",
                            help="週次以星期一～星期日計算，每月1日所在的週為第1週。例：2027年1月第1週是1/1～1/3、第3週是1/11～1/17。月底可寫「限定最後一週」。"
                        )
                        st.caption(
                            f"目前選擇 {month:%Y/%m} 的週次（星期一～星期日）："
                            + "｜".join(
                                f"第{week}週 {first}～{last}日"
                                for week, first, last in month_week_ranges(month)
                            )
                        )
                        st.caption("備註寫「限定第1、3週」且每月兩次，優先排第1、3週；若第1週沒有平日，或撞班、師傅休假、客戶時段限制導致原週次排不齊，會嘗試整組順延第2、4週。兩趟都排得進去才會順延，否則保留原班表及待排項目。")
                    submitted = st.form_submit_button(
                        "儲存修改" if selected_record else "新增客戶",
                        type="primary"
                    )
                if submitted:
                    import re
                    name = shop_name.strip()
                    freq = frequency_text.strip()
                    first = first_month.strip()
                    last_text = last_completed_text.strip()
                    fixed_tech = "" if fixed_tech.strip() in ("不指定", "不限", "無指定", "無") else fixed_tech
                    duplicate = next(
                        (r for r in saved_customers
                         if r["customer_key"] != record_key
                         and (normalize_shop_search(name) == normalize_shop_search(r["customer_key"])
                              or normalize_shop_search(name) == normalize_shop_search(
                                  (r.get("details") or {}).get("客戶／案場", "")))),
                        None
                    ) if name else None
                    if not name or not area.strip() or not freq:
                        st.error("請填寫店家名稱、區域及施工頻率。")
                    elif duplicate:
                        st.error("已有相同店名的客戶，請改用「修改客戶」，避免重複建立。")
                    elif first and not re.fullmatch(r"\d{4}-(0[1-9]|1[0-2])", first):
                        st.error("首次排班月份請填 YYYY-MM，例如 2026-12。")
                    elif continuous_months(freq) and not first:
                        st.error("連續施工客戶必須填寫首次排班月份。")
                    elif last_text and not re.fullmatch(r"\d{4}-\d{2}-\d{2}", last_text):
                        st.error("上次完工日期請填 YYYY-MM-DD，例如 2026-11-10。")
                    elif last_text and not _valid_customer_date(last_text):
                        st.error("上次完工日期不是有效日期，請重新確認。")
                    elif fixed_tech.strip().upper() not in ("", "A", "B", "C", "D"):
                        st.error("指定防治師請填 A、B、C、D，或留空。")
                    elif parse_limited_weeks(notes)[1]:
                        st.error("限定週次備註有誤：" + parse_limited_weeks(notes)[1])
                    else:
                        details = dict(original)
                        crew = 2 if is_songchuan(name) else required_staff(name, staff)
                        details.update({
                            "客戶／案場": name,
                            "區域": area.strip(),
                            "施工頻率": freq,
                            "預估工時(分鐘)": str(duration),
                            "建議施工時間": time_preference.strip(),
                            "_手動施工時間": True,
                            "最低派工人數": str(crew),
                            "地址": address.strip(),
                            "防治項目": service.strip(),
                            "可施工星期": weekdays.strip(),
                            "指定防治師": fixed_tech.strip().upper(),
                            "_首次排班月份": first,
                            "特殊限制／備註": notes.strip(),
                        })
                        try:
                            upsert_customers([{
                                "customer_key": record_key or name,
                                "details": details,
                                "last_completed": last_text or None,
                            }])
                            persisted = next((r for r in load_customers() if r["customer_key"] == (record_key or name)), None)
                            if persisted is None:
                                raise RuntimeError("客戶寫入後找不到資料。")
                            actual = persisted.get("details") or {}
                            mismatches = [field for field, value in details.items() if actual.get(field) != value]
                            if (persisted.get("last_completed") or "") != last_text:
                                mismatches.append("上次完工日期")
                            if mismatches:
                                raise RuntimeError("寫入後讀回不一致：" + "、".join(mismatches))
                            st.session_state["customer_reset_form"] = form_prefix
                            st.session_state["customer_flash"] = (
                                f"已更新並驗證永久資料庫：{name}。既有班表需重新產生才會套用。" if selected_record else f"已新增並驗證：{name}"
                            )
                            st.rerun()
                        except Exception as exc:
                            st.error("儲存失敗：" + str(exc))
                st.caption("松川精密固定由同一組兩位師傅施工；益壽每次至少兩位。修改客戶不會覆蓋已儲存的歷史班表。")

    with unscheduled_tab:
        st.caption(f"查看 {month:%Y 年 %m 月} 尚未安排的店家；每月需施工多次的客戶也會檢查是否排齊。")
        current_schedule, current_pending = st.session_state.get(
            "schedule_result", (pd.DataFrame(), pd.DataFrame())
        )
        has_month_schedule = "schedule_result" in st.session_state
        if not has_month_schedule:
            st.info("本月尚未建立班表。以下可查看需要安排的客戶，請到「重新排班」建立班表。")
        scheduled_names = (
            current_schedule["店家"].fillna("").astype(str).map(normalize_shop_search).value_counts().to_dict()
            if not current_schedule.empty and "店家" in current_schedule.columns else {}
        )
        pending_names = (
            current_pending["店家"].fillna("").astype(str).map(normalize_shop_search).value_counts().to_dict()
            if not current_pending.empty and "店家" in current_pending.columns else {}
        )
        unscheduled_rows = []
        for record in saved_customers:
            details = record.get("details") or {}
            name = str(details.get("客戶／案場") or record["customer_key"]).strip()
            if not name:
                continue
            key = normalize_shop_search(name)
            scheduled_count = scheduled_names.get(key, 0)
            pending_count = pending_names.get(key, 0)
            freq = str(details.get("施工頻率", ""))
            monthly_count = frequency(freq)
            if monthly_count:
                due_count = monthly_count
                due_status = "本月應排"
            else:
                info = cross_month_info(record, month, cycle_months)
                due_count = 1 if info["是否本月應排"] else 0
                due_status = info["本月狀態"]
            if scheduled_count >= due_count and (scheduled_count > 0 or due_count == 0) and not pending_count:
                if scheduled_count > 0:
                    continue
            if pending_count:
                status = "待排／待確認"
            elif due_count > scheduled_count:
                status = "未排齊" if scheduled_count else "本月應排"
            elif "待確認" in due_status:
                status = "待確認"
            else:
                status = "尚未到期／已結束"
            unscheduled_rows.append({
                "店家": name,
                "區域": details.get("區域", ""),
                "施工頻率": freq,
                "狀態": status,
                "已排趟數": scheduled_count,
                "本月應排趟數": due_count,
                "待排趟數": pending_count,
                "備註": details.get("特殊限制／備註", ""),
            })
        unscheduled_search, unscheduled_status = st.columns([2, 1])
        with unscheduled_search:
            unscheduled_keyword = st.text_input(
                "搜尋未排班店家", key="unscheduled_customer_search",
                placeholder="輸入店家名稱"
            )
        with unscheduled_status:
            unscheduled_filter = st.selectbox(
                "篩選狀態", ["需要處理", "全部未排", "本月應排／未排齊", "待確認", "尚未到期／已結束"],
                key="unscheduled_customer_filter"
            )
        filtered_unscheduled = []
        for item in unscheduled_rows:
            if unscheduled_keyword.strip() and normalize_shop_search(unscheduled_keyword) not in normalize_shop_search(item["店家"]):
                continue
            status = item["狀態"]
            if unscheduled_filter == "需要處理" and status not in ("待排／待確認", "本月應排", "未排齊", "待確認"):
                continue
            if unscheduled_filter == "本月應排／未排齊" and status not in ("本月應排", "未排齊", "待排／待確認"):
                continue
            if unscheduled_filter == "待確認" and "待確認" not in status:
                continue
            if unscheduled_filter == "尚未到期／已結束" and status != "尚未到期／已結束":
                continue
            filtered_unscheduled.append(item)
        st.caption(f"符合條件 {len(filtered_unscheduled)} 家；切換「全部未排」可查看未到期的客戶。")
        if filtered_unscheduled:
            st.dataframe(
                pd.DataFrame(filtered_unscheduled), hide_index=True, use_container_width=True
            )
        else:
            st.success("目前沒有符合條件的未排班店家。")

    with cross_month_tab:
        st.caption(f"跨月客戶共 {len(cross_month_records)} 家。施工月份依週期及完工紀錄判斷，備註月份僅供核對。")
        cross_left, cross_right = st.columns([2, 1])
        with cross_left:
            cross_keyword = st.text_input(
                "搜尋跨月客戶", key="cross_month_keyword", placeholder="例如：益壽、松川"
            )
        with cross_right:
            cross_filter = st.selectbox(
                "本月狀態", ["全部", "本月應排", "待確認", "尚未到期／已結束"],
                key="cross_month_filter"
            )
        cross_rows = []
        for record in cross_month_records:
            details = record.get("details") or {}
            name = str(details.get("客戶／案場") or record["customer_key"])
            info = cross_month_info(record, month, cycle_months)
            status = info["本月狀態"]
            if cross_keyword.strip() and normalize_shop_search(cross_keyword) not in normalize_shop_search(name + " " + str(record["customer_key"])):
                continue
            if cross_filter == "本月應排" and not info["是否本月應排"]:
                continue
            if cross_filter == "待確認" and "待確認" not in status:
                continue
            if cross_filter == "尚未到期／已結束" and (info["是否本月應排"] or "待確認" in status):
                continue
            cross_rows.append({
                "店家": name,
                "區域": details.get("區域", ""),
                "施工頻率": details.get("施工頻率", ""),
                "預計施工月份": info["預計施工月份"],
                "本月狀態": status,
                "上次完工": record.get("last_completed") or "未登記",
                "最低派工人數": details.get("最低派工人數", "1"),
                "施工備註": details.get("特殊限制／備註", ""),
            })
        st.caption(f"符合條件 {len(cross_rows)} 家")
        if cross_rows:
            st.dataframe(pd.DataFrame(cross_rows), hide_index=True, use_container_width=True)
        else:
            st.info("目前沒有符合條件的跨月客戶。")


with tab_generate:
    st.subheader("重新排班")
    st.caption("預設使用永久客戶資料庫；需要調整下班時間或休假時，請開啟上方「排班設定」。重新排班會覆蓋該月原班表；若新結果已排趟數明顯少於現行版，會先擋下並要求確認，不會直接覆蓋。")
    with st.expander("查看完整排班規則", expanded=False):
        st.write(f"週一至週五預設 08:00 開始施工，客戶指定早班可提早；首案不加通勤緩衝，僅案場間保留交通時間。優先 17:00 前完工；以完成案件為優先，必要時可延長至 {day_end_minutes//60:02d}:{day_end_minutes%60:02d}。11:00–14:30 保留至少 30 分鐘午休。")
        st.write("同區域優先，依指定配線表優先集中同日、同半天；員林優先週一，北港鬥牛牛排館固定週二。路線為偏好，並依完整地址的街道及門牌接近程度優先集中；未取得實際車程時保留原交通緩衝，不會覆蓋客戶施工時段、休假、週次或人力限制。")
        st.dataframe(pd.DataFrame(route_guidance_rows()), hide_index=True, use_container_width=True)
        st.caption("大埤、小東／新光、竹山＋信義等先作候選；憶滿樓、湖山水庫、永光、古坑休息站、麥寮橋頭／後安、四湖百鴻、口湖三井仍須核對門牌及車程。")
        st.write("鄰近區域暫留至少 45 分鐘、其他跨區至少 90 分鐘。交通緩衝僅為估算，正式派工請核對實際地址；未排入案件列入待排。")
        st.write("益壽國際各案場每次至少兩位師傅；松川精密所有當月據點固定同一天、全程只由同一組兩位師傅依序施工，不得拆成兩組四人。")
        st.write("限定週次以星期一到星期日計算，每月1日所在週為第1週。備註明確限定第1、3週的客戶永遠不自動順延，排不進就列待排請人工確認。沒有明確限定的每月兩次客戶，系統預設排第1、3週；若第1週沒有實際可施工日（扣除週末與假日），排班開始前就整組改排第2、4週；若因撞班、師傅休假、指定時段等限制而無法排齊，補排後會嘗試兩趟整組改到第2、4週。兩趟都能安排才順延，不允許第1、4週或第2、3週混排；仍無法排齊則保留原班表並列待排。")
        st.write("松川精密廠內各處預留 5 分鐘移動，並保留至少 30 分鐘午休。原建議 08:00–10:00，兩人施工若不足可暫排至 14:00，但超時時段須先向客戶確認；若無法同日完成則列待排。")
    def persist_generated(result):
        """Save a regenerated schedule with overwrite protection.

        A materially worse result (far fewer scheduled visits than the
        saved schedule) is NOT written automatically; it is held for an
        explicit confirmation below. The saved snapshot is re-checked
        right before writing so a concurrent edit is not silently lost.
        """
        if not configured():
            st.session_state["schedule_result"] = result
            st.warning("尚未連接資料庫，本次排班只顯示、未永久保存。")
            return
        existing = load_month(month_key)
        existing_count = len((existing or {}).get("scheduled") or [])
        allowed, reason = overwrite_decision(existing_count, len(result[0]))
        if not allowed:
            st.session_state["pending_overwrite"] = (
                month_key, result, existing)
            st.error(reason)
            return
        latest = load_month(month_key)
        if (existing is None) != (latest is None) or (
                existing is not None and not matches_saved_snapshot(
                    latest, pd.DataFrame(existing.get("scheduled") or []),
                    pd.DataFrame(existing.get("pending") or []))):
            st.error("這個月份的正式班表剛被其他人修改，沒有儲存。請重新整理後再產生排班。")
            return
        save_month(month_key, result[0], result[1])
        st.session_state.pop("pending_overwrite", None)
        st.session_state["schedule_result"] = result
        st.success(f"{month_key} 已儲存：已排 {len(result[0])} 趟、待排 {len(result[1])} 趟。")

    pending_overwrite = st.session_state.get("pending_overwrite")
    if pending_overwrite and pending_overwrite[0] == month_key:
        _mk, held_result, held_existing = pending_overwrite
        st.warning(
            f"待確認覆蓋：新排班已排 {len(held_result[0])} 趟、待排 {len(held_result[1])} 趟；"
            f"目前已儲存版本已排 {len((held_existing or {}).get('scheduled') or [])} 趟。"
            "尚未覆蓋正式班表。")
        confirm_col, cancel_col = st.columns(2)
        if confirm_col.button("確認覆蓋正式班表", key="confirm_overwrite"):
            try:
                latest = load_month(month_key)
                if held_existing is not None and (
                        latest is None or not matches_saved_snapshot(
                            latest,
                            pd.DataFrame(held_existing.get("scheduled") or []),
                            pd.DataFrame(held_existing.get("pending") or []))):
                    st.session_state.pop("pending_overwrite", None)
                    st.error("正式班表已變更，已取消覆蓋。請重新整理後再產生排班。")
                else:
                    save_month(month_key, held_result[0], held_result[1])
                    st.session_state.pop("pending_overwrite", None)
                    st.session_state["schedule_result"] = held_result
                    st.success(f"{month_key} 已覆蓋儲存：已排 {len(held_result[0])} 趟、待排 {len(held_result[1])} 趟。")
                    st.rerun()
            except Exception as exc:
                st.error("覆蓋儲存失敗：" + str(exc))
        if cancel_col.button("取消，保留原班表", key="cancel_overwrite"):
            st.session_state.pop("pending_overwrite", None)
            st.info("已取消覆蓋，正式班表維持原版。")
            st.rerun()

    source = st.radio("本次排班資料來源", ["已儲存客戶（不用上傳）", "本次上傳的 Excel"],
                      horizontal=True, index=0 if saved_customers else 1)
    with st.expander("匯入 Excel／CSV｜新增或更新客戶時使用"):
        files = st.file_uploader("一次匯入多個客戶 Excel（.xlsx）或 CSV",
                                 type=["xlsx", "csv"], accept_multiple_files=True)
    stored_df = pd.DataFrame([dict(r.get("details") or {}) for r in saved_customers]) if saved_customers else pd.DataFrame()
    if not stored_df.empty:
        completed_lookup = {r["customer_key"]: r.get("last_completed") for r in saved_customers}
        if "上次施工日期" not in stored_df.columns:
            stored_df["上次施工日期"] = ""
        stored_df["上次施工日期"] = stored_df.apply(
            lambda r: completed_lookup.get(customer_key(r)) or r.get("上次施工日期", ""), axis=1)
        if "_首次排班月份" not in stored_df.columns:
            stored_df["_首次排班月份"] = month_key

    # 將「永久客戶資料庫」的應排名單和產生按鈕放在一起；
    # 不必重新上傳 Excel，且每月固定客戶不依賴上次完工日期。
    if source == "已儲存客戶（不用上傳）":
        st.caption(f"{month:%Y 年 %m 月}｜排班預覽")
        selected_customers = monthly_customers if monthly_only else monthly_customers + due
        st.caption(
            f"永久資料庫：每月固定 {len(monthly_customers)} 家（{monthly_visits_total} 趟），"
            f"跨月本月到期 {len(due)} 家；本次將安排 {len(selected_customers)} 家。"
        )
        if monthly_only and due:
            st.caption("如要同時安排跨月到期與連續施工客戶，請取消上方「本次只排每月固定客戶」勾選。")
        if missing_dates:
            st.warning(f"另有 {len(missing_dates)} 家跨月客戶尚未登記上次完工，未判定本月是否應排。"
                       "請到「客戶管理 → 跨月客戶列表」核對；這些客戶沒有從資料庫消失。")
        if selected_customers:
            with st.expander(f"查看 {month:%Y/%m} 本次應排的 {len(selected_customers)} 家客戶"):
                preview = pd.DataFrame(selected_customers).copy()
                preview["排班類型"] = ["每月固定"] * len(monthly_customers) + (
                    [] if monthly_only else ["跨月到期"] * len(due))
                show_cols = [c for c in ["客戶／案場", "施工頻率", "區域", "建議施工時間", "特殊限制／備註", "排班類型"] if c in preview.columns]
                st.dataframe(preview[show_cols], use_container_width=True, hide_index=True)
            if st.button(f"📅 產生 {month:%Y 年 %m 月} 排班（永久客戶資料庫）",
                         type="primary", key="generate_saved_month"):
                st.session_state.pop("calendar_editor", None)
                result = allocate(pd.DataFrame(selected_customers), month, buffer, max_jobs, leave, day_end_minutes, include_e=include_e)
                try:
                    persist_generated(result)
                except Exception as exc:
                    st.error("排班儲存失敗：" + str(exc))
        else:
            st.warning("本月沒有符合目前勾選條件的客戶。請檢查客戶施工頻率，或取消「只排每月固定客戶」。")
        if unrecognized_customers:
            with st.expander(f"⚠ {len(unrecognized_customers)} 家施工頻率無法辨識，未自動安排"):
                unknown = pd.DataFrame(unrecognized_customers)
                st.dataframe(unknown[[c for c in ["客戶／案場", "施工頻率"] if c in unknown.columns]],
                             hide_index=True, use_container_width=True)

    LEGACY_COLUMNS = ["客戶編號", "客戶／案場", "地址", "地址查詢狀態", "區域", "防治項目", "施工頻率", "可施工星期", "原始施工時間"]

    def import_customer_sheet(uploaded):
        """支援標準欄名表及舊版九欄、無標題的排班時間表。"""
        is_excel = uploaded.name.lower().endswith(".xlsx")
        raw = (pd.read_excel(uploaded, header=None, dtype=str, engine="openpyxl")
               if is_excel else pd.read_csv(uploaded, header=None, dtype=str, encoding="utf-8-sig"))
        raw = raw.fillna("")
        if raw.empty:
            return pd.DataFrame()
        first = [str(x).strip() for x in raw.iloc[0].tolist()]
        if {"客戶／案場", "施工頻率", "區域"}.issubset(set(first)):
            raw.columns = first
            frame = raw.iloc[1:].copy()
        elif len(raw.columns) == 9:
            raw.columns = LEGACY_COLUMNS
            frame = raw.copy()
            # 舊表最後一欄有單一時間、時間區間和文字備註；只自動採用單一 HH:MM。
            import re
            def single_time(value):
                value = str(value).strip()
                match = re.fullmatch(r"(\\d{1,2}):(\\d{2})(?::00)?", value)
                if not match: return ""
                hour, minute = int(match.group(1)), int(match.group(2))
                return f"{hour:02d}:{minute:02d}" if hour < 24 and minute < 60 else ""
            frame["建議施工時間"] = frame["原始施工時間"].map(single_time)
            frame["預估工時(分鐘)"] = "60"
            frame["工時來源"] = "預設60分鐘，請確認"
        else:
            raise ValueError("無法辨識欄位：請使用有標題的標準 Excel，或九欄無標題的排班時間表")
        frame.columns = frame.columns.astype(str).str.strip()
        frame = frame.fillna("")
        frame = frame[frame["客戶／案場"].astype(str).str.strip().ne("")].copy()
        if "預估工時(分鐘)" not in frame.columns:
            frame["預估工時(分鐘)"] = "60"
            frame["工時來源"] = "預設60分鐘，請確認"
        return frame.reset_index(drop=True)

    if files:
        frames = []
        for uploaded in files:
            try:
                frame = import_customer_sheet(uploaded)
                frames.append((uploaded.name, frame))
            except Exception as exc:
                st.error(f'{uploaded.name} 無法讀取：{exc}')
        required = {'客戶／案場', '區域', '施工頻率', '預估工時(分鐘)'}
        valid = []
        for filename, frame in frames:
            missing_cols = required - set(frame.columns)
            if missing_cols:
                st.warning(f'{filename} 缺少欄位：{chr(12289).join(sorted(missing_cols))}；已略過')
            else:
                valid.append(frame)
                st.success(f'{filename}：讀取 {len(frame)} 筆')
                if "工時來源" in frame.columns:
                    st.warning("這份舊格式沒有施工工時欄，暫以每案 60 分鐘匯入；請先確認工時。複雜時間備註已保留在「原始施工時間」，不會擅自設定固定開工時間。")
        if not valid:
            st.error('沒有符合必要欄位的檔案，請檢查 Excel 第一個工作表。')
            st.stop()
        df = pd.concat(valid, ignore_index=True)
        if configured() and st.button("💾 儲存這批 Excel 客戶到永久資料庫"):
            try:
                previous_records = {r["customer_key"]: r for r in saved_customers}
                records = []
                for _, customer in df.iterrows():
                    key = customer_key(customer)
                    if not key: continue
                    previous = previous_records.get(key, {})
                    details = {str(k): str(v) for k, v in customer.items()}
                    details["_首次排班月份"] = (previous.get("details") or {}).get("_首次排班月份") or month_key
                    # Explicit manual time edits take precedence over subsequent Excel imports.
                    previous_details = previous.get("details") or {}
                    if previous_details.get("_手動施工時間") is True or str(previous_details.get("_手動施工時間", "")).lower() == "true":
                        details["建議施工時間"] = previous_details.get("建議施工時間", "")
                        details["_手動施工時間"] = True
                    # Reimporting Excel must not erase permanent crew-size requirements.
                    if not str(details.get("最低派工人數", "")).strip():
                        existing_minimum = (previous.get("details") or {}).get("最低派工人數")
                        if existing_minimum is not None:
                            details["最低派工人數"] = str(existing_minimum)
                    imported_last = parse_date(customer.get("上次施工日期", ""))
                    records.append({"customer_key": key, "details": details,
                                    "last_completed": (parse_date(previous.get("last_completed")) or imported_last).isoformat() if (parse_date(previous.get("last_completed")) or imported_last) else None})
                if records:
                    upsert_customers(records)
                    st.success(f"已永久保存／更新 {len(records)} 家客戶；下次不用上傳 Excel。")
                    st.rerun()
                else:
                    st.warning("Excel 沒有可儲存的客戶")
            except Exception as exc:
                st.error("客戶資料儲存失敗：" + str(exc))
        if due and not monthly_only:
            keys = {customer_key(r) for _, r in df.iterrows()}
            extra = [r for r in due if customer_key(r) not in keys]
            if extra:
                df = pd.concat([df, pd.DataFrame(extra)], ignore_index=True)
                st.info(f"已自動帶入 {len(extra)} 家跨月客戶")
        st.caption(f'已合併 {len(valid)} 個檔案，共 {len(df)} 筆。請留意重複資料不會自動去除。')
        required = {"客戶／案場", "區域", "施工頻率", "預估工時(分鐘)"}
        if missing := required - set(df.columns):
            st.error("缺少必要欄位：" + "、".join(sorted(missing)))
            st.stop()
        st.write(f"匯入 {len(df)} 筆資料")
        if monthly_only:
            monthly_mask = df["施工頻率"].map(frequency).gt(0)
            monthly_df = df.loc[monthly_mask].copy()
            st.info(f"本次只排每月固定客戶：{len(monthly_df)} 家；暫不安排其他 {len(df) - len(monthly_df)} 家（不列入待排）。")
            df_for_schedule = monthly_df
        else:
            df_for_schedule = df
        if source == "已儲存客戶（不用上傳）":
            st.caption("目前選擇永久資料庫，請使用上方「產生本月排班（永久客戶資料庫）」按鈕；Excel 不會取代資料庫名單。")
        if source == "本次上傳的 Excel" and st.button("產生試排班", type="primary"):
            st.session_state.pop("calendar_editor", None)
            result = allocate(df_for_schedule, month, buffer, max_jobs, leave, day_end_minutes, include_e=include_e)
            try:
                persist_generated(result)
            except Exception as exc:
                st.error(f"資料庫儲存失敗：{exc}")
    if not files and due and not monthly_only and source != "已儲存客戶（不用上傳）":
        st.info(f"本月有 {len(due)} 家跨月客戶，無須重新上傳 Excel。")
        if st.button("產生跨月客戶試排班"):
            result = allocate(pd.DataFrame(due), month, buffer, max_jobs, leave, day_end_minutes, include_e=include_e)
            try:
                persist_generated(result)
            except Exception as exc:
                st.error("儲存失敗：" + str(exc))

raw_scheduled, pending = st.session_state.get("schedule_result", (pd.DataFrame(), pd.DataFrame()))
scheduled = raw_scheduled
if "schedule_result" in st.session_state:
    week_limits = {}
    paired_week_limits = {}
    for record in saved_customers:
        details = record.get("details") or {}
        weeks, week_error = parse_limited_weeks(details.get("特殊限制／備註", ""))
        explicit_weeks = bool(weeks)
        if frequency(details.get("施工頻率", "")) == 2 and not weeks and not week_error:
            weeks = default_twice_monthly_weeks(month)
        if weeks and not week_error:
            customer_name = str(details.get("客戶／案場") or record["customer_key"]).strip()
            week_limits[customer_name] = weeks
            visits = frequency(details.get("施工頻率", ""))
            if visits > 1:
                # Same explicit/default distinction as allocate(): explicit
                # limits never gain a shifted alternate in manual edits or
                # region clustering either.
                base = visit_week_limits(weeks, visits, month,
                                         explicit=explicit_weeks)
                alternate = shifted_visit_week_limits(
                    weeks, visits, month, explicit=explicit_weeks)
                if not explicit_weeks and visits == 2 and month.month != 2:
                    plans = {(next(iter(base[0])), next(iter(base[1])))}
                    if alternate:
                        plans.add((2, 4))
                    plans.update(fifth_week_pairs(month))
                    paired_week_limits[customer_name] = plans
                    for visit_num in (1, 2):
                        week_limits[(customer_name, visit_num)] = {
                            pair[visit_num - 1] for pair in plans}
                else:
                    for visit_num, allowed_weeks in enumerate(base, start=1):
                        if alternate:
                            allowed_weeks = allowed_weeks | alternate[visit_num - 1]
                        week_limits[(customer_name, visit_num)] = allowed_weeks
                    if alternate:
                        paired_week_limits[customer_name] = {(1, 3), (2, 4)}
    # Manual edits affect only this month's saved schedule.
    import hashlib
    import re
    from collections import Counter
    fields = ["日期", "師傅", "協作師傅", "開始", "結束", "區域", "店家", "第幾次"]
    scheduled = raw_scheduled.reset_index(drop=True).copy()
    for field in fields:
        if field not in scheduled.columns:
            scheduled[field] = ""
    scheduled["協作師傅"] = scheduled["協作師傅"].fillna("")
    revision = hashlib.sha256(scheduled.to_json(force_ascii=False).encode("utf-8")).hexdigest()[:16]
    customer_records = {
        str(r["customer_key"]): r.get("details") or {}
        for r in saved_customers
    }

    details_customers = {str(v.get("客戶／案場") or key).strip(): v for key, v in customer_records.items()}

    def visit_key(row):
        try:
            visit = int(float(row.get("第幾次", 0)))
        except (ValueError, TypeError):
            visit = 0
        return (str(row.get("店家", "")).strip(), visit)

    def persist_manual(candidate, next_pending, receipt=None, detail_draft_key=None,
                       check_snapshot=False):
        candidate = candidate.reset_index(drop=True)
        if not candidate.empty and not candidate["日期"].astype(str).str.fullmatch(
                f"{month:%Y-%m}-[0-9]{{2}}", na=False).all():
            st.error("施工日期必須在目前班表月份內。")
            return
        # Existing auto-generated warnings must not prevent unrelated repairs.
        # Newly introduced warnings still block the save.
        def normalized(issue):
            return re.sub(r"^第 \d+ 列：", "", issue)
        old_issues = validate_schedule(scheduled, leave, buffer, max_jobs,
                                       day_end_minutes, week_limits, paired_week_limits)
        new_issues = validate_schedule(candidate, leave, buffer, max_jobs,
                                       day_end_minutes, week_limits, paired_week_limits)
        remaining = Counter(normalized(x) for x in old_issues)
        introduced = []
        for issue in new_issues:
            key = normalized(issue)
            if remaining[key] > 0:
                remaining[key] -= 1
            else:
                introduced.append(issue)
        if introduced:
            st.error("發現新增排班衝突，未儲存修改。")
            for issue in introduced[:50]:
                st.write("• " + issue)
            return
        if not configured():
            st.warning("尚未設定資料庫，修改無法永久保存。")
            return
        try:
            candidate = candidate.sort_values(["日期", "師傅", "開始"]).reset_index(drop=True)
            if receipt is not None or detail_draft_key is not None or check_snapshot:
                latest = load_month(month_key)
                if latest is None or not matches_saved_snapshot(latest, raw_scheduled, pending):
                    st.error("這個月份的正式班表已變更，沒有儲存。請重新整理頁面，再選一次要修改的趟次。")
                    return
            save_month(month_key, candidate, next_pending)
            st.session_state["schedule_result"] = (candidate.copy(), next_pending.copy())
            st.session_state["unified_saved_month"] = month_key
            st.session_state.pop("quick_visit_receipt", None)
            if detail_draft_key is not None:
                st.session_state.pop(detail_draft_key, None)
                reset = f"details_edit_reset_{month_key}"
                st.session_state[reset] = st.session_state.get(reset, 0) + 1
            if receipt is not None:
                st.session_state.pop(f"quick_visit_preview_{month_key}", None)
                st.session_state.pop(f"quick_visit_resume_{month_key}", None)
                st.session_state[f"manual_day_{month_key}"] = receipt["after"]["日期"]
                st.session_state[f"manual_tech_{month_key}"] = "全部"
                st.session_state[f"manual_shop_{month_key}"] = ""
                st.session_state["quick_visit_receipt"] = (month_key, receipt)
        except Exception as exc:
            st.error(f"儲存失敗：{exc}")
            return
        st.rerun()


with tab_search:
    st.subheader("搜尋店家")
    show_quick_visit_receipt(month_key, "search")
    search_shop = st.text_input("輸入店家名稱（可輸入部分名稱）", key="shop_search", placeholder="例如：全聯")
    search_all_months = st.checkbox("包含其他已儲存月份", value=True, key="shop_search_all")
    if search_shop.strip():
        keyword = search_shop.strip()
        found = find_shop_rows(scheduled, keyword)
        pending_found = find_shop_rows(pending, keyword)
        if not found.empty:
            found["排班月份"] = month_key
        if not pending_found.empty:
            pending_found["排班月份"] = month_key
        searched_months = {month_key}
        lookup_failures = []
        if search_all_months and configured():
            try:
                for entry in list_months():
                    other_month = str(entry.get("month", ""))
                    if not other_month or other_month in searched_months:
                        continue
                    searched_months.add(other_month)
                    try:
                        saved = load_month(other_month)
                        if not saved:
                            continue
                        extra_scheduled = find_shop_rows(pd.DataFrame(saved.get("scheduled") or []), keyword)
                        extra_pending = find_shop_rows(pd.DataFrame(saved.get("pending") or []), keyword)
                        if not extra_scheduled.empty:
                            extra_scheduled["排班月份"] = other_month
                            found = pd.concat([found, extra_scheduled], ignore_index=True)
                        if not extra_pending.empty:
                            extra_pending["排班月份"] = other_month
                            pending_found = pd.concat([pending_found, extra_pending], ignore_index=True)
                    except Exception as exc:
                        lookup_failures.append(f"{other_month}：{exc}")
            except Exception as exc:
                lookup_failures.append(f"無法取得月份清單：{exc}")
        if not found.empty:
            st.success(f"找到 {len(found)} 筆已排班紀錄")
            display_cols = [c for c in ["店家", "排班月份", "日期", "開始", "結束", "師傅", "協作師傅", "區域", "第幾次"] if c in found.columns]
            sort_cols = [c for c in ["日期", "開始"] if c in found.columns]
            shown = found[display_cols]
            current_rows = find_shop_rows(scheduled, keyword)
            if not current_rows.empty and "schedule_result" in st.session_state:
                show_quick_visit_editor(current_rows, scheduled, pending, month, revision, persist_manual)
            elif not found.empty:
                st.caption("如要修改其他月份，先切到該月份，再搜尋要改的店家。")
            st.dataframe(shown.sort_values(sort_cols) if sort_cols else shown, use_container_width=True, hide_index=True)
        if not pending_found.empty:
            st.warning(f"另有 {len(pending_found)} 筆待排／待確認")
            st.dataframe(pending_found, use_container_width=True, hide_index=True)
        # Search the permanent customer registry too. A customer with no
        # scheduled visits must still be findable by name.
        matching_customers = [
            r for r in saved_customers
            if normalize_shop_search(keyword) in normalize_shop_search(r["customer_key"])
            or normalize_shop_search(keyword) in normalize_shop_search(
                (r.get("details") or {}).get("客戶／案場", ""))
        ]
        if matching_customers:
            st.info(f"永久客戶資料庫另找到 {len(matching_customers)} 家（不代表已排入班表）")
            registry_rows = []
            for r in matching_customers:
                details = r.get("details") or {}
                last = parse_date(r.get("last_completed"))
                freq = details.get("施工頻率", "")
                if frequency(freq):
                    status = "每月固定客戶；請查看是否已產生本月班表"
                elif cycle_months(freq) and last is None:
                    status = "跨月客戶，尚未登記上次完工；本月是否到期需確認"
                    if monthly_only:
                        status += "；目前只排每月固定客戶"
                elif cycle_months(freq):
                    months_since = elapsed_months(last, month)
                    status = ("本月週期到期" if months_since >= cycle_months(freq)
                              and months_since % cycle_months(freq) == 0
                              else "依完工日期計算，本月尚未到期")
                    if monthly_only:
                        status += "；目前只排每月固定客戶"
                else:
                    status = "施工頻率尚無法辨識"
                registry_rows.append({
                    "客戶": r["customer_key"], "施工頻率": freq,
                    "上次完工": r.get("last_completed") or "未登記",
                    "本月狀態": status,
                    "最低派工人數": details.get("最低派工人數", "1"),
                    "施工備註": details.get("特殊限制／備註", "")
                })
            st.dataframe(pd.DataFrame(registry_rows), hide_index=True, use_container_width=True)
        if lookup_failures:
            st.warning(f"部分歷史月份無法查詢（{len(lookup_failures)} 個），結果可能不完整。")
        if found.empty and pending_found.empty:
            if matching_customers:
                st.warning("查得到這家永久客戶，但目前搜尋的月份沒有已排班或待排紀錄。"
                           "請檢查上次完工日期、施工頻率及是否勾選「只排每月固定客戶」。")
            elif search_all_months and configured() and not lookup_failures:
                st.info(f"已查詢 {len(searched_months)} 個月份，沒有符合的店家；請嘗試縮短關鍵字。")
            else:
                st.info("目前查詢範圍沒有符合的店家；請確認月份、資料庫連線或縮短關鍵字。")

with tab_schedule:
    st.subheader(f"{month:%Y 年 %m 月} 班表")
    if "schedule_result" not in st.session_state:
        st.info("這個月份還沒有班表。請切換到「重新排班」建立，或從左側歷史月份查看。")
    else:
        show_quick_visit_receipt(month_key, "schedule")
        if st.session_state.get("unified_saved_month") == month_key:
            if not st.session_state.get("quick_visit_receipt"):
                st.success("班表修改已儲存，月曆已更新。")
            del st.session_state["unified_saved_month"]
        metrics = st.columns(3)
        metrics[0].metric("已排工作", f"{len(scheduled)} 趟")
        metrics[1].metric("待排／待確認", f"{len(pending)} 趟")
        has_e = any(scheduled.get(col, pd.Series(dtype=str)).fillna("").astype(str).str.strip().str.upper().eq("E").any() for col in ("師傅", "協作師傅"))
        metrics[2].metric("排班師傅", "A · B · C · D" + (" · E" if has_e else ""))
        if not pending.empty:
            st.warning(f"還有 {len(pending)} 趟待排或待確認，請展開下方待排清單。")
        with st.expander("🧭 同地區集中整理（不用重新排班）", expanded=False):
            st.caption(
                "直接整理目前已儲存的班表：把落單的店家移到同一地區已有的那一天、"
                "同一位師傅，例如崙背的店盡量集中在崙背那天。不會重新排班、"
                "不會動待排清單；每趟最多移動一次，並保留客戶可施工星期、"
                "施工時段、指定師傅、限定週次、休假、午休與交通緩衝。"
                "先預覽每一趟的異動，確認後才儲存。"
            )
            cluster_key = f"region_cluster_preview_{month_key}"
            cluster_preview = st.session_state.get(cluster_key)
            if cluster_preview and cluster_preview.get("revision") != revision:
                st.session_state.pop(cluster_key, None)
                cluster_preview = None
            if st.button("預覽同地區集中整理", type="primary",
                         key=f"region_cluster_run_{month_key}",
                         disabled=scheduled.empty):
                with st.spinner("正在比對同地區班表，尋找可集中的趟次…"):
                    clustered, cluster_changes, score_before, score_after = \
                        propose_region_clustering(
                            scheduled.to_dict("records"), details_customers,
                            leave=leave, travel=buffer, max_jobs=max_jobs,
                            end_minutes=day_end_minutes, week_limits=week_limits,
                            paired_week_limits=paired_week_limits, max_moves=250)
                st.session_state[cluster_key] = {
                    "revision": revision,
                    "candidate": pd.DataFrame(clustered, columns=scheduled.columns),
                    "changes": cluster_changes,
                    "score_before": score_before, "score_after": score_after,
                }
                st.rerun()
            if cluster_preview:
                cluster_changes = cluster_preview["changes"]
                if not cluster_changes:
                    st.info("目前班表已盡量同地區集中，沒有找到不違反客戶限制的移動。")
                else:
                    improvement = cluster_preview["score_before"] - cluster_preview["score_after"]
                    st.success(
                        f"找到 {len(cluster_changes)} 趟可集中，地區分散程度改善 "
                        f"{improvement:.0f} 分（分數越低越集中）。尚未儲存，請先核對下表。")
                    st.dataframe(pd.DataFrame(cluster_changes),
                                 hide_index=True, use_container_width=True)
                    cluster_confirm, cluster_cancel = st.columns(2)
                    if cluster_confirm.button(
                            "確認儲存集中整理", type="primary",
                            key=f"region_cluster_save_{month_key}"):
                        persist_manual(cluster_preview["candidate"], pending,
                                       check_snapshot=True)
                    if cluster_cancel.button(
                            "取消，不修改班表",
                            key=f"region_cluster_cancel_{month_key}"):
                        st.session_state.pop(cluster_key, None)
                        st.rerun()
        with st.expander("🤖 AI 臨時調班諮詢", expanded=False):
            st.caption(
                "例如：A 師傅突然請假、客戶臨時改時間、下雨延後或緊急插單。"
                "AI 會參考目前已儲存的班表提出調整方案，但不會直接修改或儲存。"
            )
            st.caption(
                "送出後會將相關日期的班表與必要施工限制傳給 AI 服務分析；"
                "不傳送客戶地址、電話等獨立欄位。請勿在問題中填寫私人聯絡資料。"
            )
            ai_api_key = os.getenv("OPENAI_API_KEY", "").strip()
            if not ai_api_key:
                try:
                    ai_api_key = str(st.secrets.get("OPENAI_API_KEY", "")).strip()
                except Exception:
                    ai_api_key = ""
            if not ai_api_key:
                st.warning(
                    "AI 諮詢窗格已建立，但尚未啟用："
                    "需先在 Render 服務的 Environment 設定 OPENAI_API_KEY，"
                    "重新部署後即可在這裡直接提問。"
                )
            ai_history_key = f"ai_schedule_chat_{month_key}"
            if ai_history_key not in st.session_state:
                st.session_state[ai_history_key] = []
            with st.form(key=f"ai_schedule_form_{month_key}"):
                ai_date_col, ai_tech_col = st.columns([2, 1])
                with ai_date_col:
                    ai_default_day = (date.today() if date.today().year == month.year
                                      and date.today().month == month.month
                                      else month.replace(day=1))
                    ai_incident_day = st.date_input(
                        "突發狀況發生日期",
                        value=ai_default_day,
                        min_value=month.replace(day=1),
                        max_value=month.replace(day=monthrange(month.year, month.month)[1]),
                        key=f"ai_incident_day_{month_key}",
                    )
                with ai_tech_col:
                    ai_involved_tech = st.selectbox(
                        "涉及哪位師傅",
                        ["全部", "A", "B", "C", "D"] + (["E"] if has_e else []),
                        key=f"ai_involved_tech_{month_key}",
                    )
                ai_question = st.text_area(
                    "請描述突發狀況",
                    placeholder="例如：12/10 A 師傅臨時請假，當天的工作能怎麼改？"
                                "請先列出受影響店家，再提出不撞班的候選方案。",
                    height=100,
                    key=f"ai_question_{month_key}",
                )
                ai_submit = st.form_submit_button(
                    "詢問 AI 如何調班", type="primary",
                    disabled=not bool(ai_api_key),
                )
            if ai_submit:
                if not ai_question.strip():
                    st.warning("請先輸入發生了什麼狀況。")
                else:
                    with st.spinner("正在比對已儲存班表並產生調班建議…"):
                        try:
                            ai_context = build_advice_context(
                                month, scheduled, pending, saved_customers,
                                ai_incident_day, technician=ai_involved_tech,
                                buffer_minutes=buffer, max_jobs=max_jobs,
                                leave=leave, end_minutes=day_end_minutes,
                                question=ai_question,
                            )
                            ai_answer = request_schedule_advice(
                                ai_api_key, ai_context, ai_question,
                                history=st.session_state[ai_history_key],
                            )
                        except (ValueError, RuntimeError) as exc:
                            st.error(str(exc))
                        except Exception:
                            st.error("AI 諮詢暫時無法使用，請稍後再試。")
                        else:
                            st.session_state[ai_history_key].extend([
                                {"role": "user",
                                 "content": f"【{ai_incident_day}／{ai_involved_tech}】{ai_question.strip()}"},
                                {"role": "assistant", "content": ai_answer},
                            ])
            for ai_message in st.session_state[ai_history_key][-12:]:
                with st.chat_message(ai_message["role"]):
                    st.markdown(ai_message["content"])
            if st.session_state[ai_history_key]:
                if st.button("清除這個月份的 AI 諮詢紀錄",
                             key=f"clear_ai_schedule_chat_{month_key}"):
                    st.session_state[ai_history_key] = []
                    st.rerun()
            st.caption("AI 建議不是已確認的可排空檔；正式修改前仍需核對客戶限制、交通、休假與衝突。")
        with st.expander("🚗 單日路線最佳化（ORS）", expanded=False):
            from daily_route import preview as daily_route_preview, test_connection as ors_test_connection
            st.caption("只預覽指定日期及師傅的路線，不變更日期、人員或已儲存班表。地址會傳送至 ORS；不傳店名或電話。")
            route_key = os.getenv("ORS_API_KEY", "").strip()
            if not route_key:
                st.warning("請在 Render Environment 設定 ORS_API_KEY。")
            elif not scheduled.empty:
                if st.button("測試 ORS API 連線", key=f"ors_test_{month_key}"):
                    try:
                        with st.spinner("測試地址定位及道路矩陣…"):
                            ors_test_connection(route_key)
                        st.success("ORS 地址定位及道路矩陣測試成功。")
                    except ValueError as exc:
                        st.error(str(exc))
                    except Exception as exc:
                        st.error("ORS 測試異常：" + type(exc).__name__)
                route_days = sorted(scheduled["日期"].astype(str).unique())
                route_day = st.selectbox("路線日期", route_days, key=f"route_day_{month_key}")
                route_tech = st.selectbox("路線師傅", list("ABCDE" if has_e else "ABCD"), key=f"route_tech_{month_key}")
                route_rows = scheduled[scheduled["日期"].astype(str) == route_day].fillna("")
                route_rows = route_rows[(route_rows["師傅"] == route_tech) |
                    (route_rows.get("協作師傅", pd.Series("", index=route_rows.index)) == route_tech)]
                if st.button("計算當日道路路線", key=f"route_run_{month_key}"):
                    try:
                        with st.spinner("查詢地址及道路車程…"):
                            route_result, old_drive, new_drive = daily_route_preview(
                                route_rows.to_dict("records"), saved_customers, route_key,
                                buffer, day_end_minutes)
                        st.write(f"原順序預估車程：{old_drive} 分鐘；建議順序：{new_drive} 分鐘")
                        st.dataframe(pd.DataFrame(route_result), hide_index=True, use_container_width=True)
                        st.caption("請核對定位結果及客戶限制，再使用下方既有班表編輯功能儲存。ORS 車程不含即時路況。")
                    except ValueError as exc:
                        st.warning(str(exc))
                    except Exception as exc:
                        st.error("路線計算異常：" + type(exc).__name__ + "；原班表未變更。")
        st.markdown("#### 🗓️ 整月月曆｜每位師傅一列")
        st.caption("全部施工都在同一張月曆：星期日到星期六，每週固定 A、B、C、D 各一列，E 有施工才顯示；雙人施工列在兩位師傅名下。")
        month_html = build_month_wall_calendar(month, scheduled, len(pending))
        st.download_button(
            "📄 下載整月月曆（全體師傅同一張｜A3 橫式）",
            data=month_html.encode("utf-8"),
            file_name=calendar_filename(month),
            mime="text/html",
            key=f"download_wall_calendar_{month_key}",
        )
        with st.expander("🔎 放大預覽整月月曆（師傅分列）", expanded=False):
            st.caption("已放大字體與每日格子；案件較多時，可在該師傅的日期格內上下捲動。")
            st.components.v1.html(month_html, height=1510, scrolling=True)
        st.markdown("#### 班表明細｜直接編輯")
        st.caption("雙擊「店家」「開始」或「結束」欄即可修改；輸入時間後按 Enter。改完按「預覽班表修改」，確認後才會同步更新月曆。")
        if not scheduled.empty:
            day_options = ["整月"] + sorted(scheduled["日期"].dropna().astype(str).unique().tolist())
            filter_day, filter_tech = st.columns([2, 1])
            with filter_day:
                selected_day = st.selectbox("查看日期", day_options, key=f"manual_day_{month_key}")
            with filter_tech:
                selected_tech = st.selectbox("查看師傅", ["全部", "A", "B", "C", "D"] + (["E"] if has_e else []),
                                             key=f"manual_tech_{month_key}")
            visible = scheduled if selected_day == "整月" else scheduled[
                scheduled["日期"].astype(str) == selected_day]
            if selected_tech != "全部":
                visible = visible[(visible["師傅"] == selected_tech) |
                                  (visible["協作師傅"] == selected_tech)]
            detail_shop = st.text_input("依店名篩選班表明細", key=f"manual_shop_{month_key}")
            if detail_shop.strip():
                visible = find_shop_rows(visible, detail_shop)
            display = visible.sort_values(["日期", "開始"]).copy()
            st.caption(f"目前顯示 {len(display)} 趟；日期格式 YYYY-MM-DD，時間格式 HH:MM。")
            if not display.empty:
                editor_base = display[list(DETAIL_EDITABLE)].copy()
                editor_base["移至待排"] = False
                result_key = hashlib.sha256(repr(display.index.tolist()).encode()).hexdigest()[:12]
                reset_key = f"details_edit_reset_{month_key}"
                editor_key = f"manual_editor_{month_key}_{revision}_{result_key}_{st.session_state.get(reset_key, 0)}"
                draft_key = f"details_edit_preview_{month_key}"
                shop_options = sorted(set(details_customers) | set(editor_base["店家"].dropna().astype(str)))
                draft = st.session_state.get(draft_key)
                if draft and draft["editor_key"] != editor_key:
                    st.session_state.pop(draft_key, None)
                    draft = None
                if draft:
                    st.info("下列修改還沒儲存。換店家時，原趟會移至待排，不會刪除客戶。")
                    st.dataframe(draft["changes"], hide_index=True, use_container_width=True)
                    confirm, back = st.columns(2)
                    if confirm.button("確認儲存並更新月曆", type="primary", key=editor_key + "_save"):
                        persist_manual(draft["candidate"], draft["pending"], detail_draft_key=draft_key)
                    if back.button("取消預覽", key=editor_key + "_back"):
                        st.session_state.pop(draft_key, None)
                        st.session_state[reset_key] = st.session_state.get(reset_key, 0) + 1
                        st.rerun()
                else:
                    edited = st.data_editor(
                        display.assign(移至待排=False), num_rows="fixed", use_container_width=True,
                        hide_index=True, key=editor_key,
                        column_order=list(DETAIL_EDITABLE) + ["區域", "第幾次", "移至待排"] +
                                     [col for col in ("施工備註", "本趟備註") if col in display.columns],
                        disabled=[c for c in display.columns if c not in DETAIL_EDITABLE],
                        column_config={
                            "店家": st.column_config.SelectboxColumn("店家", options=shop_options, required=True, width="medium"),
                            "師傅": st.column_config.SelectboxColumn("師傅", options=list("ABCDE"), required=True),
                            "協作師傅": st.column_config.SelectboxColumn("協作師傅", options=[""] + list("ABCDE")),
                            "開始": st.column_config.TextColumn("開始", help="24 小時制，例如 08:30", required=True),
                            "結束": st.column_config.TextColumn("結束", help="24 小時制，例如 09:10", required=True),
                            "移至待排": st.column_config.CheckboxColumn("移至待排", default=False),
                        },
                    )
                    if st.button("預覽班表修改", type="primary", key=editor_key + "_preview"):
                        try:
                            candidate, next_pending, changes = prepare_detail_changes(
                                scheduled, pending, display, edited, details_customers, month,
                                day_end_minutes, frequency)
                        except ValueError as exc:
                            st.error(str(exc))
                        else:
                            if changes:
                                st.session_state[draft_key] = {
                                    "editor_key": editor_key, "candidate": candidate,
                                    "pending": next_pending, "changes": changes}
                                st.rerun()
                            else:
                                st.info("表格沒有修改；輸入時間後請按 Enter，再按預覽。")
            else:
                st.info("這個日期／師傅沒有安排工作。")
        else:
            st.info("目前沒有已排工作，可在下方新增。")

        with st.expander("＋ 手動新增排班／安排待排案件", expanded=False):
            if not customer_records:
                st.info("請先建立客戶資料。")
            else:
                def customer_label(key):
                    details = customer_records[key]
                    return f"{details.get('客戶／案場') or key}｜{details.get('區域', '')}｜{key}"
                add_key = st.selectbox("客戶／案場", list(customer_records), format_func=customer_label,
                                       key=f"manual_customer_{month_key}")
                details = customer_records[add_key]
                name = str(details.get("客戶／案場") or add_key).strip()
                area = str(details.get("區域") or "").strip()
                st.caption("施工限制：" + str(details.get("特殊限制／備註") or "無") +
                           "｜建議時段：" + str(details.get("建議施工時間") or "未設定"))
                used_visits = {visit_key(row)[1] for _, row in scheduled.iterrows()
                               if visit_key(row)[0] == name}
                pending_visits = sorted({visit_key(row)[1] for _, row in pending.iterrows()
                                         if visit_key(row)[0] == name and visit_key(row)[1] > 0
                                         and visit_key(row)[1] not in used_visits})
                next_visit = pending_visits[0] if pending_visits else max(used_visits | {0}) + 1
                with st.form(f"manual_add_{month_key}_{add_key}_{revision}"):
                    add_day = st.date_input("施工日期", value=month,
                                            min_value=month,
                                            max_value=date(month.year, month.month, monthrange(month.year, month.month)[1]))
                    add_tech = st.selectbox("師傅", list("ABCDE"), format_func=lambda x: "E（老闆）" if x == "E" else x)
                    add_assistant = st.selectbox("協作師傅", [""] + list("ABCDE"), format_func=lambda x: "E（老闆）" if x == "E" else x)
                    add_start = st.time_input("開始時間", value=time(8, 0), step=300)
                    add_end = st.time_input("結束時間", value=time(9, 0), step=300)
                    add_visit = st.number_input("第幾次", min_value=1, value=int(next_visit), step=1)
                    add_submit = st.form_submit_button("新增並更新月曆", type="primary")
                if add_submit:
                    if int(add_visit) in used_visits:
                        st.error("該客戶本月已有這個施工次數，請修改原排程或選擇其他次數。")
                    else:
                        row = {"日期": add_day.isoformat(), "師傅": add_tech,
                               "協作師傅": add_assistant, "開始": add_start.strftime("%H:%M"),
                               "結束": add_end.strftime("%H:%M"), "區域": area,
                               "店家": name, "第幾次": int(add_visit)}
                        candidate = pd.concat([scheduled, pd.DataFrame([row])], ignore_index=True)
                        mask = [visit_key(p) != visit_key(row) for _, p in pending.iterrows()]
                        next_pending = pending.loc[mask].copy() if len(pending) else pending.copy()
                        persist_manual(candidate, next_pending)
        with st.expander(f"待排與待確認（{len(pending)} 趟）", expanded=False):
            if pending.empty:
                st.caption("目前沒有待排工作。")
            else:
                st.dataframe(pending, use_container_width=True, hide_index=True)
        output = io.BytesIO()
        with pd.ExcelWriter(output, engine="openpyxl") as writer:
            scheduled.to_excel(writer, sheet_name="排程明細", index=False)
            pending.to_excel(writer, sheet_name="待排清單", index=False)
        st.download_button("下載試排 Excel", output.getvalue(), "排班試排.xlsx", mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")

        with st.expander("週曆檢視（進階功能）", expanded=False):
            show_calendar(scheduled, leave, buffer, max_jobs, day_end_minutes,
                          week_limits=week_limits, paired_week_limits=paired_week_limits,
                          read_only=True)

