"""Preview and save one visit without editing the customer registry."""
from calendar import monthrange
from datetime import date, time
import json

import pandas as pd
import streamlit as st


FIELDS = ("日期", "開始", "結束", "師傅", "協作師傅", "本趟備註")


def _text(value):
    return "" if pd.isna(value) else str(value).strip()


def matches_saved_snapshot(latest, scheduled, pending):
    """Reject a known stale session, including changes to the pending list."""
    def normalized(rows):
        return json.loads(pd.DataFrame(rows).to_json(
            orient="records", force_ascii=False, date_format="iso"))

    return (normalized(latest.get("scheduled") or []) == normalized(scheduled)
            and normalized(latest.get("pending") or []) == normalized(pending))


def normalize_change(values, month):
    day = values["日期"]
    if not isinstance(day, date) or (day.year, day.month) != (month.year, month.month):
        raise ValueError("施工日期必須在目前班表月份內。")
    start, end = values["開始"].strip(), values["結束"].strip()
    try:
        start_time, end_time = time.fromisoformat(start), time.fromisoformat(end)
        if any(tm.strftime("%H:%M") != source
               for tm, source in ((start_time, start), (end_time, end))):
            raise ValueError
    except ValueError:
        raise ValueError("開始與結束時間請填 HH:MM，例如 14:30。") from None
    if end_time <= start_time:
        raise ValueError("結束時間必須晚於開始時間。")
    tech, assistant = values["師傅"], values["協作師傅"]
    if tech not in list("ABCDE") or assistant not in [""] + list("ABCDE"):
        raise ValueError("無法辨識師傅，請重新選擇。")
    if tech == assistant:
        raise ValueError("主責與協作師傅不能是同一位。")
    return {"日期": day.isoformat(), "開始": start, "結束": end,
            "師傅": tech, "協作師傅": assistant, "本趟備註": values["本趟備註"].strip()}


def format_slot(row):
    assistant = _text(row.get("協作師傅"))
    team = _text(row.get("師傅")) + (f"＋{assistant}" if assistant else "")
    return f"{_text(row.get('日期'))}　{_text(row.get('開始'))}–{_text(row.get('結束'))}　{team} 師傅"


def show_quick_visit_receipt(month_key, location):
    saved = st.session_state.get("quick_visit_receipt")
    if not saved or saved[0] != month_key:
        return
    receipt = saved[1]
    st.success(f"已儲存「{receipt['shop']}」這一趟｜{format_slot(receipt['after'])}。月曆已更新。")
    if location == "search":
        st.caption("到「看班表」可查看更新後的月曆；其他趟次及永久客戶資料未修改。")
    if st.button("關閉儲存通知", key=f"quick_receipt_{location}_{month_key}"):
        st.session_state.pop("quick_visit_receipt", None)
        st.rerun()


def show_quick_visit_editor(matches, scheduled, pending, month, revision, persist_manual):
    month_key = month.strftime("%Y-%m")
    scope = f"{month_key}_{revision}"
    preview_key = f"quick_visit_preview_{month_key}"
    resume_key = f"quick_visit_resume_{month_key}"
    rows = matches.sort_values(["日期", "開始"])
    with st.container(border=True):
        st.markdown("#### 改這一趟")
        st.caption(f"只修改 {month_key} 的單趟班表，不會修改客戶資料或其他月份。")
        options = rows.index.tolist()
        selection = st.selectbox(
            "選擇要修改的趟次", options, index=None,
            placeholder="請選擇店家、日期和時段",
            format_func=lambda idx: f"{_text(rows.loc[idx].get('店家'))}｜{format_slot(rows.loc[idx])}",
            key=f"quick_visit_choice_{scope}")
        draft = st.session_state.get(preview_key)
        if selection is None:
            st.session_state.pop(preview_key, None)
            st.session_state.pop(resume_key, None)
            return
        row = scheduled.loc[selection]
        target = (revision, int(selection))
        if draft and draft["target"] != target:
            st.session_state.pop(preview_key, None)
            draft = None
        before = {field: _text(row.get(field)) for field in FIELDS}
        resume = st.session_state.get(resume_key)
        if resume and resume["target"] != target:
            st.session_state.pop(resume_key, None)
            resume = None
        if not draft:
            form_values = resume["after"] if resume else before
            try:
                old_date = date.fromisoformat(form_values["日期"])
                if old_date.strftime("%Y-%m") != month_key:
                    raise ValueError
            except ValueError:
                st.error("這趟的原施工日期不是有效的本月日期，請先核對班表明細。")
                return
            people, assistants = list("ABCDE"), [""] + list("ABCDE")
            with st.form(f"quick_visit_form_{scope}_{selection}"):
                day = st.date_input("施工日期", value=old_date, min_value=month,
                                    max_value=month.replace(day=monthrange(month.year, month.month)[1]))
                c1, c2 = st.columns(2)
                start = c1.text_input("開始時間（HH:MM）", value=form_values["開始"])
                end = c2.text_input("結束時間（HH:MM）", value=form_values["結束"])
                primary = c1.selectbox("主責師傅", people,
                              index=people.index(form_values["師傅"]) if form_values["師傅"] in people else None,
                              format_func=lambda p: "E（老闆）" if p == "E" else p)
                helper = c2.selectbox("協作師傅", assistants,
                              index=assistants.index(form_values["協作師傅"]) if form_values["協作師傅"] in assistants else None,
                              format_func=lambda p: "不需要" if not p else "E（老闆）" if p == "E" else p)
                note = st.text_area("本趟備註（不影響客戶固定備註）", value=form_values["本趟備註"], max_chars=1000)
                submit = st.form_submit_button("預覽修改", type="primary")
            if submit:
                try:
                    after = normalize_change(dict(zip(FIELDS, (day, start, end, primary, helper, note))), month)
                except ValueError as exc:
                    st.error(str(exc))
                    return
                if after == before:
                    st.info("這一趟沒有變更，不需要儲存。")
                    return
                st.session_state[preview_key] = {"target": target, "after": after}
                st.rerun()
            return

        after = draft["after"]
        st.caption("這是修改預覽，還沒有儲存。")
        changes = [{"欄位": k, "修改前": before[k] or "無", "修改後": after[k] or "無"}
                   for k in FIELDS if before[k] != after[k]]
        st.dataframe(changes, hide_index=True, use_container_width=True)
        confirm, cancel = st.columns(2)
        if confirm.button("確認儲存這一趟", key=f"quick_visit_confirm_{scope}", type="primary"):
            candidate = scheduled.copy()
            for k in FIELDS:
                if not any(x["欄位"] == k for x in changes):
                    continue
                if k not in candidate.columns:
                    candidate[k] = None
                elif k == "本趟備註":
                    candidate[k] = candidate[k].astype(object)
                candidate.at[selection, k] = after[k]
            persist_manual(candidate, pending, receipt={"shop": _text(row.get("店家")), "after": after})
        if cancel.button("返回修改", key=f"quick_visit_cancel_{scope}"):
            st.session_state.pop(preview_key, None)
            st.session_state[resume_key] = draft
            st.rerun()
