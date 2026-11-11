"""Rev A interface review: capillary seating, wedge contact strategies, cover-clearance stack, TEC mounting, pressure scenarios; each against an independent formula."""
import dataclasses
import math
import pathlib

import pytest

from mh100.cad.parameters import Params
from mh100.calculations import capillary_support as cs, cover_clearance as cc, fluid_temperature as ft, pressure_interfaces as pi, tec_curves as tcv, tec_mounting as tm

P = Params.for_objective("10x")
ROOT = pathlib.Path(__file__).resolve().parents[1]


# ---------------------------------------------------------------- CAD parameters
def test_floor_seating_geometry_and_rail_top_unchanged():
    leg = dataclasses.replace(P, capillary_seating="legacy")
    assert P.groove_floor_gap == pytest.approx(0.0, abs=1e-12)
    assert leg.groove_floor_gap == pytest.approx(0.055, abs=1e-9)                 # the visual-review 55 um float
    assert P.z_groove_bottom == pytest.approx(-P.finished_od / 2)
    assert P.z_rail_top == pytest.approx(leg.z_rail_top)                            # every level above and below the rail is unchanged
    assert P.groove_depth == pytest.approx(0.1688, abs=1e-4) and leg.groove_depth == pytest.approx(0.2238, abs=1e-4)
    assert P.groove_width == pytest.approx(0.473, abs=1e-9)


def test_invalid_seating_rejected():
    with pytest.raises(ValueError):
        dataclasses.replace(P, capillary_seating="floating")


def test_cad_capillary_sits_on_the_floor_and_cover_clearance_is_60_um():
    pytest.importorskip("cadquery")
    from mh100.cad import assembly as A
    parts = {x.name: x for x in A.build_parts(P)}
    b = parts["capillary_coating"].bbox()                                           # (xmin, xmax, ymin, ymax, zmin, zmax)
    assert b[4] == pytest.approx(P.z_groove_bottom, abs=1e-6)                       # coated surface touches the groove floor (line contact)
    zc = parts["optical_cover"].bbox()[4]
    assert (zc - b[5]) * 1e3 == pytest.approx(60.0, abs=0.5)
    assert A.interference(list(parts.values())) == []
    p50 = Params.for_objective("50x")
    assert A.interference(A.build_parts(p50)) == []


# ---------------------------------------------------------------- wedge strategies
def test_flat_conductance_matches_the_phase7_function():
    geo = ft.geometry(P)
    g_direct = ft.g_wedge(geo, 2e-6, P.groove_width / 2 * 1e-3, wall_height_above_bottom_m=P.groove_depth * 1e-3, a_w=ft.a_wall(geo))
    assert cs.conductance(P, "flat", 2e-6) == pytest.approx(g_direct, rel=1e-12)
    off, rtot, rc = cs.offset_k(P, g_direct)
    q_amb, q_hyd = ft.q_prime(geo, 277.7)
    assert off == pytest.approx((q_amb + q_hyd) * (ft.r_water(geo) + 1 / g_direct), rel=1e-12)


def test_floating_55um_bound_reproduces_the_phase7_1p05_k():
    assert cs.floating_bound(P)[0] == pytest.approx(1.05, abs=0.01)


def test_strategy_ordering_and_monotonic_in_delta0():
    sw = cs.delta0_sweep(P)
    for i in range(len(sw["flat"])):
        d = sw["flat"][i][0]
        if d <= 10.0:                                                                  # at 25 um the round groove loses its advantage over the V (gap grows with (R_g - r))
            assert sw["round"][i][1] < sw["vee"][i][1] < sw["flat"][i][1]
        else:
            assert sw["vee"][i][1] < sw["flat"][i][1]
    for key in sw:
        offs = [o for _, o in sw[key]]
        assert offs == sorted(offs)


def test_vee_is_twice_one_wedge():
    geo = ft.geometry(P)
    one = ft.g_wedge(geo, 2e-6, 1e-3, wall_height_above_bottom_m=0.0, a_w=ft.a_wall(geo))
    assert cs.conductance(P, "vee", 2e-6) == pytest.approx(2 * one, rel=1e-12)


