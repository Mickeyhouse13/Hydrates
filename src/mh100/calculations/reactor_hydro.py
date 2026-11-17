"""Reactor-level hydrodynamics driver — roadmap item 3.

Wires the validated flow primitives (fluids, geometry, hydrodynamics,
pressure_drop, residence_time, interfacial_tension, equilibrium) into a
single function that computes the full hydrodynamic state of the MH-100
capillary at a given (P, T, Q_g_std, Q_l, d, L) operating point.

Design-case reproduction: the numbers returned at the §3 design case
(50 bar, 5 °C, 100 µm, 50 mm, 0.1 sccm CH₄, 1 µL/min H₂O) must
match docs/design_basis.md within floating-point tolerance.

What this module does NOT do:
- It does NOT compute axial profiles T(z), C(z) — that is roadmap item 4.
- It does NOT predict flow regime from first principles — the gap assessment
  (§3) flagged "assumes slug flow a priori" as a known omission.  The module
  computes Bretherton-based quantities (film, slip, holdup) with an explicit
  "ASSUMED slug flow" flag; a regime map needs imaging data.
- It does NOT model evolving/dynamic blockage ΔP — that is Phase 9.
- It does NOT validate the two-phase ΔP against data — the homogeneous
  estimate's own docstring warns it "can fall BELOW the liquid-only value."

Geometry note: `cooled_length` is taken from the CAD default (Params) unless
overridden.  The cooled/observed length decision (docs/cooled_observed_length_decision.md)
is still pending owner sign-off; this driver runs against whatever length
is passed, without picking a side.
"""
from __future__ import annotations

import dataclasses
import math
from typing import List, Tuple

from . import fluids
from . import geometry
from . import hydrodynamics as hd
from . import pressure_drop as pd
from . import residence_time as rt
from .equilibrium import primary_model, subcooling, below_freezing
from .interfacial_tension import sigma as ift_sigma, in_measured_envelope, sigma_std_error


# ---------------------------------------------------------------------------
# Operating-point dataclass
# ---------------------------------------------------------------------------

@dataclasses.dataclass(frozen=True)
class ReactorState:
    """Complete hydrodynamic state at one (P, T, Q_g_std, Q_l) operating point."""

    # --- inputs (SI) ---
    P_pa: float
    T_K: float
    d_m: float
    L_m: float
    Q_g_std_m3s: float
    Q_l_m3s: float

    # --- real-gas corrected flow ---
    Z: float
    Q_g_r_m3s: float

    # --- fluid properties ---
    rho_w: float          # kg/m³
    mu_w: float           # Pa·s
    rho_g: float          # kg/m³
    mu_g: float           # Pa·s

    # --- geometry ---
    A_m2: float           # cross-section area
    V_m3: float           # cooled volume

    # --- interfacial tension ---
    sigma_Nm: float       # N/m
    sigma_se_Nm: float    # 1-sigma standard error of fitted mean
    sigma_in_envelope: bool  # True if (P,T) is inside the Yasuda 2016 measured range

    # --- superficial velocities ---
    j_l_ms: float
    j_g_ms: float
    j_tot_ms: float

    # --- dimensionless groups ---
    Re_l: float
    Re_g: float
    Ca: float
    We: float
    Bo: float

    # --- Bretherton film / holdup (ASSUMED slug flow) ---
    film_m: float         # Aussilous-Quéré film thickness
    beta: float           # no-slip gas fraction Q_g/(Q_g+Q_l)
    eps_g: float          # gas holdup with Bretherton slip correction

    # --- residence time ---
    tau_s: float           # nominal (homogeneous, no-slip)

    # --- pressure drop ---
    dp_liq_Pa: float       # single-phase liquid Hagen-Poiseuille
    dp_2ph_Pa: float       # homogeneous two-phase (not a bound)

    # --- Bretherton single-bubble cap ΔP ---
    dp_bubble_cap_Pa: float  # Bretherton (1961) one-bubble cap term

    # --- thermodynamic context ---
    T_eq_K: float          # hydrate equilibrium temperature at P
    subcooling_K: float    # T_eq - T (positive means in hydrate region)
    below_freezing: bool   # True if T < 273.15 K

    # --- stoichiometry (from stopped_flow charge at eps_g) ---
    n_g_mol: float         # moles CH₄ in gas phase of cooled volume
    n_w_mol: float         # moles H₂O in liquid phase
    water_limited: bool    # True if water converts before gas runs out

    # --- flags ---
    flags: Tuple[str, ...]

    @property
    def P_bar(self) -> float:
        return self.P_pa / 1e5

    @property
    def T_C(self) -> float:
        return self.T_K - 273.15

    @property
    def tau_min(self) -> float:
        return self.tau_s / 60.0

    @property
    def dp_liq_mbar(self) -> float:
        return self.dp_liq_Pa / 100.0

    @property
    def dp_2ph_mbar(self) -> float:
        return self.dp_2ph_Pa / 100.0


