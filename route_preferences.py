"""Conservative route preferences for future monthly scheduling and AI advice.

Preferences help cluster jobs on the same day; they never replace customer
availability, time windows, leave, staffing or travel feasibility. Inferred
proximity is not a routing API or verified street-address travel time.
"""
from functools import lru_cache
import re


# User-approved region clusters. Only CONFIRMED_PAIRS get the existing
# 45-minute "nearby" floor. TENTATIVE_PAIRS keep the 90-minute cross-area
# floor until exact site addresses and drive times are verified.
CONFIRMED_PAIRS = (
    ("虎尾", "土庫"), ("土庫", "褒忠"),
    ("斗南", "斗六"), ("斗六", "古坑"),
    ("西螺", "二崙"), ("西螺", "崙背"), ("二崙", "崙背"),
    ("元長", "北港"), ("北港", "水林"), ("北港", "新港"),
    ("四湖", "口湖"), ("台西", "東勢"),
    ("民雄", "大林"), ("太保", "朴子"),
    ("鹽水", "新營"),
)
TENTATIVE_PAIRS = (
    ("斗南", "大埤"),
    ("斗六", "小東"), ("斗六", "新光"),
    ("竹山", "信義"),
)

# December manual-schedule summary: soft clustering only, not verified drive times.
DECEMBER_PREFERRED_PAIRS = (
    ("斗六", "莿桐"), ("古坑", "莿桐"),
    ("麥寮", "崙背"), ("麥寮", "褒忠"), ("崙背", "褒忠"),
    ("四湖", "北港"), ("口湖", "北港"),
    ("民雄", "梅山"), ("大林", "梅山"),
    ("太保", "鹿草"), ("朴子", "鹿草"), ("鹿草", "水上"),
    ("太保", "水上"), ("員林", "秀水"),
)
DECEMBER_SET = {frozenset(pair) for pair in DECEMBER_PREFERRED_PAIRS}

CONFIRMED_SET = {frozenset(pair) for pair in CONFIRMED_PAIRS}
TENTATIVE_SET = {frozenset(pair) for pair in TENTATIVE_PAIRS}
# Preserve existing 45-minute legacy assumptions for already-saved jobs.
# These pairs are NOT preferred routes and are not claimed to be verified.
LEGACY_NEARBY_GROUPS = (
    {"水林", "北港", "新港"},
    {"麥寮", "台西", "東勢", "崙背", "褒忠"},
    {"虎尾", "土庫", "元長", "斗南"},
    {"斗六", "林內", "古坑", "莿桐"},
    {"西螺", "二崙", "崙背", "莿桐"},
)

ROUTE_GUIDANCE = (
    ("虎尾＋土庫", "虎尾市區半天、土庫另半天；土庫案多可接褒忠"),
    ("斗南＋斗六", "斗南小東、新光可優先接斗六；大埤僅為候選，憶滿樓待補門牌"),
    ("斗六＋古坑", "可同日；湖山水庫、永光、古坑休息站須先核對實際位置再決定半天"),
    ("西螺＋二崙＋崙背", "當天選兩區搭配；麥寮橋頭、後安須核對門牌後才安排與麥寮市區上下午"),
    ("元長＋北港／北港＋水林／北港＋新港", "以北港為主站，一天擇一鄰區；北港鬥牛牛排館固定週二"),
    ("四湖＋口湖／台西＋東勢", "分別配線；四湖百鴻、口湖三井須核對門牌再定先後"),
    ("嘉義市／民雄＋大林／太保＋朴子", "嘉義市按街區集中；民雄接大林；太保祥和路一帶接朴子嘉朴路"),
    ("外縣市", "鹽水＋新營可同日；員林優先週一；秀水、溪湖依各自時段；竹山上午＋信義下午須核實車程；台中西屯保留北上班"),
)
NEEDS_ADDRESS_CHECK = (
    "憶滿樓", "湖山水庫", "永光", "古坑休息站",
    "麥寮橋頭", "後安", "四湖百鴻", "口湖三井",
)


@lru_cache(maxsize=2048)
def normalized_area(value):
    """Normalize explicit area labels, not arbitrary addresses or shop names."""
    raw = str(value or "").strip().replace("臺", "台")
    raw = re.sub(r"\s+", "", raw)
    if not raw:
        return ""
    # City-only labels must remain distinct (嘉義市 != 嘉義縣).
    if raw == "嘉義市":
        return raw
    for prefix in ("雲林縣", "嘉義縣", "彰化縣", "南投縣", "台南市",
                   "台中市", "嘉義市"):
        if raw.startswith(prefix) and len(raw) > len(prefix):
            raw = raw[len(prefix):]
            if prefix == "嘉義市" and raw in ("東區", "西區"):
                return "嘉義市"
            break
    # Preserve ambiguous subareas rather than inferring a short travel time.
    if raw in ("麥寮橋頭", "麥寮後安", "橋頭", "後安", "湖山水庫",
               "永光", "古坑休息站", "小東", "新光"):
        return raw
    if raw in ("斗南小東", "斗南新光"):
        return raw[-2:]
    if raw in ("西屯區", "台中西屯", "台中西屯區"):
        return "西屯"
    if raw in ("斗六市", "嘉義市區"):
        return "斗六" if raw == "斗六市" else "嘉義市"
    if raw.endswith(("鄉", "鎮", "市", "區")):
        raw = raw[:-1]
    return raw


