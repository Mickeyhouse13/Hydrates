"""8.4 Flow-regime assessment — closes the gap-assessment §3 item "assumes slug flow a priori".

`reactor_hydro.compute()` returns Bretherton slug-flow quantities (film, slip, holdup) under an
explicit *ASSUMED slug flow* flag, because the repo had no module that actually checks whether
Taylor (slug/plug) flow is the expected pattern at a given operating point. This module supplies
that missing check: from (P, T, Q_g, Q_l, d) it computes the gas- and liquid-superficial Weber
numbers and the Eötvös (Bond) number and reports whether surface-tension-held Taylor flow is
*supported*, instead of assuming it.

WHAT IS SOLID HERE (certain physics, no fitted constants):
  * Per-phase superficial Weber numbers  We_gs = ρ_g j_g² d / σ,  We_ls = ρ_l j_l² d / σ
    (phase inertia vs. surface tension) — built from the same `hydrodynamics.weber` primitive the
    rest of the code uses.
  * Eötvös / Bond number  Eo = (ρ_l − ρ_g) g d² / σ  (gravity vs. surface tension).
  * Surface-tension-dominated (micro/capillary) criterion  Eo < (2π)² ≈ 39.5
    (Brauner & Moalem-Maron, Int. J. Multiphase Flow 18 (1992) 123): below it, gravity-driven
    stratification/separation is suppressed and the channel behaves as a capillary in which
    Taylor/plug (slug) flow is the expected intermittent pattern. At the MH-100 100 µm bore this
    is satisfied by a wide margin (Eo ≈ 2×10⁻³), so stratified flow is physically excluded — that
    part is a firm result, not a correlation.

WHAT IS NOT CLAIMED (flagged, never fabricated):
  * The quantitative slug↔annular boundary. The standard microchannel map is Akbar, Plummer &
    Ghiaasiaan, Int. J. Multiphase Flow 29 (2003) 855, a four-zone We_gs/We_ls map. Its exact
    boundary constants are deliberately NOT transcribed here: they could not be verified against
    the primary source in-session, and this project does not hard-code correlation constants it
    cannot check. The slug→annular onset is instead an ORDER-OF-MAGNITUDE crossover,
    ``WE_GS_ANNULAR_ONSET`` (gas inertia ≈ surface tension, default 1.0), an overridable
    placeholder. Replace it with the sourced Akbar boundary — and VALIDATE against MH-100 imaging —
    before making any quantitative slug-vs-annular claim.
  * Validity for CH₄–water at 278 K / 50 bar. Every published microchannel regime map was built
    for near-atmospheric air–water; applying one here is UNVALIDATED. Treat the regime call as a
    screening indicator confirmed only by imaging, exactly as the gap assessment requires.
"""
from __future__ import annotations

import dataclasses
import math
from typing import TYPE_CHECKING, Tuple

from . import fluids
from . import geometry
from . import hydrodynamics as hd
from .interfacial_tension import sigma as ift_sigma

if TYPE_CHECKING:  # avoid an import cycle at runtime; only needed for the annotation
    from .reactor_hydro import ReactorState

# --- thresholds -------------------------------------------------------------
# Surface-tension-dominated (no gravity stratification) when Eo below this.
# Brauner & Moalem-Maron (1992): the critical Eötvös number is (2π)².
EO_SURFACE_TENSION_CRIT = (2.0 * math.pi) ** 2  # ≈ 39.48
# Stricter "gravity strongly negligible" marker (Bo < 1), reported for context only.
EO_GRAVITY_STRONG = 1.0
# ORDER-OF-MAGNITUDE placeholder for the surface-tension → gas-inertia (slug → annular)
# crossover.  NOT the Akbar et al. (2003) boundary (its constants are unverified here).
# Overridable per call; must be replaced with the sourced boundary + imaging validation.
WE_GS_ANNULAR_ONSET = 1.0

_UNVALIDATED_FLAG = (
    "UNVALIDATED for CH₄–water at MH-100 conditions: every microchannel regime map was built for "
    "near-atmospheric air–water; this call is a screening indicator, confirm by imaging"
)
_PLACEHOLDER_FLAG = (
    "slug→annular onset WE_GS_ANNULAR_ONSET=%g is an order-of-magnitude placeholder, NOT the "
    "Akbar et al. (2003) boundary — replace with the sourced constant + imaging validation"
)