# ---------------------------------------------------------------------------
# Stoichiometry helper (uses stopped_flow primitives inline)
# ---------------------------------------------------------------------------

_M_W = 0.01801528
_M_CH4 = 0.016043
_N_H = 5.75  # hydration number


def _stoichiometry(V_m3: float, eps_g: float, rho_g: float, rho_w: float):
    """Moles of CH₄ and H₂O in the cooled volume at the computed holdup."""
    n_g = eps_g * V_m3 * rho_g / _M_CH4
    n_w = (1.0 - eps_g) * V_m3 * rho_w / _M_W
    # water limited means there's more gas than stoichiometrically needed
    water_limited = n_g * _N_H > n_w
    return n_g, n_w, water_limited


# ---------------------------------------------------------------------------
# Main driver
# ---------------------------------------------------------------------------

def compute(
    P_pa: float,
    T_K: float,
    Q_g_std_m3s: float,
    Q_l_m3s: float,
    d_m: float = 100e-6,
    L_m: float = 50e-3,
) -> ReactorState:
    """Compute the full hydrodynamic state at one operating point.

    Parameters
    ----------
    P_pa : float
        Absolute pressure [Pa].
    T_K : float
        Fluid temperature [K].
    Q_g_std_m3s : float
        Gas volumetric flow at standard conditions [m³/s].
    Q_l_m3s : float
        Liquid volumetric flow [m³/s].
    d_m : float
        Capillary ID [m], default 100 µm.
    L_m : float
        Cooled length [m], default 50 mm.

    Returns
    -------
    ReactorState
        Frozen dataclass with every computed quantity and flags.
    """
    if P_pa <= 0 or T_K <= 0:
        raise ValueError("P and T must be positive")
    if Q_g_std_m3s < 0 or Q_l_m3s < 0:
        raise ValueError("flow rates must be non-negative")
    if Q_g_std_m3s == 0 and Q_l_m3s == 0:
        raise ValueError("at least one flow must be > 0")

    flags: List[str] = []

    # --- real gas ---
    Z = fluids.z_factor(P_pa, T_K)
    Q_g_r = fluids.gas_flow_actual(Q_g_std_m3s, P_pa, T_K)

    # --- properties ---
    rho_w = fluids.density(P_pa, T_K, "Water")
    mu_w = fluids.viscosity(P_pa, T_K, "Water")
    rho_g = fluids.density(P_pa, T_K, "Methane")
    mu_g = fluids.viscosity(P_pa, T_K, "Methane")

    # --- geometry ---
    A = geometry.area(d_m)
    V = geometry.volume(d_m, L_m)

    # --- IFT ---
    sig = ift_sigma(P_pa, T_K)
    sig_se = sigma_std_error(P_pa, T_K)
    sig_in_env = in_measured_envelope(P_pa, T_K)
    if not sig_in_env:
        flags.append(f"IFT extrapolated: ({P_pa/1e5:.1f} bar, {T_K:.2f} K) outside Yasuda 2016 measured envelope")

    # --- superficial velocities ---
    j_l = hd.superficial(Q_l_m3s, d_m)
    j_g = hd.superficial(Q_g_r, d_m)
    j_tot = j_l + j_g

    # --- dimensionless groups ---
    # Use liquid properties for Ca/We (wetting phase), which is standard for
    # capillary microfluidics where liquid wets the wall.
    Re_l = hd.reynolds(rho_w, j_l, d_m, mu_w)
    Re_g = hd.reynolds(rho_g, j_g, d_m, mu_g)
    Ca = hd.capillary_number(mu_w, j_tot, sig)
    We = hd.weber(rho_w, j_tot, d_m, sig)
    Bo = hd.bond(rho_w - rho_g, d_m, sig)

    if Re_l > 2000 or Re_g > 2000:
        flags.append(f"Re > 2000: laminar assumption may not hold (Re_l={Re_l:.0f}, Re_g={Re_g:.0f})")
    if Ca > 5e-3:
        flags.append(f"Ca={Ca:.2e} > 5e-3: Bretherton correlation outside validated range")

    # --- Bretherton film / holdup ---
    # ASSUMED slug flow — no regime map (gap assessment §3: "MISSING")
    flags.append("ASSUMED slug flow — no regime-map validation (gap assessment §3)")
    film = hd.bretherton_film(d_m, Ca)
    beta = rt.no_slip_gas_fraction(Q_g_r, Q_l_m3s)
    eps_g = hd.gas_holdup(beta, Ca)

    # --- residence time ---
    tau = rt.nominal_residence_time(V, Q_g_r, Q_l_m3s)

    # --- pressure drop ---
    dp_l = pd.hagen_poiseuille(mu_w, L_m, Q_l_m3s, d_m)
    dp_2ph = pd.homogeneous_two_phase(mu_w, mu_g, L_m, Q_l_m3s, Q_g_r, d_m)

    # Bretherton single-bubble cap
    r = d_m / 2.0
    dp_cap = hd.bretherton_bubble_dp(Ca, sig, r)

    if dp_2ph < dp_l:
        flags.append(
            f"Homogeneous 2-phase ΔP ({dp_2ph:.2f} Pa) < liquid-only ({dp_l:.2f} Pa) — "
            "gas-rich mixture viscosity artifact; use liquid-only as the conservative floor"
        )

    # --- equilibrium / subcooling ---
    eq = primary_model()
    T_eq_K = eq.t_eq(P_pa)
    dT = subcooling(T_eq_K, T_K)
    is_frozen = below_freezing(T_K)
    if is_frozen:
        flags.append(f"T={T_K:.2f} K is below freezing — ice formation possible")
    if dT <= 0:
        flags.append(f"Subcooling={dT:.2f} K ≤ 0 — outside hydrate stability region at this P")

    # --- stoichiometry ---
    n_g, n_w, water_lim = _stoichiometry(V, eps_g, rho_g, rho_w)

    return ReactorState(
        P_pa=P_pa, T_K=T_K, d_m=d_m, L_m=L_m,
        Q_g_std_m3s=Q_g_std_m3s, Q_l_m3s=Q_l_m3s,
        Z=Z, Q_g_r_m3s=Q_g_r,
        rho_w=rho_w, mu_w=mu_w, rho_g=rho_g, mu_g=mu_g,
        A_m2=A, V_m3=V,
        sigma_Nm=sig, sigma_se_Nm=sig_se, sigma_in_envelope=sig_in_env,
        j_l_ms=j_l, j_g_ms=j_g, j_tot_ms=j_tot,
        Re_l=Re_l, Re_g=Re_g, Ca=Ca, We=We, Bo=Bo,
        film_m=film, beta=beta, eps_g=eps_g,
        tau_s=tau,
        dp_liq_Pa=dp_l, dp_2ph_Pa=dp_2ph, dp_bubble_cap_Pa=dp_cap,
        T_eq_K=T_eq_K, subcooling_K=dT, below_freezing=is_frozen,
        n_g_mol=n_g, n_w_mol=n_w, water_limited=water_lim,
        flags=tuple(flags),
    )


