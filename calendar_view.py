"""Weekly calendar and editable scheduling table for Streamlit."""
from datetime import date, timedelta, datetime
import pandas as pd
import streamlit as st
from team_rules import required_staff, team_members
from week_restrictions import week_matches, describe_weeks, week_of_month, FIFTH_WEEK_MIN_GAP

FIELDS = ["日期", "師傅", "協作師傅", "開始", "結束", "區域", "店家", "第幾次"]

def _minutes(value):
    try:
        h, m = map(int, str(value).split(":"))
        if h not in range(24) or m not in range(60):
            return None
        return h * 60 + m
    except (ValueError, TypeError):
        return None

def validate_schedule(df, days_off, travel, limit, end_minutes=1020,
                      week_limits=None, paired_week_limits=None):
    """Validate every technician occupied by a visit, including its assistant."""
    issues = []
    if df.empty:
        return issues
    if "店家" in df.columns and "日期" in df.columns:
        songchuan = df[df["店家"].fillna("").astype(str).str.startswith("松川精密")]
        if not songchuan.empty:
            if songchuan["日期"].astype(str).nunique() > 1:
                issues.append("松川精密同月份各據點必須安排在同一天，不能分散到不同日期")
            crews = [frozenset(team_members(row)) for _, row in songchuan.iterrows()]
            if any(len(crew) != 2 for crew in crews) or len(set(crews)) != 1:
                issues.append("松川精密整月只能由同一組兩位師傅施工，不可分成兩組四人")
    # A fallback is a *paired* move: week 1/3 or week 2/4.
    # A mixed schedule such as week 1/4 must not be saved as valid.
    if paired_week_limits and "店家" in df.columns:
        names = df["店家"].fillna("").astype(str).str.strip()
        for shop_name, plans in paired_week_limits.items():
            visits = {}
            for _, row in df[names == shop_name].iterrows():
                try:
                    visit = int(float(row.get("第幾次", 1)))
                    if visit in (1, 2):
                        visits[visit] = date.fromisoformat(str(row["日期"])[:10])
                except (ValueError, TypeError):
                    continue
            if 1 in visits and 2 in visits:
                pair = (week_of_month(visits[1]), week_of_month(visits[2]))
                if pair not in plans:
                    allowed = "／".join(f"第{a}、{b}週" for a, b in sorted(plans))
                    issues.append(f"{shop_name} 每月兩次只能整組排{allowed}，不能只順延其中一趟")
                elif pair[1] == 5 and (visits[2] - visits[1]).days < FIFTH_WEEK_MIN_GAP:
                    issues.append(f"{shop_name} 第五週補排施工間隔至少10天")
    # The same shop + visit number must appear at most once; duplicated
    # rows otherwise double-book the customer without any warning.
    if "店家" in df.columns and "第幾次" in df.columns:
        seen_visits = {}
        for i, r in df.iterrows():
            shop_name = str(r.get("店家", "")).strip()
            try:
                visit_num = int(float(r.get("第幾次", 1)))
            except (ValueError, TypeError):
                continue
            if not shop_name:
                continue
            key = (shop_name, visit_num)
            if key in seen_visits:
                issues.append(
                    f"第 {i+1} 列：{shop_name} 第{visit_num}次重複排班"
                    f"（與第 {seen_visits[key]+1} 列相同）")
            else:
                seen_visits[key] = i
    expanded = []
    for i, r in df.iterrows():
        try:
            day = date.fromisoformat(str(r["日期"])[:10])
        except (ValueError, TypeError):
            issues.append(f"第 {i+1} 列：日期格式錯誤")
            continue
        shop_name = str(r.get("店家", "")).strip()
        try:
            visit_num = int(float(r.get("第幾次", 1)))
        except (ValueError, TypeError):
            visit_num = 1
        limits = week_limits or {}
        allowed_weeks = limits.get((shop_name, visit_num), limits.get(shop_name))
        if allowed_weeks and not week_matches(allowed_weeks, day):
            weeks_text = describe_weeks(allowed_weeks)
            issues.append(f"第 {i+1} 列：{r.get('店家', '')} 備註限定 {weeks_text}，不可排在 {day:%m/%d}")
        members = team_members(r)
        raw_assistant = str(r.get("協作師傅", "") or "").strip().upper()
        if (not members or any(t not in "ABCDE" or len(t) != 1 for t in members)
                or (raw_assistant and raw_assistant not in ("NAN", "NONE")
                    and raw_assistant == str(r["師傅"]).strip().upper())):
            issues.append(f"第 {i+1} 列：師傅與協作師傅須為不同的 A、B、C、D、E")
            continue
        if len(members) < required_staff(r.get("店家", "")):
            issues.append(f"第 {i+1} 列：{r.get('店家', '')} 每次施工至少需兩位師傅")
        start, end = _minutes(r["開始"]), _minutes(r["結束"])
        if start is None or end is None or start >= end or start < 480 or end > end_minutes:
            end_label = f"{end_minutes//60:02d}:{end_minutes%60:02d}"
            issues.append(f"第 {i+1} 列：工時超出 08:00–{end_label}")
            continue
        for tech in members:
            if day.weekday() >= 5 or day.isoformat() in days_off.get(tech, set()):
                issues.append(f"第 {i+1} 列：{tech} 師傅休假或週末")
            expanded.append({"日期": day.isoformat(), "師傅": tech,
                             "開始": r["開始"], "結束": r["結束"],
                             "區域": r["區域"], "店家": r["店家"]})
    if not expanded:
        return issues
    occupied = pd.DataFrame(expanded)
    for (day, tech), g in occupied.groupby(["日期", "師傅"], dropna=False):
        if len(g) > limit:
            issues.append(f"{day} {tech}：超過每日 {limit} 案")
        if g["區域"].nunique() > 1:
            issues.append(f"{day} {tech}：跨區域施工，請檢查交通")
        appointments = sorted(
            [(_minutes(r["開始"]), _minutes(r["結束"]), r["店家"])
             for _, r in g.iterrows()]
        )
        for prev, nxt in zip(appointments, appointments[1:]):
            # 松川精密各樓層／餐廳屬同廠區，預留 5 分鐘移動。
            buffer = 5 if (str(prev[2]).startswith("松川精密") and
                           str(nxt[2]).startswith("松川精密")) else travel
            if nxt[0] < prev[1] + buffer:
                issues.append(f"{day} {tech}：{prev[2]} → {nxt[2]} 時段重疊或交通緩衝不足")
    return issues