@dataclasses.dataclass(frozen=True)
class FlowRegimeAssessment:
    """Flow-regime screening result at one operating point."""

    We_gs: float            # gas superficial Weber number
    We_ls: float            # liquid superficial Weber number
    Eo: float               # Eötvös / Bond number
    j_g_ms: float
    j_l_ms: float
    surface_tension_dominated: bool   # Eo < (2π)²  → no gravity stratification (firm)
    gravity_strongly_negligible: bool # Eo < 1 (context only)
    taylor_slug_supported: bool       # surface-tension-dominated AND We_gs below the onset
    regime_label: str
    flags: Tuple[str, ...]

    @property
    def slug_assumption_holds(self) -> bool:
        """Does the reactor_hydro Bretherton 'ASSUMED slug flow' path have support here?"""
        return self.taylor_slug_supported


def classify(
    We_gs: float,
    We_ls: float,
    Eo: float,
    *,
    we_gs_annular_onset: float = WE_GS_ANNULAR_ONSET,
    eo_crit: float = EO_SURFACE_TENSION_CRIT,
) -> Tuple[str, bool, bool, Tuple[str, ...]]:
    """Pure classification from the three dimensionless groups.

    Returns (regime_label, surface_tension_dominated, taylor_slug_supported, regime_flags).
    Kept free of property calculations so it can be unit-tested on synthetic inputs.
    """
    flags = [_UNVALIDATED_FLAG, _PLACEHOLDER_FLAG % we_gs_annular_onset]
    surface_tension_dominated = Eo < eo_crit

    if not surface_tension_dominated:
        label = (
            f"gravity-influenced (Eo={Eo:.1f} ≥ (2π)²≈{eo_crit:.1f}): outside the microchannel "
            "surface-tension regime — stratified/separated flow possible; slug assumption NOT supported"
        )
        return label, False, False, tuple(flags)

    taylor_slug_supported = We_gs < we_gs_annular_onset
    if taylor_slug_supported:
        label = (
            f"surface-tension-dominated; gas inertia below crossover (We_gs={We_gs:.2e} < "
            f"{we_gs_annular_onset:g}): bubbly / Taylor (slug–plug) expected — slug assumption supported"
        )
    else:
        label = (
            f"surface-tension-dominated but gas inertia at/above crossover (We_gs={We_gs:.2e} ≥ "
            f"{we_gs_annular_onset:g}): trending toward annular — slug assumption NOT supported"
        )
        flags.append(
            f"Taylor/slug-flow assumption used by reactor_hydro is NOT supported here "
            f"(We_gs={We_gs:.2e} ≥ onset {we_gs_annular_onset:g}, Eo={Eo:.2e})"
        )
    return label, True, taylor_slug_supported, tuple(flags)


def _build(We_gs, We_ls, Eo, j_g, j_l, we_gs_annular_onset) -> FlowRegimeAssessment:
    label, st_dom, slug_ok, flags = classify(
        We_gs, We_ls, Eo, we_gs_annular_onset=we_gs_annular_onset
    )
    return FlowRegimeAssessment(
        We_gs=We_gs, We_ls=We_ls, Eo=Eo, j_g_ms=j_g, j_l_ms=j_l,
        surface_tension_dominated=st_dom,
        gravity_strongly_negligible=Eo < EO_GRAVITY_STRONG,
        taylor_slug_supported=slug_ok,
        regime_label=label, flags=flags,
    )


def assess_point(
    P_pa: float,
    T_K: float,
    Q_g_std_m3s: float,
    Q_l_m3s: float,
    d_m: float = 100e-6,
    sigma_Nm: float | None = None,
    we_gs_annular_onset: float = WE_GS_ANNULAR_ONSET,
) -> FlowRegimeAssessment:
    """Assess the flow regime at one operating point, computing properties from CoolProp/IFT.

    Uses real-gas-corrected gas flow (so We_gs reflects the actual in-capillary gas velocity).
    `sigma_Nm` defaults to the Yasuda-2016 IFT fit at (P, T).
    """
    if d_m <= 0:
        raise ValueError("d_m must be positive")
    if Q_g_std_m3s < 0 or Q_l_m3s < 0:
        raise ValueError("flow rates must be non-negative")

    rho_g = fluids.density(P_pa, T_K, "Methane")
    rho_w = fluids.density(P_pa, T_K, "Water")
    sig = ift_sigma(P_pa, T_K) if sigma_Nm is None else sigma_Nm

    Q_g_r = fluids.gas_flow_actual(Q_g_std_m3s, P_pa, T_K)
    j_g = hd.superficial(Q_g_r, d_m)
    j_l = hd.superficial(Q_l_m3s, d_m)

    We_gs = hd.weber(rho_g, j_g, d_m, sig)
    We_ls = hd.weber(rho_w, j_l, d_m, sig)
    Eo = hd.bond(rho_w - rho_g, d_m, sig)
    return _build(We_gs, We_ls, Eo, j_g, j_l, we_gs_annular_onset)


