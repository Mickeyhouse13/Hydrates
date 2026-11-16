"""Tests for the Kinetics & Figure Studio engine: Eq. 10 growth-kinetics curves, the
separate MH-100 power-law fit, figure dispatch (including the "no data yet" paths), and
the export pipeline."""
from __future__ import annotations

import numpy as np
import pytest

from mh100.calculations import chen_model as cm
from mh100.imaging import analysis as ia
from mh100.kinetics import export as kexport
from mh100.kinetics import figures as kfig
from mh100.kinetics import mh100_fit as kfit
from mh100.kinetics import model as kmodel
from mh100.protocols import analysis as pana
from mh100.protocols import definitions as defs
from mh100.protocols import runner as rn


# ---------------------------------------------------------------------------
# model.py -- published Eq. 10 benchmark
# ---------------------------------------------------------------------------

def test_published_point_matches_worked_example_60_8_bar_3k():
    pt = kmodel.published_point(60.8, 3.0)
    # Worked example from the design brief: Eq. 10 at 60.8 bar, 3 K subcooling -> ~93.5 um/s.
    assert pt["v_um_s"] == pytest.approx(93.5, abs=1.0)
    assert pt["r_heat_um_s"] == pytest.approx(119.9, abs=1.0)
    assert "benchmark" in pt["source"].lower()


def test_published_point_rejects_non_table2_pressure():
    with pytest.raises(kmodel.KineticsError):
        kmodel.published_point(55.0, 3.0)


def test_heat_transfer_only_exceeds_or_equals_total():
    """The heat-transfer-only limit must be >= the Eq. 10 series-resistance total
    (series resistance of two positive rates is never larger than either alone)."""
    for p in kmodel.TABLE2_PRESSURES_BAR:
        total = kmodel.published_point(p, 2.0)["v_um_s"]
        alt = kmodel.heat_transfer_only_point(p, 2.0)["v_um_s"]
        assert alt >= total


def test_fig6a_is_flat_across_flow_range():
    d = kmodel.fig6a_growth_vs_flow(60.8, 3.0)
    ys = d["series"][0]["y"]
    assert ys[0] == pytest.approx(ys[1])
    assert "no flow-rate term" in d["notes"][0]


def test_fig6b_has_one_curve_per_published_pressure():
    d = kmodel.fig6b_growth_vs_subcooling()
    assert len(d["series"]) == len(kmodel.TABLE2_PRESSURES_BAR)
    for s in d["series"]:
        assert len(s["x"]) == len(s["y"]) > 0


def test_fig6c_growth_increases_with_pressure_at_fixed_subcooling():
    d = kmodel.fig6c_growth_vs_pressure(3.0)
    ys = d["series"][0]["y"]
    assert ys == sorted(ys)   # Chen's Table 2 trend: higher P -> higher rate at fixed subcooling


def test_fig8a_total_never_exceeds_either_component_limit():
    d = kmodel.fig8a_combined_model(60.8)
    heat, cryst, total = (s["y"] for s in d["series"])
    for h, c, t in zip(heat, cryst, total):
        assert t <= h + 1e-9 and t <= c + 1e-9


def test_fig8b_alternative_is_heat_transfer_only_and_labeled_honestly():
    d = kmodel.fig8b_alternative_heat_transfer(60.8)
    assert "Freer" in d["notes"][0]
    assert "not available in this repository" in d["notes"][0]


def test_fig8c_residuals_with_no_measurements():
    d = kmodel.fig8c_residuals([])
    assert d["rows"] == []
    assert "No MH-100 growth measurements" in d["notes"][0]


def test_fig8c_residuals_computes_signed_residual():
    bench = kmodel.published_point(60.8, 3.0)["v_um_s"]
    measured = bench - 5.0
    d = kmodel.fig8c_residuals([{"run_id": "r1", "p_bar": 60.8, "subcooling_k": 3.0, "measured_v_um_s": measured}])
    assert d["rows"][0]["residual_vs_benchmark_um_s"] == pytest.approx(-5.0, abs=1e-6)
    assert d["n_comparable"] == 1


