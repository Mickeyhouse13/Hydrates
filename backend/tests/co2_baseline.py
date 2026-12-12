"""A deterministic CO₂ baseline for review and eligibility tests: known telemetry on a fixed day.

The block temperature starts at 10 °C at T0 (9 Dec 2026, 00:00 UTC), crosses T_eq (6.2 °C at 26.5 bar) by T0 + 60 s and holds at
4 °C, sampled every minute for 24 h. Verified absolute reactor pressure of 26.5 bar is recorded at the same instants. The test
spectra (test_onset.drop) are acquired from 10:00 that day, so the whole review window is covered."""
from __future__ import annotations

from datetime import datetime, timezone

T0 = datetime(2026, 12, 9, tzinfo=timezone.utc).timestamp()
BAR = 26.5


def cold(exp, ctx):
    return [(T0, 10.0)] + [(T0 + 60 * k, 4.0) for k in range(1, 24 * 60)], "test block", None


def measured(bar=BAR, drop_out: tuple[float, float] | None = None):
    """Verified absolute reactor pressure at the temperature's instants; ``drop_out`` = (from, to) when no valid reading exists."""
    def f(exp, ctx):
        pts = [(t, BAR) for t, _ in cold(exp, ctx)[0] if not (drop_out and drop_out[0] <= t <= drop_out[1])]
        return {"bar_abs": bar(ctx) if callable(bar) else bar, "source": "measured reactor pressure, upstream, absolute", "n": len(pts),
                "verified": True, "basis": "measured", "reason": None, "points": pts}
    return f


DECLARED = {"bar_abs": BAR, "source": "declared in the run's template (not measured): planning estimate only", "n": 0,
            "verified": False, "basis": "declared", "reason": "no reactor pressure was recorded with this run"}