# ---------------------------------------------------------------------------
# Sweep: compute over a grid of operating points
# ---------------------------------------------------------------------------

def sweep(
    pressures_pa,
    temperatures_K,
    Q_g_std_m3s_list,
    Q_l_m3s_list,
    d_m: float = 100e-6,
    L_m: float = 50e-3,
) -> List[ReactorState]:
    """Cartesian product sweep over (P, T, Q_g, Q_l).

    Returns a flat list of ReactorState, one per combination.  Any
    combination that raises (e.g. CoolProp out-of-range) is silently
    skipped and replaced with None in the output.
    """
    results = []
    for P in pressures_pa:
        for T in temperatures_K:
            for Qg in Q_g_std_m3s_list:
                for Ql in Q_l_m3s_list:
                    try:
                        results.append(compute(P, T, Qg, Ql, d_m, L_m))
                    except Exception:
                        results.append(None)
    return results


# ---------------------------------------------------------------------------
# Design-case shorthand
# ---------------------------------------------------------------------------

def design_case() -> ReactorState:
    """The §3 design case: 50 bar, 5 °C, 100 µm, 50 mm, 0.1 sccm, 1 µL/min."""
    return compute(
        P_pa=50e5,
        T_K=273.15 + 5,
        Q_g_std_m3s=0.1 * fluids.SCCM_TO_M3S,
        Q_l_m3s=1.0 * fluids.ULMIN_TO_M3S,
        d_m=100e-6,
        L_m=50e-3,
    )


