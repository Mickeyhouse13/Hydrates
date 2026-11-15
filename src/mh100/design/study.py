"""Geometry study: diameter- and length-dependent physics, hard constraints, Pareto comparison and assumption-robustness of candidate MH-100 architectures.

Evidence classes used in every output:  SOURCED (manufacturer / published value in the repo), MODELLED (analytical or numerical result from the stated equations),
ASSUMED (a placeholder that must be measured or confirmed).  Nothing here is a measurement of this apparatus.

Operating basis. For a candidate (ID d, cooled length L, support A/B/C, objective) the cooled-section volume is V = pi d^2 L / 4. The experiment needs the CAPILLARY residence time
tau = V / Q_tot to span the published window (Chen et al. 2017: 0.4-16.1 min => 24-966 s) at pump-feasible flows (Q_tot >= Q_min, ASSUMED requirement, pump capability UNVERIFIED).
The mean velocity is u = L / tau (independent of d) so Ca, We and the Bretherton film ratio delta/d depend on tau and L only; d enters through Re, dP ~ 1/d^2, area per volume ~ 1/d,
diffusion time ~ d^2, wall resistance, stress and the flow window.
"""
from __future__ import annotations

import dataclasses
import math
from dataclasses import dataclass

import numpy as np

from mh100.cad.parameters import Params
from mh100.calculations import capillary_support as cs, fluid_temperature as ft, fluids as fl, hydrodynamics as hd, pressure_drop as pdrop, rail_profile as rpf, tec_mounting as tmn

BAR = 1e5
R_GAS = 8.314462618
P_OP, T_OP = 50.0, 278.15                     # design case (MODELLED conditions; Rev A report): 50 bar, 5 C
from mh100.calculations import interfacial_tension as _ift
SIGMA_OP = _ift.sigma(P_OP * BAR, T_OP)       # SOURCED: fit to Yasuda, Mori & Ohmura 2016 (57 pts), 0.0667 N/m at 50 bar, 5 C
SIGMA_LO, SIGMA_HI = SIGMA_OP - 0.003, SIGMA_OP + 0.003   # bracket = ~u95 of a single point (2.5-3 mN/m); fit SE is 0.2 mN/m
D_CH4_WATER = 1.5e-9                          # m2/s dissolved-methane diffusivity (ASSUMED order of magnitude)
TAU_LO_S, TAU_HI_S = 0.4 * 60.0, 16.1 * 60.0  # SOURCED: Chen et al. 2017 residence-time range 0.4-16.1 min
Q_MIN_UL_MIN = 0.05                           # ASSUMED requirement on pump capability (UNVERIFIED for the installed ISCO pumps)
M_CH4, M_W, N_HYD, RHO_HYD = 0.016043, 0.01801528, 5.75, 913.0
MODULE_PITCH_MM = 15.6
Q_END_W = 0.043
BUDGET_W_AT_60MM = 0.562                      # Phase 6/7 cold-side budget at the 60 mm rail (MODELLED, T2)
COP = 1.2                                     # order of the extracted-curve results (docs/tec_selection_curves.md)
CAMERA_SENSOR_MM = 13.3                       # ASSUMED (1-inch class); camera UNIDENTIFIED
BETA = 0.5                                    # no-slip gas volume fraction chosen for the study


@dataclass(frozen=True)
class Candidate:
    id_um: float = 100.0
    l_cool_mm: float = 50.0
    support: str = "A"                        # A flat floor + compliant retention, B 90 deg V-groove, C round-bottom groove
    objective: str = "10x"
    window_mm: float = 27.0                   # maximum observable length through the lid opening (27 = Rev A 30 mm opening; 57 = extended opening, larger lid / cover glass: NOT designed)

    @property
    def key(self):
        return f"d{self.id_um:.0f}_L{self.l_cool_mm:.0f}_{self.support}_{self.objective}" + ("" if self.window_mm == 27.0 else f"_W{self.window_mm:.0f}")


BASELINE = Candidate(100.0, 50.0, "A", "10x")


def params_for(c: Candidate) -> Params:
    return dataclasses.replace(Params.for_objective(c.objective), capillary_id=c.id_um * 1e-3, cooled_length=c.l_cool_mm, window_length=min(c.window_mm + 3.0, c.l_cool_mm + 8.0))


ISO_LIMIT_K = 0.05                            # axial variation allowed across the observed length (criterion chosen in the TEC study: 5 % of a 1 K subcooling step)
_AX = {}


