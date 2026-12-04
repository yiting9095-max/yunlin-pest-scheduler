"""ORS road matrix and conservative single-day route preview."""
import json
import math
from urllib.request import Request, urlopen
from urllib.parse import urlencode
from urllib.error import HTTPError, URLError
import socket
from functools import lru_cache
from customer_constraints import customer_start_options

def request_json(url, key, payload=None):
    req = Request(url, data=None if payload is None else json.dumps(payload).encode(),
                  headers={"Authorization": key, "Content-Type": "application/json"})
    stage = "地址定位" if "/geocode/" in url else "道路矩陣"
    try:
        with urlopen(req, timeout=25) as response:
            return json.load(response)
    except HTTPError as exc:
        messages = {401: "金鑰未授權", 403: "金鑰或服務權限不足", 429: "呼叫頻率或額度超限", 400: "請求參數不正確", 404: "API 路徑不存在"}
        raise ValueError(f"ORS {stage} HTTP {exc.code}：{messages.get(exc.code, '服務回應異常')}") from None
    except (URLError, TimeoutError, socket.timeout):
        raise ValueError(f"ORS {stage}：網路連線失敗或逾時") from None
    except (ValueError, TypeError):
        raise ValueError(f"ORS {stage}：回應格式異常") from None

def test_connection(key):
    if not key.strip():
        raise ValueError("尚未設定 ORS_API_KEY")
    query = urlencode({"text": "Taipei", "boundary.country": "TWN", "size": 1})
    geo = request_json("https://api.openrouteservice.org/geocode/search?" + query, key)
    if not geo.get("features"):
        raise ValueError("ORS 地址定位測試未取得結果")
    matrix = request_json("https://api.openrouteservice.org/v2/matrix/driving-car", key,
                          {"locations": [[121.517,25.047],[121.525,25.041]], "metrics": ["duration"]})
    if matrix.get("durations", [[None,None]])[0][1] is None:
        raise ValueError("ORS 道路矩陣測試未取得車程")
    return True

@lru_cache(maxsize=2048)
def locate(key, address):
    query = urlencode({"text": address, "boundary.country": "TWN", "size": 3})
    data = request_json("https://api.openrouteservice.org/geocode/search?" + query, key)
    features = data.get("features", [])
    if not features:
        raise ValueError("地址查無定位：" + address)
    feature = features[0]
    props = feature.get("properties", {})
    if props.get("layer") != "address" or float(props.get("confidence", 0)) < 0.8:
        raise ValueError("地址定位精度不足，請人工確認：" + address)
    return tuple(feature["geometry"]["coordinates"]), props.get("label", address)

def clock(value):
    h, m = map(int, str(value).split(":")[:2])
    return h * 60 + m

def fmt(value):
    return f"{value//60:02d}:{value%60:02d}"

def preview(rows, customers, key, buffer, end_minutes):
    if not 2 <= len(rows) <= 12:
        raise ValueError("請選擇有 2–12 趟工作的單日師傅。")
    registry = {}
    for record in customers:
        d = record.get("details") or {}
        name = str(d.get("客戶／案場") or record.get("customer_key", "")).strip()
        registry.setdefault(name, []).append(d)
    jobs = []
    for row in sorted(rows, key=lambda r: clock(r["開始"])):
        if str(row.get("協作師傅") or "").strip() or "松川" in str(row["店家"]):
            raise ValueError("此日含雙人或松川施工，為避免協作衝突暫不自動排序。")
        name = str(row["店家"]).strip()
        matches = registry.get(name, [])
        if len(matches) != 1:
            raise ValueError("客戶資料缺少或重複：" + name)
        d = matches[0]
        address = str(d.get("完整地址") or d.get("地址") or "").strip()
        if not address or address.lower() == "nan":
            raise ValueError("缺少地址：" + name)
        duration = clock(row["結束"]) - clock(row["開始"])
        if duration <= 0:
            raise ValueError("工時無效：" + name)
        note = str(d.get("特殊限制／備註") or "").strip()
        starts, error = customer_start_options(d.get("建議施工時間", ""), note, duration, end_minutes)
        if error:
            raise ValueError(name + "：" + error)
        # Unstructured notes are not silently overridden.
        if note or row.get("施工備註"):
            starts = [s for s in starts if s == clock(row["開始"])]
        coords, label = locate(key, address)
        jobs.append((row, duration, starts, address, coords, label))
    matrix = request_json("https://api.openrouteservice.org/v2/matrix/driving-car", key,
                          {"locations": [j[4] for j in jobs], "metrics": ["duration", "distance"]})
    n = len(jobs)
    raw = matrix["durations"]
    if any(v is None for line in raw for v in line):
        raise ValueError("部分案場間無法取得道路車程。")
    drive = [[math.ceil(v / 60) for v in line] for line in raw]
    # Beam search, open route, no depot; lunch may occur before a drive or job.
    states = [(0, 480, False, (), ())]
    for depth in range(n):
        candidates = {}
        for cost, finish, lunch, order, times in states:
            for i, job in enumerate(jobs):
                if i in order:
                    continue
                travel = 0 if not order else max(buffer, drive[order[-1]][i])
                for take_lunch in (False, True):
                    if take_lunch and (lunch or not order):
                        continue
                    depart = max(finish, 660) + 30 if take_lunch else finish
                    if take_lunch and depart > 870:
                        continue
                    arrival = depart + travel
                    for start in job[2]:
                        if start < arrival or (not order and start != 480):
                            continue
                        end = start + job[1]
                        if end > end_minutes:
                            continue
                        rested = lunch or take_lunch or min(start, 870) - max(arrival, 660) >= 30
                        if not rested and end > 840:
                            continue
                        new_order = order + (i,)
                        state = (cost + (drive[order[-1]][i] if order else 0), end, rested,
                                 new_order, times + ((start, end, travel),))
                        k = (frozenset(new_order), i, rested, end)
                        if k not in candidates or state[0] < candidates[k][0]:
                            candidates[k] = state
        states = sorted(candidates.values(), key=lambda s: (s[0], s[1]))[:1500]
        if not states:
            raise ValueError("無符合 08:00 首案、客戶時段與午休的候選路線；保留原班表。")
    valid = [s for s in states if s[2] or s[1] <= 840]
    if not valid:
        raise ValueError("無符合午休的路線。")
    cost, finish, _, order, times = min(valid, key=lambda s: (s[1] > 1020, s[0], s[1]))
    original = sum(drive[i][i+1] for i in range(n-1))
    result = []
    for i, (start, end, travel) in zip(order, times):
        row = dict(jobs[i][0])
        row.update({"開始": fmt(start), "結束": fmt(end), "地址": jobs[i][3],
                    "定位結果": jobs[i][5], "交通緩衝(分鐘)": travel})
        result.append(row)
    return result, original, cost