def test_fig8c_residuals_notes_unmatched_pressure_without_fabricating_a_number():
    d = kmodel.fig8c_residuals([{"run_id": "r1", "p_bar": 55.0, "subcooling_k": 3.0, "measured_v_um_s": 50.0}])
    assert d["rows"][0]["benchmark_v_um_s"] is None
    assert "note" in d["rows"][0]


# ---------------------------------------------------------------------------
# mh100_fit.py -- separate MH-100-specific power-law model
# ---------------------------------------------------------------------------

def test_fit_power_law_recovers_known_parameters():
    rng = np.random.default_rng(1)
    K_true, n_true = 12.0, 2.1
    dts = np.array([1.0, 1.5, 2.0, 2.5, 3.0])
    vs = K_true * dts ** n_true + rng.normal(0, 0.3, size=dts.shape)
    points = [{"subcooling_k": float(dt), "v_um_s": float(v)} for dt, v in zip(dts, vs)]
    result = kfit.fit_power_law(points)
    assert result["K"] == pytest.approx(K_true, rel=0.1)
    assert result["n"] == pytest.approx(n_true, rel=0.1)
    assert result["r_squared"] > 0.99
    assert len(result["points"]) == len(points)


def test_fit_power_law_requires_three_points():
    with pytest.raises(kfit.FitError):
        kfit.fit_power_law([{"subcooling_k": 1.0, "v_um_s": 10.0}, {"subcooling_k": 2.0, "v_um_s": 20.0}])


def test_fit_power_law_requires_distinct_subcoolings():
    points = [{"subcooling_k": 2.0, "v_um_s": v} for v in (10.0, 11.0, 12.0)]
    with pytest.raises(kfit.FitError):
        kfit.fit_power_law(points)


def test_fit_power_law_never_uses_chens_constants():
    """Sanity: the fit module must not import chen_model's fitted Table 2 at all."""
    import mh100.kinetics.mh100_fit as mod
    assert "chen_model" not in mod.__dict__ and "cm" not in mod.__dict__


# ---------------------------------------------------------------------------
# protocols/analysis.py -- growth measurement extraction from a Protocol D run
# ---------------------------------------------------------------------------

def _run_protocol_d_with_video_evidence(v_um_s=90.0, sigma=0.5, pressure_bar=60.8, subcooling_k=3.0):
    tpl = defs.build("D", pressure_bar=pressure_bar, subcooling_k=subcooling_k)
    run = rn.ProtocolRun(tpl, run_id="d1")
    run.start()
    run.attach_evidence("pressure_stable", {"p_up_bar": pressure_bar})
    run.attach_evidence("temperature_stable", {"t_fluid_est_c": 1.0})
    run.confirm_step(operator_confirmed=True)
    run.next()
    run.attach_evidence("raman_confirmation", {"band_cm1": 2904})
    run.attach_evidence("microscope_observation", "nucleation seen")
    run.confirm_step(operator_confirmed=True)
    run.next()
    run.attach_evidence("video_analysis", {"v_um_s": v_um_s, "sigma_v_um_s": sigma, "method": "test"})
    run.confirm_step(operator_confirmed=True)
    return run


def test_growth_from_run_state_extracts_pressure_subcooling_and_velocity():
    run = _run_protocol_d_with_video_evidence()
    g = pana.growth_from_run_state(run.to_dict())
    assert g["p_bar"] == 60.8
    assert g["measured_v_um_s"] == 90.0
    assert g["subcooling_k"] == pytest.approx(3.0, abs=1e-6)


def test_growth_from_run_state_rejects_non_protocol_d():
    tpl = defs.build("C", pressure_bar=60.8)
    run = rn.ProtocolRun(tpl, run_id="c1")
    with pytest.raises(pana.GrowthExtractionError):
        pana.growth_from_run_state(run.to_dict())


def test_growth_from_run_state_requires_video_evidence():
    tpl = defs.build("D", pressure_bar=60.8, subcooling_k=3.0)
    run = rn.ProtocolRun(tpl, run_id="d2")
    with pytest.raises(pana.GrowthExtractionError):
        pana.growth_from_run_state(run.to_dict())


def test_collect_growth_measurements_skips_incomplete_runs_with_a_note():
    good = _run_protocol_d_with_video_evidence()
    tpl = defs.build("D", pressure_bar=60.8, subcooling_k=3.0)
    bad = rn.ProtocolRun(tpl, run_id="d_bad")
    measurements, notes = pana.collect_growth_measurements([good.to_dict(), bad.to_dict()])
    assert len(measurements) == 1
    assert any("d_bad" in n for n in notes)


