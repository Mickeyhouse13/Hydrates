"""Manufacturer-curve data (Same Sky CP50141 / CP35147 / CP20151): integrity of the extracted data, cross-check against the ratings, interpolation, operating points.

The data come from tools/extract_tec_curves.py (PyMuPDF, not a project dependency); these tests read only the committed CSV/JSON. They check that the extraction is internally consistent and
consistent with the ratings; they do not prove that a module will perform as drawn.
"""
import csv
import json
import math
import pathlib

import numpy as np
import pytest

from mh100.calculations import tec_curves as tcv

ROOT = pathlib.Path(__file__).resolve().parents[1]
CURVES = ROOT / "config" / "tec_curves"
OUTC = ROOT / "outputs" / "calculations"
MODS = tcv.MODULES


@pytest.fixture(scope="module")
def mods():
    return {n: tcv.Module(n) for n in MODS}


def test_extracted_files_and_metadata_are_complete():
    rep = json.loads((CURVES / "extraction_report.json").read_text(encoding="utf-8"))
    assert set(rep["modules"]) == set(MODS)
    n_rows = {"CP50141": 80, "CP35147": 80, "CP20151": 40}
    for n in MODS:
        rows = list(csv.DictReader(open(CURVES / f"{n}_curves.csv", encoding="utf-8")))
        assert len(rows) == n_rows[n]
        for col in ("module", "Th_C", "quantity", "current_A", "dT_K", "value", "source_pdf", "source_url", "source_page", "method", "u_value_est", "u_dT_est_K"):
            assert col in rows[0]
        assert all(r["source_url"].startswith("https://www.sameskydevices.com/product/resource/") and r["source_page"] == "3" for r in rows)
        e = rep["modules"][n]
        assert len(e["pdf_sha256"]) == 64 and set(e["panels"]) == {"27", "50"}
        for th, p in e["panels"].items():
            assert p["uncertainty_estimate"]["dT_K"] < 0.05 and p["uncertainty_estimate"]["Q_W"] < 0.02 and p["uncertainty_estimate"]["V_V"] < 0.01
            assert len(p["currents_A"]) == 5
    assert (ROOT / "tools" / "extract_tec_curves.py").exists()


def test_curves_reproduce_the_ratings_except_the_documented_cp20151_deviation(mods):
    for n in ("CP50141", "CP35147"):
        m = mods[n]
        for th in (27, 50):
            assert m.q_direct(th, m.rating["imax"], 0.0) == pytest.approx(m.rating["qmax"][th], abs=0.02)
            assert m.curves[th]["Q"][m.rating["imax"]][-1][0] == pytest.approx(m.rating["dtmax"][th], abs=0.1)
        assert m.curves[27]["V"][m.rating["imax"]][-1][1] == pytest.approx(m.rating["vmax"], abs=0.01)
    m = mods["CP20151"]
    assert m.q_direct(27, 2.0, 0.0) == pytest.approx(3.7, abs=0.02) and m.curves[27]["V"][2.0][-1][1] == pytest.approx(3.8, abs=0.03)
    assert m.curves[27]["Q"][2.0][-1][0] == pytest.approx(70.0, abs=0.1) and m.rating["dtmax"][27] == 66.0        # curve vs table: recorded, not reconciled
    assert m.curves[50]["Q"][2.0][-1][0] == pytest.approx(77.0, abs=0.1) and m.q_direct(50, 2.0, 0.0) == pytest.approx(4.2, abs=0.02) and m.rating["qmax"][50] == 4.0
    rows = list(csv.DictReader(open(OUTC / "tec_curve_crosscheck.csv", encoding="utf-8")))
    assert any("NOT reconciled" in r["note"] for r in rows if r["module"] == "CP20151")