def show_calendar(df, days_off, travel, limit, end_minutes=1020,
                  week_limits=None, paired_week_limits=None, read_only=False):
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
                    crew = "＋".join(team_members(r))
                    st.info(f"**{r['開始']}–{r['結束']}｜{crew} 師傅**\n\n{r['區域']} · {r['店家']}")
    else:
        for tech in "ABCDE":
            week_end = selected + timedelta(days=5)
            assistants = df["協作師傅"] if "協作師傅" in df.columns else pd.Series("", index=df.index)
            subset = df[((df["師傅"] == tech) | (assistants == tech)) &
                        (df["日期"].astype(str) >= selected.isoformat()) &
                        (df["日期"].astype(str) < week_end.isoformat())]
            if tech == "E" and subset.empty:
                continue
            st.markdown(f"**{tech} 師傅**")
            if subset.empty:
                st.caption("本週無排程")
            else:
                st.dataframe(subset.sort_values(["日期", "開始"]), use_container_width=True, hide_index=True)
    if read_only:
        return df, []
    st.subheader("手動修改排班")
    st.caption("可修改日期、師傅、協作師傅、開始／結束時間；雙人案件兩位師傅須同時有空檔，不能刪除協作人員。")
    editable = df.copy()
    if "協作師傅" not in editable.columns:
        editable["協作師傅"] = ""
    editable["協作師傅"] = editable["協作師傅"].fillna("")
    edited = st.data_editor(editable[FIELDS].copy(), num_rows="fixed", use_container_width=True, hide_index=True, key="calendar_editor")
    issues = validate_schedule(edited, days_off, travel, limit, end_minutes,
                               week_limits, paired_week_limits)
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


