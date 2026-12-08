"""What the web app knows about its link to the desktop Lab Controller. Reads files only; no instrument access.

The readings themselves come in through adapters/controller_feed.py.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Mapping

ENV = "MH100_LIVE_CONTROLLER_FEED"
INSTRUMENTS = ("temperature", "pump", "flow")


def bridge_folder(env: Mapping[str, str] | None = None) -> str:
    """The controller's feed folder, or "" when this app is not bridged to the desktop controller."""
    return ((os.environ if env is None else env).get(ENV) or "").strip()


def instrument_descriptions(folder: str | Path) -> dict:
    """What the controller says about each instrument (<name>.json beside its feed). Absent or unreadable = {}."""
    out = {}
    for name in INSTRUMENTS:
        try:
            out[name] = json.loads((Path(folder) / f"{name}.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            out[name] = {}
    return out