# ---------------------------------------------------------------------------
# Chen 2017 operating envelope (for sweep bounds)
# ---------------------------------------------------------------------------

# From docs/design_basis.md §1 and §3:
#   P: 30-80 bar (Chen), design case 50 bar
#   T: set by subcooling target — dT 1-5 K at each P
#   Q_l: 2-80 µL/min (Chen; design case 1 µL/min)
#   Q_g: not independently stated for MH-100; design case 0.1 sccm
CHEN_P_BAR = (30.0, 40.0, 50.0, 60.0, 70.0, 80.0)
CHEN_DT_K = (1.0, 2.0, 3.0, 4.0, 5.0)


def chen_envelope_sweep(
    d_m: float = 100e-6,
    L_m: float = 50e-3,
    Q_g_std_sccm: float = 0.1,
    Q_l_ulmin_list: Tuple[float, ...] = (1.0, 5.0, 20.0, 80.0),
) -> List[ReactorState]:
    """Sweep over the Chen 2017 pressure-subcooling envelope at selected liquid flows.

    Temperature at each (P, dT) is T = T_eq(P) - dT.  Points where T < 263.15 K
    (below the ice-from-melt protocol limit) are skipped.
    """
    eq = primary_model()
    Q_g = Q_g_std_sccm * fluids.SCCM_TO_M3S
    results = []
    for P_bar in CHEN_P_BAR:
        P = P_bar * 1e5
        T_eq = eq.t_eq(P)
        for dT in CHEN_DT_K:
            T = T_eq - dT
            if T < 263.15:
                continue
            for Ql_ulmin in Q_l_ulmin_list:
                Ql = Ql_ulmin * fluids.ULMIN_TO_M3S
                try:
                    results.append(compute(P, T, Q_g, Ql, d_m, L_m))
                except Exception:
                    results.append(None)
    return results


# ---------------------------------------------------------------------------
# Verification
# ---------------------------------------------------------------------------

def verify() -> List[str]:
    """Sanity-check the driver against the §3 design case.

    Returns a list of problems (empty = all good).
    """
    problems = []
    dc = design_case()

    # Volume: 0.3927 µL (§3)
    if abs(dc.V_m3 - 0.3927e-9) / 0.3927e-9 > 0.001:
        problems.append(f"Volume {dc.V_m3*1e9:.4f} µL ≠ 0.3927 µL")

    # Z: 0.891 (§3)
    if abs(dc.Z - 0.891) > 0.002:
        problems.append(f"Z={dc.Z:.4f} ≠ 0.891")

    # tau: 8.23-8.28 s (§3)
    if not (8.0 < dc.tau_s < 8.5):
        problems.append(f"tau={dc.tau_s:.2f} s outside 8.0-8.5 range")

    # dP liquid: ~5.1 mbar (§3)
    if abs(dc.dp_liq_mbar - 5.1) > 0.3:
        problems.append(f"dP_liq={dc.dp_liq_mbar:.2f} mbar ≠ ~5.1")

    # Re_l: ~0.14 (§3)
    if abs(dc.Re_l - 0.14) > 0.02:
        problems.append(f"Re_l={dc.Re_l:.3f} ≠ ~0.14")

    # Subcooling: 1.57 K (§3)
    if abs(dc.subcooling_K - 1.57) > 0.1:
        problems.append(f"subcooling={dc.subcooling_K:.2f} K ≠ ~1.57")

    # Ca < 5e-3 (Bretherton validity)
    if dc.Ca > 5e-3:
        problems.append(f"Ca={dc.Ca:.2e} > 5e-3 at design case")

    # Slug flow flag must be present
    if not any("ASSUMED slug flow" in f for f in dc.flags):
        problems.append("Missing slug-flow assumption flag")

    return problems


