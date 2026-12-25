"""Loader for the 40 official Twiggy Genie evaluation intents."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[1]
INTENTS_PATH = REPO_ROOT / "datasets" / "intents.json"


def load_official_intents(*, limit: int | None = None) -> list[dict[str, Any]]:
    intents = json.loads(INTENTS_PATH.read_text(encoding="utf-8"))
    if limit is not None:
        return intents[:limit]
    return intents

