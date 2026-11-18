"""Post-hoc analysis of a completed (or in-progress) ProtocolRun.

This is deliberately separate from definitions.py (which only describes what a step
IS) and runner.py (which only does step-navigation bookkeeping). Nothing here is
computed until an operator asks for it -- it reads back evidence the operator already
recorded and performs a stated statistical computation, nothing more.
"""
from __future__ import annotations

import statistics

from . import definitions as defs
from .runner import ProtocolRun

CHEN_RANGE_BAR = (30.0, 80.9)   # mh100.calculations.equilibrium.chen2017_measured() supported range


class AnalysisError(ValueError):
    pass


def _replicate_pressure_bar(run: ProtocolRun) -> float:
    pressure_step = next((r for r in run.records if r.step.id == "c1_pressure"), None)
    if pressure_step is None:
        raise AnalysisError("this run has no 'c1_pressure' step; equilibrium_from_replicates is Protocol C only")
    if pressure_step.step.target and pressure_step.step.target.p_bar is not None:
        return pressure_step.step.target.p_bar
    ev = pressure_step.evidence.get("pressure_stable")
    if isinstance(ev, dict):
        p = ev.get("p_up_bar") or ev.get("p_bar") or ev.get("p")
        if isinstance(p, (int, float)):
            return float(p)
    raise AnalysisError("pressure for this run was not recorded (c1_pressure has no target and no pressure_stable evidence)")


def _replicate_temperatures_c(run: ProtocolRun) -> list[float]:
    temps: list[float] = []
    for rec in run.records:
        if not rec.step.id.startswith("c3_replicate"):
            continue
        payload = rec.evidence.get("temperature_stable")
        if not isinstance(payload, dict):
            continue
        t = payload.get("t_fluid_est_c")
        if t is None:
            t = payload.get("t_c")
        if isinstance(t, (int, float)):
            temps.append(float(t))
    return temps


def equilibrium_from_replicates(run: ProtocolRun) -> dict:
    """Combine Protocol C's recorded replicate temperatures into a measured T_eq with
    uncertainty, and compare against the repository's model and, where the pressure
    falls inside the published range, the Chen 2017 Table 1 value.

    Requires >= 3 replicate steps to have numeric temperature_stable evidence attached
    (Chen et al. repeated each pressure point at least 3 times; this module does not
    compute an "equilibrium temperature" from fewer observations than the method it
    is replicating used).
    """
    if run.template.id != "C":
        raise AnalysisError(f"equilibrium_from_replicates applies only to Protocol C runs, not '{run.template.id}'")

    pressure_bar = _replicate_pressure_bar(run)
    temps_c = _replicate_temperatures_c(run)
    if len(temps_c) < 3:
        raise AnalysisError(
            f"need >= 3 replicate steps with recorded numeric temperature_stable evidence "
            f"(e.g. {{'t_fluid_est_c': ...}}); have {len(temps_c)}"
        )

    mean_c = statistics.fmean(temps_c)
    stdev_c = statistics.stdev(temps_c) if len(temps_c) >= 2 else None

    model = defs.equilibrium_point(pressure_bar, published_only=False)
    out: dict = {
        "pressure_bar": pressure_bar,
        "n_replicates": len(temps_c),
        "replicate_temps_c": temps_c,
        "measured_t_eq_c": mean_c,
        "measured_uncertainty_k": stdev_c,
        "model_t_eq_c": model["t_eq_c"],
        "model_source": model["source"],
        "difference_vs_model_k": mean_c - model["t_eq_c"],
    }
    if CHEN_RANGE_BAR[0] <= pressure_bar <= CHEN_RANGE_BAR[1]:
        pub = defs.equilibrium_point(pressure_bar, published_only=True)
        out["chen2017_t_eq_c"] = pub["t_eq_c"]
        out["chen2017_source"] = pub["source"]
        out["difference_vs_chen2017_k"] = mean_c - pub["t_eq_c"]
    else:
        out["chen2017_t_eq_c"] = None
        out["chen2017_source"] = f"pressure {pressure_bar:.1f} bar outside Chen 2017 Table 1 range {CHEN_RANGE_BAR} bar -- no comparison"
        out["difference_vs_chen2017_k"] = None
    out["csmgem_comparison"] = "deferred -- CSMGem is licensed software, not available in this repository"
    return out


# ---------------------------------------------------------------------------
# Protocol D growth-measurement extraction -- feeds the Kinetics & Figure Studio
# (mh100.kinetics.model.fig8c_residuals, mh100.kinetics.mh100_fit.fit_power_law).
# Works on a run's to_dict() snapshot (not just a live ProtocolRun) so it applies
# equally to in-memory runs and runs reloaded from storage after a restart.
# ---------------------------------------------------------------------------

class GrowthExtractionError(ValueError):
    pass


def _step_by_id(state: dict, step_id: str) -> dict | None:
    return next((s for s in state["steps"] if s["id"] == step_id), None)


def growth_from_run_state(state: dict) -> dict:
    """Pull (pressure, subcooling, measured growth velocity) from a Protocol D run's
    recorded evidence: d1_conditions' target gives (p_bar, growth T), and d3_video's
    video_analysis evidence gives the measured velocity -- the convention is a payload
    dict with a numeric 'v_um_s' key (optionally 'sigma_v_um_s', from e.g. a
    mh100.imaging.analysis.fit_velocity() result, or the equivalent POST /api/kinetics/track
    computation). Raises GrowthExtractionError if this run is not Protocol D or that
    evidence has not been recorded yet -- never fabricates a velocity.
    """
    if state["template"]["id"] != "D":
        raise GrowthExtractionError(f"growth_from_run_state applies only to Protocol D runs, not '{state['template']['id']}'")
    cond = _step_by_id(state, "d1_conditions")
    if cond is None or not cond.get("target") or cond["target"].get("p_bar") is None or cond["target"].get("t_c") is None:
        raise GrowthExtractionError("d1_conditions has no recorded (pressure, growth temperature) target")
    p_bar = cond["target"]["p_bar"]
    growth_t_c = cond["target"]["t_c"]
    model_eq = defs.equilibrium_point(p_bar, published_only=False)
    subcooling_k = model_eq["t_eq_c"] - growth_t_c

    video = _step_by_id(state, "d3_video")
    payload = video["evidence"].get("video_analysis") if video else None
    if not isinstance(payload, dict) or not isinstance(payload.get("v_um_s"), (int, float)):
        raise GrowthExtractionError(
            "d3_video has no recorded video_analysis evidence with a numeric 'v_um_s' -- "
            "attach front-tracking results (see POST /api/kinetics/track) before requesting this analysis"
        )
    return {
        "run_id": state["run_id"], "experiment_id": state.get("experiment_id"),
        "p_bar": p_bar, "subcooling_k": subcooling_k,
        "measured_v_um_s": float(payload["v_um_s"]),
        "measured_sigma_v_um_s": payload.get("sigma_v_um_s"),
        "method": payload.get("method", "operator-recorded front-tracking (Protocol D, d3_video)"),
    }


def collect_growth_measurements(states: list[dict]) -> tuple[list[dict], list[str]]:
    """Best-effort growth_from_run_state over many run states. Returns (measurements, skipped_notes)
    -- runs missing the needed evidence are skipped with a note, never silently dropped."""
    out, notes = [], []
    for state in states:
        try:
            out.append(growth_from_run_state(state))
        except GrowthExtractionError as e:
            notes.append(f"run {state.get('run_id', '?')}: {e}")
    return out, notes
