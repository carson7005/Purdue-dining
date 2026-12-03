"""Build a short Purdue dining summary for Carson's usual stations.

Writes lunch-today.txt, dinner-today.txt, lunch-tomorrow.txt, dinner-tomorrow.txt
and today.txt (the current meal), menu.json (the same meals plus hours and
open/closed status, for the iOS widget),
and keeps history.json so dishes not seen recently can be flagged as new.
Standard library only, so the GitHub Action needs no installs.
"""

import json
import re
import sys
import unicodedata
import urllib.parse
import urllib.request
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

API = "https://api.hfs.purdue.edu/menus/v2/locations/{loc}/{date}"
TZ = ZoneInfo("America/Indiana/Indianapolis")
ROOT = Path(__file__).parent
HISTORY = ROOT / "history.json"
NEW_WINDOW_DAYS = 14
MAX_PER_STATION = 2  # first items at a station are usually the mains

# Hall -> stations to report (None = every station)
HALLS = {
    "Earhart": ["Granite Grill", "Heartland Classics"],
    "Ford": ["BoilerQ", "Potato Potato"],
    "Hillenbrand": ["Clickbait", "Power Up", "Firewall"],
    "Wiley": ["La Fonda", "Classic Flavors"],
    "Windsor": ["Regent Grill"],
    "1bowl at Meredith Hall": None,
}
SHORT_NAME = {"1bowl at Meredith Hall": "1bowl"}

# Words that mark condiments, toppings and filler rather than a dish
SKIP_WORDS = [
    "sauce", "dressing", "dip", "bun", "butter", "margarine", "topper",
    "ranch", "tortilla", "cracker", "bacon bits", "shredded", "grated",
    "pickle slices", "sliced onions", "crushed red pepper", "baby carrots",
    "celery", "chutney", "salsa", "gravy", "glaze", "brown sugar", "syrup",
    "mayonnaise", "mayo", "cilantro", "roasted red peppers", "guacamole",
    "station", "ketchup", "mustard", "aioli", "chips", "salads and wraps",
    "applesauce", "peppers and onions", "topping", "jelly", "bread roll",
    "dinner roll", "yeasty roll",
]
# Words that suggest a main dish; these are listed before sides at a station
MAIN_WORDS = [
    "chicken", "beef", "pork", "steak", "burger", "fish", "salmon", "shrimp",
    "turkey", "ham", "sausage", "kielbasa", "brat", "hot dog", "tofu", "pasta",
    "pizza", "macaroni", "curry", "taco", "fajita", "burrito", "empanada",
    "wing", "rib", "risotto", "tortellini", "rigatoni", "spaghetti", "meatball",
    "sandwich", "cheesesteak", "bowl", "stew", "pierogi", "lasagna", "birria",
    "masala", "paneer", "grilled cheese", "noodle", "jollof", "piccata",
    "chorichicken", "stromboli", "shells", "enchilada", "quesadilla",
]
PLAIN_SIDES = {"long grain rice", "jasmine rice", "basmati rice", "white rice",
               "brown rice", "steamed rice"}


def norm(s: str) -> str:
    s = unicodedata.normalize("NFKD", s)
    s = "".join(c for c in s if not unicodedata.combining(c))
    return re.sub(r"[^a-z0-9]", "", s.lower())


HARD_SKIP = ["sauce", "dressing", "dip", "topping", "topper", "gravy", "glaze", " bun",
             "peppers and onions", "bread roll", "chips"]


def is_main(name: str) -> bool:
    low = name.lower()
    return any(w in low for w in MAIN_WORDS)


def is_dish(name: str) -> bool:
    low = name.lower().strip()
    if low in PLAIN_SIDES or any(w in low for w in HARD_SKIP):
        return False
    # a main-dish word beats softer filters ("Cowboy Butter Grilled Chicken")
    return is_main(low) or not any(w in low for w in SKIP_WORDS)