def _rail_m(c: Candidate, n=None):
    n = n_tec(c) if n is None else n
    return max(c.l_cool_mm + 10.0, 15 + (n - 1) * MODULE_PITCH_MM) * 1e-3


def _profile(c: Candidate):
    n = n_tec(c)
    key = (c.l_cool_mm, n)
    if key not in _AX:
        rail_m = _rail_m(c, n)
        scale = rail_m / 0.06
        _AX[key] = rpf.profile(rail_length_m=rail_m, module_span_m=(15 + (n - 1) * MODULE_PITCH_MM) * 1e-3, q_dist_w=max(BUDGET_W_AT_60MM * scale - 2 * Q_END_W, 0.05), q_end_w=Q_END_W)
    return _AX[key]


def span_over(c: Candidate, length_mm: float) -> float:
    x, T = _profile(c)
    return rpf.summary(x, T, visible_m=length_mm * 1e-3)["visible_span_K"]


def l_obs_mm(c: Candidate) -> float:
    """Observed length: the longest centred length <= min(cooled length, lid window) over which the rail axial variation stays <= ISO_LIMIT_K (1 mm steps)."""
    cap = min(c.l_cool_mm, c.window_mm - 0.0)
    ell = math.floor(cap)
    while ell > 1 and span_over(c, ell) > ISO_LIMIT_K:
        ell -= 1
    return float(ell)


def n_tec(c: Candidate) -> int:
    need = min(c.l_cool_mm, c.window_mm) + 12.0                         # extraction zone extends >= 6 mm beyond each end of the cooled / observed length
    return max(1, math.ceil((need - 15.0) / MODULE_PITCH_MM) + 1)


def volume_m3(c: Candidate) -> float:
    return math.pi * (c.id_um * 0.5e-6) ** 2 * c.l_cool_mm * 1e-3


# ------------------------------------------------------------------------------------------------------ hydrodynamics at a chosen residence time
def fluid_props(p_bar=P_OP, t_k=T_OP):
    p = p_bar * BAR
    return {"rho_l": fl.density(p, t_k, "Water"), "mu_l": fl.viscosity(p, t_k, "Water"), "rho_g": fl.density(p, t_k, "Methane"), "mu_g": fl.viscosity(p, t_k, "Methane"),
            "z": fl.z_factor(p, t_k), "p": p, "t": t_k}


def hydro(c: Candidate, tau_s=60.0, p_bar=P_OP, t_k=T_OP, sigma=None, beta=BETA):
    """Flow state at residence time tau (volumetric, no-slip) and gas volume fraction beta. Taylor-flow unit cell from the squeezing scaling L_b/d = 1 + alpha Qg/Ql,
    L_s/d = 1 + Ql/Qg with alpha = 1 (Garstecki et al., Lab Chip 6, 437 (2006), rectangular channels: NOT validated for a circular capillary or for this mixer)."""
    fp = fluid_props(p_bar, t_k)
    sigma = _ift.sigma(p_bar * BAR, t_k) if sigma is None else sigma
    d = c.id_um * 1e-6
    a = math.pi * d**2 / 4
    v = volume_m3(c)
    q_tot = v / tau_s
    qg, ql = beta * q_tot, (1 - beta) * q_tot
    u = q_tot / a
    ca = fp["mu_l"] * u / sigma
    film = hd.bretherton_film(d, ca)
    phi = (1 - 2 * film / d) ** 2                                       # bubble cross-section fraction (stagnant film)
    u_bubble = u / phi
    lb, ls = d * (1 + beta / (1 - beta)), d * (1 + (1 - beta) / beta)
    n_b = c.l_cool_mm * 1e-3 / (lb + ls)
    dp_slugs = pdrop.hagen_poiseuille(fp["mu_l"], c.l_cool_mm * 1e-3 * (1 - beta), q_tot, d)     # liquid-slug friction, liquid fraction of the length at the mean velocity
    dp_bubbles = n_b * hd.bretherton_bubble_dp(ca, sigma, d / 2)      # 3.58 (3Ca)^(2/3) sigma/r (Bretherton 1961; was 7.16 sigma/r, 2x high)
    n_dot = fp["p"] * qg / (fp["z"] * R_GAS * t_k)
    v_hyd = n_dot * (M_CH4 + N_HYD * M_W) / RHO_HYD                      # m3/s of hydrate if ALL methane converted
    return {"Q_tot_ul_min": q_tot * 6e10, "Q_g_ul_min": qg * 6e10, "Q_l_ul_min": ql * 6e10, "u_mm_s": u * 1e3, "Re_l": hd.reynolds(fp["rho_l"], (1 - beta) * u, d, fp["mu_l"]),
            "Ca": ca, "We": hd.weber(fp["rho_l"], u, d, sigma), "Bo": hd.bond(fp["rho_l"] - fp["rho_g"], d, sigma), "film_um": film * 1e6, "film_over_d": film / d,
            "slip_fraction": u_bubble / u - 1.0, "L_bubble_um": lb * 1e6, "L_slug_um": ls * 1e6, "bubble_freq_Hz": u / (lb + ls), "N_bubbles": n_b,
            "dP_slugs_mbar": dp_slugs / 100.0, "dP_bubbles_mbar": dp_bubbles / 100.0, "dP_total_mbar": (dp_slugs + dp_bubbles) / 100.0,
            "interfacial_area_per_volume_1_m": 4 * (1 - 2 * film / d) * beta / d, "diffusion_time_s": (d / 2) ** 2 / D_CH4_WATER, "n_ch4_umol_s": n_dot * 1e6,
            "plug_bound_s": v / v_hyd, "tau_s": tau_s, "rho_g": fp["rho_g"]}


