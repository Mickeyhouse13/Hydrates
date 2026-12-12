"""Deferred imports for the heavy scientific libraries (CoolProp, pandas, scipy, matplotlib).

Importing them costs several seconds, and the web app imports every calculation module at start. A module bound with
`lazy("scipy.stats")` is imported on its first attribute access, and `lazy_attr("scipy.optimize", "curve_fit")` on its
first call, so the web app answers as soon as its own code is loaded. `warm()` imports them all ahead of use (the web
app does this in a background thread right after it starts)."""
from __future__ import annotations

import importlib
from typing import Any, Callable

_NAMES: list[str] = []
_SETUP: dict[str, Callable[[], None]] = {"matplotlib.pyplot": lambda: importlib.import_module("matplotlib").use("Agg")}


def _load(name: str):
    if name in _SETUP and name not in _loaded:
        _SETUP[name]()
    _loaded.add(name)
    return importlib.import_module(name)


_loaded: set[str] = set()


class lazy:
    """Stands in for a module until it is first used."""

    def __init__(self, name: str):
        object.__setattr__(self, "_name", name)
        _NAMES.append(name)

    def __getattr__(self, attr: str) -> Any:
        return getattr(_load(object.__getattribute__(self, "_name")), attr)

    def __repr__(self) -> str:
        return f"<lazy module {object.__getattribute__(self, '_name')}>"


def lazy_attr(module: str, attr: str) -> Callable[..., Any]:
    """A function from `module`, imported on its first call."""
    _NAMES.append(module)

    def call(*args, **kwargs):
        return getattr(_load(module), attr)(*args, **kwargs)
    call.__name__ = attr
    return call


def warm() -> None:
    """Import every deferred library now (each only once)."""
    for name in dict.fromkeys(_NAMES):
        _load(name)