def fetch(loc: str, date: str):
    url = API.format(loc=urllib.parse.quote(loc), date=date)
    req = urllib.request.Request(url, headers={"Accept": "application/json",
                                               "User-Agent": "purdue-dining-summary"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)


def is_open(m) -> bool:
    """A meal counts as served only if it isn't marked Closed and has stations."""
    return bool(m) and (m.get("Status") or "Open").lower() != "closed" and bool(m.get("Stations"))


def find_meal(data, meal: str):
    meals = {m.get("Name", "").lower(): m for m in (data or {}).get("Meals") or []}
    names = ["lunch", "late lunch"] if meal == "lunch" else ["dinner"]
    # weekends often list "Lunch" as Closed with no stations but serve "Late Lunch"
    for n in names:
        if is_open(meals.get(n)):
            return meals[n]
    return None


def meal_hours(data, meal: str):
    """("11:00", "14:00") for the meal, or None if closed / no hours listed."""
    m = find_meal(data, meal)
    h = (m or {}).get("Hours") or {}
    start, end = h.get("StartTime"), h.get("EndTime")
    return (start[:5], end[:5]) if start and end else None


def dishes_for(data, meal: str, stations):
    m = find_meal(data, meal)
    if not m or not m.get("Stations"):
        return None
    wanted = None if stations is None else {norm(s) for s in stations}
    out, shown = [], []
    for st in m["Stations"]:
        if wanted is not None and norm(st.get("Name", "")) not in wanted:
            continue
        names = [(it.get("Name") or "").strip() for it in st.get("Items") or []]
        names = [n for n in names if n and is_dish(n) and n not in out]
        names.sort(key=lambda n: not is_main(n))
        out += names
        shown += names[:MAX_PER_STATION]
    return out, shown


def load_history():
    try:
        return json.loads(HISTORY.read_text())
    except (FileNotFoundError, json.JSONDecodeError):
        return {}


def build_json(meal: str, menus: dict, day, when: str) -> dict:
    """Structured version of one meal for the widget: every hall with status and hours."""
    courts = []
    for hall, stations in HALLS.items():
        short = SHORT_NAME.get(hall, hall)
        data = menus.get(hall)
        res = None if data is None else dishes_for(data, meal, stations)
        if res is None:
            # None data = API failed, so we don't actually know it's closed
            courts.append({"name": short, "status": "unknown" if data is None else "closed",
                           "items": []})
            continue
        dishes, shown = res
        hours = meal_hours(data, meal)
        courts.append({
            "name": short,
            "status": "open" if dishes else "empty",
            "start": hours[0] if hours else None,
            "end": hours[1] if hours else None,
            "items": shown,
            "all": dishes,
        })
    return {"meal": meal, "when": when, "date": day.isoformat(),
            "title": f"{'Lunch' if meal == 'lunch' else 'Dinner'} {when}, {day:%a %b} {day.day}",
            "courts": courts}


def build(meal: str, menus: dict, today, history: dict, when: str = "today", real_today=None):
    """Return (text, dishes_seen) for one meal on the date `today`."""
    label = "Lunch" if meal == "lunch" else "Dinner"
    lines = [f"{label} {when}, {today:%a %b} {today.day}:"]
    seen, new = [], []
    cutoff = (today - timedelta(days=NEW_WINDOW_DAYS)).isoformat()
    for hall, stations in HALLS.items():
        short = SHORT_NAME.get(hall, hall)
        data = menus.get(hall)
        res = None if data is None else dishes_for(data, meal, stations)
        if res is None:
            lines.append(f"{short}: closed or no menu")
            continue
        dishes, shown = res
        if not dishes:
            lines.append(f"{short}: nothing at your stations")
            continue
        lines.append(f"{short}: " + ", ".join(shown))
        # only flag "new" once there's at least a day of history before today
        started = history.get("_started", (real_today or today).isoformat())
        for d in dishes:
            seen.append(d)
            rec = history.get("dishes", {}).get(d) or {}
            # date this dish was last served before today
            prior = rec.get("prev") if rec.get("last") == today.isoformat() else rec.get("last")
            if started < (real_today or today).isoformat() and (prior is None or prior < cutoff):
                new.append(f"{d} at {short}")
    if new:
        lines.append("New: " + "; ".join(new[:3]))
    return "\n".join(lines) + "\n", seen


def fetch_all(date: str):
    menus = {}
    for hall in HALLS:
        try:
            menus[hall] = fetch(hall, date)
        except Exception as e:  # one hall failing shouldn't sink the rest
            print(f"warn: {hall} {date}: {e}", file=sys.stderr)
            menus[hall] = None
    return menus


def main():
    now = datetime.now(TZ)
    today = now.date()
    history = load_history()
    texts, today_seen, structured = {}, [], {}
    for when, day in (("today", today), ("tomorrow", today + timedelta(days=1))):
        menus = fetch_all(day.isoformat())
        for meal in ("lunch", "dinner"):
            text, seen = build(meal, menus, day, history, when, today)
            texts[f"{meal}-{when}"] = text
            (ROOT / f"{meal}-{when}.txt").write_text(text)
            structured[f"{meal}-{when}"] = build_json(meal, menus, day, when)
            if when == "today":
                today_seen += seen

    # today.txt kept for the original shortcut: lunch before 2 PM, dinner after
    current = "lunch" if now.hour < 14 else "dinner"
    (ROOT / "today.txt").write_text(texts[f"{current}-today"])

    (ROOT / "menu.json").write_text(json.dumps(
        {"generated": now.isoformat(timespec="minutes"), "meals": structured}, indent=1) + "\n")

    date = today.isoformat()
    history.setdefault("_started", date)
    dishes = history.setdefault("dishes", {})
    for d in today_seen:
        rec = dishes.setdefault(d, {})
        if rec.get("last") != date:
            rec["prev"], rec["last"] = rec.get("last"), date
    history["dishes"] = dict(sorted(dishes.items()))
    HISTORY.write_text(json.dumps(history, indent=1) + "\n")
    print("".join(texts.values()))


if __name__ == "__main__":
    main()
