"""Five experimental protocol templates for the MH-100 Protocol Explorer.

Primary reference: Chen, W., Pinho, B., and Hartman, R. L. (2017). "Flash crystallization
kinetics of methane (sI) hydrate in a thermoelectrically-cooled microreactor." Lab on a Chip,
17, 3051-3060. DOI: 10.1039/C7LC00645D. Sections 2.1-2.3, Figures 1-3, Table 1.

Templates:
  A - Chen et al. (2017) reference method: a HISTORICAL replication on the original
      silicon-Pyrex apparatus. Not an approved MH-100 operating procedure.
  B - MH-100 continuous-flow hydrate formation: the published method adapted to the
      100 um-ID fused-silica capillary with independently supplied CH4/H2O streams.
      Growth kinetics, hydrodynamics and residence time are NOT assumed to transfer
      from the original chip.
  C - Hydrate phase-equilibrium measurement: repeated-observation determination of
      T_eq(P) with uncertainty, compared against the repository's model and the
      Chen 2017 reference table. CSMGem comparison is listed as a deferred step
      (CSMGem is licensed software, not available in this repository).
  D - Hydrate growth and propagation measurement: time-resolved video + Raman
      confirmation of front position, velocity, and morphology.
  E - One cooling-and-hold cycle along a planned pressure-temperature path. Its stages carry a
      `role`, and the web app checks the measured P and T against `settings` before a stage can
      be confirmed (backend/mh100_app/pt_stages.py). Numbers are planning values, not approved limits.

Equilibrium temperatures:
  - Protocol A uses ONLY `equilibrium.chen2017_measured()` -- the published Table 1
    points (+/-0.01 K repeatability) -- never the repository's independent model, so the
    historical reference stays a historical reference.
  - Protocols B, C and D use `equilibrium.primary_model()` -- the repository's
    Klauda-Sandler implementation -- because they describe NEW conditions in the
    MH-100 capillary, not a replication of Chen's measurements.
  Both paths are exposed through `equilibrium_point()` below, which also reports which
  kind of value (published vs model-derived vs interpolated) was used, so templates
  never blur the distinction the design basis requires.

Guest gas: B, C and D take gas="CH4" | "CO2". CO2 uses the cached Klauda-Sandler CO2 + water curve
(equilibrium.co2_curve, 15-44.5 bar abs, MODEL ONLY) and CO2-specific Raman checks (O-H bonded ratio with
the CO2 Fermi dyad). Protocol A replicates Chen's CH4 table and stays CH4-only. A gas never silently falls
back to another gas's curve.

Dissociation / growth targets follow the published protocol exactly:
  dissociation target = T_eq + 1 K
  growth target        = T_eq - subcooling_k

This module defines WHAT each step is (purpose, targets, required evidence). It does
not decide whether a step is "done" -- see runner.py, which requires operator-supplied
evidence and never auto-completes a step from a temperature match alone.
"""
from __future__ import annotations

import dataclasses
import math
from enum import Enum

from mh100.calculations import equilibrium as eq

WATER_FREEZE_K = 273.15
ICE_FORMATION_K = 263.15          # Chen Sec. 2.2: 10 degC below freezing
ICE_FORMATION_HOLD_S = 5.0
TRANSFORMATION_K = 273.65          # Chen Sec. 2.2: ice -> hydrate transformation
DISSOCIATION_OFFSET_K = 1.0        # T_eq + 1 K
CHEN_PRESSURE_POINTS_BAR = (30.0, 39.6, 49.5, 60.8, 71.5, 80.9)   # Table 1, exact
DEFAULT_SUBCOOLING_K = 3.0
DEFAULT_PRESSURE_BAR = {"CH4": {"A": 60.8, "B": 50.0, "C": 50.0, "D": 60.8, "E": 50.0},
                        "CO2": {"B": 26.5, "C": 26.5, "D": 26.5, "E": 26.5}}       # 26.5 bar abs = 370 psig, the CO2 runs' pressure

# What each gas changes in the step text. CH4 strings are the original wording, unchanged.
GAS_TEXT = {
    "CH4": {
        "name": "CH4", "long": "methane",
        "model": "Repository Klauda-Sandler model (mh100.calculations.equilibrium.primary_model)",
        "raman_basis": "imaging.raman classification at the 2904 cm-1 large-cavity band",
        "raman_classify": "imaging.raman.classify(): 2904 cm-1 large-cavity band discriminates hydrate from gas/liquid; 2915/2916 cm-1 bands are only 1 cm-1 apart and do not discriminate alone.",
        "raman_obs": "Raman spectrum showing the 2904 cm-1 large-cavity band above the noise floor.",
        "reference_table": "the Chen 2017 Table 1 point nearest this pressure",
        "reference_short": "the Chen 2017 reference table",
    },
    "CO2": {
        "name": "CO2", "long": "carbon dioxide",
        "model": "Repository CO2 + water curve (mh100.calculations.equilibrium.co2_curve, Klauda-Sandler via P2F, MODEL ONLY)",
        "raman_basis": ("the Raman onset method (raman-onset-v1): a persistent rise of the O-H bonded ratio (I~3150 / I~3400 cm-1), "
                        "corroborated by the CO2 Fermi dyad (~1276 / ~1381 cm-1) moving from the gas to the aqueous/hydrate position; "
                        "the dyad alone cannot tell dissolved CO2 from hydrate"),
        "raman_classify": ("O-H bonded ratio (I~3150 / I~3400 cm-1) rising past the location's baseline, with the CO2 Fermi dyad "
                           "(~1276 / ~1381 cm-1) in the aqueous/hydrate position; dissolved CO2 alone moves the dyad the same way, "
                           "so the O-H change is required."),
        "raman_obs": "O-H bonded ratio persistently above baseline, with the CO2 dyad in the aqueous/hydrate position.",
        "reference_table": "the Boettger 2016 CO2 + water measurements nearest this pressure",
        "reference_short": "the Boettger 2016 CO2 + water measurements",
    },
}


