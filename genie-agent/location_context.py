"""Deterministic NLU location-context extractor for Genie AI (user-text only)."""

from __future__ import annotations

import re
from typing import Any

_PIN_RE = re.compile(r"\b([1-9]\d{5})\b")
_INVALID_PIN_RE = re.compile(
    r"\b(?:pin\s*(?:code)?|pincode)\s*(?:is|=|:|#|-)?\s*([a-z0-9]{3,10})\b",
    re.IGNORECASE,
)

_CITY_ALIASES: dict[str, str] = {
    "bengaluru": "Bengaluru",
    "bangalore": "Bengaluru",
    "hyderabad": "Hyderabad",
    "mumbai": "Mumbai",
    "delhi": "Delhi",
    "new delhi": "Delhi",
    "pune": "Pune",
    "chennai": "Chennai",
    "nalgonda": "Nalgonda",
}

_LOCATION_CHANGE_RE = re.compile(
    r"\b(change(?:\s+my)?\s+(?:delivery\s+)?(?:location|address|pin)|"
    r"deliver\s+(?:this\s+)?(?:order\s+)?to|instead\s+of\s+(?:home|office|work)|"
    r"switch\s+(?:location|address)\s+to|order\s+(?:food\s+)?for\s+(?:my\s+)?(?:parents|friend|family))\b",
    re.IGNORECASE,
)

_FULL_ADDRESS_HINT_RE = re.compile(
    r"\b(flat|house|h\.?\s*no|door|plot|apartment|apt|floor|street|st\.|road|rd\.|"
    r"lane|colony|nagar|enclave|residency|towers|layout|sector|block|phase|near|opp\.?)\b",
    re.IGNORECASE,
)

_RECIPIENT_RE = re.compile(
    r"\b(parents|mother|father|mom|dad|friend|office|work|home)\b",
    re.IGNORECASE,
)


def extract_location_updates(
    user_message: str,
    *,
    saved_addresses: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Extract structured delivery location updates strictly from authenticated user text."""
    text = (user_message or "").strip()
    text_lc = text.lower()
    updates: dict[str, Any] = {}

    pin_match = _PIN_RE.search(text)
    if pin_match:
        updates["delivery_pin_code"] = pin_match.group(1)
        updates["location_changed"] = True
    else:
        invalid_match = _INVALID_PIN_RE.search(text)
        if invalid_match:
            candidate = invalid_match.group(1)
            if not _PIN_RE.fullmatch(candidate):
                updates["invalid_pin_attempt"] = candidate

    for alias, canonical in _CITY_ALIASES.items():
        if re.search(rf"\b{re.escape(alias)}\b", text_lc):
            updates["delivery_city"] = canonical
            break

    rec_match = _RECIPIENT_RE.search(text_lc)
    if rec_match:
        raw_rec = rec_match.group(1).lower()
        updates["recipient_label"] = "Work" if raw_rec in ("office", "work") else raw_rec.title()

    if _LOCATION_CHANGE_RE.search(text):
        updates["location_changed"] = True

    # Match saved Home / Work address only when user explicitly asks to deliver there
    if saved_addresses and rec_match:
        target_type = (
            "Work" if rec_match.group(1).lower() in ("office", "work")
            else ("Home" if rec_match.group(1).lower() == "home" else None)
        )
        if target_type and updates.get("location_changed"):
            for addr in saved_addresses:
                if str(addr.get("address_type", "")).lower() == target_type.lower():
                    updates["matched_saved_address"] = {
                        "delivery_address_id": addr.get("id"),
                        "delivery_address": addr.get("formatted_address"),
                        "delivery_pin_code": addr.get("pin_code"),
                        "delivery_city": addr.get("city"),
                        "recipient_label": addr.get("address_type"),
                        "address_complete": True,
                    }
                    break

    # Detect whether the user typed a complete street/house address in this message
    if _FULL_ADDRESS_HINT_RE.search(text) and len(text) >= 12:
        cleaned = re.sub(
            r"^(?:deliver\s+to|delivery\s+address\s*(?:is|:)?|my\s+address\s*(?:is|:)?|send\s+to|use\s+address)\s*",
            "",
            text,
            flags=re.IGNORECASE,
        ).strip(" .")
        if len(cleaned) >= 10:
            updates["delivery_address"] = cleaned
            updates["address_complete"] = True
            updates["location_changed"] = True

    return updates
