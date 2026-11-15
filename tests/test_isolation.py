import pytest
from mh100.calculations import isolation_supports as iso, cooling_budget as cb, enclosure_thermal as et
from mh100.cad.parameters import Params

DT = 17.0


def test_user_illustrative_peek_load_is_reproduced():
    s = iso.Supports()
    assert iso.g_spacers(s) == pytest.approx(4 * 0.29 * 25e-6 / 5e-3)
    assert iso.g_spacers(s) * DT == pytest.approx(0.10, abs=0.002)      # user: about 0.10 W through the PEEK alone at 17 K


def test_fasteners_are_a_dominant_thermal_bridge():
    s = iso.Supports()
    assert iso.g_fasteners(s) > 3 * iso.g_spacers(s)
    peek = iso.Supports(fastener_material="peek")
    assert iso.g_fasteners(peek) < 0.1 * iso.g_spacers(peek) * 1.0 + 1e-3
    assert iso.g_fasteners(iso.Supports(fastener_material="none", n_fasteners=0)) == 0.0


def test_gap_fill_foam_is_worse_than_air():
    assert iso.g_gas_gap(iso.Supports(gap_fill="armaflex")) > iso.g_gas_gap(iso.Supports(gap_fill="air"))


def test_paths_sum_and_fractions():
    pa = iso.paths(iso.Supports(wires=3e-3), DT)
    parts = [v["Q_W"] for k, v in pa.items() if k != "TOTAL"]
    assert sum(parts) == pytest.approx(pa["TOTAL"]["Q_W"])
    assert sum(v["fraction"] for k, v in pa.items() if k != "TOTAL") == pytest.approx(1.0)


def test_sensitivity_directions():
    base = iso.paths(iso.Supports(), DT)["TOTAL"]["Q_W"]
    assert iso.paths(iso.Supports(length=12e-3), DT)["TOTAL"]["Q_W"] < base          # longer spacers isolate better
    assert iso.paths(iso.Supports(a=8e-3, b=8e-3), DT)["TOTAL"]["Q_W"] > base        # bigger section leaks more
    assert iso.paths(iso.Supports(n=8, n_fasteners=8), DT)["TOTAL"]["Q_W"] > base


def test_stiffness_is_ample_but_focus_drifts_beyond_depth_of_focus():
    s = iso.Supports()
    assert iso.deflection(5.0, iso.axial_stiffness(s)) < 0.2e-6                       # < 0.2 um
    assert iso.deflection(1.0, iso.lateral_stiffness(s)) < 0.2e-6
    dof = iso.depth_of_focus_um(550, 0.65)
    assert dof == pytest.approx(1.30, abs=0.02)
    assert iso.focus_drift_um(s, 10.0, 20.0) > 2 * dof                                # refocus needed after cool-down
    assert iso.focus_drift_um(iso.Supports(length=12e-3), 10.0, 20.0) > iso.focus_drift_um(s, 10.0, 20.0)


def test_wiring_and_capillary_conductances_small():
    assert iso.wiring_conductance(12, 0.127e-3, 0.1) == pytest.approx(5.9e-4, rel=0.03)
    assert iso.capillary_conductance(333e-6, 100e-6, 0.056) < 1e-4


def test_breakdown_categories_sum_and_separate():
    r = cb.breakdown(278.15, 0.2, Params(), topology="T2")
    tot = r["conduction_W"] + r["convection_W"] + r["radiation_W"] + r["purge_enthalpy_W"] + r["process_W"]
    assert tot == pytest.approx(r["TOTAL_W"])
    assert r["conduction_W"] == pytest.approx(r["conduction_gas_gaps_W"] + r["conduction_supports_W"])
    # sensible feed load from room temperature (2026-11-15 review R1; was a 0.365 mW 1-5 K pre-cool constant)
    assert r["process_W"] == pytest.approx(3.89e-3 + cb.FEED_W_PER_K * (cb.et.EnclosureAssumptions().t_amb - 278.15))
    assert r["process_W"] < 0.01 * r["TOTAL_W"]
    assert r["conduction_supports_W"] > r["conduction_gas_gaps_W"]                    # stainless screws + gas gap under the stack


def test_plastic_fasteners_and_isolated_frame_reduce_load():
    p = Params()
    base = cb.breakdown(278.15, 0.2, p, topology="T2")["TOTAL_W"]
    plastic = cb.breakdown(278.15, 0.2, p, s=iso.Supports(fastener_material="peek"), topology="T2")["TOTAL_W"]
    isolated = cb.breakdown(278.15, 0.2, p, et.EnclosureAssumptions(frame_cold_fraction=0.25), iso.Supports(fastener_material="peek"), topology="T2")["TOTAL_W"]
    assert plastic < base - 0.3 and isolated < plastic


def test_purge_enthalpy_is_separate_and_small():
    r0, r1 = cb.breakdown(278.15, 0.0, Params()), cb.breakdown(278.15, 0.2, Params())
    assert r0["purge_enthalpy_W"] == 0.0 and 1e-3 < r1["purge_enthalpy_W"] < 2e-2