def _gas(gas: str | None) -> str:
    key = eq.gas_key(gas)
    if key is None:
        raise ValueError(f"unknown guest gas {gas!r}; choices: CH4, CO2")
    return key

REFERENCE = "Chen, Pinho & Hartman (2017), Lab Chip 17, 3051-3060, doi:10.1039/C7LC00645D"


class Evidence(str, Enum):
    """What an operator can attach to a step as completion evidence. See runner.py:
    a step is never marked complete by a temperature reading alone."""
    MICROSCOPE_OBSERVATION = "microscope_observation"   # free-text / image reference of what was seen
    RAMAN_CONFIRMATION = "raman_confirmation"            # a classify_raman() result or spectrum reference
    VIDEO_ANALYSIS = "video_analysis"                    # an analyze_frames() result (front position/velocity)
    TEMPERATURE_STABLE = "temperature_stable"            # operator confirms T has settled at/near target
    PRESSURE_STABLE = "pressure_stable"                  # operator confirms P has settled at/near target
    EQUILIBRIUM_REPLICATE = "equilibrium_replicate"      # one of >=3 repeated T_eq determinations (Protocol C)
    OPERATOR_CONFIRMATION = "operator_confirmation"      # always required; a human must say "yes, proceed"


@dataclasses.dataclass(frozen=True)
class StepTarget:
    """A target condition for a step, or None if the step has no numeric target."""
    t_c: float | None = None
    p_bar: float | None = None
    label: str = ""
    t_eq_source: str = ""     # "chen2017_table1" | "chen2017_table1_interpolated" | "klauda_sandler_model"
    t_eq_kind: str = ""       # "measured" | "estimated" (mirrors backend Kind enum, decoupled to avoid a web-app dependency)


@dataclasses.dataclass(frozen=True)
class ProtocolStep:
    id: str
    title: str
    purpose: str
    scientific_basis: str
    target: StepTarget | None
    measurement_requirements: tuple[str, ...]
    expected_observations: str
    required_evidence: tuple[Evidence, ...]
    apparatus_note: str = ""
    historical_reference_only: bool = False
    role: str = ""            # protocol E: baseline | stabilize | cool | hold | finish; "" = no measured check


@dataclasses.dataclass(frozen=True)
class ProtocolTemplate:
    id: str
    name: str
    version: str
    reference: str
    historical_reference: bool
    validated_for_mh100: bool
    summary: str
    safety_note: str
    steps: tuple[ProtocolStep, ...]
    gas: str = "CH4"
    t_eq_source: str = ""
    settings: dict | None = None      # protocol E: the planned path, tolerances and stabilization window


def equilibrium_point(p_bar: float, *, published_only: bool, gas: str = "CH4") -> dict:
    """T_eq at p_bar [bar abs]. published_only=True uses ONLY Chen 2017 Table 1 (interpolated between
    the 6 published points, never extrapolated); published_only=False uses the repository's model
    (Klauda-Sandler, primary_model()). Never an independently derived calculation.
    gas="CO2" uses the cached CO2 + water curve (MODEL ONLY, 15-44.5 bar abs); there is no published-only CO2 path."""
    p_pa = round(p_bar * 1e5, 3)
    if _gas(gas) == "CO2":
        if published_only:
            raise ValueError("No published CO2 table is used for templates; CO2 targets come from the CO2 model only")
        lo, hi = eq.CO2_P_RANGE_BAR
        if not lo <= p_bar <= hi:
            raise ValueError(f"The CO2 hydrate curve covers {lo:g}-{hi:g} bar abs; {p_bar:g} bar is outside it "
                             f"(above ~{hi:g} bar CO2 condenses to liquid at these temperatures, the Q2 point)")
        t_k = eq.co2_curve().t_eq(p_pa)
        return {"t_eq_k": t_k, "t_eq_c": t_k - WATER_FREEZE_K, "p_bar": p_bar,
                "source": "CO2 model (Klauda-Sandler, unvalidated)", "kind": "estimated"}
    if published_only:
        table = eq.chen2017_measured()
        t_k = table.t_eq(p_pa)
        exact = any(abs(p_bar - pt) < 1e-6 for pt in CHEN_PRESSURE_POINTS_BAR)
        return {
            "t_eq_k": t_k, "t_eq_c": t_k - WATER_FREEZE_K, "p_bar": p_bar,
            "source": "Chen 2017 Table 1" + ("" if exact else " (interpolated)"),
            "kind": "measured" if exact else "estimated",
        }
    model = eq.primary_model()
    t_k = model.t_eq(p_pa)
    return {
        "t_eq_k": t_k, "t_eq_c": t_k - WATER_FREEZE_K, "p_bar": p_bar,
        "source": model.name, "kind": "estimated",
    }


def _target(t_c: float | None, p_bar: float | None, label: str, eqp: dict | None = None) -> StepTarget:
    src = eqp["source"] if eqp else ""
    kind = eqp["kind"] if eqp else ""
    return StepTarget(t_c=t_c, p_bar=p_bar, label=label, t_eq_source=src, t_eq_kind=kind)


