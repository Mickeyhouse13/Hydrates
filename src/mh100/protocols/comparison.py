"""Experimental Method Comparison: Chen, Pinho & Hartman (2017) published conditions
side-by-side with MH-100 conditions for the SAME pressure/subcooling choice.

This is a planning and manuscript-support tool, not a validation claim: entries tagged
"published" are the paper's own numbers (main text + ESI); entries tagged "model" come
from the repository's own modules (design/study.py hydrodynamics, calculations/equilibrium.py
thermodynamics); nothing here claims that MH-100 will reproduce Chen's rates or regime.

Dimensions compared: reactor geometry, flow regime, temperature response (cooling),
residence time, and hydrate propagation rate.
"""
from __future__ import annotations

import dataclasses
import math

from mh100.calculations import chen_model as cm
from mh100.calculations import equilibrium as eq
from mh100.calculations import interfacial_tension as ift
from mh100.design import study as st

MH100_ID_UM_DEFAULT = 100.0
MH100_L_COOL_MM_DEFAULT = 50.0


@dataclasses.dataclass(frozen=True)
class ComparisonRow:
    dimension: str
    chen_2017: str
    mh100: str
    note: str = ""
    basis: str = "published vs model"   # "published vs model" | "published vs design-target" | "published only"


def _mh100_hydro(p_bar: float, t_c: float, id_um: float, l_cool_mm: float,
                  q_g_ul_min: float, q_l_ul_min: float) -> dict:
    """Mirrors mh100_app.physics.hydro_summary without a backend dependency."""
    q_tot = q_g_ul_min + q_l_ul_min
    beta = q_g_ul_min / q_tot
    v = math.pi / 4 * (id_um * 1e-6) ** 2 * l_cool_mm * 1e-3
    tau = v / (q_tot * 1e-9 / 60)
    c = st.Candidate(id_um=id_um, l_cool_mm=l_cool_mm)
    r = st.hydro(c, tau_s=tau, p_bar=p_bar, t_k=t_c + 273.15, beta=min(max(beta, 1e-3), 0.999))
    ca = r["Ca"]
    regime = "Taylor (slug) flow" if ca < 1e-2 and r["Re_l"] < 2000 else ("transitional" if ca < 0.1 else "annular/film")
    return {"regime": regime, "tau_s": tau, "v_mm_s": r["u_mm_s"], **r}