# ---------------------------------------------------------------------------
# figures.py -- dispatcher
# ---------------------------------------------------------------------------

def test_fig3a_overlays_model_curve_table_points_and_operating_marker():
    d = kfig.build("3a", pressure_bar=60.8, subcooling_k=3.0)
    names = [s["name"] for s in d["series"]]
    assert "Chen 2017 Table 1 (measured)" in names
    assert "Chosen operating point" in names


def test_fig3b_requires_a_published_pressure():
    with pytest.raises(kfig.FigureError):
        kfig.build("3b", pressure_bar=55.0, subcooling_k=3.0)


def test_fig3b_schedule_is_monotonic_in_time():
    d = kfig.build("3b", pressure_bar=60.8, subcooling_k=3.0)
    xs = d["series"][0]["x"]
    assert xs == sorted(xs)


def test_fig4_5a_5b_8c_report_missing_data_without_fabricating():
    for fid in ("4", "5a", "5b", "8c"):
        d = kfig.build(fid, run_states=[])
        assert d.get("series", []) == [] and d.get("rows", []) == []
        assert d["notes"]


def test_fig5a_and_8c_use_real_run_evidence_when_present():
    run = _run_protocol_d_with_video_evidence(v_um_s=80.0)
    # attach a front-track series too, on top of the scalar velocity, for Fig 5a
    t = np.linspace(0, 1, 10).tolist()
    x = (50 + 80.0 * np.linspace(0, 1, 10)).tolist()
    run.records[2].evidence["video_analysis"]["track"] = {"t_s": t, "x_um": x}
    state = run.to_dict()

    d5a = kfig.build("5a", run_states=[state])
    assert len(d5a["series"]) == 1 and len(d5a["series"][0]["x"]) == 10

    d8c = kfig.build("8c", run_states=[state])
    assert d8c["rows"][0]["measured_v_um_s"] == 80.0


def test_unknown_figure_id_raises():
    with pytest.raises(kfig.FigureError):
        kfig.build("99z")


def test_mh100_model_fit_end_to_end_from_runs():
    runs = [
        _run_protocol_d_with_video_evidence(v_um_s=v, subcooling_k=dt, pressure_bar=60.8)
        for dt, v in [(1.0, 10.0), (2.0, 35.0), (3.0, 80.0)]
    ]
    for i, r in enumerate(runs):
        r.run_id = f"d_fit_{i}"
    states = [r.to_dict() for r in runs]
    result = kfig.mh100_model_fit(states, 60.8)
    assert result["n_points"] == 3
    assert result["pressure_bar"] == 60.8


# ---------------------------------------------------------------------------
# export.py
# ---------------------------------------------------------------------------

def test_export_csv_from_series():
    d = kmodel.fig6c_growth_vs_pressure(3.0)
    text = kexport.to_csv(d)
    lines = text.strip().splitlines()
    assert lines[0] == "series,x,y,provenance"
    assert len(lines) == 1 + len(d["series"][0]["x"])


def test_export_csv_from_rows():
    d = {"fig_id": "8c", "rows": [{"a": 1, "b": 2}, {"a": 3, "b": 4}]}
    text = kexport.to_csv(d)
    assert text.strip().splitlines()[0] == "a,b"


def test_export_csv_rejects_figure_without_data():
    with pytest.raises(kexport.ExportError):
        kexport.to_csv({"fig_id": "4", "notes": ["no data"]})


@pytest.mark.parametrize("fmt", ["png", "svg", "pdf"])
def test_export_image_formats(fmt):
    d = kmodel.fig8a_combined_model(60.8)
    body = kexport.to_image(d, fmt)
    assert isinstance(body, bytes) and len(body) > 100


def test_export_image_rejects_empty_series():
    with pytest.raises(kexport.ExportError):
        kexport.to_image({"fig_id": "4", "series": []}, "png")


def test_export_metadata_carries_citation_and_notes():
    d = kmodel.fig8b_alternative_heat_transfer(60.8)
    meta = kexport.metadata(d)
    assert "Chen" in meta["citation"]
    assert meta["notes"] == d["notes"]