def test_od_tolerance_changes_the_offset_in_the_expected_direction():
    rows = cs.compare(P, 2.0)
    flat = rows[0]["per_od"]
    assert flat["min"]["offset_K"] < flat["nom"]["offset_K"] < flat["max"]["offset_K"]      # a thicker coating adds wall resistance
    assert flat["min"]["lateral_play_um"] == pytest.approx(60.0) and flat["max"]["lateral_play_um"] == pytest.approx(50.0)
    assert rows[1]["per_od"]["nom"]["lateral_play_um"] == 0.0


def test_hertz_against_the_closed_form_and_force_balance():
    r = 181.5e-6
    f = 20.0
    b, p0 = cs.hertz_half_width(f, r)
    e_star = 1.0 / ((1 - cs.NU_AF**2) / cs.E_AF + (1 - cs.NU_CU**2) / cs.E_CU)
    assert b == pytest.approx(math.sqrt(4 * f * r / (math.pi * e_star)), rel=1e-12)
    assert (math.pi / 2) * b * p0 == pytest.approx(f, rel=1e-12)                                  # elliptical pressure distribution integrates to F'
    assert 1e-6 < b < 4e-6                                                                         # about 2 um at 20 N/m


def test_conformity_wavelength_satisfies_its_defining_equation():
    lam, ei = cs.conductance and cs.conformity_wavelength_m(20.0)
    assert 20.0 == pytest.approx(ei * (2 * math.pi / lam) ** 4 * 5e-6, rel=1e-9)
    assert cs.conformity_wavelength_m(cs.weight_per_length(P))[0] > 0.1                          # gravity alone bridges waves shorter than ~0.11 m


def test_weight_per_length_hand_calculation():
    geo = ft.geometry(P)
    w = 9.80665 * (2200 * math.pi * (geo["r_si"] ** 2 - geo["r_i"] ** 2) + 2150 * math.pi * (geo["r_f"] ** 2 - geo["r_si"] ** 2) + 998 * math.pi * geo["r_i"] ** 2)
    assert cs.weight_per_length(P) == pytest.approx(w, rel=1e-12) and 1e-3 < w < 4e-3


# ---------------------------------------------------------------- cover clearance
def test_cover_clearance_nominals_and_stack():
    assert cc.nominal_um(P, 0.0)[0] == pytest.approx(5.0, abs=1e-6)                 # the visual-review 5 um
    assert cc.nominal_um(P)[0] == pytest.approx(60.0, abs=1e-6)                     # adopted
    s = cc.stack(P, 0.0, cover_gap_mm=0.0)
    assert s["worst_min_um"] == pytest.approx(5.0 - sum(e[1] for e in cc.STACK))
    assert s["worst_max_um"] == pytest.approx(5.0 + sum(e[2] for e in cc.STACK))
    assert s["interference_possible"] and s["worst_min_um"] < s["stat_min_um"] < s["nominal_um"] < s["stat_max_um"] < s["worst_max_um"]
    assert not cc.stack(P, 0.0)["interference_possible"]
    assert cc.stack(P, 309.0)["worst_min_um"] < -250                                  # an end-reacted TEC load path destroys the clearance


def test_required_nominal_keeps_the_minimum():
    need = cc.nominal_for_minimum(10.0, P)
    s = cc.stack(P, 0.0, cover_gap_mm=need * 1e-3 - 0.005)                           # clearance = r_max - r_nom (5 um) + gap
    assert s["nominal_um"] == pytest.approx(need, abs=1e-6) and s["worst_min_um"] == pytest.approx(10.0, abs=1e-6)


# ---------------------------------------------------------------- TEC mounting
def test_module_layout_fits_three_not_four():
    assert tm.layout(3, 60.0)["fits_rail"] and not tm.layout(4, 60.0)["fits_rail"]
    assert tm.layout(3)["span_mm"] == pytest.approx(15 + 2 * 15.6)


def test_rail_bow_matches_the_full_span_beam_formula_and_bridge_is_negligible():
    pitch = (60.0 - 15.0) / 2                                                         # span = 60 mm = the supported length
    f = 225.0
    got = tm.rail_bow_um(3, f, 60.0, 12.0, 4.0, pitch_mm=pitch, support="ends")
    i = 12e-3 * (4e-3) ** 3 / 12
    expect = 5 * (3 * f / 0.06) * 0.06**4 / (384 * 117e9 * i) * 1e6
    assert got == pytest.approx(expect, rel=1e-9)
    assert tm.rail_bow_um(3, f, support="bridge") < 0.1
    assert tm.rail_bow_um(3, f, support="ends") > 250                                  # baseline layout: hundreds of um