# ---------------------------------------------------------------------------
# Protocol A - Chen et al. (2017) reference method (HISTORICAL)
# ---------------------------------------------------------------------------

def protocol_a(pressure_bar: float = 60.8, subcooling_k: float = DEFAULT_SUBCOOLING_K, gas: str = "CH4") -> ProtocolTemplate:
    if _gas(gas) != "CH4":
        raise ValueError("Protocol A replicates the Chen 2017 CH4 points; use B, C or D for CO2")
    if pressure_bar not in CHEN_PRESSURE_POINTS_BAR:
        raise ValueError(f"Protocol A replicates only the published Table 1 pressures: {CHEN_PRESSURE_POINTS_BAR}")
    eqp = equilibrium_point(pressure_bar, published_only=True)
    t_eq_c = eqp["t_eq_c"]
    dissociate_c = t_eq_c + DISSOCIATION_OFFSET_K
    growth_c = t_eq_c - subcooling_k
    apparatus = ("Original silicon-Pyrex microreactor (200x200 um channels, 4.5 uL mixing + 27.7 uL "
                 "crystallization zones). This is a HISTORICAL apparatus description, not the MH-100 "
                 "capillary. Reproducing these numbers on MH-100 hardware is NOT implied.")
    steps = (
        ProtocolStep(
            id="a1_prepare", title="Prepare and pressurize with DI water",
            purpose="Wet the system and establish the baseline liquid-filled state before introducing methane.",
            scientific_basis="Chen Sec. 2.2: system wetted with high-purity DI water, pressurized to the target pressure.",
            target=_target(None, pressure_bar, "system pressure"),
            measurement_requirements=("p_up_bar", "p_down_bar"),
            expected_observations="Stable liquid-filled channel at set pressure; no gas phase present yet.",
            required_evidence=(Evidence.PRESSURE_STABLE, Evidence.OPERATOR_CONFIRMATION),
            apparatus_note=apparatus,
        ),
        ProtocolStep(
            id="a2_interface", title="Establish methane-water interface",
            purpose="Introduce methane to form the annular CH4/H2O interface characteristic of the original apparatus.",
            scientific_basis="Chen Sec. 2.2: water pump stopped, methane injected at a selected flow rate to form an annular interface.",
            target=None,
            measurement_requirements=("q_ch4_sccm", "p_up_bar"),
            expected_observations="Methane core forms with a wall-adjacent water film (annular flow), visible on microscope.",
            required_evidence=(Evidence.MICROSCOPE_OBSERVATION, Evidence.OPERATOR_CONFIRMATION),
            apparatus_note=apparatus,
        ),
        ProtocolStep(
            id="a3_ice", title="Cool to 263.15 K for ice formation",
            purpose="Form ice in the water phase as the nucleation precursor used by the published memory-effect procedure.",
            scientific_basis=f"Chen Sec. 2.2: cool to {ICE_FORMATION_K} K ({ICE_FORMATION_K - WATER_FREEZE_K:.2f} degC) and hold {ICE_FORMATION_HOLD_S:.0f} s.",
            target=_target(ICE_FORMATION_K - WATER_FREEZE_K, pressure_bar, "ice formation"),
            measurement_requirements=("t_rail_c", "t_fluid_est_c"),
            expected_observations="Visible ice formation in the water phase within the hold period.",
            required_evidence=(Evidence.TEMPERATURE_STABLE, Evidence.MICROSCOPE_OBSERVATION, Evidence.OPERATOR_CONFIRMATION),
            apparatus_note=("This 263.15 K / 5 s step is a historical reference parameter for the original "
                             "silicon-Pyrex chip. It is NOT validated for the MH-100 fused-silica capillary -- "
                             "thermal response, channel wall effects and ice nucleation behaviour differ by geometry."),
            historical_reference_only=True,
        ),
        ProtocolStep(
            id="a4_transform", title="Heat to 273.65 K: ice-to-hydrate transformation",
            purpose="Melt the ice and promote conversion of the melt/methane interface into methane hydrate.",
            scientific_basis=f"Chen Sec. 2.2: heat to {TRANSFORMATION_K} K ({TRANSFORMATION_K - WATER_FREEZE_K:.2f} degC).",
            target=_target(TRANSFORMATION_K - WATER_FREEZE_K, pressure_bar, "transformation"),
            measurement_requirements=("t_rail_c", "t_fluid_est_c"),
            expected_observations="Ice disappears; hydrate crystals form at the interface.",
            required_evidence=(Evidence.TEMPERATURE_STABLE, Evidence.MICROSCOPE_OBSERVATION, Evidence.OPERATOR_CONFIRMATION),
            apparatus_note=apparatus, historical_reference_only=True,
        ),
        ProtocolStep(
            id="a5_dissociate", title="Heat to T_eq + 1 K: dissociation",
            purpose="Heat until hydrate is no longer optically resolved, clearing prior crystal history before the growth measurement.",
            scientific_basis="Chen Sec. 2.2: heat to T_eq + 1 K until hydrate is no longer optically resolved at the 2.78 um/px detection scale.",
            target=_target(dissociate_c, pressure_bar, "dissociation (T_eq + 1 K)", eqp),
            measurement_requirements=("t_rail_c", "t_fluid_est_c", "p_up_bar"),
            expected_observations=("Hydrate crystals shrink below the optical detection scale. Note: this does NOT "
                                    "necessarily prove all hydrate structure has dissociated -- only that it is no "
                                    "longer resolvable at this magnification (Chen et al. caveat)."),
            required_evidence=(Evidence.TEMPERATURE_STABLE, Evidence.MICROSCOPE_OBSERVATION, Evidence.OPERATOR_CONFIRMATION),
            apparatus_note=apparatus, historical_reference_only=True,
        ),
        ProtocolStep(
            id="a6_growth", title="Cool to T_eq - subcooling: measure hydrate growth",
            purpose="Hold the chosen subcooling and measure hydrate growth-front propagation, per the published method.",
            scientific_basis="Chen Sec. 2.2/2.3: cool to T_eq - deltaT and quantify axial growth-front velocity by microscopy, confirmed by Raman.",
            target=_target(growth_c, pressure_bar, f"growth (T_eq - {subcooling_k:g} K)", eqp),
            measurement_requirements=("t_rail_c", "t_fluid_est_c", "p_up_bar", "p_down_bar"),
            expected_observations="Hydrate front advances at a rate consistent with Chen Fig. 8 (3.1-196.3 um/s across the published P/subcooling range).",
            required_evidence=(Evidence.TEMPERATURE_STABLE, Evidence.VIDEO_ANALYSIS, Evidence.RAMAN_CONFIRMATION, Evidence.OPERATOR_CONFIRMATION),
            apparatus_note=apparatus, historical_reference_only=True,
        ),
    )
    return ProtocolTemplate(
        id="A", name="Chen et al. (2017) Reference Method", version="1.0", reference=REFERENCE,
        historical_reference=True, validated_for_mh100=False, gas="CH4", t_eq_source=eqp["source"],
        summary=("Historical replication of the published temperature-stepping procedure on the ORIGINAL "
                 "silicon-Pyrex apparatus. Useful as a documented benchmark; its temperature sequence and "
                 "timings are not an approved MH-100 operating procedure."),
        safety_note=("Guided monitoring and data recording only. This protocol does not command the TEC, "
                     "pumps, or BPR. All temperature/pressure changes implied by the steps must be made "
                     "manually at the instrument, by an operator, under existing lab safety procedures."),
        steps=steps,
    )


