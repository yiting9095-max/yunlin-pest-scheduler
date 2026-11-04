import os
import json
from urllib.request import Request, urlopen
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
    with urlopen(req, timeout=15) as res:
        body = res.read()
        return json.loads(body) if body else None

def load_month(month):
    rows = api("GET", "monthly_schedules?month=eq." + month + "&select=scheduled,pending")
    return rows[0] if rows else None

def save_month(month, scheduled, pending):
    def rows(df):
        return json.loads(df.to_json(orient="records", force_ascii=False, date_format="iso"))
    api("POST", "monthly_schedules?on_conflict=month", [{"month": month, "scheduled": rows(scheduled), "pending": rows(pending)}], "resolution=merge-duplicates,return=minimal")

def list_months():
    """List persisted monthly schedules, newest first, without fetching customer details."""
    return api("GET", "monthly_schedules?select=month,updated_at&order=month.desc&limit=120") or []
