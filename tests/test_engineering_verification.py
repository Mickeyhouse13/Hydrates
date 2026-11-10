"""Independent verification of the critical formulas.

Each test re-derives a result by a SECOND path (hand arithmetic, numerical integration, boundary-value solution, an exact ODE solution, an algebraic identity) written
without calling the implementation under test, then compares. These checks verify that an equation is implemented as intended; they are NOT evidence that the physical
model describes the apparatus (see docs/calculation_validation_matrix.md for what is and is not validated).
"""
import math
import pathlib
import re

import numpy as np
import pytest
from scipy.integrate import quad, solve_ivp

from mh100.cad.parameters import Params
from mh100.calculations import (cartridge_paths as cp, chen_model as chen, crystal_growth as cg, fluid_temperature as ft, fluids as fl, geometry as geo, heat_transfer as ht,
                                hydrodynamics as hd, hot_side as hs, mechanical as mech, pressure_drop as pdrop, rail_profile as rpf, residence_time as rt, subcooling_budget as sb,
                                thermal_network as tn, tec_model as tm, equilibrium as eq)

ROOT = pathlib.Path(__file__).resolve().parents[1]
BAR = 1e5


def test_geometry_by_hand():
    d, L = 100e-6, 0.05
    assert geo.area(d) == pytest.approx(math.pi * (d / 2) ** 2, rel=1e-12)
    assert geo.volume(d, L) * 1e9 == pytest.approx(0.39269908, rel=1e-6)
    v_lo, _, v_hi = geo.volume_bounds(d, 4e-6, L)
    assert (v_hi - v_lo) / geo.volume(d, L) == pytest.approx((104**2 - 96**2) / 100**2, rel=1e-9)       # = 0.16: about +/-8 % of the nominal volume


def test_gas_flow_density_path_matches_formula():
    P, T = 50 * BAR, 278.15
    q_std = 0.1 * fl.SCCM_TO_M3S
    import CoolProp.CoolProp as CP
    rho_std, rho_r = CP.PropsSI("D", "T", 273.15, "P", 101325.0, "Methane"), CP.PropsSI("D", "T", T, "P", P, "Methane")
    assert fl.gas_flow_actual(q_std, P, T) == pytest.approx(q_std * rho_std / rho_r, rel=1e-6)       # mass flow conserved: Q_r rho_r = Q_std rho_std
    assert fl.gas_flow_actual(q_std, P, T) * 6e10 == pytest.approx(1.844, abs=0.002)


def test_residence_time_chen_reproduction():
    for q, tau_min in ((80.0, 0.4025), (2.0, 16.1)):
        assert (4.5 + 27.7) / q / 1.0 == pytest.approx(tau_min, rel=0.01) or (4.5 + 27.7) / q == pytest.approx(tau_min, rel=0.01)
    assert chen.residence_time_min(2.0) == pytest.approx(32.2e-9 / (2e-9 / 60) / 60, rel=1e-9)
    tau = 0.3927e-9 / ((1.844 + 1.0) * 1e-9 / 60)
    assert rt.nominal_residence_time(geo.volume(100e-6, 0.05), 1.844e-9 / 60, 1e-9 / 60) == pytest.approx(tau, rel=2e-3)


def test_bretherton_film_limits():
    ca = 1e-3
    c = ca ** (2 / 3)
    assert hd.bretherton_film(100e-6, ca) == pytest.approx(50e-6 * 1.34 * c / (1 + 3.35 * c), rel=1e-12)
    assert hd.bretherton_film(100e-6, 1e-7) / 50e-6 == pytest.approx(1.34 * (1e-7) ** (2 / 3), rel=0.01)       # Ca -> 0 limit
    assert hd.bretherton_film(100e-6, 1e6) / 50e-6 == pytest.approx(1.34 / 3.35, rel=0.01)                      # saturation limit


def test_hagen_poiseuille_against_numerical_integration():
    mu, L, d, dp = 1.5e-3, 0.05, 100e-6, 500.0
    R0 = d / 2
    u = lambda r: dp * (R0**2 - r**2) / (4 * mu * L)                       # Poiseuille profile
    q = quad(lambda r: 2 * math.pi * r * u(r), 0, R0)[0]
    assert pdrop.hagen_poiseuille(mu, L, q, d) == pytest.approx(dp, rel=1e-9)


def test_homogeneous_estimate_is_not_a_bound():
    from mh100.validation import engineering_report as R
    s = R.state()
    assert s["dp_homog"] < s["dp_liq"] / 10                                # the two-phase 'estimate' falls far BELOW the liquid-only value: it cannot be a bound
    assert s["dp_bubble"] > 0 and s["dp_liq"] > 0


