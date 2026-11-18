"""Figure dispatcher for the Kinetics & Figure Studio: one entry point, `build(fig_id, ...)`,
that reproduces each of the 11 figure panels named in the design brief (Chen et al. 2017
Figs. 3-8), each tagged with where its data actually came from.

Figures split into two kinds:
  - Calculable directly from the repository's equations/tables (3a, 6a, 6b, 6c, 8a, 8b):
    always available.
  - Requiring original measurements -- video frames, Raman spectra, or recorded protocol
    evidence (3b is an illustrative schedule, not measured; 4, 5a, 5b, 8c need evidence
    an operator has actually recorded): return clearly whether data was found, never a
    fabricated stand-in.
"""
from __future__ import annotations

from mh100.calculations import equilibrium as eq
from mh100.protocols import analysis as pana
from mh100.protocols import definitions as pdefs

from . import mh100_fit
from . import model as km

FIGURE_INDEX = [
    {"id": "3a", "title": "Hydrate phase diagram", "requires_run_data": False},
    {"id": "3b", "title": "Temperature program (Protocol A schedule)", "requires_run_data": False},
    {"id": "4", "title": "Raman spectra", "requires_run_data": True},
    {"id": "5a", "title": "Crystal propagation (front position vs. time)", "requires_run_data": True},
    {"id": "5b", "title": "Interface morphology", "requires_run_data": True},
    {"id": "6a", "title": "Growth rate vs. flow", "requires_run_data": False},
    {"id": "6b", "title": "Growth rate vs. subcooling", "requires_run_data": False},
    {"id": "6c", "title": "Growth rate vs. pressure", "requires_run_data": False},
    {"id": "8a", "title": "Combined kinetics model", "requires_run_data": False},
    {"id": "8b", "title": "Alternative heat-transfer model", "requires_run_data": False},
    {"id": "8c", "title": "Residual analysis", "requires_run_data": True},
]


class FigureError(ValueError):
    pass


def list_figures() -> list[dict]:
    return FIGURE_INDEX


def _fig3a(pressure_bar: float, subcooling_k: float, p_lo_bar: float = 28.5, p_hi_bar: float = 94.5, n: int = 30) -> dict:
    model = eq.primary_model()
    table = eq.chen2017_measured()
    p_lo_bar = max(p_lo_bar, model.p_min / 1e5 + 0.01)
    p_hi_bar = min(p_hi_bar, model.p_max / 1e5 - 0.01)
    step = (p_hi_bar - p_lo_bar) / (n - 1)
    model_p = [p_lo_bar + i * step for i in range(n)]
    model_t = [model.t_eq(p * 1e5) - 273.15 for p in model_p]
    pub_p = list(table.P / 1e5)
    pub_t = [t - 273.15 for t in table.T]
    eqp = pdefs.equilibrium_point(pressure_bar, published_only=False)
    operating_t = eqp["t_eq_c"] - subcooling_k
    return {
        "fig_id": "3a", "title": "Hydrate phase diagram",
        "x_label": "Temperature [degC]", "y_label": "Pressure [bar abs]",
        "series": [
            {"name": "Repository model (Klauda-Sandler)", "x": model_t, "y": model_p, "provenance": model.name},
            {"name": "Chen 2017 Table 1 (measured)", "x": pub_t, "y": pub_p, "provenance": "Chen 2017 Table 1", "style": "points"},
            {"name": "Chosen operating point", "x": [operating_t], "y": [pressure_bar], "provenance": "current selection", "style": "marker"},
        ],
        "notes": [f"Operating point: {pressure_bar:.1f} bar, {subcooling_k:g} K subcooling "
                  f"-> T_eq={eqp['t_eq_c']:.2f} degC ({eqp['source']}), target {operating_t:.2f} degC."],
    }


def _fig3b(pressure_bar: float, subcooling_k: float) -> dict:
    """Illustrative temperature-stage schedule from Protocol A's target temperatures.
    Absolute stage durations are NOT published by Chen et al.; this uses the single
    reported rate (1.05 K/s) to size each ramp and a short placeholder hold for each
    plateau, and says so -- it is a schedule illustration, not a recorded trace."""
    if pressure_bar not in pdefs.CHEN_PRESSURE_POINTS_BAR:
        raise FigureError(f"Fig. 3b (Protocol A schedule) is defined only at the published pressures {pdefs.CHEN_PRESSURE_POINTS_BAR}")
    tpl = pdefs.build("A", pressure_bar=pressure_bar, subcooling_k=subcooling_k)
    rate_k_s = 1.05
    hold_s = 30.0
    t, temps, labels = 0.0, [], []
    xs, ys = [], []
    prev_c = None
    for step in tpl.steps:
        target_c = step.target.t_c if step.target else prev_c
        if target_c is None:
            continue
        if prev_c is not None and target_c != prev_c:
            ramp_s = abs(target_c - prev_c) / rate_k_s
            xs.append(t); ys.append(prev_c)
            t += ramp_s
            xs.append(t); ys.append(target_c)
        else:
            xs.append(t); ys.append(target_c)
        t += hold_s
        xs.append(t); ys.append(target_c)
        labels.append(step.title)
        prev_c = target_c
    return {
        "fig_id": "3b", "title": f"Temperature program at {pressure_bar:.1f} bar (Protocol A, illustrative)",
        "x_label": "Elapsed time [s] (illustrative)", "y_label": "Target temperature [degC]",
        "series": [{"name": "Target temperature schedule", "x": xs, "y": ys, "provenance": "Protocol A targets (definitions.py)"}],
        "notes": [
            "Ramp segments sized from Chen's single reported cooling rate (1.05 K/s, original chip); "
            f"holds are a {hold_s:.0f} s placeholder -- Chen et al. do not publish absolute stage durations.",
            "This is a schedule illustration from the historical Protocol A targets, not a recorded temperature trace.",
        ],
    }