# ---------------------------------------------------------------------------
# Protocol B - MH-100 continuous-flow hydrate formation (ADAPTED)
# ---------------------------------------------------------------------------

def protocol_b(pressure_bar: float | None = None, subcooling_k: float = DEFAULT_SUBCOOLING_K,
               id_um: float = 100.0, l_cool_mm: float = 50.0, gas: str = "CH4") -> ProtocolTemplate:
    g = _gas(gas)
    gt = GAS_TEXT[g]
    pressure_bar = DEFAULT_PRESSURE_BAR[g]["B"] if pressure_bar is None else pressure_bar
    eqp = equilibrium_point(pressure_bar, published_only=False, gas=g)
    t_eq_c = eqp["t_eq_c"]
    growth_c = t_eq_c - subcooling_k
    apparatus = ("MH-100 microsystem: 100 um-ID fused-silica capillary, PEEK-supported cooling cartridge, "
                 f"custom inlet transition combining independently-supplied {gt['name']} and H2O streams. Everything "
                 "outside the microsystem (both ISCO 65DM pumps, BPR, WIKA A-10 transducers, cDAQ/LabVIEW) "
                 "is existing laboratory apparatus, used as-is.")
    steps = (
        ProtocolStep(
            id="b1_prime", title="Prime and pressurize the capillary system",
            purpose="Wet the capillary and inlet transition and bring the system to the target pressure before flow characterization.",
            scientific_basis="Analogous intent to Chen Sec. 2.2 step 1, adapted to two independently-controlled ISCO pumps feeding a common inlet transition.",
            target=_target(None, pressure_bar, "system pressure"),
            measurement_requirements=("p_up_bar", "p_down_bar"),
            expected_observations="Stable pressure at both WIKA A-10 locations; no flow restriction evident.",
            required_evidence=(Evidence.PRESSURE_STABLE, Evidence.OPERATOR_CONFIRMATION),
            apparatus_note=apparatus,
        ),
        ProtocolStep(
            id="b2_flow", title=f"Establish independent {gt['name']}/H2O flow and characterize regime",
            purpose=f"Set {gt['name']} and H2O flow rates and characterize the resulting two-phase flow regime in the capillary (do not assume the original chip's annular flow applies).",
            scientific_basis="design/study.py Taylor-flow model (Ca, Re, Bretherton film); NOT the Chen annular-flow hydrodynamics -- the capillary has no integrated mixer.",
            target=None,
            measurement_requirements=("q_ch4_sccm", "q_h2o_ul_min", "p_up_bar", "t_rail_c"),
            expected_observations="A classified flow regime (Taylor/slug, transitional, or annular/film) from hydro_summary(), not assumed in advance.",
            required_evidence=(Evidence.OPERATOR_CONFIRMATION,),
            apparatus_note=("Flow characterization uses the repository's design/study.py hydrodynamic model "
                             "(mh100_app.physics.hydro_summary); results are model-derived, not measured."),
        ),
        ProtocolStep(
            id="b3_stabilize", title="Stabilize cooling at target subcooling",
            purpose="Bring the PEEK cartridge / TEC assembly to the fluid temperature needed for the chosen subcooling.",
            scientific_basis="Published cooling rate (1.05 K/s) is the original chip's performance and is NOT assumed for this geometry; see docs/cooling_comparison.md.",
            target=_target(growth_c, pressure_bar, f"growth (T_eq - {subcooling_k:g} K)", eqp),
            measurement_requirements=("t_rail_c", "t_fluid_est_c", "tec_current_a"),
            expected_observations="Rail/fluid temperature settles near target; no ice formation unless deliberately staged.",
            required_evidence=(Evidence.TEMPERATURE_STABLE, Evidence.OPERATOR_CONFIRMATION),
            apparatus_note=apparatus,
        ),
        ProtocolStep(
            id="b4_nucleation", title="Monitor for hydrate nucleation",
            purpose="Detect the onset of hydrate formation in the capillary by optical change, confirmed by Raman.",
            scientific_basis=f"imaging.analysis.detect_nucleation() baseline-deviation statistic; {gt['raman_basis']}.",
            target=None,
            measurement_requirements=("hydrate_status",),
            expected_observations="A detectable optical change at the gas-liquid interface, later corroborated (or not) by Raman.",
            required_evidence=(Evidence.MICROSCOPE_OBSERVATION, Evidence.RAMAN_CONFIRMATION, Evidence.OPERATOR_CONFIRMATION),
            apparatus_note=apparatus,
        ),
        ProtocolStep(
            id="b5_restriction", title="Monitor for flow restriction / plugging",
            purpose="Watch for signs of hydrate plugging the narrower capillary bore during continuous flow.",
            scientific_basis=("WIKA A-10 dP computed from two absolute sensors has +/-1770 mbar resolution; the "
                               "plugging signal is only 5-40 mbar (see docs/wika_a10_dp_assessment.md). Visual "
                               "observation is therefore the PRIMARY plugging indicator for this geometry; dp_mbar "
                               "serves only as a gross-blockage alarm."),
            target=None,
            measurement_requirements=("dp_mbar", "p_up_bar", "p_down_bar"),
            expected_observations="No visible constriction of the flow channel; dp_mbar within the gross-alarm band.",
            required_evidence=(Evidence.MICROSCOPE_OBSERVATION, Evidence.OPERATOR_CONFIRMATION),
            apparatus_note=apparatus,
        ),
        ProtocolStep(
            id="b6_record", title="Record propagation and end-of-run state",
            purpose="Capture final growth-front state and decide whether to continue, hold, or end the run.",
            scientific_basis="imaging.analysis.track_front()/fit_velocity(); compared against Chen's reported range (3.1-196.3 um/s) as a benchmark only.",
            target=None,
            measurement_requirements=("hydrate_status", "dp_mbar"),
            expected_observations="A recorded front velocity (if resolvable) and a clear end-of-run disposition.",
            required_evidence=(Evidence.VIDEO_ANALYSIS, Evidence.OPERATOR_CONFIRMATION),
            apparatus_note=apparatus,
        ),
    )
    return ProtocolTemplate(
        id="B", name="MH-100 Continuous-Flow Hydrate Formation", version="1.0", reference=REFERENCE,
        historical_reference=False, validated_for_mh100=False, gas=g, t_eq_source=eqp["source"],
        summary=("The published method adapted to the 100 um-ID fused-silica capillary with independently "
                  f"supplied {gt['name']}/H2O streams. Hydrodynamics, residence time, and growth kinetics are treated "
                  "as unknown for this geometry until characterized here, not assumed from Chen et al."),
        safety_note=(f"Guided monitoring and data recording only. This protocol does not command {gt['name']} injection, "
                     "pump start/stop, TEC cycling, or BPR actuation. All setpoint changes are made manually "
                     "by an operator under existing lab safety procedures."),
        steps=steps,
    )


