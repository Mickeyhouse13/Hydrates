"""Physics-driven design study: each equation is checked against an independent formula; the generated documents must report the computed numbers."""
import math
import pathlib

import numpy as np
import pytest

from mh100.design import axial_thermal as at, pressure_boundary as pb, study as S

ROOT = pathlib.Path(__file__).resolve().parents[1]
DOCS = ROOT / "docs" / "physics_design"


# ---------------------------------------------------------------- hydrodynamics scaling
def test_velocity_is_independent_of_diameter_at_fixed_residence_time():
    u = [S.hydro(S.Candidate(d, 27.0), 60.0)["u_mm_s"] for d in (50.0, 100.0, 300.0)]
    assert u[0] == pytest.approx(u[1]) == pytest.approx(u[2]) == pytest.approx(27.0 / 60.0, rel=1e-9)         # u = L / tau
    ca = [S.hydro(S.Candidate(d, 27.0), 60.0)["Ca"] for d in (50.0, 300.0)]
    assert ca[0] == pytest.approx(ca[1])
    f = [S.hydro(S.Candidate(d, 27.0), 60.0)["film_over_d"] for d in (50.0, 300.0)]
    assert f[0] == pytest.approx(f[1], rel=1e-6)                                                             # delta/d depends on Ca only


def test_flow_state_against_hand_formulas():
    c = S.Candidate(100.0, 50.0)
    h = S.hydro(c, 60.0, sigma=0.0675)
    v = math.pi * (50e-6) ** 2 * 0.05
    assert h["Q_tot_ul_min"] == pytest.approx(v / 60.0 * 6e10)
    assert h["Q_g_ul_min"] == pytest.approx(h["Q_l_ul_min"])
    fp = S.fluid_props()
    assert h["Ca"] == pytest.approx(fp["mu_l"] * 0.05 / 60.0 / 0.0675)
    ca = h["Ca"]
    delta = 50e-6 * 1.34 * ca ** (2 / 3) / (1 + 3.35 * ca ** (2 / 3))                                         # Aussillous-Quere
    assert h["film_um"] == pytest.approx(delta * 1e6, rel=1e-9)
    assert h["slip_fraction"] == pytest.approx(1 / (1 - 2 * delta / 100e-6) ** 2 - 1, rel=1e-9)
    lam = h["L_bubble_um"] + h["L_slug_um"]
    assert h["bubble_freq_Hz"] == pytest.approx(0.05 / 60.0 / (lam * 1e-6))
    # Bretherton 1961: 3.58 (3Ca)^(2/3) sigma / r per bubble (= 7.16 sigma / D); corrected 2026-11-15 from 7.16 sigma / r
    assert h["dP_bubbles_mbar"] == pytest.approx(h["N_bubbles"] * 3.58 * (3 * ca) ** (2 / 3) * 0.0675 / 50e-6 / 100.0)


def test_plug_bound_scales_with_residence_time_not_diameter():
    a = S.hydro(S.Candidate(100.0, 27.0), 60.0)["plug_bound_s"]
    b = S.hydro(S.Candidate(300.0, 27.0), 60.0)["plug_bound_s"]
    c = S.hydro(S.Candidate(100.0, 27.0), 120.0)["plug_bound_s"]
    assert a == pytest.approx(b, rel=1e-6) and c == pytest.approx(2 * a, rel=1e-6)


def test_hoop_stress_lame():
    c = S.Candidate(100.0)
    ro, ri = 166.5e-6, 50e-6
    assert S.hoop_stress_mpa(c, 100.0) == pytest.approx(10e6 * (ro**2 + ri**2) / (ro**2 - ri**2) / 1e6)
    assert S.hoop_stress_mpa(S.Candidate(300.0)) > 5 * S.hoop_stress_mpa(c)


# ---------------------------------------------------------------- constraints
def test_rev_a_baseline_fails_the_coverage_constraint_and_short_cooled_length_passes():
    base = S.evaluate(S.Candidate(100.0, 50.0, "A", "10x"))
    assert base["unobserved_mm"] == pytest.approx(23.0)
    assert any("not fully observed" in x for x in S.hard_constraints(base))
    ok = S.evaluate(S.Candidate(100.0, 27.0, "A", "10x"))
    assert not S.hard_constraints(ok)
    assert S.hard_constraints(S.evaluate(S.Candidate(100.0, 50.0, "A", "10x", 57.0))) == []                  # extended opening is the alternative


def test_flow_window_formula_and_pump_minimum():
    c = S.Candidate(100.0, 27.0)
    w = S.flow_window(c, 0.05)
    v = S.volume_m3(c)
    assert w["Q_hi"] == pytest.approx(min(v / S.TAU_LO_S * 6e10, w["Q_thermal_ul_min"]))
    assert w["Q_lo"] == pytest.approx(max(v / S.TAU_HI_S * 6e10, 0.05))
    assert S.flow_window(c, 1.0)["decades"] == 0.0                                                            # pump minimum above the reachable flow


def test_pareto_returns_only_non_dominated_points():
    rows = [S.evaluate(S.Candidate(d, 27.0, s)) for d in (100.0, 200.0) for s in ("A", "C")]
    idx = S.pareto(rows)
    vec = [S.vector(r) for r in rows]
    for i in idx:
        assert not any(np.all(vec[j] <= vec[i]) and np.any(vec[j] < vec[i]) for j in range(len(rows)) if j != i)
    assert idx