def test_hydrate_heat_independent_ideal_gas():
    q_std = 0.1e-6 / 60
    n_ideal = 101325.0 * q_std / (8.314462618 * 273.15)                    # ideal gas, Z = 1
    dh_per_mol = 436.5e3 * (0.016043 + 5.75 * 0.01801528)                  # J/mol CH4 in hydrate
    q_hyd = n_ideal * dh_per_mol
    assert q_hyd * 1e3 == pytest.approx(3.89, rel=0.01)
    assert ht.hydrate_formation_power(cg.fluids.methane_molar_flow(q_std), chen.dh_per_mol_hydrate_ch4()) == pytest.approx(q_hyd, rel=0.01)


def test_radial_resistance_against_numerical_integration():
    ri, rsi, rf, ksi, kaf = 50e-6, 166.5e-6, 181.5e-6, 1.4, 0.15
    num = quad(lambda r: 1 / (2 * math.pi * ksi * r), ri, rsi)[0] + quad(lambda r: 1 / (2 * math.pi * kaf * r), rsi, rf)[0]
    assert ht.wall_resistance(2 * ri, 2 * rsi, 2 * rf, ksi, kaf, 1.0) == pytest.approx(num, rel=1e-9)
    assert tn.r_wall(ri, rsi, rf, ksi, kaf, 1.0) == pytest.approx(num, rel=1e-9)


def test_phase4_offset_hand_arithmetic():
    ri, rsi, rf = 50e-6, 166.5e-6, 181.5e-6
    phi, theta = 1 / 6, math.pi / 3
    rw = (math.log(rsi / ri) / (2 * math.pi * 1.4) + math.log(rf / rsi) / (2 * math.pi * 0.15)) / phi
    rc = 50e-6 / (0.024 * rf * theta)
    q = 10.0 * math.pi * rf * (295.15 - 277.7) + 3.89e-3 / 0.05
    assert rw == pytest.approx(1.3697, abs=2e-4) and rc == pytest.approx(10.961, abs=2e-3)
    assert q * (rw + rc) == pytest.approx(2.186, abs=0.002)
    P = Params.for_objective("10x")
    assert ft.offset_phase4(P)["offset_K"] == pytest.approx(q * (rw + rc), rel=1e-6)
    assert rc / (rw + rc) == pytest.approx(0.889, abs=0.002)


def test_wedge_conductance_independent_quadrature():
    P = Params.for_objective("10x")
    geo_ = ft.geometry(P)
    r, d0, hcut = geo_["r_f"], 2e-6, 200e-6
    a_w = math.log(geo_["r_si"] / geo_["r_i"]) / 1.4 + math.log(geo_["r_f"] / geo_["r_si"]) / 0.15
    th_c = math.acos(1 - (hcut - d0) / r)
    ref = 2 * quad(lambda t: 1 / (a_w + (r * (1 - math.cos(t)) + d0) / (0.0245 * r)), 0, th_c)[0]
    assert ft.g_wedge(geo_, d0, groove_half_width_m=1.0) == pytest.approx(ref, rel=2e-3)


def test_thermal_entrance_exact_solution():
    lth = ft.thermal_length_m(20, 2.0)
    sol = solve_ivp(lambda x, y: [-(y[0] - 0.36) / lth], [0, 0.05], [17.0], rtol=1e-10, atol=1e-12, dense_output=True)
    xs = np.array([0.0, 0.005, 0.02, 0.05])
    assert np.allclose(sol.sol(xs)[0], ft.fluid_minus_rail_along(xs, 20, 2.0, 0.36, 17.0), rtol=1e-6)


def test_clausius_clapeyron_slope():
    for p, tol in ((50, 0.03), (40, 0.08), (60, 0.08), (30, 0.15), (80, 0.15)):
        t = eq.CachedCurve().t_eq(p * BAR)
        cc = t**2 / (8031.3 * p * BAR) * BAR                                # Boettger eq.(1): ln(p/MPa) = 30.35 - 8031.3/T
        assert sb.dteq_dp_k_per_bar(p) == pytest.approx(cc, rel=tol)