# ---------------------------------------------------------------------------
# Protocol C - Hydrate phase-equilibrium measurement
# ---------------------------------------------------------------------------

def protocol_c(pressure_bar: float | None = None, n_replicates: int = 3, gas: str = "CH4") -> ProtocolTemplate:
    if n_replicates < 3:
        raise ValueError("Chen et al. repeated each pressure point at least 3 times; use n_replicates >= 3")
    g = _gas(gas)
    gt = GAS_TEXT[g]
    pressure_bar = DEFAULT_PRESSURE_BAR[g]["C"] if pressure_bar is None else pressure_bar
    eqp = equilibrium_model_hint = equilibrium_point(pressure_bar, published_only=False, gas=g)
    steps = [
        ProtocolStep(
            id="c1_pressure", title="Set and stabilize pressure",
            purpose="Establish the pressure at which the equilibrium temperature will be determined.",
            scientific_basis="Chen Sec. 2.3B: equilibrium determined at a fixed, stable pressure.",
            target=_target(None, pressure_bar, "pressure setpoint"),
            measurement_requirements=("p_up_bar", "p_down_bar"),
            expected_observations="Pressure settles within instrument resolution (+/-0.5% of WIKA A-10 span).",
            required_evidence=(Evidence.PRESSURE_STABLE, Evidence.OPERATOR_CONFIRMATION),
        ),
        ProtocolStep(
            id="c2_approach", title="Approach the expected equilibrium temperature",
            purpose="Bring the fluid temperature near the model-predicted T_eq before fine adjustment.",
            scientific_basis=f"{gt['model']} gives the starting estimate; it is a prediction, not the measurement being made.",
            target=_target(equilibrium_model_hint["t_eq_c"], pressure_bar, "model T_eq (starting point)", eqp),
            measurement_requirements=("t_rail_c", "t_fluid_est_c"),
            expected_observations="Hydrate neither clearly growing nor clearly dissociating.",
            required_evidence=(Evidence.TEMPERATURE_STABLE, Evidence.MICROSCOPE_OBSERVATION, Evidence.OPERATOR_CONFIRMATION),
        ),
    ]
    for i in range(1, n_replicates + 1):
        steps.append(ProtocolStep(
            id=f"c3_replicate_{i}", title=f"Replicate {i} of {n_replicates}: stable-hydrate temperature",
            purpose="Record one determination of the temperature at which hydrate is visually stable (fine-tuned, neither growing nor dissociating).",
            scientific_basis="Chen Sec. 2.3B: adjust temperature until hydrate appears stable; repeat at least 3 times per pressure; reported repeatability +/-0.01 K.",
            target=None,
            measurement_requirements=("t_rail_c", "t_fluid_est_c"),
            expected_observations="A stable hydrate front/crystal population over the observation window.",
            required_evidence=(Evidence.TEMPERATURE_STABLE, Evidence.MICROSCOPE_OBSERVATION, Evidence.EQUILIBRIUM_REPLICATE, Evidence.OPERATOR_CONFIRMATION),
        ))
    steps.append(ProtocolStep(
        id="c4_analyze", title="Compute equilibrium temperature and uncertainty",
        purpose="Combine the replicate determinations into a mean T_eq(P) with an uncertainty estimate.",
        scientific_basis=f"Standard deviation (or range) across replicates; compare against {gt['reference_table']} and the repository's model prediction.",
        target=None,
        measurement_requirements=(),
        expected_observations="A measured T_eq with uncertainty, alongside the model prediction and (where available) the nearest Chen 2017 table point, kept as three clearly labeled values.",
        required_evidence=(Evidence.OPERATOR_CONFIRMATION,),
        apparatus_note="CSMGem comparison is a deferred step: CSMGem is licensed software not available in this repository (see design basis docs).",
    ))
    return ProtocolTemplate(
        id="C", name="Hydrate Phase-Equilibrium Measurement", version="1.0", reference=REFERENCE,
        historical_reference=False, validated_for_mh100=False, gas=g, t_eq_source=eqp["source"],
        summary=("Repeated-measurement determination of the hydrate phase-equilibrium temperature at a "
                  "chosen pressure, with uncertainty, compared against the repository's thermodynamic model "
                  f"and {gt['reference_short']}. A CSMGem comparison step is included but deferred."),
        safety_note="Guided monitoring and data recording only. Pressure and temperature setpoints are set manually by an operator.",
        steps=tuple(steps),
    )


