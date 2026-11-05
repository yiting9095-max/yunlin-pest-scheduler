import os
import json
from urllib.request import Request, urlopen
from urllib.error import HTTPError
import pandas as pd

def configured():
    return bool(os.getenv("SUPABASE_URL") and os.getenv("SUPABASE_SERVICE_ROLE_KEY"))

def api(method, path, payload=None, prefer=None):
    key = os.environ["SUPABASE_SERVICE_ROLE_KEY"]
    headers = {"apikey": key, "Authorization": "Bearer " + key, "Content-Type": "application/json"}
    if prefer:
        headers["Prefer"] = prefer
    data = json.dumps(payload, ensure_ascii=False).encode("utf-8") if payload is not None else None
    req = Request(os.environ["SUPABASE_URL"].rstrip("/") + "/rest/v1/" + path, data=data, headers=headers, method=method)
    try:
        with urlopen(req, timeout=15) as res:
            body = res.read()
            return json.loads(body) if body else None
    except HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")
        try:
            error = json.loads(detail)
            detail = error.get("message") or error.get("details") or detail
            if error.get("hint"):
                detail += "；" + error["hint"]
            if error.get("code"):
                detail = error["code"] + "：" + detail
        except (ValueError, TypeError):
            pass
        raise RuntimeError(f"Supabase HTTP {exc.code}：{detail[:600]}") from exc

def load_month(month):
    rows = api("GET", "monthly_schedules?month=eq." + month + "&select=scheduled,pending")
    return rows[0] if rows else None

def save_month(month, scheduled, pending):
    def rows(df):
        return json.loads(df.to_json(orient="records", force_ascii=False, date_format="iso"))
    api("POST", "monthly_schedules?on_conflict=month", [{"month": month, "scheduled": rows(scheduled), "pending": rows(pending)}], "resolution=merge-duplicates,return=minimal")

def list_months():
    """List persisted monthly schedules, newest first, without fetching customer details."""
    return api("GET", "monthly_schedules?select=month&order=month.desc&limit=120") or []

def load_customers():
    return api("GET", "customer_cycles?select=customer_key,details,last_completed&order=customer_key.asc") or []

def upsert_customers(rows):
    if rows:
        # 同一批 Excel 常有同一家店多筆施工資料；Supabase 不接受同一批 upsert 重複主鍵。
        unique = {str(row["customer_key"]): row for row in rows if str(row.get("customer_key", "")).strip()}
        for offset in range(0, len(unique), 200):
            batch = list(unique.values())[offset:offset + 200]
            api("POST", "customer_cycles?on_conflict=customer_key", batch,
                "resolution=merge-duplicates,return=minimal")

def mark_completed(customer_key, completed_date):
    api("PATCH", "customer_cycles?customer_key=eq." + __import__("urllib.parse", fromlist=["quote"]).quote(customer_key, safe=""),
        {"last_completed": completed_date}, "return=minimal")