def test_curve_shapes_are_physical(mods):
    for n, m in mods.items():
        for th in (27, 50):
            for cur, pts in m.curves[th]["Q"].items():
                q = [p[1] for p in pts]
                assert all(a > b for a, b in zip(q, q[1:])), (n, th, cur)           # Q falls with dT
                assert q[-1] == pytest.approx(0.0, abs=0.2)                         # ends at (about) zero heat pumped
            for dt in (5.0, 15.0, 25.0):
                qs = [m.q_direct(th, c, dt) for c in m.currents]
                assert all(a < b for a, b in zip(qs, qs[1:])), (n, th, dt)         # more current -> more heat pumped (below the optimum current)
                vs = [m.v_direct(th, c, dt) for c in m.currents]
                assert all(a < b for a, b in zip(vs, vs[1:]))
        assert m.q_direct(50, m.rating["imax"], 10.0) > m.q_direct(27, m.rating["imax"], 10.0)             # a hotter hot side pumps more in these drawings


def test_interpolation_reproduces_drawn_vertices_and_refuses_to_extrapolate(mods):
    m = mods["CP50141"]
    for cur, pts in m.curves[27]["Q"].items():
        for dt, q in pts[:-1]:
            assert m.q_direct(27, cur, dt) == pytest.approx(q, abs=1e-6)
    assert m.q_direct(27, 0.5, 10.0) is None and m.v_direct(27, 0.5, 10.0) is None        # below the lowest drawn current: not read from the curves
    assert m.q_direct(27, 1.0, 60.0) is None                                              # beyond the end of the 1 A curve
    assert m.qmax_curve(27, 0.0) == pytest.approx(5.5, abs=0.02)


def test_quadratic_in_current_model_matches_the_drawn_points_and_the_physics(mods):
    for n, m in mods.items():
        for dt in (10.0, 20.0, 30.0):
            c, res, k = m._icoef(27, "Q", dt)
            assert k == 5 and res < 0.08                                                   # <= 0.08 W against the five drawn curves
            assert c[0] < 0 and c[2] < 0                                                   # -I^2 R/2 term and -K dT passive term
            cv, resv, _ = m._icoef(27, "V", dt)
            assert resv < 0.06
        # the extrapolation to a lower current depends little on which curves are used
        assert m.extrapolation_spread(27, 20.0, 0.5 * m.currents[0]) < 0.12
    # independent check of one coefficient set with a plain numpy fit
    m = mods["CP35147"]
    xs = m.currents
    ys = [np.interp(20.0, *zip(*m.curves[27]["Q"][c])) for c in xs]
    assert np.allclose(np.polyfit(xs, ys, 2), m._icoef(27, "Q", 20.0)[0])


def test_constant_parameter_model_is_not_adequate_for_these_curves(mods):
    for n, m in mods.items():
        f = m.fit(27)
        assert f.max_q > 0.2 and f.rms_q > 0.1                                             # documented: the curves are not of constant alpha/R/K form
        assert f.alpha > 0 and f.r_ohm > 0 and f.k_w_per_k > 0


def test_solve_current_and_hot_side_circuit(mods):
    from mh100.validation import tec_curve_report as R
    m = mods["CP50141"]
    i1, e1 = m.solve_current_data(0.5, 20.0, 20.0)
    i2, e2 = m.solve_current_data(0.9, 20.0, 20.0)
    assert i2 > i1 and m.q_model(i1, 20.0, 20.0) == pytest.approx(0.5, abs=1e-6)
    assert e1 and not e2                                                                    # at dT = 20 K, 0.5 W needs < 1 A (the 1 A curve gives 0.68 W): below the lowest drawn curve
    assert m.solve_current_data(50.0, 20.0, 20.0) is None
    r = R.operate(m, 3, 0.93, 273.15, 20.0, 50.0)
    mdot_cp = 50e-6 / 60 * 998 * 4180
    assert r["feasible"] and r["Qh_W"] == pytest.approx(0.93 + r["P_el_W"], rel=1e-9)
    assert r["Th_C"] == pytest.approx(20.0 + r["Qh_W"] * (R.R_IF_PER_MODULE / 3 + R.R_PLATE + 1 / (2 * mdot_cp)), abs=1e-4)
    assert r["V_total_V"] * r["I_A"] == pytest.approx(r["P_el_W"], rel=1e-9) and r["COP"] == pytest.approx(0.93 / r["P_el_W"], rel=1e-9)
    hot = R.operate(m, 3, 0.93, 273.15, 25.0, 50.0)
    assert hot["P_el_W"] > r["P_el_W"] and hot["Th_C"] > r["Th_C"]                         # warmer coolant -> more electrical power