def flow_window(c: Candidate, q_min_ul_min=Q_MIN_UL_MIN, thermal_fraction=0.25):
    """Flow range [Q_lo, Q_hi] (uL/min) that keeps tau within the published window, Q >= pump minimum and the thermal entrance length <= thermal_fraction x observed length."""
    v = volume_m3(c)
    q_lo = max(v / TAU_HI_S * 6e10, q_min_ul_min)
    r_tot = ft.r_water(ft.geometry(params_for(c))) + 1.0 / cs.conductance(params_for(c), "flat" if c.support == "A" else ("vee" if c.support == "B" else "round"), 2e-6)
    q_th = thermal_fraction * l_obs_mm(c) * 1e-3 / (ft.RHO_W * ft.CP_W * r_tot) * 6e10          # L_th = rho cp Q R' <= fraction x L_obs
    q_hi = min(v / TAU_LO_S * 6e10, q_th)
    return {"Q_lo": q_lo, "Q_hi": q_hi, "decades": math.log10(q_hi / q_lo) if q_hi > q_lo else 0.0, "Q_thermal_ul_min": q_th}


# ------------------------------------------------------------------------------------------------------ thermal: fluid-temperature uncertainty
def _strategy(c):
    return {"A": "flat", "B": "vee", "C": "round"}[c.support]


def offset_samples(c: Candidate, n=300, seed=11, q_amb_range=(0.05, 0.15)):
    """Monte Carlo of the fluid-minus-rail offset (K): delta0 lognormal (median 2 um, sigma_ln 0.8), k_AF U(0.10, 0.25), ambient gain U(q_amb_range) W/m (ASSUMED ranges)."""
    p = params_for(c)
    rng = np.random.default_rng(seed)
    d0 = np.exp(rng.normal(math.log(2e-6), 0.8, n))
    kaf = rng.uniform(0.10, 0.25, n)
    qa = rng.uniform(*q_amb_range, n)
    geo0 = ft.geometry(p)
    out = np.empty(n)
    strat = _strategy(c)
    half = p.groove_width / 2 * 1e-3
    for i in range(n):
        a_w = ft.a_wall(geo0, 1.4, kaf[i])
        if strat == "flat":
            g = ft.g_wedge(geo0, d0[i], half, wall_height_above_bottom_m=p.groove_depth * 1e-3, a_w=a_w)
        elif strat == "vee":
            g = 2.0 * ft.g_wedge(geo0, d0[i], 1e-3, wall_height_above_bottom_m=0.0, a_w=a_w)
        else:
            g = cs._g_round(geo0, d0[i], cs.radii_m(p)["max"] + 5e-6 - geo0["r_f"], a_w, depth_m=p.groove_depth * 1e-3)
        out[i] = (qa[i] + 3.89e-3 / 0.05) * (ft.r_water(geo0) + 1.0 / g)
    return out


def axial_span_k(c: Candidate):
    return span_over(c, l_obs_mm(c)), _rail_m(c) * 1e3


def sigma_t_fluid(c: Candidate, offs=None, t_rail_c=5.0):
    """1-sigma uncertainty of the TRUE fluid temperature [K] (offset MC, PT100 class A uniform, controller 0.10 K ASSUMED, axial non-uniformity uniform)."""
    offs = offset_samples(c) if offs is None else offs
    span, _ = axial_span_k(c)
    pt = (0.15 + 0.002 * abs(t_rail_c)) / math.sqrt(3)
    return math.sqrt(float(np.std(offs)) ** 2 + pt**2 + 0.10**2 + span**2 / 12.0), float(np.mean(offs))