# ---------------------------------------------------------------------------
# Protocol D - Hydrate growth and propagation measurement
# ---------------------------------------------------------------------------

def protocol_d(pressure_bar: float | None = None, subcooling_k: float = DEFAULT_SUBCOOLING_K, gas: str = "CH4") -> ProtocolTemplate:
    g = _gas(gas)
    gt = GAS_TEXT[g]
    pressure_bar = DEFAULT_PRESSURE_BAR[g]["D"] if pressure_bar is None else pressure_bar
    eqp = equilibrium_point(pressure_bar, published_only=False, gas=g)
    growth_c = eqp["t_eq_c"] - subcooling_k
    steps = (
        ProtocolStep(
            id="d1_conditions", title="Establish pressure and subcooling",
            purpose="Set the fixed pressure and subcooling at which growth/propagation will be measured.",
            scientific_basis=f"Chen Fig. 8 (CH4): propagation rate depends on subcooling and pressure, not gas flow rate{'' if g == 'CH4' else '; assumed, not shown, for CO2'}.",
            target=_target(growth_c, pressure_bar, f"growth (T_eq - {subcooling_k:g} K)", eqp),
            measurement_requirements=("p_up_bar", "t_rail_c", "t_fluid_est_c"),
            expected_observations="Pressure and temperature both stable at target.",
            required_evidence=(Evidence.PRESSURE_STABLE, Evidence.TEMPERATURE_STABLE, Evidence.OPERATOR_CONFIRMATION),
        ),
        ProtocolStep(
            id="d2_nucleate", title="Nucleate and confirm by Raman",
            purpose="Obtain a nucleation event and confirm hydrate (not just an optical artifact) via Raman before starting growth timing.",
            scientific_basis=gt["raman_classify"],
            target=None,
            measurement_requirements=("hydrate_status",),
            expected_observations=gt["raman_obs"],
            required_evidence=(Evidence.RAMAN_CONFIRMATION, Evidence.MICROSCOPE_OBSERVATION, Evidence.OPERATOR_CONFIRMATION),
        ),
        ProtocolStep(
            id="d3_video", title="Time-resolved video capture of growth front",
            purpose="Record front position over time to derive propagation velocity.",
            scientific_basis="imaging.analysis.track_front()/fit_velocity(); camera calibration (um/px) is adapter-reported for the CURRENT camera, never assumed equal to Chen's 2.78 um/px.",
            target=None,
            measurement_requirements=(),
            expected_observations="A front-position time series with sufficient frames for a velocity fit (>=5 good points).",
            required_evidence=(Evidence.VIDEO_ANALYSIS, Evidence.OPERATOR_CONFIRMATION),
        ),
        ProtocolStep(
            id="d4_morphology", title="Morphological analysis",
            purpose="Characterize the final hydrate morphology (coverage, shape) from the recorded video.",
            scientific_basis="imaging.analysis.morphology().",
            target=None,
            measurement_requirements=(),
            expected_observations="Coverage fraction and morphology metrics computed from the final frame mask.",
            required_evidence=(Evidence.VIDEO_ANALYSIS, Evidence.OPERATOR_CONFIRMATION),
        ),
        ProtocolStep(
            id="d5_correlate", title="Correlate velocity with pressure, subcooling, and flow",
            purpose="Record the run's conditions alongside the measured velocity for later cross-run comparison.",
            scientific_basis="Chen Fig. 8 reports propagation vs subcooling and pressure as the primary correlation; the gas flow rate is reported as not a primary driver in the original (CH4) apparatus.",
            target=None,
            measurement_requirements=("p_up_bar", "t_fluid_est_c", "q_ch4_sccm", "q_h2o_ul_min"),
            expected_observations="A recorded (P, subcooling, velocity, flow) tuple for this run.",
            required_evidence=(Evidence.OPERATOR_CONFIRMATION,),
        ),
        ProtocolStep(
            id="d6_confirm", title="Final Raman confirmation",
            purpose="Confirm the hydrate identity of the final state, independent of the nucleation-stage check.",
            scientific_basis="imaging.raman.classify() on the end-of-run spectrum.",
            target=None,
            measurement_requirements=(),
            expected_observations="Raman classification consistent with hydrate at run end.",
            required_evidence=(Evidence.RAMAN_CONFIRMATION, Evidence.OPERATOR_CONFIRMATION),
        ),
    )
    return ProtocolTemplate(
        id="D", name="Hydrate Growth and Propagation Measurement", version="1.0", reference=REFERENCE,
        historical_reference=False, validated_for_mh100=False, gas=g, t_eq_source=eqp["source"],
        summary=("Time-resolved measurement of hydrate growth-front position, velocity, and morphology in "
                  "the MH-100 capillary, with Raman confirmation and correlation against pressure, "
                  "subcooling, and flow conditions."),
        safety_note="Guided monitoring and data recording only. No pump, TEC, or BPR actuation is performed by this protocol.",
        steps=steps,
    )


