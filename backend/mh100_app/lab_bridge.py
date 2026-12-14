"""What the web app knows about its link to the desktop Lab Controller. Reads files only; no instrument access.

The readings themselves come in through adapters/controller_feed.py.
"""
from __future__ import annotations

import json
import os
import time
from pathlib import Path
from typing import Mapping

ENV = "MH100_LIVE_CONTROLLER_FEED"
ROUTE_ENV = "MH100_DESKTOP_ROUTE"
INSTRUMENTS = ("temperature", "pump", "flow", "purge", "interlock")


def bridge_folder(env: Mapping[str, str] | None = None) -> str:
    """The controller's feed folder, or "" when this app is not bridged to the desktop controller."""
    return ((os.environ if env is None else env).get(ENV) or "").strip()


def route_folder() -> str:
    """Where the desktop window and the dashboard tell each other which page is open. In home mode there is no feed, only this."""
    return (os.environ.get(ROUTE_ENV) or "").strip() or bridge_folder()


STALE_S = 15.0     # the controller writes a reading about every second; silence this long means it is not running


def _last_write(folder: Path, name: str) -> float | None:
    times = []
    for suffix in (".csv", ".json"):
        try:
            times.append((folder / f"{name}{suffix}").stat().st_mtime)
        except OSError:
            pass
    return max(times) if times else None


def instrument_descriptions(folder: str | Path, now: float | None = None) -> dict:
    """What the controller says about each instrument (<name>.json beside its feed). Absent or unreadable = {}.

    The controller marks an instrument disconnected only when it closes cleanly, so a controller that was killed leaves
    "connected": true behind. An instrument counts as connected only while its feed is still being written; `stale` says
    when the description is old. `simulated` marks the controller's simulated instruments (port "SIM")."""
    folder, now = Path(folder), time.time() if now is None else now
    out = {}
    for name in INSTRUMENTS:
        try:
            info = json.loads((folder / f"{name}.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            out[name] = {}
            continue
        last = _last_write(folder, name)
        stale = last is None or now - last > STALE_S
        info["simulated"] = str(info.get("port") or "").upper() == "SIM"
        info["stale"] = stale
        info["last_update_unix_s"] = last
        if stale:
            info["connected"] = False
        out[name] = info
    return out


def read_route(folder: str | Path) -> dict:
    """The dashboard page the desktop window last asked for."""
    try:
        return json.loads((Path(folder) / "ui-route.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def request_desktop(folder: str | Path, page: str, path: str) -> None:
    """Tell the desktop window to open one of its control pages, or which dashboard page is showing."""
    Path(folder).mkdir(parents=True, exist_ok=True)
    body = {"seq": time.time_ns(), "page": page, "path": path}
    (Path(folder) / "ui-request.json").write_text(json.dumps(body), encoding="utf-8")