def assess(state: "ReactorState", we_gs_annular_onset: float = WE_GS_ANNULAR_ONSET) -> FlowRegimeAssessment:
    """Assess the flow regime from an already-computed ``ReactorState`` (no re-querying CoolProp).

    ``ReactorState`` stores the mixture Weber number only; the per-phase superficial Weber
    numbers are reconstructed from its stored velocities, densities, bore and σ.
    """
    We_gs = hd.weber(state.rho_g, state.j_g_ms, state.d_m, state.sigma_Nm)
    We_ls = hd.weber(state.rho_w, state.j_l_ms, state.d_m, state.sigma_Nm)
    return _build(We_gs, We_ls, state.Bo, state.j_g_ms, state.j_l_ms, we_gs_annular_onset)


# ---------------------------------------------------------------------------
# Verification + doc generation (mirrors reactor_hydro's pattern)
# ---------------------------------------------------------------------------

def verify() -> list[str]:
    """Sanity-check the assessment at the §3 design case. Returns problems (empty = good)."""
    from .reactor_hydro import design_case

    problems: list[str] = []
    a = assess(design_case())
    if not a.surface_tension_dominated:
        problems.append(f"design case should be surface-tension-dominated (Eo={a.Eo:.2e})")
    if not a.taylor_slug_supported:
        problems.append(f"design case should support slug flow (We_gs={a.We_gs:.2e})")
    if not any("UNVALIDATED" in f for f in a.flags):
        problems.append("missing UNVALIDATED-for-MH-100 flag")
    if not any("placeholder" in f for f in a.flags):
        problems.append("missing placeholder-threshold flag")
    return problems


import pathlib

_DOC = pathlib.Path(__file__).resolve().parents[3] / "docs" / "flow_regime.md"


def _md() -> str:
    from .reactor_hydro import design_case

    a = assess(design_case())
    problems = verify()
    lines = [
        "# Flow-regime assessment — gap-assessment §3 (\"assumes slug flow a priori\")",
        "",
        "Status: **module added; screening-level, imaging-validation pending.** Generated by",
        "`src/mh100/calculations/flow_regime.py` (`python -m mh100.calculations.flow_regime`).",
        "Not a fabrication release and not a validated regime prediction.",
        "",
        "## 1. What it does",
        "",
        "Replaces the bare *ASSUMED slug flow* flag in `reactor_hydro` with an explicit check: it",
        "computes the per-phase superficial Weber numbers and the Eötvös number at an operating",
        "point and reports whether surface-tension-held Taylor (slug/plug) flow is **supported**.",
        "",
        "## 2. Firm vs. flagged",
        "",
        "- **Firm:** Eo < (2π)² ⇒ surface-tension-dominated (no gravity stratification), Brauner &",
        "  Moalem-Maron (1992). At 100 µm this holds by ~4 orders of magnitude.",
        "- **Flagged placeholder:** the slug→annular onset `WE_GS_ANNULAR_ONSET` is an",
        "  order-of-magnitude crossover, **not** the Akbar et al. (2003) boundary (constants",
        "  unverified in-session). Must be sourced and imaging-validated before quantitative use.",
        "- **Unvalidated:** all microchannel maps are air–water; CH₄–water at 278 K/50 bar is",
        "  outside any validated envelope.",
        "",
        "## 3. Design-case screening (50 bar, 5 °C, 100 µm, 0.1 sccm CH₄, 1 µL/min H₂O)",
        "",
        "| Quantity | Value |",
        "|---|---|",
        f"| We_gs (gas superficial) | {a.We_gs:.3e} |",
        f"| We_ls (liquid superficial) | {a.We_ls:.3e} |",
        f"| Eo (Eötvös) | {a.Eo:.3e} |",
        f"| surface-tension-dominated | {a.surface_tension_dominated} |",
        f"| Taylor/slug supported | {a.taylor_slug_supported} |",
        "",
        f"Regime label: {a.regime_label}",
        "",
        "## 4. Flags",
        "",
    ]
    for f in a.flags:
        lines.append(f"- {f}")
    lines += ["", f"## 5. Verification: {len(problems)} problems", ""]
    lines += ([f"- ⚠ {p}" for p in problems] if problems
              else ["Design-case screening behaves as expected."])
    lines.append("")
    return "\n".join(lines)


def write() -> None:
    _DOC.write_text(_md())
    problems = verify()
    print(f"Wrote {_DOC}")
    print(f"Verification: {len(problems)} problems")
    for p in problems:
        print(f"  ⚠ {p}")


if __name__ == "__main__":
    write()
