"""Shared domain constants, diet/allergen normalization, and city centroids."""

from __future__ import annotations

import re

VALID_DIETS: tuple[str, ...] = ("veg", "nonveg", "jain", "eggetarian")
VALID_VEG_TYPES: tuple[str, ...] = ("veg", "egg", "nonveg")
CANONICAL_ALLERGENS: tuple[str, ...] = (
    "dairy",
    "egg",
    "gluten",
    "peanut",
    "shellfish",
    "soy",
    "tree_nut",
)

# Exact centroids computed from the 20 official restaurants per city in datasets/restaurants.json
CITY_CENTROIDS: dict[str, tuple[float, float]] = {
    "Bengaluru": (12.96801, 77.58710),
    "Chennai": (13.06893, 80.27467),
    "Delhi": (28.62248, 77.21457),
    "Hyderabad": (17.38923, 78.48036),
    "Mumbai": (19.05897, 72.87822),
    "Pune": (18.51159, 73.87447),
}

_CITY_CANONICAL_MAP: dict[str, str] = {
    "bengaluru": "Bengaluru",
    "bangalore": "Bengaluru",
    "blr": "Bengaluru",
    "chennai": "Chennai",
    "madras": "Chennai",
    "delhi": "Delhi",
    "new delhi": "Delhi",
    "ncr": "Delhi",
    "hyderabad": "Hyderabad",
    "hyd": "Hyderabad",
    "mumbai": "Mumbai",
    "bombay": "Mumbai",
    "pune": "Pune",
}

_DIET_ALIASES: dict[str, str] = {
    "veg": "veg",
    "vegetarian": "veg",
    "pure veg": "veg",
    "pure_veg": "veg",
    "nonveg": "nonveg",
    "non-veg": "nonveg",
    "non_veg": "nonveg",
    "non vegetarian": "nonveg",
    "non-vegetarian": "nonveg",
    "jain": "jain",
    "jain-friendly": "jain",
    "jain_friendly": "jain",
    "eggetarian": "eggetarian",
    "egg": "eggetarian",
    "ovo-vegetarian": "eggetarian",
}

_ALLERGEN_ALIASES: dict[str, str] = {
    "peanut": "peanut",
    "peanuts": "peanut",
    "groundnut": "peanut",
    "groundnuts": "peanut",
    "tree_nut": "tree_nut",
    "tree nut": "tree_nut",
    "tree nuts": "tree_nut",
    "tree-nut": "tree_nut",
    "tree-nuts": "tree_nut",
    "treenut": "tree_nut",
    "treenuts": "tree_nut",
    "nuts": "tree_nut",
    "almond": "tree_nut",
    "almonds": "tree_nut",
    "cashew": "tree_nut",
    "cashews": "tree_nut",
    "walnut": "tree_nut",
    "walnuts": "tree_nut",
    "dairy": "dairy",
    "milk": "dairy",
    "lactose": "dairy",
    "cheese": "dairy",
    "butter": "dairy",
    "cream": "dairy",
    "gluten": "gluten",
    "wheat": "gluten",
    "barley": "gluten",
    "rye": "gluten",
    "soy": "soy",
    "soya": "soy",
    "soybean": "soy",
    "soybeans": "soy",
    "egg": "egg",
    "eggs": "egg",
    "shellfish": "shellfish",
    "shellfishes": "shellfish",
    "prawn": "shellfish",
    "prawns": "shellfish",
    "shrimp": "shellfish",
    "crab": "shellfish",
    "lobster": "shellfish",
}


def normalize_diet(value: str) -> str:
    cleaned = re.sub(r"\s+", " ", value.strip().lower())
    if cleaned not in _DIET_ALIASES:
        raise ValueError(
            f"Unsupported diet '{value}'. Must be one of: {', '.join(VALID_DIETS)}."
        )
    return _DIET_ALIASES[cleaned]


def normalize_allergen(value: str) -> str:
    cleaned = re.sub(r"\s+", " ", value.strip().lower())
    return _ALLERGEN_ALIASES.get(cleaned, cleaned.replace(" ", "_").replace("-", "_"))


def normalize_allergens(values: list[str] | None) -> list[str]:
    if not values:
        return []
    return sorted({normalize_allergen(v) for v in values if v and v.strip()})


def normalize_city(value: str) -> str:
    cleaned = re.sub(r"\s+", " ", value.strip().lower())
    return _CITY_CANONICAL_MAP.get(cleaned, value.strip())


def get_city_coordinates(city: str) -> tuple[float | None, float | None]:
    canonical = normalize_city(city)
    if canonical in CITY_CENTROIDS:
        return CITY_CENTROIDS[canonical]
    return (None, None)