def _fig_requires_runs(fig_id: str, run_states: list[dict] | None) -> dict:
    run_states = run_states or []
    if fig_id == "4":
        spectra = []
        for s in run_states:
            for step in s["steps"]:
                payload = step["evidence"].get("raman_confirmation")
                if isinstance(payload, dict) and payload.get("spectrum"):
                    spectra.append({"run_id": s["run_id"], "step_id": step["id"], "spectrum": payload["spectrum"]})
        if not spectra:
            return {"fig_id": "4", "title": "Raman spectra", "series": [],
                    "notes": ["No Raman spectrum evidence (raman_confirmation.spectrum) recorded on any supplied run."]}
        series = [{"name": f"{sp['run_id']}/{sp['step_id']}", "x": sp["spectrum"].get("wavenumber_cm1", []),
                   "y": sp["spectrum"].get("intensity", []), "provenance": f"recorded Raman evidence, run {sp['run_id']}"}
                  for sp in spectra]
        return {"fig_id": "4", "title": "Raman spectra", "x_label": "Raman shift [cm-1]", "y_label": "Intensity [a.u.]",
                "series": series, "notes": []}
    if fig_id in ("5a", "5b"):
        tracks = []
        for s in run_states:
            for step in s["steps"]:
                payload = step["evidence"].get("video_analysis")
                if isinstance(payload, dict):
                    tracks.append({"run_id": s["run_id"], "step_id": step["id"], "payload": payload})
        if fig_id == "5a":
            series = [{"name": f"{t['run_id']}/{t['step_id']}", "x": t["payload"]["track"]["t_s"],
                       "y": t["payload"]["track"]["x_um"], "provenance": f"recorded front-track, run {t['run_id']}"}
                      for t in tracks if isinstance(t["payload"].get("track"), dict)]
            notes = [] if series else [
                "No front-position time series (video_analysis.track = {t_s: [...], x_um: [...]}) recorded on "
                "any supplied run. Figs. 5(a-b) require actual microscopy frames/tracking output; they cannot "
                "be reconstructed from the kinetics equations alone."
            ]
            return {"fig_id": "5a", "title": "Crystal propagation (front position vs. time)",
                    "x_label": "Time [s]", "y_label": "Front position [um]", "series": series, "notes": notes}
        rows = [{"run_id": t["run_id"], "step_id": t["step_id"], **t["payload"]["morphology"]}
                for t in tracks if isinstance(t["payload"].get("morphology"), dict)]
        notes = [] if rows else [
            "No morphology evidence (video_analysis.morphology, e.g. from mh100.imaging.analysis.morphology()) "
            "recorded on any supplied run. Fig. 5(b) requires an analyzed microscopy mask; it cannot be "
            "reconstructed from the kinetics equations alone."
        ]
        return {"fig_id": "5b", "title": "Interface morphology", "rows": rows, "notes": notes}
    if fig_id == "8c":
        measurements, skip_notes = pana.collect_growth_measurements(run_states)
        result = km.fig8c_residuals(measurements)
        result["notes"] = result.get("notes", []) + skip_notes
        return result
    raise FigureError(f"unknown figure id '{fig_id}'")


def build(fig_id: str, *, pressure_bar: float = 60.8, subcooling_k: float = 3.0,
          run_states: list[dict] | None = None, mh100_fit_points: list[dict] | None = None) -> dict:
    if fig_id == "3a":
        return _fig3a(pressure_bar, subcooling_k)
    if fig_id == "3b":
        return _fig3b(pressure_bar, subcooling_k)
    if fig_id in ("4", "5a", "5b", "8c"):
        return _fig_requires_runs(fig_id, run_states)
    if fig_id == "6a":
        return km.fig6a_growth_vs_flow(pressure_bar, subcooling_k)
    if fig_id == "6b":
        return km.fig6b_growth_vs_subcooling()
    if fig_id == "6c":
        return km.fig6c_growth_vs_pressure(subcooling_k)
    if fig_id == "8a":
        return km.fig8a_combined_model(pressure_bar)
    if fig_id == "8b":
        return km.fig8b_alternative_heat_transfer(pressure_bar)
    raise FigureError(f"unknown figure id '{fig_id}'")


def mh100_model_fit(run_states: list[dict], pressure_bar: float) -> dict:
    """Fit the separate MH-100-specific power-law model (mh100_fit.fit_power_law) to the
    measurements recorded at one pressure across the supplied Protocol D runs."""
    measurements, skip_notes = pana.collect_growth_measurements(run_states)
    at_pressure = [m for m in measurements if abs(m["p_bar"] - pressure_bar) < 1e-6]
    points = [{"subcooling_k": m["subcooling_k"], "v_um_s": m["measured_v_um_s"],
               "sigma_v_um_s": m.get("measured_sigma_v_um_s")} for m in at_pressure]
    result = mh100_fit.fit_power_law(points)
    result["pressure_bar"] = pressure_bar
    result["skipped_runs"] = skip_notes
    return result