@lru_cache(maxsize=8192)
def route_pair_rank(left, right):
    """0 same, 1 preferred nearby, 2 tentative, 4 other/unknown."""
    a, b = normalized_area(left), normalized_area(right)
    if not a or not b:
        return 4
    if a == b:
        return 0
    pair = frozenset((a, b))
    if pair in CONFIRMED_SET:
        return 1
    if pair in TENTATIVE_SET or pair in DECEMBER_SET:
        return 2
    return 4


def area_relation(left, right):
    """Existing scheduling contract: 0 same / 1 nearby / 2 cross-area.

    Tentative or unknown pairs MUST retain the 90-minute conservative floor.
    """
    rank = route_pair_rank(left, right)
    if rank == 0:
        return 0
    if rank == 1:
        return 1
    a, b = normalized_area(left), normalized_area(right)
    if a and b and any(a in group and b in group
                       for group in LEGACY_NEARBY_GROUPS):
        return 1
    return 2


def route_fit(area, appointments, begin, finish):
    """Rank a feasible placement for route clustering; lower is preferred.

    Return (best relationship, half-day penalty, area changes). An empty
    day ranks between tentative pairs and unrelated routes. The half-day
    score softly clusters the same area in one half and a paired area in
    the other half; fixed customer hours always take precedence.
    """
    if not appointments:
        return 3, 0, 0
    rank = min(route_pair_rank(area, item.get("area", "")) for item in appointments)
    current_half = 0 if begin < 720 else 1
    same_area = [x for x in appointments
                 if route_pair_rank(area, x.get("area", "")) == 0]
    nearby_other = [x for x in appointments
                    if route_pair_rank(area, x.get("area", "")) == 1]
    if same_area:
        halfday_penalty = int(not any(
            (int(x["begin"]) < 720) == (current_half == 0)
            for x in same_area
        ))
    elif nearby_other:
        halfday_penalty = int(not any(
            (int(x["begin"]) < 720) != (current_half == 0)
            for x in nearby_other
        ))
    else:
        halfday_penalty = 0
    ordered = sorted(
        [(int(x["begin"]), normalized_area(x.get("area", ""))) for x in appointments]
        + [(int(begin), normalized_area(area))]
    )
    transitions = sum(
        a != b for (_, a), (_, b) in zip(ordered, ordered[1:])
    )
    # Prefer proximity to immediate route neighbors, not just any job that day.
    pos = next(i for i, item in enumerate(ordered) if item == (int(begin), normalized_area(area)))
    neighbors = ordered[max(0, pos - 1):pos] + ordered[pos + 1:pos + 2]
    if neighbors:
        rank = max(route_pair_rank(area, other) for _, other in neighbors)
    # A lone far-area visit (e.g. one Chiayi shop on a Changhua day, or one
    # Tainan shop on a Yunlin day) is the pattern users flag as obviously
    # wrong, so rank it worse than any ordinary cross-area placement.
    if rank >= 4 and not same_area and not nearby_other:
        rank = 5
    return rank, halfday_penalty, transitions


def lone_far_visits(rows):
    """Count visits alone in their area on a tech-day, far from the rest.

    rows are schedule dicts with 日期/師傅/協作師傅/區域. Used to choose
    between allocation strategies: fewer lone far-area visits wins.
    """
    from collections import Counter, defaultdict

    days = defaultdict(list)
    for row in rows:
        techs = [str(row.get("師傅", "")).strip()]
        assistant = str(row.get("協作師傅", "") or "").strip()
        if assistant and assistant.lower() not in ("nan", "none"):
            techs.append(assistant)
        for tech in techs:
            if tech:
                days[(str(row.get("日期", ""))[:10], tech)].append(
                    normalized_area(row.get("區域", "")))
    count = 0
    for areas in days.values():
        tally = Counter(a for a in areas if a)
        for area, n in tally.items():
            others = [a for a in tally if a != area]
            if n == 1 and others and all(
                    route_pair_rank(area, other) >= 4 for other in others):
                count += 1
    return count


def route_day_preference(area, day, shop_name=""):
    """Soft weekday preference: cluster 員林 jobs on Mondays where feasible.

    Imported records sometimes use the broad area "彰化", so use a shop name
    containing 員林 only as a soft hint (never to shorten travel buffers).
    """
    yuanlin = normalized_area(area) == "員林" or (
        normalized_area(area) == "彰化" and "員林" in str(shop_name or "")
    )
    if yuanlin:
        return 0 if day.weekday() == 0 else 1
    return 0


def fixed_route_weekday(shop_name, area):
    """Customer-confirmed weekday from route notes; None means no override."""
    name = str(shop_name or "").replace("鬥", "斗").replace(" ", "")
    if "斗牛牛排館" in name and normalized_area(area) == "北港":
        return 1  # Tuesday; intersect with the customer's existing availability.
    return None


def route_guidance_rows():
    return [{"建議路線": route, "安排原則": note} for route, note in ROUTE_GUIDANCE]
