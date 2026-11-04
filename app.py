from datetime import date, datetime, timedelta, time
from calendar import monthrange
import io
import pandas as pd
import streamlit as st
from calendar_view import show_calendar
from auth import login
from schedule_store import configured, load_month, save_month

st.set_page_config(page_title="耘箖環衛｜智慧排班", layout="wide")
user = login()
if user["role"] == "tech":
    st.title("耘箖環衛｜" + user["technician"] + " 師傅行程")
    st.info("師傅帳號權限已建立，但尚未接入共享資料庫。管理員匯入的班表目前不會同步到師傅帳號，正式使用前須完成資料同步及權限測試。")
    st.stop()
st.title("耘箖環衛｜智慧排班")
st.caption("效率與每日工作量兼顧：優先補足低工時師傅、同區域集中、保留午休及交通緩衝。跨區暫以至少 90 分鐘估算，請人工核對實際路程。")
files = st.file_uploader("一次匯入多個客戶 Excel（.xlsx）或 CSV", type=["xlsx", "csv"], accept_multiple_files=True)
month = st.date_input("排程月份", date(2026, 11, 1))
buffer = st.number_input("兩案間交通緩衝（分鐘）", min_value=0, max_value=180, value=30, step=5)
max_jobs = st.number_input("每位師傅每日最多案數", min_value=1, max_value=12, value=6)
leave = {}
cols = st.columns(4)
for i, tech in enumerate("ABCD"):
    raw = cols[i].text_input(f"{tech} 師傅休假日", placeholder="2026-11-12,2026-11-20")
    leave[tech] = {x.strip() for x in raw.split(",") if x.strip()}
st.info("每日工作量不足優先補足：週一至週五 08:00–17:00，11:00–14:30 保留至少 30 分鐘午休；同區域優先，跨區保守預留至少 90 分鐘，未能排入的案件列入待排。")

def allowed_days(value):
    text = str(value).strip()
    if not text or text in ("nan", "不限", "皆可", "每天"):
        return set(range(5))
    mapping = {"一": 0, "二": 1, "三": 2, "四": 3, "五": 4}
    found = {v for k, v in mapping.items() if ("週" + k) in text or ("星期" + k) in text}
    return found if found else set(range(5))

def minutes(value):
    try:
        parts = str(value).strip().split(":")
        return int(parts[0]) * 60 + int(parts[1])
    except (ValueError, IndexError):
        return None

def frequency(value):
    s = str(value).replace(" ", "")
    if any(x in s for x in ("每月三次", "每個月三次", "每月3次")): return 3
    if any(x in s for x in ("每月兩次", "每個月兩次", "每月二次", "每個月二次", "每月2次")): return 2
    if any(x in s for x in ("每月一次", "每個月一次", "每月1次", "每個月1次")): return 1
    return 0

