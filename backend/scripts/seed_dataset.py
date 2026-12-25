"""Idempotent seeder for the official Twiggy Genie dataset (120 restaurants, 3,000 dishes)."""

from __future__ import annotations

import json
import sys
from pathlib import Path

from sqlalchemy.orm import Session

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.config import get_settings
from app.database import SessionLocal
from app.models.dish import Dish
from app.models.restaurant import Restaurant
from app.services.constants import normalize_allergens


def seed_dataset(db: Session, dataset_dir: Path | None = None) -> tuple[int, int]:
    """Upsert all official restaurants and dishes while preserving exact dataset IDs."""
    data_dir = dataset_dir or get_settings().dataset_dir
    restaurants_data = json.loads((data_dir / "restaurants.json").read_text(encoding="utf-8"))
    dishes_data = json.loads((data_dir / "dishes.json").read_text(encoding="utf-8"))

    for row in restaurants_data:
        restaurant = Restaurant(
            id=row["id"],
            name=row["name"],
            city=row["city"],
            cuisine=row["cuisine"],
            description=row["description"],
            lat=float(row["lat"]),
            lng=float(row["lng"]),
            rating=float(row["rating"]),
            open_hours=row["open_hours"],
            is_open=bool(row["is_open"]),
            price_band=int(row["price_band"]),
        )
        db.merge(restaurant)

    db.flush()

    for row in dishes_data:
        raw_allergens = row.get("allergens")
        allergens_known = isinstance(raw_allergens, list)
        normalized = normalize_allergens(raw_allergens) if allergens_known else None
        dish = Dish(
            id=row["id"],
            restaurant_id=row["restaurant_id"],
            name=row["name"],
            veg_type=row["veg_type"],
            jain_friendly=bool(row["jain_friendly"]),
            spice_level=int(row["spice_level"]),
            allergens=normalized,
            allergens_known=allergens_known,
            price=int(row["price"]),
            prep_minutes=int(row["prep_minutes"]),
            rating=float(row["rating"]),
        )
        db.merge(dish)

    db.commit()
    return len(restaurants_data), len(dishes_data)


def main() -> int:
    with SessionLocal() as db:
        r_count, d_count = seed_dataset(db)
    print(f"Seeded {r_count} restaurants and {d_count} dishes successfully.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