# ------------------------------------------------------------------------------------------------------ mechanics
def hoop_stress_mpa(c: Candidate, p_bar=100.0):
    """Lame inner-wall hoop stress of the silica tube at p [MPa] (fixed silica OD 333 um): an INDICATOR, not a rating (no qualification claim)."""
    ro, ri = 166.5e-6, c.id_um * 0.5e-6
    return p_bar * BAR * (ro**2 + ri**2) / (ro**2 - ri**2) / 1e6


def alignment_error_um(c: Candidate):
    p = params_for(c)
    play = cs.lateral_play_um(p, "flat", cs.radii_m(p)["nom"]) if c.support == "A" else 5.0           # V/round: machining-limited centring (ASSUMED 5 um)
    z = cs.focus_and_field(p)["axis_shift_um"][_strategy(c)]
    return math.hypot(play, z)


def closure_fraction(c: Candidate, crystal_um=5.0):
    """Fraction of the bore cross-section closed by a hydrate layer of thickness s on the wall: 1 - (1 - s/r)^2 (ASSUMED s; hydrate morphology in this bore is UNKNOWN)."""
    r = c.id_um / 2.0
    return 1.0 - (1.0 - crystal_um / r) ** 2


# ------------------------------------------------------------------------------------------------------ optics and systems
def objective_data(c: Candidate):
    p = params_for(c)
    na = p.obj_na
    mag = 10.0 if c.objective == "10x" else 50.0
    return {"na": na, "abbe_um": 0.532 / (2 * na), "fov_mm": CAMERA_SENSOR_MM / mag, "dof_um": 0.532 / na**2}


def power_w(c: Candidate):
    return BUDGET_W_AT_60MM * (_rail_m(c) * 1e3 / 60.0) / COP


def procurement_risk(c: Candidate):
    r = 1 if c.id_um == 100.0 else (2 if c.id_um in (50.0, 75.0, 150.0, 200.0) else 3)               # TSU100375 is the only datasheet-confirmed tube; others UNVERIFIED
    r += {"A": 0, "B": 1, "C": 1}[c.support]
    r += 0 if c.objective == "10x" else 1
    r += 0 if c.window_mm == 27.0 else 1
    return r


def service_score(c: Candidate):
    return {"A": 1, "B": 2, "C": 3}[c.support] + (0 if c.objective == "10x" else 1) + (0 if c.window_mm == 27.0 else 1)


def evaluate(c: Candidate, q_min_ul_min=Q_MIN_UL_MIN, crystal_um=5.0, tau_s=60.0, offs=None):
    h = hydro(c, tau_s)
    w = flow_window(c, q_min_ul_min)
    sig, mean_off = sigma_t_fluid(c, offs)
    ob = objective_data(c)
    span, rail_mm = axial_span_k(c)
    r = {"key": c.key, "id_um": c.id_um, "L_mm": c.l_cool_mm, "support": c.support, "objective": c.objective, "n_tec": n_tec(c), "rail_mm": rail_mm, "V_uL": volume_m3(c) * 1e9,
         "sigma_T_K": sig, "offset_mean_K": mean_off, "axial_span_K": span, "window_decades": w["decades"], "Q_lo": w["Q_lo"], "Q_hi": w["Q_hi"], "Q_thermal": w["Q_thermal_ul_min"],
         "closure": closure_fraction(c, crystal_um), "t_diff_s": h["diffusion_time_s"], "power_W": power_w(c), "stress_MPa_100bar": hoop_stress_mpa(c), "align_um": alignment_error_um(c),
         "coverage_loss": 1.0 - l_obs_mm(c) / c.l_cool_mm, "unobserved_mm": c.l_cool_mm - l_obs_mm(c), "window_mm": c.window_mm, "cells_in_view": l_obs_mm(c) * 1e3 / (hydro(c)["L_bubble_um"] + hydro(c)["L_slug_um"]), "service": service_score(c), "procurement": procurement_risk(c), "dP_mbar_60s": h["dP_total_mbar"], "film_um_60s": h["film_um"],
         "abbe_um": ob["abbe_um"], "fov_mm": ob["fov_mm"], "tiles_to_cover": math.ceil(l_obs_mm(c) / ob["fov_mm"]), "L_obs_mm": l_obs_mm(c)}
    return r


