"""Who is acting on the current request. Set by the access-control middleware (security.py) before the endpoint runs and
read by the storage layer when it records a run event, a note or a plan-tracking change. None when access control is off."""
from __future__ import annotations

from contextvars import ContextVar

_actor: ContextVar[str | None] = ContextVar("mh100_actor", default=None)


def current_actor() -> str | None:
    return _actor.get()


def set_actor(name: str | None):
    return _actor.set(name)


def reset_actor(token) -> None:
    _actor.reset(token)