def test_compression_and_layout_geometry():
    assert tcv.compression_force_n("CP50141") == pytest.approx(225.0)
    from mh100.validation import tec_curve_report as R
    from mh100.calculations import rail_profile as rpf
    ax = {n: R.axial(n, 0.615) for n in (1, 2, 3, 4)}
    assert ax[1]["visible_span_K"] > ax[2]["visible_span_K"] > ax[3]["visible_span_K"] > ax[4]["visible_span_K"]
    assert ax[2]["visible_span_K"] > R.VISIBLE_SPAN_LIMIT_K > ax[3]["visible_span_K"]
    x, T = rpf.profile(module_span_m=0.045, thick_m=8e-3, q_dist_w=0.5, q_end_w=0.043)
    x4, T4 = rpf.profile(module_span_m=0.045, thick_m=4e-3, q_dist_w=0.5, q_end_w=0.043)
    assert rpf.summary(x, T)["visible_span_K"] == pytest.approx(0.5 * rpf.summary(x4, T4)["visible_span_K"], rel=0.05)      # variation scales as 1/(k A)


def test_ranking_gates_and_weighting_sensitivity():
    rows = list(csv.DictReader(open(OUTC / "tec_curve_ranking.csv", encoding="utf-8")))
    passed = [r for r in rows if r["gate"] == "PASS"]
    assert {(r["module"], r["n_modules"]) for r in passed} == {(m, n) for m in MODS for n in ("3", "4")}
    assert all(r["gate"].startswith("FAIL") for r in rows if r["n_modules"] in ("1", "2"))
    best_c = min(passed, key=lambda r: int(r["rank_controlled"]))
    best_p = min(passed, key=lambda r: int(r["rank_power_weighted"]))
    assert (best_c["module"], best_c["n_modules"]) == ("CP50141", "4") and best_p["module"] == "CP20151"      # weighting changes the answer: power must not drive the choice
    assert all(float(r["min_capacity_ratio"]) >= 2.0 and float(r["max_I_over_Imax"]) <= 0.75 for r in passed)


def test_load_reconciliation_and_document_content():
    lr = list(csv.DictReader(open(OUTC / "tec_load_reconciliation.csv", encoding="utf-8")))
    base = next(float(r["load_W"]) for r in lr if r["T_rail_C"] == "2.0" and r["variant"].startswith("base"))
    # 0.556 W is the current deterministic generator output; the previously committed CSV/expectation
    # (0.563) was stale relative to the code and was exposed by a full doc/CSV regeneration (the test had
    # been reading the stale committed file rather than a fresh run). No scientific constant changed.
    assert base == pytest.approx(0.556, abs=0.003) and 1.5 * base == pytest.approx(0.835, abs=0.01)
    stainless = next(float(r["ratio_to_1p5x_budget"]) for r in lr if r["T_rail_C"] == "2.0" and "stainless" in r["variant"])
    others = [float(r["ratio_to_1p5x_budget"]) for r in lr if r["T_rail_C"] == "2.0" and "stainless" not in r["variant"]]
    assert stainless > 1.0 and max(others) < 1.0
    t = (ROOT / "docs" / "tec_selection_curves.md").read_text(encoding="utf-8")
    for key in ("no TEC is selected", "NOT reconciled", "0.93", "extrapolated", "compression", "225 N", "https://www.sameskydevices.com/product/resource/cp50.pdf", "blockers", "visible axial span"):
        assert key.lower() in t.lower(), key