# ------------------------------------------------------------------------------------------------------ hard constraints, Pareto, robustness
OBJECTIVES = ("sigma_T_K", "neg_window", "closure", "t_diff_s", "power_W", "stress_MPa_100bar", "align_um", "service", "procurement")


def hard_constraints(r, min_decades=1.0, abbe_over_d=0.1, max_unobserved_mm=2.5, min_cells=10):
    """Hard (non-weighted) constraints: (1) the flow window must span >= min_decades within the residence-time window, pump minimum and thermal-entrance limit;
    (2) the optical resolution must resolve the bore (Abbe limit <= 10 % of d); (3) the module row must fit the rail without extending it beyond +20 mm.
    The pressure-boundary requirement (documented rating >= relief set pressure x factor) is UNDETERMINED for every candidate and is therefore NOT used to rank them."""
    fails = []
    if r["window_decades"] < min_decades:
        fails.append("flow window < %.1f decade" % min_decades)
    if r["abbe_um"] > abbe_over_d * r["id_um"]:
        fails.append("optics cannot resolve the bore")
    if r["rail_mm"] > r["L_mm"] + 10.0 + 20.0:
        fails.append("rail must be extended > 20 mm")
    if r["unobserved_mm"] > max_unobserved_mm:
        fails.append("cooled length not fully observed (induction-time bias)")
    if r["cells_in_view"] < min_cells:
        fails.append("< %d bubble unit cells in view" % min_cells)
    return fails


def vector(r):
    v = dict(r)
    v["neg_window"] = -r["window_decades"]
    return np.array([v[k] for k in OBJECTIVES], float)


def pareto(rows):
    """Indices of non-dominated rows (all objectives minimised)."""
    vecs = [vector(r) for r in rows]
    keep = []
    for i, vi in enumerate(vecs):
        dom = False
        for j, vj in enumerate(vecs):
            if j != i and np.all(vj <= vi + 1e-12) and np.any(vj < vi - 1e-12):
                dom = True
                break
        if not dom:
            keep.append(i)
    return keep


GRID_ID = (50.0, 75.0, 100.0, 150.0, 200.0, 300.0)
GRID_L = (15.0, 20.0, 25.0, 27.0, 30.0, 40.0, 50.0, 75.0, 100.0)


def grid(objectives=("10x", "50x"), supports=("A", "B", "C"), windows=(27.0, 57.0)):
    return [Candidate(d, L, s, o, w) for d in GRID_ID for L in GRID_L for s in supports for o in objectives for w in windows if not (w > 27.0 and L <= 27.0)]


def evaluate_grid(q_min_ul_min=Q_MIN_UL_MIN, crystal_um=5.0, cands=None):
    cands = grid() if cands is None else cands
    cache = {}
    rows = []
    for c in cands:
        k = (c.id_um, c.l_cool_mm, c.support)                                                         # offsets do not depend on the objective
        if k not in cache:
            cache[k] = offset_samples(c)
        rows.append(evaluate(c, q_min_ul_min, crystal_um, offs=cache[k]))
    return rows


def robustness(rows_by_scenario, n_weights=400, seed=5):
    """Fraction of random weight vectors (Dirichlet) and assumption scenarios for which each FEASIBLE candidate is the best (normalised weighted sum) / in the best 5.
    rows_by_scenario: list of row lists (same candidates, different assumption sets). Returns {key: (p_best, p_top5, n_feasible_scenarios)}."""
    rng = np.random.default_rng(seed)
    keys = [r["key"] for r in rows_by_scenario[0]]
    best = {k: 0 for k in keys}
    top5 = {k: 0 for k in keys}
    feas = {k: 0 for k in keys}
    total = 0
    for rows in rows_by_scenario:
        ok = [i for i, r in enumerate(rows) if not hard_constraints(r)]
        if not ok:
            continue
        V = np.array([vector(rows[i]) for i in ok])
        lo, hi = V.min(0), V.max(0)
        Vn = (V - lo) / np.where(hi - lo > 0, hi - lo, 1.0)
        for i in ok:
            feas[rows[i]["key"]] += 1
        for _ in range(n_weights // max(1, len(rows_by_scenario)) + 1):
            w = rng.dirichlet(np.ones(len(OBJECTIVES)))
            s = Vn @ w
            order = np.argsort(s)
            best[rows[ok[order[0]]]["key"]] += 1
            for j in order[:5]:
                top5[rows[ok[j]]["key"]] += 1
            total += 1
    return {k: (best[k] / max(total, 1), top5[k] / max(total, 1), feas[k]) for k in keys}
