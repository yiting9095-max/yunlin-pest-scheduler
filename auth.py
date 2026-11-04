import os
import json
import hashlib
import hmac
import streamlit as st

def verify_password(password, encoded):
    try:
        algorithm, iterations, salt, expected = encoded.split("$")
        if algorithm != "pbkdf2_sha256":
            return False
        digest = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt), int(iterations))
        return hmac.compare_digest(digest, bytes.fromhex(expected))
    except (ValueError, TypeError):
        return False

def login():
    raw = os.environ.get("SCHEDULER_USERS_JSON", "")
    if raw:
        try:
            users = json.loads(raw)
        except json.JSONDecodeError:
            st.error("SCHEDULER_USERS_JSON 不是有效的 JSON，請檢查 Render Environment 設定。")
            st.stop()
    else:
        try:
            users = st.secrets["users"]
        except (KeyError, FileNotFoundError):
            st.error("尚未設定登入帳號。請在 Render → Environment 設定 SCHEDULER_USERS_JSON。")
            st.stop()
    username = st.session_state.get("user_id")
    if username not in users:
        st.title("耘箖環衛｜登入")
        with st.form("login"):
            username = st.text_input("帳號")
            password = st.text_input("密碼", type="password")
            submit = st.form_submit_button("登入")
        if submit:
            user = users.get(username)
            if user and verify_password(password, user.get("password_hash", "")):
                st.session_state["user_id"] = username
                st.rerun()
            st.error("帳號或密碼錯誤")
        st.stop()
    user = users[username]
    role = user.get("role", "")
    technician = user.get("technician", "")
    if role not in ("admin", "tech") or (role == "tech" and technician not in ["A","B","C","D"]):
        st.error("帳號權限設定不正確")
        st.stop()
    with st.sidebar:
        st.write("登入：" + username)
        if st.button("登出"):
            for key in ("user_id", "schedule_result", "calendar_editor"):
                st.session_state.pop(key, None)
            st.rerun()
    return {"role": role, "technician": technician}