def compare(pressure_bar: float = 60.8, subcooling_k: float = 3.0, *,
            id_um: float = MH100_ID_UM_DEFAULT, l_cool_mm: float = MH100_L_COOL_MM_DEFAULT,
            q_ch4_ul_min: float = 1.84, q_h2o_ul_min: float = 1.0) -> list[ComparisonRow]:
    """Build the full side-by-side comparison at a chosen pressure and subcooling.

    `pressure_bar` need not be one of Chen's 6 published points -- the Chen-side rows
    describe the apparatus and its reported RANGES (geometry, flow range, residence range,
    propagation range), not a per-pressure replication. Only the thermodynamic model rows
    (T_eq, growth target) are pressure-specific, and those come from the repository's own
    equilibrium model, not Chen's table, to keep "published" and "model-derived" distinct.
    """
    t_eq_k = eq.primary_model().t_eq(pressure_bar * 1e5)
    t_eq_c = t_eq_k - 273.15
    growth_c = t_eq_c - subcooling_k
    sigma = ift.sigma(pressure_bar * 1e5, growth_c + 273.15)
    hydro = _mh100_hydro(pressure_bar, growth_c, id_um, l_cool_mm, q_ch4_ul_min, q_h2o_ul_min)
    mh100_residence_s = hydro["tau_s"]
    mh100_v_mm_s = hydro["v_mm_s"]

    rows = [
        ComparisonRow(
            dimension="Reactor material / construction",
            chen_2017="Silicon, through-etched, bonded Pyrex lid (1 mm)",
            mh100=f"Fused-silica capillary, {id_um:.0f} um ID, polyimide-coated (TSU100375)",
            note="Different thermal conductivity, optical path, and wall roughness; not assumed equivalent.",
            basis="published vs design-target",
        ),
        ComparisonRow(
            dimension="Channel cross-section",
            chen_2017="200 x 200 um (square, etched)",
            mh100=f"{id_um:.0f} um ID (circular)",
            note=f"Chen cross-section area {cm.CHANNEL_W**2 * 1e12:.0f} um^2 vs MH-100 {math.pi/4*id_um**2:.0f} um^2 "
                 f"({(cm.CHANNEL_W**2)/(math.pi/4*(id_um*1e-6)**2):.1f}x larger in Chen).",
            basis="published vs design-target",
        ),
        ComparisonRow(
            dimension="Mixing zone",
            chen_2017=f"{cm.V_MIX*1e9:.1f} uL on-chip mixing zone (integrated)",
            mh100="No integrated mixing zone -- external inlet transition (micro-tee or custom manifold) upstream of the capillary; see docs/inlet_transition.md",
            note="A qualitative, not just dimensional, difference: the capillary relies on an external component Chen's chip did not need.",
            basis="published only",
        ),
        ComparisonRow(
            dimension="Crystallization-zone volume",
            chen_2017=f"{cm.V_CRYST*1e9:.1f} uL",
            mh100=f"{math.pi/4*(id_um*1e-6)**2*l_cool_mm*1e-3*1e9:.3f} uL (for a {l_cool_mm:.0f} mm cooled section)",
            note=f"~{(cm.V_CRYST)/(math.pi/4*(id_um*1e-6)**2*l_cool_mm*1e-3):.0f}x smaller crystallization volume in MH-100 at this length.",
            basis="published vs design-target",
        ),
        ComparisonRow(
            dimension="Flow regime",
            chen_2017="Annular flow (CH4 core, wall-adjacent water film) -- reported, not modelled",
            mh100=f"{hydro['regime']} (model: Ca={hydro['Ca']:.3g}, Re_l={hydro['Re_l']:.3g}) at {q_ch4_ul_min:.2f}/{q_h2o_ul_min:.2f} uL/min CH4/H2O",
            note="MH-100 has no integrated mixer, so the regime is NOT assumed to be annular; it is predicted from the Taylor-flow design model and must be confirmed by microscopy (Protocol B).",
            basis="published vs model",
        ),
        ComparisonRow(
            dimension="Cooling hardware",
            chen_2017="TE Technology HP-127-1.4-1.5-74 (65 W max), 1.05 K/s reported cooling rate, MP-2444 thermistor + RS485 PID",
            mh100="Same TE Technology hardware retained (owner-confirmed reuse) where compatible with the new PEEK cartridge geometry; see docs/cooling_comparison.md",
            note="The published 1.05 K/s rate is the ORIGINAL chip's thermal mass and contact geometry; it is not assumed for the capillary + PEEK cartridge.",
            basis="published vs design-target",
        ),
        ComparisonRow(
            dimension="Temperature uniformity across observation zone",
            chen_2017=f"{cm.IR_UNIFORMITY_K*1000:.1f} mK (ESI Fig S2, IR map; zone size not stated)",
            mh100="Not yet characterized for the capillary + PEEK cartridge; requires its own IR/thermal mapping",
            note="A benchmark number, not a performance claim carried over to MH-100.",
            basis="published only",
        ),
        ComparisonRow(
            dimension="Residence time (at the chosen flow split)",
            chen_2017=f"{cm.RESIDENCE_RANGE_MIN[0]:.2f}-{cm.RESIDENCE_RANGE_MIN[1]:.1f} min over the published flow range {cm.FLOW_RANGE_ULMIN[0]:.0f}-{cm.FLOW_RANGE_ULMIN[1]:.0f} uL/min",
            mh100=f"{mh100_residence_s:.1f} s ({mh100_residence_s/60:.3f} min) at {q_ch4_ul_min + q_h2o_ul_min:.2f} uL/min total, {l_cool_mm:.0f} mm cooled length",
            note="MH-100's much smaller crystallization volume gives a much shorter residence time at comparable flow rates; not a like-for-like comparison without matching flow rates.",
            basis="published vs model",
        ),
        ComparisonRow(
            dimension="Equilibrium temperature at this pressure",
            chen_2017=f"Nearest published Table 1 point; see Protocol A / C outputs for the exact value at a Table 1 pressure",
            mh100=f"{t_eq_c:.2f} degC at {pressure_bar:.1f} bar (repository Klauda-Sandler model)",
            note="Kept as two separate numbers deliberately -- see Protocol C, which compares them directly with uncertainty.",
            basis="published vs model",
        ),
        ComparisonRow(
            dimension="Growth (subcooled) target temperature",
            chen_2017="T_eq - subcooling, evaluated at a published Table 1 pressure (Protocol A)",
            mh100=f"{growth_c:.2f} degC (T_eq - {subcooling_k:g} K at {pressure_bar:.1f} bar, model-derived)",
            basis="published vs model",
        ),
        ComparisonRow(
            dimension="Hydrate propagation velocity",
            chen_2017=f"{cm.V_PROP_RANGE[0]*1e6:.1f}-{cm.V_PROP_RANGE[1]*1e6:.1f} um/s across P=30-80.9 bar, subcooling 1-4 K (reported range; apparatus-dependent fit)",
            mh100="Not predicted here -- growth kinetics (h', k', kC, Cm) are apparatus-dependent per Chen's own statement and are NOT transferred to the capillary; measured directly via Protocol D",
            note="This is the central 'do not assume transfers' boundary in the design basis: Chen's rates are a benchmark, never a prediction, for MH-100.",
            basis="published only",
        ),
        ComparisonRow(
            dimension="Pressure-drop / plugging signal",
            chen_2017=f"ΔP rose {CLOG_BEFORE:.0f}->{CLOG_AFTER:.0f} mbar over ~{cm.CLOG_ONSET_MIN:.0f} min at {cm.CLOG_CONDITIONS['P_bar']:.1f} bar, {cm.CLOG_CONDITIONS['subcooling_K']:.1f} K subcooling, {cm.CLOG_CONDITIONS['ch4_ul_min']:.0f} uL/min CH4 (ESI Fig S4)",
            mh100="Narrower bore is expected to be MORE susceptible to restriction; existing WIKA A-10 ΔP resolution (±1770 mbar) cannot resolve this 50-70 mbar published signal -- visual observation is the primary plugging indicator (docs/wika_a10_dp_assessment.md)",
            note="A capability gap carried forward explicitly, not glossed over.",
            basis="published vs design-target",
        ),
        ComparisonRow(
            dimension="Interfacial tension (model input)",
            chen_2017="Not reported directly in the paper's main text",
            mh100=f"{sigma*1000:.1f} mN/m at {pressure_bar:.1f} bar, {growth_c:.1f} degC (Yasuda, Mori & Ohmura 2016 fit)",
            basis="published vs model",
        ),
    ]
    return rows


CLOG_BEFORE = cm.CLOG_CONDITIONS["dP_bar_before"] * 1000
CLOG_AFTER = cm.CLOG_CONDITIONS["dP_bar_after_5min"] * 1000


def compare_as_dicts(*args, **kwargs) -> list[dict]:
    return [dataclasses.asdict(r) for r in compare(*args, **kwargs)]
