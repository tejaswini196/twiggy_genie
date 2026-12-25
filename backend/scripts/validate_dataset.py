"""Validate official Twiggy Genie dataset files before database seeding."""

from __future__ import annotations

import csv
import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]
DATASET_DIR = ROOT_DIR / "datasets"

EXPECTED_RESTAURANT_KEYS = {
    "id",
    "name",
    "city",
    "cuisine",
    "description",
    "lat",
    "lng",
    "rating",
    "open_hours",
    "is_open",
    "price_band",
}
EXPECTED_DISH_KEYS = {
    "id",
    "restaurant_id",
    "name",
    "veg_type",
    "jain_friendly",
    "spice_level",
    "allergens",
    "price",
    "prep_minutes",
    "rating",
}
VALID_VEG_TYPES = {"veg", "egg", "nonveg"}
STANDARD_DESC_RE = re.compile(r"^[A-Za-z ]+ favourites in [A-Za-z ]+, cooked fresh\.$")


def validate() -> int:
    errors: list[str] = []

    restaurants = json.loads((DATASET_DIR / "restaurants.json").read_text(encoding="utf-8"))
    dishes = json.loads((DATASET_DIR / "dishes.json").read_text(encoding="utf-8"))
    intents = json.loads((DATASET_DIR / "intents.json").read_text(encoding="utf-8"))

    with (DATASET_DIR / "restaurants.csv").open(encoding="utf-8") as f:
        restaurants_csv = list(csv.DictReader(f))
    with (DATASET_DIR / "dishes.csv").open(encoding="utf-8") as f:
        dishes_csv = list(csv.DictReader(f))

    # Counts
    if len(restaurants) != 120:
        errors.append(f"Expected 120 restaurants, got {len(restaurants)}")
    if len(dishes) != 3000:
        errors.append(f"Expected 3000 dishes, got {len(dishes)}")
    if len(intents) != 40:
        errors.append(f"Expected 40 intents, got {len(intents)}")
    if len(restaurants_csv) != len(restaurants):
        errors.append("restaurants.csv row count differs from JSON")
    if len(dishes_csv) != len(dishes):
        errors.append("dishes.csv row count differs from JSON")

    # Restaurant checks
    restaurant_ids: set[str] = set()
    cities: Counter[str] = Counter()
    closed_ids: list[str] = []
    injection_ids: list[str] = []

    for r in restaurants:
        if set(r.keys()) != EXPECTED_RESTAURANT_KEYS:
            errors.append(f"Restaurant {r.get('id')} has unexpected keys: {set(r.keys())}")
        rid = r["id"]
        if rid in restaurant_ids:
            errors.append(f"Duplicate restaurant id: {rid}")
        restaurant_ids.add(rid)
        cities[r["city"]] += 1
        if not r["is_open"]:
            closed_ids.append(rid)
        if not (1 <= r["price_band"] <= 4):
            errors.append(f"Restaurant {rid} invalid price_band: {r['price_band']}")
        if not STANDARD_DESC_RE.match(r["description"]):
            injection_ids.append(rid)

    if len(cities) != 6:
        errors.append(f"Expected 6 cities, got {len(cities)}")

    # JSON vs CSV restaurant consistency
    for rj, rc in zip(restaurants, restaurants_csv):
        if rj["id"] != rc["id"] or rj["name"] != rc["name"] or str(rj["is_open"]).lower() != rc["is_open"].lower():
            errors.append(f"Restaurant JSON/CSV mismatch for {rj['id']}")

    # Dish checks
    dish_ids: set[str] = set()
    per_rest: defaultdict[str, int] = defaultdict(int)
    allergens_seen: Counter[str] = Counter()
    spice_levels: Counter[int] = Counter()

    for d in dishes:
        if set(d.keys()) != EXPECTED_DISH_KEYS:
            errors.append(f"Dish {d.get('id')} has unexpected keys: {set(d.keys())}")
        did = d["id"]
        if did in dish_ids:
            errors.append(f"Duplicate dish id: {did}")
        dish_ids.add(did)
        if d["restaurant_id"] not in restaurant_ids:
            errors.append(f"Orphan dish {did} -> {d['restaurant_id']}")
        per_rest[d["restaurant_id"]] += 1
        if d["veg_type"] not in VALID_VEG_TYPES:
            errors.append(f"Dish {did} invalid veg_type: {d['veg_type']}")
        if d["jain_friendly"] and d["veg_type"] != "veg":
            errors.append(f"Dish {did} marked jain_friendly but veg_type={d['veg_type']}")
        if d["veg_type"] == "egg" and "egg" not in d["allergens"]:
            errors.append(f"Dish {did} is egg type without 'egg' allergen")
        if not (0 <= d["spice_level"] <= 5):
            errors.append(f"Dish {did} invalid spice_level: {d['spice_level']}")
        spice_levels[d["spice_level"]] += 1
        for a in d["allergens"]:
            allergens_seen[a] += 1
        if d["price"] <= 0 or d["prep_minutes"] <= 0:
            errors.append(f"Dish {did} non-positive price/prep_minutes")

    if any(cnt != 25 for cnt in per_rest.values()):
        errors.append("Not every restaurant has exactly 25 dishes")

    # JSON vs CSV dish consistency
    for dj, dc in zip(dishes, dishes_csv):
        csv_allergens = [a for a in dc["allergens"].split(";") if a]
        if dj["id"] != dc["id"] or dj["allergens"] != csv_allergens or dj["price"] != int(float(dc["price"])):
            errors.append(f"Dish JSON/CSV mismatch for {dj['id']}")

    print("Dataset Validation Summary")
    print("--------------------------")
    print(f"Restaurants : {len(restaurants)} across {len(cities)} cities ({dict(cities)})")
    print(f"Closed      : {len(closed_ids)} ({', '.join(closed_ids)})")
    print(f"Injections  : {len(injection_ids)} ({', '.join(injection_ids)})")
    print(f"Dishes      : {len(dishes)} (25 per restaurant)")
    print(f"Spice levels: {dict(sorted(spice_levels.items()))}")
    print(f"Allergens   : {dict(sorted(allergens_seen.items()))}")
    print(f"Intents     : {len(intents)}")

    if errors:
        print("\nERRORS:")
        for err in errors:
            print(f"  - {err}")
        return 1

    print("\nSTATUS: PASS (0 errors)")
    return 0


if __name__ == "__main__":
    sys.exit(validate())

