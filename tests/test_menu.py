"""Offline test: feeds menu.py fixture data shaped like Purdue's API."""
import json, sys, tempfile
from datetime import date, datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import menu


def st(name, *items):
    return {"Name": name, "Items": [{"Name": i} for i in items]}


FORD = {"Meals": [{"Name": "Dinner", "Stations": [
    st("BoilerQ", "Hamburger", "Hamburger Bun", "Grill Toppers", "Thin Cut Fries",
       "Battered Green Beans", "Chipotle Ranch Dip", "Smoky Honey BBQ Sauce"),
    st("Potāto, Potäto", "Barbecue Pork Loin", "Roasted Brussels Sprouts",
       "Loaded Mashed Potatoes", "Garlic Cheese Biscuit", "Whipped Butter"),
    st("Sugar Hill", "Sundae Bar")]}]}
HILL = {"Meals": [
    {"Name": "Late Lunch", "Stations": [st("Power Up", "Grilled Cheese", "Bacon Bits")]},
    {"Name": "Dinner", "Stations": [
        st("Clickbait", "Spaghetti", "Meatballs with Marinara", "Marinara Sauce",
           "Grated Parmesan Cheese", "Garlic Cheese Bread"),
        st("Firewall", "Kristina's Sweet Heat Chicken Wings", "Hidden Valley Ranch Dressing",
           "Celery Sticks")]}]}
BOWL = {"Meals": [{"Name": "Dinner", "Stations": [
    st("Main Course", "Chicken Empanada Bowl"), st("Salads", "Salads and Wraps")]}]}

FORD["Meals"][0]["Hours"] = {"StartTime": "17:00:00", "EndTime": "21:00:00"}
# weekend shape: Lunch marked Closed with no stations, Late Lunch actually served
WINDSOR = {"Meals": [
    {"Name": "Lunch", "Status": "Closed", "Hours": None, "Stations": []},
    {"Name": "Late Lunch", "Status": "Open", "Hours": {"StartTime": "14:00:00", "EndTime": "17:00:00"},
     "Stations": [st("Regent Grill", "Turkey Burger")]},
    {"Name": "Dinner", "Status": "Closed", "Hours": None, "Stations": []}]}

fixtures = {"Ford": FORD, "Hillenbrand": HILL, "1bowl at Meredith Hall": BOWL, "Windsor": WINDSOR}
menu.fetch = lambda loc, d: fixtures.get(loc, {"Meals": []})

tmp = Path(tempfile.mkdtemp())
menu.ROOT, menu.HISTORY = tmp, tmp / "history.json"

def run(day, hour):
    class FakeDT(datetime):
        @classmethod
        def now(cls, tz=None):
            return datetime(day.year, day.month, day.day, hour, 0, tzinfo=tz)
    menu.datetime = FakeDT
    menu.main()
    return (tmp / "today.txt").read_text()

out1 = run(date(2026, 12, 2), 17)
assert "Ford: Hamburger, Thin Cut Fries, Barbecue Pork Loin, Roasted Brussels Sprouts\n" in out1, out1
assert "Bun" not in out1 and "Sauce" not in out1 and "Ranch" not in out1
assert "Hillenbrand: Spaghetti, Meatballs with Marinara, Kristina's Sweet Heat Chicken Wings\n" in out1
assert "1bowl: Chicken Empanada Bowl\n" in out1
assert "Earhart: closed or no menu" in out1
assert "New:" not in out1                      # first run never flags new
lunch = (tmp / "lunch-today.txt").read_text()
assert (tmp / "dinner-tomorrow.txt").read_text().startswith("Dinner tomorrow, Thu Dec 3:")
assert "Hillenbrand: Grilled Cheese" in lunch and "Bacon" not in lunch   # Late Lunch fallback

# weekend-style closures
assert "Windsor: Turkey Burger" in lunch, lunch                        # Closed Lunch -> Late Lunch
assert "Windsor: closed or no menu" in out1                             # Closed Dinner
j = json.loads((tmp / "menu.json").read_text())["meals"]
courts = {c["name"]: c for c in j["dinner-today"]["courts"]}
assert courts["Ford"]["status"] == "open" and courts["Ford"]["end"] == "21:00", courts["Ford"]
assert courts["Windsor"]["status"] == "closed" and courts["Earhart"]["status"] == "closed"
lcourts = {c["name"]: c for c in j["lunch-today"]["courts"]}
assert lcourts["Windsor"]["start"] == "14:00" and lcourts["Windsor"]["items"] == ["Turkey Burger"]
assert j["dinner-tomorrow"]["date"] == "2026-12-03"

# next day: add a never-seen dish -> flagged new, in both morning and evening runs
FORD["Meals"][0]["Stations"][1]["Items"].append({"Name": "Pot Roast"})
run(date(2026, 12, 3), 10)
out3 = run(date(2026, 12, 3), 17)
assert "New: Pot Roast at Ford" in out3, out3
assert "Hamburger at" not in out3            # seen yesterday -> not new
assert menu.is_dish("Cowboy Butter Grilled Chicken") and not menu.is_dish("Garlic Butter")
assert not menu.is_dish("Sausage & Queso Dip") and not menu.is_dish("Hot Sandwich Toppings")
print(out1); print(out3); print("ALL TESTS PASSED")