# ---------------------------------------------------------------------------
# Protocol E - One cooling-and-hold cycle along a planned P-T path
# ---------------------------------------------------------------------------

# (name, default, lowest, highest). Planning values: none is a qualified limit of the apparatus.
E_LIMITS = {
    "cooling_k_per_min": (0.5, 0.05, 10.0),
    "hold_min": (60.0, 0.5, 4320.0),
    "t_tol_k": (0.2, 0.02, 5.0),
    "p_tol_bar": (0.5, 0.05, 20.0),
    "window_s": (300.0, 10.0, 3600.0),
}
E_START_ABOVE_TEQ_K = 5.0
E_MIN_START_MARGIN_K = 0.5


def protocol_e(pressure_bar: float | None = None, subcooling_k: float = DEFAULT_SUBCOOLING_K, gas: str = "CO2",
               start_c: float | None = None, cooling_k_per_min: float | None = None, hold_min: float | None = None,
               t_tol_k: float | None = None, p_tol_bar: float | None = None, window_s: float | None = None,
               bench: bool = False) -> ProtocolTemplate:
    """bench=True is the unpressurized rehearsal: the same temperature path, with no pressure target or pressure check."""
    g = _gas(gas)
    pressure_bar = DEFAULT_PRESSURE_BAR[g]["E"] if pressure_bar is None else float(pressure_bar)
    if not math.isfinite(subcooling_k) or not 0 < subcooling_k <= 15:
        raise ValueError("The target subcooling must be above 0 and at most 15 K")
    eqp = equilibrium_point(pressure_bar, published_only=False, gas=g)
    t_eq_c = eqp["t_eq_c"]
    given = {"cooling_k_per_min": cooling_k_per_min, "hold_min": hold_min, "t_tol_k": t_tol_k, "p_tol_bar": p_tol_bar, "window_s": window_s}
    v = {}
    for name, (default, lo, hi) in E_LIMITS.items():
        x = default if given[name] is None else float(given[name])
        if not lo <= x <= hi:                       # also refuses NaN
            raise ValueError(f"{name} must be between {lo:g} and {hi:g}")
        v[name] = x
    start_c = t_eq_c + E_START_ABOVE_TEQ_K if start_c is None else float(start_c)
    if not t_eq_c + E_MIN_START_MARGIN_K <= start_c <= 40.0:
        raise ValueError(f"The start temperature must be at least {E_MIN_START_MARGIN_K:g} K above T_eq ({t_eq_c:.2f} C) and at most 40 C, "
                         "so the run starts outside the hydrate region")
    hold_c = t_eq_c - subcooling_k
    cooling_min = (start_c - hold_c) / v["cooling_k_per_min"]
    settings = {"start_c": start_c, "hold_c": hold_c, "cooling_min": cooling_min, **v, "bench": bool(bench),
                "pressure_bar": None if bench else pressure_bar, "design_pressure_bar": pressure_bar,
                "t_eq_c": t_eq_c, "t_eq_source": eqp["source"], "gas": g}
    p = None if bench else pressure_bar
    measured = ("t_rail_c",) if bench else ("p_up_bar", "t_rail_c")
    stable = (Evidence.TEMPERATURE_STABLE, Evidence.OPERATOR_CONFIRMATION) if bench else (
        Evidence.PRESSURE_STABLE, Evidence.TEMPERATURE_STABLE, Evidence.OPERATOR_CONFIRMATION)
    op = (Evidence.OPERATOR_CONFIRMATION,)
    basis = "Yin et al. (2018) staged P-T formation trajectory (methane, sand pack): the stage-by-stage record is reused, not its conditions."
    within = f"+/-{v['t_tol_k']:g} K" + ("" if bench else f" and +/-{v['p_tol_bar']:g} bar")
    steps = (
        ProtocolStep(
            id="e1_baseline", title="Baseline", role="baseline",
            purpose="Record a Raman spectrum and a microscope frame of the capillary before any cooling.",
            scientific_basis=basis, target=None, measurement_requirements=measured,
            expected_observations="A usable view and a spectrum with no hydrate signature.",
            required_evidence=op),
        ProtocolStep(
            id="e2_stabilize", title="Stabilization", role="stabilize",
            purpose=f"Hold the warm start until every reading stays within {within} for {v['window_s']:g} s.",
            scientific_basis=basis, target=_target(start_c, p, "warm start, outside the hydrate region", eqp),
            measurement_requirements=measured, expected_observations="Steady readings with no gaps.",
            required_evidence=stable),
        ProtocolStep(
            id="e3_cool", title="Cooling", role="cool",
            purpose=f"Cool to the hold temperature at {v['cooling_k_per_min']:g} K/min. Time zero is the start of this stage.",
            scientific_basis=basis, target=_target(hold_c, p, f"hold (T_eq - {subcooling_k:g} K)", eqp),
            measurement_requirements=measured,
            expected_observations="The path crosses into the region where hydrate is thermodynamically favored. That is not hydrate detection.",
            required_evidence=stable),
        ProtocolStep(
            id="e4_hold", title="Hold and observe", role="hold",
            purpose=f"Hold for {v['hold_min']:g} min and keep collecting spectra and frames.",
            scientific_basis=GAS_TEXT[g]["raman_classify"], target=_target(hold_c, p, f"hold (T_eq - {subcooling_k:g} K)", eqp),
            measurement_requirements=measured,
            expected_observations="A last usable negative observation and, if hydrate forms, a first positive one.",
            required_evidence=stable),
        ProtocolStep(
            id="e5_finish", title="Finish and review", role="finish",
            purpose="End the observation window. Judge hydrate onset in Run Review from the spectra and frames.",
            scientific_basis=GAS_TEXT[g]["raman_classify"], target=None, measurement_requirements=(),
            expected_observations="The run is ready for review.", required_evidence=op),
    )
    return ProtocolTemplate(
        id="E", name="Cooling-and-Hold P-T Cycle" + (" (unpressurized bench test)" if bench else ""), version="1.0",
        reference="Staged P-T formation record after Yin et al. (2018)", historical_reference=False, validated_for_mh100=False,
        summary=("One cooling-and-hold cycle: baseline, stabilization, cooling, hold, review. The measured pressure and temperature are "
                 "checked against the plan at each stage, and the operator confirms every transition. Conditions are planning values."),
        safety_note="Guided monitoring and data recording only. Pressure and temperature are set outside this app, and pressure protection must not depend on it.",
        steps=steps, gas=g, t_eq_source=eqp["source"], settings=settings)