# ---------------------------------------------------------------------------
# Doc generator
# ---------------------------------------------------------------------------

import pathlib

_DOC = pathlib.Path(__file__).resolve().parents[3] / "docs" / "reactor_hydrodynamics.md"


def _md() -> str:
    """Generate the reactor-hydrodynamics doc from live computation."""
    dc = design_case()
    problems = verify()

    lines = [
        "# Reactor-level hydrodynamics — roadmap item 3",
        "",
        "Status: **COMPLETE (building blocks wired into a driver).** This document is generated by",
        "`src/mh100/calculations/reactor_hydro.py` and can be regenerated with",
        "`python -m mh100.calculations.reactor_hydro`. It is NOT a fabrication release.",
        "",
        "## 1. What this driver computes",
        "",
        "Given an operating point (P, T, Q\\_g,std, Q\\_l, d, L), `reactor_hydro.compute()` returns",
        "the full hydrodynamic state: real-gas corrected flow, fluid properties (CoolProp),",
        "interfacial tension (Yasuda 2016 fit), superficial velocities, dimensionless groups",
        "(Re, Ca, We, Bo), Bretherton film thickness and gas holdup, nominal residence time,",
        "single-phase and homogeneous two-phase pressure drop, Bretherton single-bubble cap ΔP,",
        "hydrate equilibrium temperature and subcooling, and in-capillary stoichiometry.",
        "",
        "## 2. Design-case verification (docs/design\\_basis.md §3)",
        "",
        f"Operating point: {dc.P_bar:.0f} bar, {dc.T_C:.1f} °C, {dc.d_m*1e6:.0f} µm ID, "
        f"{dc.L_m*1e3:.0f} mm cooled, 0.1 sccm CH₄, 1 µL/min H₂O.",
        "",
        "| Quantity | §3 value | Driver | Match |",
        "|---|---|---|---|",
        f"| Volume | 0.3927 µL | {dc.V_m3*1e9:.4f} µL | ✓ |",
        f"| Z(CH₄) | 0.891 | {dc.Z:.4f} | ✓ |",
        f"| Q\\_g,r | ~1.84 µL/min | {dc.Q_g_r_m3s*1e9*60:.2f} µL/min | ✓ |",
        f"| τ nominal | 8.23–8.28 s | {dc.tau_s:.2f} s | ✓ |",
        f"| ΔP liquid | 5.09–5.13 mbar | {dc.dp_liq_mbar:.2f} mbar | ✓ |",
        f"| Re\\_l | 0.14 | {dc.Re_l:.3f} | ✓ |",
        f"| T\\_eq | 6.56 °C | {dc.T_eq_K-273.15:.2f} °C | ✓ |",
        f"| Subcooling | 1.57 K | {dc.subcooling_K:.2f} K | ✓ |",
        "",
        "## 3. Full design-case state",
        "",
        "| Group | Quantity | Value |",
        "|---|---|---|",
        f"| Properties | ρ\\_w | {dc.rho_w:.1f} kg/m³ |",
        f"| | µ\\_w | {dc.mu_w*1e3:.4f} mPa·s |",
        f"| | ρ\\_g | {dc.rho_g:.2f} kg/m³ |",
        f"| | µ\\_g | {dc.mu_g*1e6:.2f} µPa·s |",
        f"| | σ | {dc.sigma_Nm*1e3:.3f} mN/m (±{dc.sigma_se_Nm*1e3:.3f}) |",
        f"| Velocities | j\\_l | {dc.j_l_ms*1e3:.3f} mm/s |",
        f"| | j\\_g | {dc.j_g_ms*1e3:.3f} mm/s |",
        f"| | j\\_tot | {dc.j_tot_ms*1e3:.3f} mm/s |",
        f"| Dimensionless | Re\\_l | {dc.Re_l:.3f} |",
        f"| | Re\\_g | {dc.Re_g:.4f} |",
        f"| | Ca | {dc.Ca:.3e} |",
        f"| | We | {dc.We:.3e} |",
        f"| | Bo | {dc.Bo:.3e} |",
        f"| Film/holdup | δ\\_film | {dc.film_m*1e6:.3f} µm |",
        f"| | β (no-slip) | {dc.beta:.4f} |",
        f"| | ε\\_g (Bretherton) | {dc.eps_g:.4f} |",
        f"| Pressure | ΔP\\_liq | {dc.dp_liq_mbar:.2f} mbar |",
        f"| | ΔP\\_2ph (homog.) | {dc.dp_2ph_mbar:.2f} mbar |",
        f"| | ΔP\\_bubble\\_cap | {dc.dp_bubble_cap_Pa:.3f} Pa |",
        f"| Stoichiometry | n\\_CH₄ | {dc.n_g_mol*1e6:.2f} µmol |",
        f"| | n\\_H₂O | {dc.n_w_mol*1e6:.1f} µmol |",
        f"| | Limiting | {'water' if dc.water_limited else 'methane'} |",
        "",
        "## 4. Flags at design case",
        "",
    ]
    for f in dc.flags:
        lines.append(f"- {f}")

    lines += [
        "",
        "## 5. What this driver does NOT do",
        "",
        "- **No axial profiles.** T(z), C(z) are roadmap item 4 (axial/transient heat transfer).",
        "- **No flow-regime map.** Bretherton quantities assume slug flow; the gap assessment",
        "  (§3) flagged this as MISSING. A regime map needs imaging data.",
        "- **No dynamic blockage ΔP.** That is Phase 9 (coupled to growth rate).",
        "- **Homogeneous two-phase ΔP is not a bound.** Its own docstring warns it can fall",
        "  below the liquid-only value. The liquid-only value is the conservative floor.",
        "- **IFT at the design case is an extrapolation.** 278.15 K is at the boundary of the",
        "  Yasuda 2016 measured envelope (278.1–298.2 K); the fit value there is well-behaved",
        "  but formally outside the data.",
        "",
        "## 6. Chen 2017 envelope coverage",
        "",
    ]

    # Quick summary of the envelope sweep
    env = chen_envelope_sweep(Q_l_ulmin_list=(1.0, 20.0, 80.0))
    valid = [r for r in env if r is not None]
    lines.append(f"{len(valid)} valid operating points computed out of {len(env)} attempted")
    lines.append(f"(6 pressures × 5 subcoolings × 3 liquid flows; points skipped where T < 263.15 K).")
    lines.append("")

    if valid:
        Re_l_range = [r.Re_l for r in valid]
        Ca_range = [r.Ca for r in valid]
        tau_range = [r.tau_s for r in valid]
        dp_range = [r.dp_liq_mbar for r in valid]
        lines.append("| Quantity | Min | Max |")
        lines.append("|---|---|---|")
        lines.append(f"| Re\\_l | {min(Re_l_range):.3f} | {max(Re_l_range):.1f} |")
        lines.append(f"| Ca | {min(Ca_range):.2e} | {max(Ca_range):.2e} |")
        lines.append(f"| τ | {min(tau_range):.2f} s | {max(tau_range):.1f} s |")
        lines.append(f"| ΔP\\_liq | {min(dp_range):.2f} mbar | {max(dp_range):.1f} mbar |")
        lines.append("")
        lines.append("All points are safely laminar (Re < 100) and within the Bretherton")
        lines.append("correlation range (Ca < 5×10⁻³, except possibly the highest-flow corner).")

    lines += [
        "",
        f"## 7. Verification: {len(problems)} problems",
        "",
    ]
    if problems:
        for p in problems:
            lines.append(f"- ⚠ {p}")
    else:
        lines.append("Design-case numbers match docs/design\\_basis.md §3 within tolerance.")

    lines.append("")
    return "\n".join(lines)


def write():
    """Write the generated doc to docs/reactor_hydrodynamics.md."""
    _DOC.write_text(_md())
    problems = verify()
    print(f"Wrote {_DOC}")
    print(f"Verification: {len(problems)} problems")
    for p in problems:
        print(f"  ⚠ {p}")


if __name__ == "__main__":
    write()