def test_robustness_fractions_are_probabilities():
    rows = [S.evaluate(S.Candidate(d, 27.0, "A")) for d in (100.0, 150.0, 200.0)]
    rb = S.robustness([rows, rows], n_weights=40)
    assert all(0 <= v[0] <= v[1] <= 1.0 + 1e-9 for v in rb.values())
    assert sum(v[0] for v in rb.values()) == pytest.approx(1.0, abs=1e-9)


# ---------------------------------------------------------------- thermal
def test_axial_profile_relaxes_to_the_steady_offset_with_the_entrance_length():
    p = S.params_for(S.BASELINE)
    q_ext, q_h = 0.04, 0.0778
    x, t, info = at.fluid_profile(p, 5.0, 295.15, 278.15, q_ext, q_h, length_mm=400.0, n=4000)
    assert t[-1] - 278.15 == pytest.approx(info["offset_far_K"], rel=1e-3)
    mdotcp = at.RHO_W * at.CP_W * 5.0 / 6e10
    assert info["L_th_mm"] == pytest.approx(mdotcp * info["R_total"] * 1e3)
    ex0 = t[0] - 278.15 - info["offset_far_K"]
    at_lth = float(np.interp(info["L_th_mm"] * 1e-3, x, t)) - 278.15 - info["offset_far_K"]
    assert at_lth == pytest.approx(ex0 * math.exp(-1), rel=0.01)              # e-folding over one entrance length


def test_entrance_length_formula_and_fin_length():
    p = S.params_for(S.BASELINE)
    lth = at.fluid_profile(p, 20.0, 295.15, 278.15, 0.04)[2]["L_th_mm"]
    assert at.entrance_length_to_tolerance_mm(p, 20.0, 17.0, 0.05, offset_k=0.0) == pytest.approx(lth * math.log(17.0 / 0.05))
    assert at.fin_length_mm(p, at.r_total(p)) < 1.0                                                          # axial conduction negligible


def test_gain_models_ordering_and_applicability():
    p = S.params_for(S.BASELINE)
    g = at.gain_models(p)
    assert g["c_stack_cover_gap"]["q"] < g["c_stack_cover_touching"]["q"] < g["a_exposed_halfcylinder_h10"]["q"] < g["b_free_cylinder_churchill_chu"]["q"]
    assert {k for k, v in g.items() if v["exists_in_cooled_section"]} == {"c_stack_cover_touching", "c_stack_cover_gap"}


def test_ice_melting_point_matches_the_iapws_depression():
    assert at.ice_melting_point_c(1.01325) == pytest.approx(0.0, abs=0.01)
    assert at.ice_melting_point_c(50.0) == pytest.approx(-0.365, abs=0.01)                                    # about -0.0073 K/bar


def test_hydrate_heat_matches_the_phase7_upper_bound():
    # 0.1 sccm CH4 -> 7.4e-8 mol/s ... 3.89 mW over 50 mm in the Phase 7 bound
    n = 0.1e-6 / 60.0 / 0.0224 * 1e6                                                                           # umol/s
    assert at.hydrate_heat_w_per_m(n, 1.0, 0.05) * 0.05 == pytest.approx(3.9e-3, rel=0.02)


# ---------------------------------------------------------------- pressure
def test_locked_liquid_expansion_pressure_grows_with_temperature_and_matches_the_integral():
    a = pb.locked_liquid_dp_bar(278.15, 293.15)
    b = pb.locked_liquid_dp_bar(278.15, 298.15)
    assert 30 < a < b and b > 60
    assert pb.locked_liquid_dp_bar(278.15, 278.15 + 1e-6) == pytest.approx(0.63e-6 * 1.0, abs=1e-6)          # ~0.63 bar/K at 5 C


def test_requirements_list_is_a_blocker_list():
    assert all("BLOCKER" in r[2] for r in pb.QUALIFICATION_REQUIREMENTS)


# ---------------------------------------------------------------- generated documents
DOC_NAMES = ["00_index.md", "01_requirements_matrix.md", "02_governing_equations_boundary_conditions.md", "03_geometry_optimization_sensitivity.md", "04_multiphysics_interaction_uncertainty.md",
             "05_capillary_contact_support_cover_modular_cartridge.md", "06_two_phase_mixing_operating_modes.md", "07_thermal_tec_configuration.md", "08_pressure_boundary_blockage_safety.md",
             "09_component_supplier_register.md", "10_cad_design_change_specification.md"]


def test_all_ten_documents_exist_and_are_consistent_with_the_code():
    for n in DOC_NAMES:
        assert (DOCS / n).stat().st_size > 1500, n
    d3 = (DOCS / "03_geometry_optimization_sensitivity.md").read_text(encoding="utf-8")
    h = S.hydro(S.Candidate(100.0, 27.0), 60.0)
    assert f"{h['dP_total_mbar']:.1f}" in d3 and f"{h['u_mm_s']:.3f}" in d3
    base = S.evaluate(S.Candidate(100.0, 50.0, "A", "10x"))
    assert "cooled length not fully observed" in d3 and f"{base['unobserved_mm']:.0f}" in d3
    d7 = (DOCS / "07_thermal_tec_configuration.md").read_text(encoding="utf-8")
    assert f"{at.ice_melting_point_c(50.0):.2f} C" in d7 and "NOT prove" in d7
    d10 = (DOCS / "10_cad_design_change_specification.md").read_text(encoding="utf-8")
    assert "No CAD dimension is changed" in d10


def test_documents_keep_evidence_classes_and_do_not_claim_safety():
    for n in DOC_NAMES:
        assert "Evidence classes" in (DOCS / n).read_text(encoding="utf-8"), n
    d8 = (DOCS / "08_pressure_boundary_blockage_safety.md").read_text(encoding="utf-8")
    assert "not a safety approval" in d8 and "not represented as safe" in d8