def allocate(df, start, travel, limit, days_off):
    """每日低工時優先補足；同區域優先，跨區保守緩衝，保留午休。"""
    end = monthrange(start.year, start.month)[1]
    dates = [date(start.year, start.month, d) for d in range(1, end + 1)
             if date(start.year, start.month, d).weekday() < 5]
    occupied = {(d, t): [] for d in dates for t in "ABCD"}
    scheduled, pending = [], []
    jobs = []
    for order, (_, row) in enumerate(df.iterrows()):
        name = str(row.get("客戶／案場", "")).strip()
        if not name:
            continue
        count = frequency(row.get("施工頻率", ""))
        if count == 0:
            pending.append({"店家": name, "原因": "施工週期需人工確認"})
            continue
        try:
            duration = int(float(row.get("預估工時(分鐘)", 60) or 60))
            if duration <= 0:
                raise ValueError
        except (ValueError, TypeError):
            pending.append({"店家": name, "原因": "施工工時無效"})
            continue
        area = str(row.get("區域", "")).strip()
        pref = minutes(row.get("建議施工時間", ""))
        permitted = allowed_days(row.get("可施工星期", ""))
        fixed_tech = str(row.get("指定防治師", "")).strip().upper()
        techs = [fixed_tech] if fixed_tech in "ABCD" and fixed_tech else list("ABCD")
        for visit in range(count):
            earliest = 1 + visit * (end // count)
            latest = end if visit == count - 1 else (visit + 1) * (end // count) + 5
            jobs.append({
                "name": name, "area": area, "duration": duration,
                "pref": pref, "permitted": permitted, "techs": techs,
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

    def available_slots(appointments, duration, pref):
        slots = [pref] if pref is not None else range(480, 1021 - duration, 15)
        for begin in slots:
            finish = begin + duration
            if begin < 480 or finish > 1020:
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
        j["pref"] is None,
        len(j["techs"]),
        len(j["permitted"]),
        j["latest"] - j["earliest"],
        -j["duration"],
        j["order"],
        j["visit"],
    ))
    for job in jobs:
        candidates = []
        for d in dates:
            if not job["earliest"] <= d.day <= job["latest"] or d.weekday() not in job["permitted"]:
                continue
            for tech in job["techs"]:
                if d.isoformat() in days_off[tech]:
                    continue
                appointments = occupied[(d, tech)]
                if len(appointments) >= limit:
                    continue
                areas = {x["area"] for x in appointments if x["area"]}
                cross_area = bool(areas and job["area"] and job["area"] not in areas)
                # 無路線資料時，跨區採保守的 90 分鐘緩衝（若使用者設定更長則沿用）。
                # 同區域仍使用畫面設定的交通緩衝。
                required_gap = max(travel, 90) if cross_area else travel
                for begin, finish in available_slots(appointments, job["duration"], job["pref"]):
                    if any(not (finish + required_gap <= item["begin"] or
                                begin >= item["finish"] + required_gap) for item in appointments):
                        continue
                    ordered = sorted(appointments + [{"begin": begin, "finish": finish}],
                                     key=lambda x: x["begin"])
                    internal_gaps = sum(max(0, nxt["begin"] - cur["finish"] - required_gap)
                                        for cur, nxt in zip(ordered, ordered[1:]))
                    same_area = sum(x["area"] == job["area"] for x in appointments)
                    workload = sum(x["finish"] - x["begin"] for x in appointments)
                    # 先讓當天工時過少的師傅有工作，再以區域與交通空檔決定。
                    # 以 240 分鐘作為優先補足的目標，不是硬性工作量下限。
                    underloaded = workload < 240
                    score = (
                        0 if underloaded else 1,
                        workload if underloaded else -same_area,
                        0 if same_area else 1 if not cross_area else 2,
                        internal_gaps,
                        d,
                        begin,
                        tech,
                    )
                    candidates.append((score, d, tech, begin, finish))
        if not candidates:
            pending.append({"店家": job["name"], "第幾次": job["visit"],
                            "原因": "指定星期／時間、工時、午休、交通、區域、休假或容量衝突"})
            continue
        _, d, tech, begin, finish = min(candidates, key=lambda item: item[0])
        occupied[(d, tech)].append({
            "begin": begin, "finish": finish, "area": job["area"]
        })
        scheduled.append({
            "日期": d.isoformat(), "師傅": tech,
            "開始": f"{begin//60:02d}:{begin%60:02d}",
            "結束": f"{finish//60:02d}:{finish%60:02d}",
            "區域": job["area"], "店家": job["name"], "第幾次": job["visit"]
        })
    scheduled.sort(key=lambda x: (x["日期"], x["師傅"], x["開始"]))
    return pd.DataFrame(scheduled), pd.DataFrame(pending)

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
if files:
    frames = []
    for uploaded in files:
        try:
            frame = (pd.read_excel(uploaded, dtype=str, engine='openpyxl') if uploaded.name.lower().endswith('.xlsx') else pd.read_csv(uploaded, dtype=str, encoding='utf-8-sig')).fillna('')
            frame.columns = frame.columns.astype(str).str.strip()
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
    if not valid:
        st.error('沒有符合必要欄位的檔案，請檢查 Excel 第一個工作表。')
        st.stop()
    df = pd.concat(valid, ignore_index=True)
    st.caption(f'已合併 {len(valid)} 個檔案，共 {len(df)} 筆。請留意重複資料不會自動去除。')
    required = {"客戶／案場", "區域", "施工頻率", "預估工時(分鐘)"}
    if missing := required - set(df.columns):
        st.error("缺少必要欄位：" + "、".join(sorted(missing)))
        st.stop()
    st.write(f"匯入 {len(df)} 筆資料")
    if st.button("產生試排班", type="primary"):
        st.session_state.pop("calendar_editor", None)
        result = allocate(df, month, buffer, max_jobs, leave)
        if configured():
            try:
                save_month(month_key, result[0], result[1])
                st.session_state["schedule_result"] = result
                st.success("已自動儲存 " + month_key)
            except Exception as exc:
                st.error(f"資料庫儲存失敗：{exc}")
        else:
            st.session_state["schedule_result"] = result
if "schedule_result" in st.session_state:
        scheduled, pending = st.session_state["schedule_result"]
        st.subheader("🔎 搜尋店家排班")
        search_shop = st.text_input("輸入店家名稱（可輸入部分名稱）", key="shop_search", placeholder="例如：全聯")
        if search_shop.strip():
            keyword = search_shop.strip()
            found = scheduled[scheduled["店家"].astype(str).str.contains(keyword, case=False, regex=False, na=False)] if "店家" in scheduled.columns else scheduled.iloc[0:0]
            pending_found = pending[pending["店家"].astype(str).str.contains(keyword, case=False, regex=False, na=False)] if "店家" in pending.columns else pending.iloc[0:0]
            if not found.empty:
                st.success(f"找到 {len(found)} 筆已排班紀錄")
                display_cols = [c for c in ["店家", "日期", "開始", "結束", "師傅", "區域", "第幾次"] if c in found.columns]
                st.dataframe(found[display_cols].sort_values(["日期", "開始"]), use_container_width=True, hide_index=True)
            if not pending_found.empty:
                st.warning(f"另有 {len(pending_found)} 筆待排／待確認")
                st.dataframe(pending_found, use_container_width=True, hide_index=True)
            if found.empty and pending_found.empty:
                st.info("找不到符合的店家，請嘗試縮短關鍵字，或確認是否已匯入該店家。")
        st.subheader(f"已排：{len(scheduled)} 趟")
        st.dataframe(scheduled, use_container_width=True)
        st.subheader(f"待確認／待排：{len(pending)} 趟")
        st.dataframe(pending, use_container_width=True)
        output = io.BytesIO()
        with pd.ExcelWriter(output, engine="openpyxl") as writer:
            scheduled.to_excel(writer, sheet_name="排程明細", index=False)
            pending.to_excel(writer, sheet_name="待排清單", index=False)
        st.download_button("下載試排 Excel", output.getvalue(), "排班試排.xlsx", mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")

        edited, issues = show_calendar(scheduled, leave, buffer, max_jobs)
        if not issues and not edited.reset_index(drop=True).equals(scheduled.reindex(columns=edited.columns).reset_index(drop=True)):
            if configured():
                try:
                    save_month(month_key, edited, pending)
                    st.session_state["schedule_result"] = (edited.copy(), pending)
                    st.success("手動調整已自動儲存")
                    st.rerun()
                except Exception as exc:
                    st.error(f"自動儲存失敗：{exc}")
            else:
                st.warning("尚未設定資料庫，修改無法永久保存。")
