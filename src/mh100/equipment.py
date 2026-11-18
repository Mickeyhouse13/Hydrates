"""Equipment registry loader with provenance enforcement.

Provenance tiers (from most to least verified):
  CONFIRMED_CURRENT              — physically identified in the current laboratory
  OWNER_CONFIRMED_REUSE          — owner confirms the historical apparatus is the existing setup;
                                   NOT equivalent to individually verified labels/interfaces/ratings
  PUBLISHED_HISTORICAL_APPARATUS — apparatus reported in a cited paper (scientific reference only)
  MANUFACTURER_DOCUMENT          — taken from a manufacturer datasheet/manual
  OBSERVED_SOFTWARE_SETTING      — observed on laboratory computer screens
  UNKNOWN                        — value is null; do not infer
"""
from __future__ import annotations

import pathlib

import yaml

CONFIG = pathlib.Path(__file__).resolve().parents[2] / "config" / "equipment.yaml"
ALLOWED = {
    "CONFIRMED_CURRENT",
    "OWNER_CONFIRMED_REUSE",
    "PUBLISHED_HISTORICAL_APPARATUS",
    "MANUFACTURER_DOCUMENT",
    "UNKNOWN",
    "OBSERVED_SOFTWARE_SETTING",
}


def load(path=CONFIG) -> dict:
    return yaml.safe_load(pathlib.Path(path).read_text(encoding="utf-8"))


def _walk(node, trail=()):
    if isinstance(node, dict):
        if "provenance" in node:
            yield trail, node
        for k, v in node.items():
            yield from _walk(v, trail + (k,))


def entries(reg=None):
    reg = reg or load()
    return {".".join(t): n for t, n in _walk(reg)}


def validate(reg=None):
    """Raise ValueError if any provenance is invalid, a historical item claims to be confirmed, or an unknown carries a value."""
    reg = reg or load()
    bad = []
    for name, n in entries(reg).items():
        if n["provenance"] not in ALLOWED:
            bad.append(f"{name}: invalid provenance {n['provenance']!r}")
        if name.startswith("published_historical_apparatus") and n["provenance"] != "PUBLISHED_HISTORICAL_APPARATUS":
            bad.append(f"{name}: historical apparatus must keep PUBLISHED_HISTORICAL_APPARATUS")
        if name.startswith("current_laboratory") and n["provenance"] == "PUBLISHED_HISTORICAL_APPARATUS":
            bad.append(f"{name}: published apparatus listed as current laboratory equipment")
        if name.startswith("owner_confirmed_reuse") and n["provenance"] != "OWNER_CONFIRMED_REUSE":
            bad.append(f"{name}: owner-confirmed reuse entries must keep OWNER_CONFIRMED_REUSE")
        if name.startswith("manufacturer_reference_config") and n["provenance"] != "MANUFACTURER_DOCUMENT":
            bad.append(f"{name}: manufacturer reference must keep MANUFACTURER_DOCUMENT")
        if name.startswith("current_laboratory_observations") and n["provenance"] != "OBSERVED_SOFTWARE_SETTING":
            bad.append(f"{name}: observed screen settings must keep OBSERVED_SOFTWARE_SETTING (not physical verification)")
        if name.startswith("verified_installed_config") and n["provenance"] != "CONFIRMED_CURRENT":
            bad.append(f"{name}: verified installed entries need CONFIRMED_CURRENT")
    for k, v in reg.get("unknown", {}).items():
        if isinstance(v, dict):
            if any(x is not None for x in v.values()):
                bad.append(f"unknown.{k}: unknowns must stay null")
        elif v is not None:
            bad.append(f"unknown.{k}: unknowns must stay null")
    if bad:
        raise ValueError("; ".join(bad))
    return True


def historical_raman(reg=None):
    return (reg or load())["published_historical_apparatus"]["raman_system"]


def confirmed_apparatus(reg=None):
    """Return the owner_confirmed_reuse section (the existing lab equipment)."""
    return (reg or load())["owner_confirmed_reuse"]


def unresolved(reg=None):
    out = []
    for k, v in (reg or load())["unknown"].items():
        if isinstance(v, dict):
            out += [f"{k}.{kk}" for kk, vv in v.items() if vv is None]
        elif v is None:
            out.append(k)
    return out