def test_preload_force_comes_from_the_datasheet_compression():
    pre = tm.preload("CP50141", 12.0)
    assert pre["F_hot_N"] == pytest.approx(tcv.compression_force_n("CP50141")) == pytest.approx(225.0)
    assert pre["F_cold_footprint_N"] == pytest.approx(180.0)


def test_frame_cannot_carry_the_preload():
    assert tm.bridge_deflection_um(675.0, 1.4) > 10_000                                # mm of deflection
    t = tm.bridge_thickness_for_mm(675.0, 10.0)
    assert tm.bridge_deflection_um(675.0, t) == pytest.approx(10.0, rel=1e-6)


def test_screw_thermal_bridge_ordering_and_channel_energy_balance():
    assert tm.screw_heat_leak_w("stainless", 15, 10) > tm.screw_heat_leak_w("titanium", 15, 10) > tm.screw_heat_leak_w("peek", 15, 10)
    c = tm.coldplate_channel(2.5, 2.0, 140.0, 1.0)
    assert c["flow_ml_min"] * 1e-6 / 60 * 998 * 4180 * 1.0 == pytest.approx(2.5, rel=1e-9)
    assert c["Re"] < 2000                                                              # laminar, as assumed for fRe and Nu


# ---------------------------------------------------------------- pressure scenarios
def test_pressure_rates_and_energies():
    assert pi.liquid_overpressure_rate_bar_s(20, 1.0) == pytest.approx((20e-9 / 60) / (4.6e-10 * 1e-6) / 1e5)
    assert pi.liquid_overpressure_rate_bar_s(20, 10.0) == pytest.approx(pi.liquid_overpressure_rate_bar_s(20, 1.0) / 10)
    assert pi.stored_gas_energy_j(60, 10) == pytest.approx(60e5 * 10e-6 * math.log(60e5 / 101325.0))
    assert pi.OPTIONS[1][2] == pytest.approx(5000 * 0.0689476) and pi.OPTIONS[5][2] > pi.OPTIONS[1][2]      # the pump range exceeds the union rating


def test_hydrate_methane_content_and_trapped_pressure_scaling():
    per_m3 = pi.hydrate_methane_mol(1000.0, bore_um=100.0) / (math.pi * (50e-6) ** 2 * 1.0)        # mol per m3 of hydrate
    assert 7000 < per_m3 < 8300                                                       # ~7.6 kmol CH4 per m3 (about 170 m3 STP per m3 hydrate)
    assert pi.trapped_dissociation_bar(20, 5) == pytest.approx(2 * pi.trapped_dissociation_bar(10, 5))
    assert pi.trapped_dissociation_bar(10, 5) == pytest.approx(10 * pi.trapped_dissociation_bar(10, 50))
    assert pi.trapped_dissociation_bar(200, 0.5) > pi.OPTIONS[1][2]                    # a long plug in a sub-microlitre trap can exceed the 345 bar union rating
    assert 60 + pi.trapped_dissociation_bar(200, 2) > 200.0                            # and 145 bar on top of 60 bar exceeds the 200 bar BPR rating


def test_enclosure_volume_and_overpressure():
    v = pi.enclosure_volume_ml(P)
    assert 100 < v < 200
    assert pi.enclosure_overpressure_bar(60, 68, v) > 20                                # a pump cylinder of methane into the sealed box


# ---------------------------------------------------------------- generated outputs
def test_interface_review_document_reports_the_computed_numbers():
    doc = (ROOT / "docs" / "rev_a_interface_review.md").read_text(encoding="utf-8")
    bow = tm.rail_bow_um(3, 225.0, P.rail_length, P.rail_width, P.rail_thickness, support="ends")
    assert f"{bow:.0f} um" in doc
    assert f"{cc.stack(P, 0.0, cover_gap_mm=0.0)['worst_min_um']:.0f}" in doc
    assert "Not a fabrication release" in doc and "Remaining fabrication blockers" in doc