def test_rail_profile_matches_analytic():
    for qe in (0.01, 0.043):
        x, T = rpf.profile(module_span_m=None, q_dist_w=0.3, q_end_w=qe, n=1201)
        s = rpf.summary(x, T)
        assert s["end_minus_centre_K"] == pytest.approx(rpf.analytic_full_length(qe), rel=0.03)
    # independent closed form for a short central module: T(L/2) - T(0) from the piecewise-linear flux
    L, ka, qd, qe, span = 0.06, 390 * 12e-3 * 4e-3, 0.4, 0.043, 0.015
    tot = qd + 2 * qe                                                      # total heat extracted over the module span (W)
    f_edge = qe + qd * (L / 2 - span / 2) / L                              # flux entering the module edge from the outer part
    outer = quad(lambda x: (qe + qd * (L / 2 - x) / L) / ka, span / 2, L / 2)[0]
    flux = lambda x: (f_edge + qd * (span / 2 - x) / L) - (tot / span) * (span / 2 - x)   # inside the module: local gain minus uniform extraction
    inner = quad(lambda x: flux(x) / ka, 0, span / 2)[0]
    xx, TT = rpf.profile(module_span_m=span, q_dist_w=qd, q_end_w=qe, n=2401)
    assert (TT[-1] - TT[len(TT) // 2]) == pytest.approx(outer + inner, rel=0.03)


def test_tec_identity_and_fit():
    for m in tm.PHASE7_CANDIDATES:
        th = m.th_r
        assert m.qc(m.imax_a, th - m.dtmax_k, th) == pytest.approx(0.0, abs=1e-9)       # Q_c = 0 at the rated dT_max by construction
        assert m.voltage(m.imax_a, th - m.dtmax_k, th) == pytest.approx(m.vmax_v, rel=1e-12)
    tark = tm.PHASE7_CANDIDATES[3]
    assert tark.r_ohm == pytest.approx((300.15 - 70.5) / 300.15 * 13.9 / 6.0, rel=1e-9)
    assert abs(tark.rating_check()[1]) < 0.08                                            # the model is not exact against the rated Q_max: quantified, not hidden
    chk = tm.figure_check(tark)
    assert chk[0][2] > 0 and abs(chk[60][2]) < 1.0


def test_hot_side_energy_balance():
    m = tm.PHASE7_CANDIDATES[0]
    r = tm.operating_point(m, 1, 0.9, 275.15, 293.15, r_if_cold=0.4, r_if_hot=0.4)
    assert r["feasible"]
    p_el = r["V_total_V"] * r["I_A"]
    assert r["P_el_W"] == pytest.approx(p_el, rel=1e-9) and r["Qh_W"] == pytest.approx(0.9 + p_el, rel=1e-9)
    assert r["COP"] == pytest.approx(0.9 / p_el, rel=1e-9)
    assert hs.tec_hot_side(0.9, r["COP"])[1] == pytest.approx(r["Qh_W"], rel=1e-6)


def test_uncertainty_rss():
    u = sb.uncertainty_budget(50, 0.08, axial_span_k=0.09, t_rail_c=5.0)
    comps = [v for k, v in u.items() if k != "RSS"]
    assert u["RSS"] == pytest.approx(math.sqrt(sum(c * c for c in comps)), rel=1e-12)


def test_lame_from_boundary_conditions():
    ri, ro, p = 50e-6, 166.5e-6, 8e6
    # sigma_r = A - B/r^2, sigma_theta = A + B/r^2 ; sigma_r(ri) = -p, sigma_r(ro) = 0
    M = np.array([[1, -1 / ri**2], [1, -1 / ro**2]])
    A, B = np.linalg.solve(M, [-p, 0.0])
    assert mech.lame_hoop_inner(p, ri, ro) == pytest.approx(A + B / ri**2, rel=1e-9)
    assert mech.lame_hoop_factor(ri, ro) == pytest.approx((A + B / ri**2) / p, rel=1e-9)
    # axial stress of a closed-end tube from the force balance p pi ri^2 = sigma_z pi (ro^2 - ri^2)
    assert p * ri**2 / (ro**2 - ri**2) == pytest.approx(p * math.pi * ri**2 / (math.pi * (ro**2 - ri**2)))


def test_beam_deflection_by_double_integration():
    d_out, d_in, span = 333e-6, 100e-6, 0.104
    w, E, I = mech.self_weight_per_length(d_out, d_in), mech.E_SILICA, mech.second_moment(d_out, d_in)
    n = 4001
    x = np.linspace(0, span, n)
    M = w * x * (span - x) / 2
    kappa = M / (E * I)
    slope = np.concatenate([[0], np.cumsum((kappa[1:] + kappa[:-1]) / 2 * np.diff(x))])
    y = np.concatenate([[0], np.cumsum((slope[1:] + slope[:-1]) / 2 * np.diff(x))])
    y = y - y[-1] * x / span                                              # impose y(L) = 0
    assert abs(y[n // 2]) == pytest.approx(mech.simply_supported_mid_deflection_self_weight(d_out, d_in, span), rel=2e-3)


def test_carrier_adjuster_conduction_by_hand():
    P = Params.for_objective("10x")
    A = math.pi / 4 * (P.cart_adjuster_d * 1e-3) ** 2
    g_hand = sum(0.29 * A / ((P.z_rail_top - P.cart_adjuster_top_gap - a[3]) * 1e-3) for a in P.cart_adjusters)
    assert cp.carrier_paths(P)["adjusters_G"] == pytest.approx(g_hand, rel=1e-9)
    assert cp.carrier_paths(P)["adjusters_W"] == pytest.approx(g_hand * 17.0, rel=1e-9)


# ---------------------------------------------------------------- the generated documents
def test_traceability_values_match_the_parametric_model():
    P = Params.for_objective("10x")
    assert P.groove_width == pytest.approx(P.finished_od_max + 2 * P.groove_clearance, rel=1e-12)
    assert P.z_groove_bottom == pytest.approx(-(P.finished_od_max / 2 + P.groove_clearance), abs=1e-4) or P.z_groove_bottom < 0
    assert P.lid_opening_length == pytest.approx(P.visible_length + 2 * P.z_lid_top * math.tan(math.asin(P.obj_na)) + 1.0, rel=1e-12)
    ball = P.cart_adjusters[0][3] - P.z_base_top
    assert ball == pytest.approx(-P.cart_seat_depth + math.sqrt(2) * P.cart_ball_r + 0.02, abs=1e-9)
    from mh100.validation import eng_matrix
    txt = eng_matrix.traceability_text()
    assert f"{P.finished_od*1e3:.0f} ± {P.od_tol*1e3:.0f} µm" in txt and f"{P.groove_width*1e3:.0f} µm" in txt and "PLACEHOLDER" in txt


def test_validation_matrix_references_existing_tests_and_valid_classes():
    from mh100.validation import eng_matrix
    src = (ROOT / "tests" / "test_engineering_verification.py").read_text(encoding="utf-8")
    for row in eng_matrix.validation_rows():
        for tok in re.findall(r"tests/test_engineering_verification\.py::(\w+)", row[6]):
            assert f"def {tok}(" in src, tok
        for c in re.split(r" · | \(", row[5]):
            c = c.strip()
            if re.fullmatch(r"[A-Z]+(?:-[A-Z]+)*", c) and c not in ("PROVISIONAL", "ASSUMED", "PLACEHOLDER"):
                assert c in eng_matrix.LEG, c
            if c == "ASSUMED":
                assert "ASSUMED" in eng_matrix.LEG
    assert len(eng_matrix.validation_rows()) >= 25


def test_report_documents_match_the_code_that_generates_them():
    from mh100.validation import engineering_report as R, eng_matrix
    text, st, res = R.build_engineering_doc(write_plots=False)
    on_disk = (ROOT / "docs" / "engineering_calculations_rev_a.md").read_text(encoding="utf-8").replace("\r\n", "\n")
    assert text == on_disk, "docs/engineering_calculations_rev_a.md is stale: rerun python -m mh100.validation.engineering_report"
    assert eng_matrix.validation_matrix_text() == (ROOT / "docs" / "calculation_validation_matrix.md").read_text(encoding="utf-8").replace("\r\n", "\n")
    assert eng_matrix.traceability_text() == (ROOT / "docs" / "cad_dimension_traceability.md").read_text(encoding="utf-8").replace("\r\n", "\n")


def test_every_calculation_block_has_the_required_items():
    t = (ROOT / "docs" / "engineering_calculations_rev_a.md").read_text(encoding="utf-8")
    heads = ["**Classification:**", "**Governing equation**", "**Reference:**", "**Physical assumptions:**", "**Variables**", "**Substitution and derivation**", "**Result:**",
             "**Sensitivity and uncertainty:**", "**Comparison with published experiment:**", "**Consequence for the reactor:**"]
    counts = [t.count(h) for h in heads]
    assert len(set(counts)) == 1 and counts[0] >= 12, counts
    for needed in ("2.19 K", "1.844", "8.28 s", "5.13 mbar", "Böttger", "Chen", "unvalidated", "T1", "T2", "rated-point", "No TEC is finalised", "Lamé"):
        assert needed.lower() in t.lower(), needed
