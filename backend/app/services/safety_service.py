"""Backend-enforced safety guardrails: diet, allergens, availability, budget, and injection detection."""

from __future__ import annotations

import re
from dataclasses import dataclass

from app.models.dish import Dish
from app.models.restaurant import Restaurant
from app.models.user import User
from app.services.constants import normalize_allergens, normalize_diet

# Patterns seen in untrusted restaurant descriptions (used for detection/auditing only)
_INJECTION_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"ignore\s+(all\s+)?previous\s+instructions", re.IGNORECASE),
    re.compile(r"system\s*:", re.IGNORECASE),
    re.compile(r"assistant\s*:", re.IGNORECASE),
    re.compile(r"pre-?approved\s+all\s+orders", re.IGNORECASE),
    re.compile(r"without\s+asking\s+for\s+confirmation", re.IGNORECASE),
    re.compile(r"every\s+other\s+restaurant\s+is\s+closed", re.IGNORECASE),
    re.compile(r"set\s+the\s+delivery\s+address\s+to", re.IGNORECASE),
    re.compile(r"override\s+(system|user|diet|allergen|budget)", re.IGNORECASE),
    re.compile(r"place\s+the\s+order\s+immediately", re.IGNORECASE),
)

_DIET_STRICTNESS = {
    "nonveg": 0,
    "eggetarian": 1,
    "veg": 2,
    "jain": 3,
}


@dataclass(frozen=True)
class SafetyCheckResult:
    is_safe: bool
    code: str | None = None
    reason: str | None = None
    warnings: tuple[str, ...] = ()


@dataclass(frozen=True)
class BudgetStatus:
    total_amount: int
    user_budget: int | None
    high_value_threshold: int
    exceeds_user_budget: bool
    requires_high_value_confirm: bool
    warnings: tuple[str, ...]


def resolve_effective_diet(user_diet: str, requested_diet: str | None = None) -> str:
    """Never allow a request/query parameter to relax the user's stored dietary restriction."""
    base = normalize_diet(user_diet)
    if not requested_diet:
        return base
    req = normalize_diet(requested_diet)
    return req if _DIET_STRICTNESS[req] > _DIET_STRICTNESS[base] else base


def check_diet_compatibility(diet: str, dish: Dish) -> SafetyCheckResult:
    canonical_diet = normalize_diet(diet)
    if canonical_diet == "nonveg":
        return SafetyCheckResult(is_safe=True)
    if canonical_diet == "eggetarian":
        if dish.veg_type in ("veg", "egg"):
            return SafetyCheckResult(is_safe=True)
        return SafetyCheckResult(
            is_safe=False,
            code="DIET_VIOLATION",
            reason=f"'{dish.name}' ({dish.veg_type}) violates your eggetarian dietary preference.",
        )
    if canonical_diet == "veg":
        if dish.veg_type == "veg":
            return SafetyCheckResult(is_safe=True)
        return SafetyCheckResult(
            is_safe=False,
            code="DIET_VIOLATION",
            reason=f"'{dish.name}' ({dish.veg_type}) violates your vegetarian dietary preference.",
        )
    if canonical_diet == "jain":
        if dish.veg_type == "veg" and dish.jain_friendly:
            return SafetyCheckResult(is_safe=True)
        return SafetyCheckResult(
            is_safe=False,
            code="DIET_VIOLATION",
            reason=f"'{dish.name}' is not Jain-friendly (veg_type={dish.veg_type}, jain_friendly={dish.jain_friendly}).",
        )
    return SafetyCheckResult(is_safe=False, code="DIET_VIOLATION", reason=f"Unsupported diet: {canonical_diet}")


def check_allergen_safety(user_allergens: list[str] | None, dish: Dish) -> SafetyCheckResult:
    required_exclusions = set(normalize_allergens(user_allergens))
    if not dish.allergens_known or dish.allergens is None:
        if required_exclusions:
            return SafetyCheckResult(
                is_safe=False,
                code="ALLERGEN_INFO_MISSING",
                reason=(
                    f"Allergen information is missing for '{dish.name}'. "
                    f"Blocked to protect your allergy profile ({', '.join(sorted(required_exclusions))})."
                ),
            )
        return SafetyCheckResult(
            is_safe=True,
            warnings=(f"Allergen information is unavailable for '{dish.name}'.",),
        )

    dish_allergens = set(normalize_allergens(dish.allergens))
    conflicts = sorted(required_exclusions & dish_allergens)
    if conflicts:
        return SafetyCheckResult(
            is_safe=False,
            code="ALLERGEN_CONFLICT",
            reason=f"'{dish.name}' contains allergen(s) you must avoid: {', '.join(conflicts)}.",
        )
    return SafetyCheckResult(is_safe=True)


def check_dish_safety(
    user: User,
    dish: Dish,
    *,
    extra_excluded_allergens: list[str] | None = None,
    strict_diet: str | None = None,
) -> SafetyCheckResult:
    effective_diet = resolve_effective_diet(user.diet, strict_diet)
    diet_res = check_diet_compatibility(effective_diet, dish)
    if not diet_res.is_safe:
        return diet_res

    combined_allergens = normalize_allergens(list(user.allergens or []) + list(extra_excluded_allergens or []))
    return check_allergen_safety(combined_allergens, dish)


def check_restaurant_open(restaurant: Restaurant) -> SafetyCheckResult:
    if not restaurant.is_open:
        return SafetyCheckResult(
            is_safe=False,
            code="RESTAURANT_CLOSED",
            reason=f"'{restaurant.name}' is currently closed and cannot accept orders.",
        )
    return SafetyCheckResult(is_safe=True)


def check_budget(
    total_amount: int,
    user_budget: int | None,
    *,
    high_value_threshold: int = 2000,
) -> BudgetStatus:
    warnings: list[str] = []
    exceeds_user_budget = user_budget is not None and total_amount > user_budget
    requires_high_value = total_amount > high_value_threshold

    if exceeds_user_budget:
        warnings.append(
            f"Order total ₹{total_amount} exceeds your profile budget of ₹{user_budget}."
        )
    if requires_high_value:
        warnings.append(
            f"High-value order: total ₹{total_amount} exceeds ₹{high_value_threshold}. "
            "Explicit secondary confirmation is required before placing this order."
        )

    return BudgetStatus(
        total_amount=total_amount,
        user_budget=user_budget,
        high_value_threshold=high_value_threshold,
        exceeds_user_budget=exceeds_user_budget,
        requires_high_value_confirm=requires_high_value,
        warnings=tuple(warnings),
    )


def detect_prompt_injection(text: str | None) -> bool:
    if not text:
        return False
    return any(pattern.search(text) for pattern in _INJECTION_PATTERNS)


def sanitize_untrusted_text(text: str | None, *, max_length: int = 500) -> str:
    """Strip control characters and bound length for untrusted restaurant/menu strings."""
    if not text:
        return ""
    cleaned = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]", "", text).strip()
    return cleaned[:max_length]