TEMPLATE_BUILDERS = {"A": protocol_a, "B": protocol_b, "C": protocol_c, "D": protocol_d, "E": protocol_e}


def build(template_id: str, **kwargs) -> ProtocolTemplate:
    try:
        builder = TEMPLATE_BUILDERS[template_id.upper()]
    except KeyError:
        raise ValueError(f"unknown protocol template '{template_id}'; choices: {sorted(TEMPLATE_BUILDERS)}") from None
    return builder(**kwargs)


def list_templates(gas: str = "CH4") -> list[dict]:
    """Lightweight metadata for all templates at the gas's default conditions (for a selector UI). A template
    that does not apply to the gas is listed with available=False and the reason."""
    g = _gas(gas)
    out = []
    for tid, builder in TEMPLATE_BUILDERS.items():
        try:
            t = builder(gas=g)
        except ValueError as e:
            out.append({"id": tid, "available": False, "reason": str(e), "gas": g})
            continue
        out.append({
            "id": t.id, "name": t.name, "version": t.version, "reference": t.reference,
            "historical_reference": t.historical_reference, "validated_for_mh100": t.validated_for_mh100,
            "summary": t.summary, "n_steps": len(t.steps), "available": True, "gas": t.gas,
            "default_pressure_bar": DEFAULT_PRESSURE_BAR[g].get(tid),
        })
    return out


def gases() -> list[dict]:
    """What each guest gas supports: pressure range, curve status, defaults, templates."""
    ch4 = eq.primary_model()
    return [
        {"gas": "CH4", "name": "methane", "p_range_bar": [round(ch4.p_min / 1e5, 2), round(ch4.p_max / 1e5, 2)],
         "curve": ch4.name, "validation": "Klauda-Sandler; Protocol A uses the Chen 2017 table",
         "default_pressure_bar": DEFAULT_PRESSURE_BAR["CH4"]["B"], "templates": ["A", "B", "C", "D", "E"],
         "chen2017_pressures_bar": list(CHEN_PRESSURE_POINTS_BAR)},
        {"gas": "CO2", "name": "carbon dioxide", "p_range_bar": list(eq.CO2_P_RANGE_BAR),
         "curve": "Klauda-Sandler CO2 + water (cached)", "validation": eq.CO2_VALIDATION_STATUS,
         "default_pressure_bar": DEFAULT_PRESSURE_BAR["CO2"]["B"], "templates": ["B", "C", "D", "E"]},
    ]
