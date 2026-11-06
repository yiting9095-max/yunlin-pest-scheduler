"""Weekly calendar and editable scheduling table for Streamlit."""
from datetime import date, timedelta, datetime
import pandas as pd
import streamlit as st

FIELDS = ["日期", "師傅", "開始", "結束", "區域", "店家", "第幾次"]

def _minutes(value):
    try:
        h, m = map(int, str(value).split(":"))
        if h not in range(24) or m not in range(60):
            return None
        return h * 60 + m
    except (ValueError, TypeError):
        return None

def validate_schedule(df, days_off, travel, limit, end_minutes=1020):
    issues = []
    if df.empty:
        return issues
    for i, r in df.iterrows():
        try:
            day = date.fromisoformat(str(r["日期"])[:10])
        except ValueError:
            issues.append(f"第 {i+1} 列：日期格式錯誤")
            continue
        tech = str(r["師傅"]).strip().upper()
        start, end = _minutes(r["開始"]), _minutes(r["結束"])
        if tech not in "ABCD" or len(tech) != 1:
            issues.append(f"第 {i+1} 列：師傅須為 A、B、C、D")
            continue
        if day.weekday() >= 5 or day.isoformat() in days_off[tech]:
            issues.append(f"第 {i+1} 列：師傅休假或週末")
        if start is None or end is None or start >= end or start < 480 or end > end_minutes:
            end_label = f"{end_minutes//60:02d}:{end_minutes%60:02d}"
            issues.append(f"第 {i+1} 列：工時超出 08:00–{end_label}")
    for (day, tech), g in df.groupby(["日期", "師傅"], dropna=False):
        if len(g) > limit:
            issues.append(f"{day} {tech}：超過每日 {limit} 案")
        if g["區域"].nunique() > 1:
            issues.append(f"{day} {tech}：跨區域施工，請檢查交通")
        appointments = sorted([( _minutes(r["開始"]), _minutes(r["結束"]), r["店家"]) for _, r in g.iterrows() if _minutes(r["開始"]) is not None and _minutes(r["結束"]) is not None])
        for prev, nxt in zip(appointments, appointments[1:]):
            if nxt[0] < prev[1] + travel:
                issues.append(f"{day} {tech}：{prev[2]} → {nxt[2]} 時段重疊或交通緩衝不足")
    return issues

def show_calendar(df, days_off, travel, limit, end_minutes=1020):
    st.subheader("每週排班行事曆")
    if df.empty:
        st.info("目前沒有已排工作")
        return df, []
    dates = pd.to_datetime(df["日期"], errors="coerce").dropna()
    if dates.empty:
        st.warning("日期無法解析")
        return df, []
    monday = dates.min().date() - timedelta(days=dates.min().weekday())
    weeks = sorted({(d.date() - timedelta(days=d.weekday())) for d in dates})
    selected = st.selectbox("選擇週次", weeks, format_func=lambda d: f"{d:%Y/%m/%d} ～ {(d+timedelta(days=4)):%m/%d}")
    view = st.radio("檢視方式", ["按日期", "按師傅"], horizontal=True)
    if view == "按日期":
        columns = st.columns(5)
        for offset, col in enumerate(columns):
            day = selected + timedelta(days=offset)
            with col:
                st.markdown(f"**{day:%m/%d}（{'一二三四五'[offset]}）**")
                today = df[df["日期"].astype(str).str[:10] == day.isoformat()].sort_values(["開始", "師傅"])
                if today.empty:
                    st.caption("無排程")
                for _, r in today.iterrows():
                    st.info(f"**{r['開始']}–{r['結束']}｜{r['師傅']} 師傅**\n\n{r['區域']} · {r['店家']}")
    else:
        for tech in "ABCD":
            st.markdown(f"**{tech} 師傅**")
            week_end = selected + timedelta(days=5)
            subset = df[(df["師傅"] == tech) & (df["日期"].astype(str) >= selected.isoformat()) & (df["日期"].astype(str) < week_end.isoformat())]
            if subset.empty:
                st.caption("本週無排程")
            else:
                st.dataframe(subset.sort_values(["日期", "開始"]), use_container_width=True, hide_index=True)
    st.subheader("手動修改排班")
    st.caption("可修改日期、師傅、開始／結束時間；修改後自動檢查衝突，無衝突時自動儲存到歷史月份。")
    edited = st.data_editor(df[FIELDS].copy(), num_rows="fixed", use_container_width=True, hide_index=True, key="calendar_editor")
    issues = validate_schedule(edited, days_off, travel, limit, end_minutes)
    if issues:
        st.error(f"發現 {len(issues)} 項排班衝突，請先修正")
        for item in issues[:50]:
            st.write("• " + item)
        if len(issues) > 50:
            st.caption("僅顯示前 50 項")
    else:
        st.success("未發現基本日期、休假、工時與交通緩衝衝突；仍須人工核對客戶限制及實際路程")
        st.download_button("下載手動調整後 CSV", edited.to_csv(index=False).encode("utf-8-sig"), file_name="手動調整排班.csv", mime="text/csv")
    return edited, issues

