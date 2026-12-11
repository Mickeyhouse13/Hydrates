"""Run serial numbers: MH100-YYYYMMDD-HHMMSSZ-NNNN, the run's creation date and UTC time and its place in the order runs were
created (0001 is the first run this lab record holds). A readable name for figures, file names and the bench notebook; the run id
stays the key everything is stored under.

New runs store their serial when they are created. Runs created before serials existed get one derived the same way from their
creation time and order; nothing stored for them is rewritten. (A derived number can move if an earlier run is deleted; a stored
one never does.)"""
from __future__ import annotations

from datetime import datetime, timezone

PREFIX = "MH100"


def make(created_utc: str, seq: int) -> str:
    t = datetime.fromisoformat(str(created_utc).replace("Z", "+00:00")).astimezone(timezone.utc)
    return f"{PREFIX}-{t:%Y%m%d}-{t:%H%M%S}Z-{seq:04d}"


def next_for(contexts: list[dict], created_utc: str) -> str:
    """The serial of a run created now: one past the highest number any existing run has (stored or derived)."""
    seqs = [_seq(serial_of(c, contexts)) for c in contexts]
    return make(created_utc, max([s for s in seqs if s is not None], default=0) + 1)


def _seq(serial: str | None) -> int | None:
    try:
        return int(str(serial).rsplit("-", 1)[1])
    except (IndexError, ValueError):
        return None


def serial_of(ctx: dict | None, contexts: list[dict] | None = None) -> str | None:
    """The run's serial: the stored one, else derived from its creation time and its place in creation order."""
    if not ctx:
        return None
    stored = (ctx.get("meta") or {}).get("serial")
    if stored:
        return stored
    created = ctx.get("created_utc")
    if not created:
        return None
    if contexts is None:
        from . import portal_api as pa
        contexts = pa._st().list_run_contexts()
    order = sorted((c.get("created_utc") or "", c["run_id"]) for c in contexts)
    seq = 1 + next((i for i, (_, rid) in enumerate(order) if rid == ctx["run_id"]), len(order))
    return make(created, seq)
