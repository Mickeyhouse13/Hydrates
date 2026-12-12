"""Thin bridge from the backend to the existing scientific package (src/mh100). Nothing here changes scientific assumptions;
it only calls the repository's functions and labels the results by provenance."""
from __future__ import annotations

import functools
import math

import numpy as np

from mh100.calculations import (
    equilibrium as eq,
    hydrodynamics as hd,
    induction_statistics as ind,
    interfacial_tension as ift,
    mass_transfer as mt,
    nucleation_hazard as nuc,
    solubility as sol,
)
from mh100.design import study as st
from mh100.imaging import analysis as ia, raman as rm, sync as sy
from mh100.imaging.metadata import Calibration, FrameMeta

FLUID_OFFSET_K = 0.34          # Phase 7 wedge model (docs/phase7_fluid_temperature_tec.md); UNVALIDATED estimate
FLUID_OFFSET_SIGMA_K = 0.08
CHEN_V_RANGE_UM_S = (3.1, 196.3)


@functools.lru_cache(maxsize=1)
def _model():
    return eq.primary_model()


@functools.lru_cache(maxsize=4)
def _gas_model(key: str):
    return eq.model_for_gas(key)


def equilibrium_key(gas: str | None) -> str | None:
    """Which curve a run's gas uses: 'CH4' or 'CO2'; a run that records no gas keeps the methane default it always had;
    any other gas has no curve (None), so it is never given another gas's equilibrium."""
    return "CH4" if not (gas or "").strip() else eq.gas_key(gas)


def t_eq_c(p_bar_abs: float, gas: str | None = None) -> float | None:
    key = equilibrium_key(gas)
    if key is None:
        return None
    try:
        m = _model() if key == "CH4" else _gas_model(key)
        return float(m.t_eq(p_bar_abs * 1e5) - 273.15)
    except Exception:
        return None


def equilibrium_reference(gas: str | None) -> str:
    key = equilibrium_key(gas)
    if key == "CO2":
        return ("hydrate equilibrium temperature at the mean measured pressure: CO2 + water L-H-V, Klauda-Sandler via P2F "
                "(cached, 15-44.5 bar; model only, not yet checked against CO2 experiments)")
    return "hydrate equilibrium temperature at the mean measured pressure: repository primary model (Klauda-Sandler via P2F, else its cached curve)"


def fluid_estimate_c(t_rail_c: float) -> tuple[float, float]:
    return t_rail_c + FLUID_OFFSET_K, FLUID_OFFSET_SIGMA_K


def hydro_summary(id_um: float, l_cool_mm: float, p_bar: float, t_c: float, q_g_ul_min: float, q_l_ul_min: float) -> dict:
    """Taylor-flow regime indicators from the design study model at the current conditions (MODEL, not measurement)."""
    q_tot = q_g_ul_min + q_l_ul_min
    if q_tot <= 0:
        return {"regime": "no flow", "model": True}
    beta = q_g_ul_min / q_tot
    c = st.Candidate(id_um=id_um, l_cool_mm=l_cool_mm)
    v = math.pi / 4 * (id_um * 1e-6) ** 2 * l_cool_mm * 1e-3
    tau = v / (q_tot * 1e-9 / 60)
    r = st.hydro(c, tau_s=tau, p_bar=p_bar, t_k=t_c + 273.15, beta=min(max(beta, 1e-3), 0.999))
    ca = r["Ca"]
    regime = "Taylor (slug) flow" if ca < 1e-2 and r["Re_l"] < 2000 else ("transitional" if ca < 0.1 else "annular/film")
    return {"regime": regime, "model": True, "beta": beta, "tau_s": tau, **{k: float(r[k]) for k in
            ("Re_l", "Ca", "We", "Bo", "film_um", "L_bubble_um", "L_slug_um", "bubble_freq_Hz", "dP_total_mbar", "dP_slugs_mbar",
             "dP_bubbles_mbar", "interfacial_area_per_volume_1_m", "diffusion_time_s", "u_mm_s")},
            "sigma_N_m": float(ift.sigma(p_bar * 1e5, t_c + 273.15)),
            "basis": "design/study.hydro: slug friction + Bretherton caps; σ from Yasuda 2016 fit; EXPERIMENTALLY UNVALIDATED"}


def restriction_indicator(dp_mbar: float, dp_model_mbar: float) -> dict:
    ratio = dp_mbar / dp_model_mbar if dp_model_mbar > 0 else float("nan")
    level = "none" if ratio < 1.5 else ("developing" if ratio < 10 else "severe")
    return {"dp_ratio_vs_model": float(ratio), "level": level,
            "note": "ratio of measured ΔP to the unplugged-flow model; (r/(r−δ))^4 ≈ 1.5 for a 10 µm wall film over the whole length"}


def plugging_prediction() -> dict:
    return {"available": False,
            "reason": "model-derived plugging-time predictions are withheld until a plugging model is experimentally validated (unresolved register)"}


def solubility_summary(p_bar: float, t_c: float, rho_w: float = 1000.0) -> dict:
    """Equilibrium dissolved-CH₄ concentration C*(P,T) (MODEL: Krichevsky-Kasarnovsky fit to Böttger 2016).

    Not a measurement. Carries the model's own extrapolation flag (278 K is below the fitted range).
    """
    p_pa, t_k = p_bar * 1e5, t_c + 273.15
    try:
        c = sol.concentration_mol_m3(p_pa, t_k, rho_w)
        m = sol.molality(p_pa, t_k)
        x = sol.mole_fraction(p_pa, t_k)
        extrap = sol.is_extrapolated(t_k)
    except Exception as e:  # keep the dashboard robust; never fabricate a number
        return {"available": False, "reason": f"solubility model error: {e}"}
    basis = "Krichevsky-Kasarnovsky fit to Böttger 2016 solubility data; MODEL, not measured here"
    if extrap:
        basis += " — EXTRAPOLATED below the fitted data range at this temperature"
    return {"available": True, "model": True,
            "c_star_mol_m3": float(c), "molality_mol_kg": float(m), "mole_fraction": float(x),
            "p_bar": float(p_bar), "t_c": float(t_c), "extrapolated": bool(extrap), "basis": basis}


def mass_transfer_summary(d_um: float, p_bar: float, t_c: float,
                          gas_holdup: float = 0.155, u_liq_mm_s: float | None = None) -> dict:
    """Liquid-side mass-transfer screening: film-theory kL, specific area a, kLa, and (optionally) the
    95%-saturation dissolution length. EXPERIMENTALLY UNVALIDATED (film theory; kLa is order-of-magnitude).
    """
    d_m = d_um * 1e-6
    try:
        dp = mt.design_point_kla(d_m=d_m, gas_holdup=gas_holdup)
        c_star = mt.c_star(p_bar * 1e5, t_c + 273.15)
        c_star_extrap = mt.c_star_extrapolated(t_c + 273.15)
    except Exception as e:
        return {"available": False, "reason": f"mass-transfer model error: {e}"}
    out = {"available": True, "model": True,
           "kL_m_s": float(dp["kL_m_s"]), "a_1_m": float(dp["a_1_m"]), "kLa_1_s": float(dp["kLa_1_s"]),
           "film_delta_m": float(dp["delta_m"]), "gas_holdup": float(dp["gas_holdup"]), "Ca": float(dp["Ca"]),
           "c_star_mol_m3": float(c_star), "c_star_extrapolated": bool(c_star_extrap),
           "p_bar": float(p_bar), "t_c": float(t_c),
           "status_kL": dp["status_kL"], "status_a": dp["status_a"],
           "basis": "film theory kL=D/δ (Bretherton film) + geometric a=4ε_g/d; EXPERIMENTALLY UNVALIDATED, "
                    "order-of-magnitude kLa — confirm against measured kLa or a published microfluidic correlation"}
    if u_liq_mm_s is not None and dp["kLa_1_s"] > 0:
        out["u_liq_mm_s"] = float(u_liq_mm_s)
        out["dissolution_length_95pct_mm"] = float(mt.dissolution_length_m(dp["kLa_1_s"], u_liq_mm_s * 1e-3) * 1e3)
    return out


def nucleation_summary(p_bar: float, subcooling_k: float) -> dict:
    """CNT nucleation driving force at (P, subcooling): supersaturation, ΔG*, r*, and rate J.

    EXPERIMENTALLY UNVALIDATED throughout — σ_sl and J0 are ASSUMED, so the absolute rate J is
    uncertain by many orders of magnitude. Surfaced as a driving-force indicator, never a prediction.
    """
    basis = "CNT (Kashchiev-Firoozabadi, spherical nucleus); EXPERIMENTALLY UNVALIDATED"
    caveats = ["σ_sl ASSUMED (literature 0.010–0.040 J/m²)",
               "J0 ASSUMED (literature 10²⁵–10³⁵ m⁻³·s⁻¹) — absolute J uncertain by many orders of magnitude"]
    try:
        T_eq_K = eq.primary_model().t_eq(p_bar * 1e5)
    except Exception as e:
        return {"available": False, "reason": f"equilibrium model error: {e}"}
    if subcooling_k <= 0:
        return {"available": True, "model": True, "p_bar": float(p_bar), "subcooling_k": float(subcooling_k),
                "t_eq_c": float(T_eq_K - 273.15), "supersaturation": 0.0, "nucleation_rate_m3_s": 0.0,
                "note": "subcooling ≤ 0: outside the hydrate stability region — no driving force",
                "basis": basis, "caveats": caveats}
    try:
        T_K = T_eq_K - subcooling_k
        sigma = nuc.supersaturation_from_subcooling(subcooling_k, T_eq_K)
        dG = nuc.critical_barrier_J(sigma, T_K)
        r = nuc.critical_radius_m(sigma, T_K)
        J = nuc.nucleation_rate(sigma, T_K)
    except Exception as e:
        return {"available": False, "reason": f"nucleation model error: {e}"}
    return {"available": True, "model": True, "p_bar": float(p_bar), "subcooling_k": float(subcooling_k),
            "t_eq_c": float(T_eq_K - 273.15), "t_c": float(T_K - 273.15),
            "supersaturation": float(sigma), "critical_barrier_J": float(dG),
            "critical_radius_nm": float(r * 1e9), "nucleation_rate_m3_s": float(J),
            "basis": basis, "caveats": caveats}


def induction_planning_summary(mean_induction_s: float, t_c_multiple: float = 1.0, eps: float = 0.2) -> dict:
    """Experiment-design statistics: how many runs to estimate the mean induction time to ±eps precision.

    This is SOUND statistics (exponential/Weibull CI campaign sizing), not a physics prediction.
    """
    if mean_induction_s <= 0 or not 0.0 < eps < 1.0:
        return {"available": False, "reason": "mean_induction_s must be > 0 and eps in (0,1)"}
    try:
        c = ind.campaign(mean_induction_s, t_c_multiple, eps)
    except Exception as e:
        return {"available": False, "reason": f"induction-planning error: {e}"}
    return {"available": True, "mean_induction_s": float(mean_induction_s), "t_c_multiple": float(t_c_multiple),
            "rel_halfwidth_eps": float(eps), "runs_needed": int(c["runs"]), "events_needed": int(c["events_needed"]),
            "p_event_per_run": float(c["p_event"]), "expected_run_s": float(c["expected_run_s"]),
            "campaign_s": float(c["campaign_s"]),
            "basis": "exponential/Weibull induction-time statistics for campaign sizing (design statistic, not a physics prediction)"}


# ---- imaging ----
def calibration(um_per_px: float, sigma: float, method: str, objective: str = "") -> Calibration:
    return Calibration(um_per_px=um_per_px, um_per_px_sigma=sigma, method=method, objective=objective)


def analyze_frames(frames: list[np.ndarray], t_s: list[float], roi: tuple[int, int, int, int], calib: Calibration, baseline_n: int = 20) -> dict:
    """Run the repository pipeline (detect_nucleation -> track_front -> fit_velocity -> morphology) and return JSON-ready results."""
    if len(frames) < max(baseline_n + 5, 10):
        return {"ok": False, "reason": f"need at least {max(baseline_n + 5, 10)} frames, have {len(frames)}"}
    y0, y1, x0, x1 = roi
    h, w = frames[0].shape
    r = ia.ROI(max(0, y0), min(h, y1), max(0, x0), min(w, x1))
    metas = [FrameMeta(i, t) for i, t in enumerate(t_s)]
    k, thr, stat = ia.detect_nucleation(frames, r, baseline_n=baseline_n)
    out = {"ok": True, "roi": roi, "threshold": float(thr), "stat": [float(v) for v in stat], "detection_index": k,
           "optical_detection_t_s": float(t_s[k]) if k is not None else None, "frame_stats": sy.frame_interval_stats(t_s)}
    if k is None:
        out["front"] = None
        return out
    sub_f, sub_m = frames[k:], metas[k:]
    ts, xs, strength = ia.track_front(sub_f, sub_m, r, calib)
    good = strength > 0.2 * np.median(strength)
    front = {"t_s": [float(v) for v in ts], "x_um": [float(v) for v in xs], "good": [bool(g) for g in good]}
    if good.sum() >= 5:
        fit = ia.fit_velocity(ts[good], xs[good])
        sig_cal = abs(fit["v_um_s"]) * calib.um_per_px_sigma / calib.um_per_px
        fit["sigma_total_um_s"] = float(math.hypot(fit["sigma_v_um_s"], sig_cal))
        fit["within_chen_range"] = CHEN_V_RANGE_UM_S[0] <= abs(fit["v_um_s"]) <= CHEN_V_RANGE_UM_S[1]
        front["velocity"] = fit
    base = r.crop(frames[0]).astype(float)
    noise = max(float(np.std(base - r.crop(frames[1]).astype(float))), 1e-9)
    mask = np.abs(r.crop(frames[-1]).astype(float) - base) > 3 * noise
    morph = ia.morphology(mask, calib)
    front["coverage_fraction"] = float(mask.mean())
    front["morphology_final"] = {kk: (None if (isinstance(v, float) and (math.isnan(v) or math.isinf(v))) else float(v)) for kk, v in morph.items()}
    out["front"] = front
    out["inference"] = {"hydrate_present": "consistent with hydrate; NOT confirmed until Raman shows the 2904 cm-1 band", "kind": "inferred"}
    return out


def classify_raman(x, y, resolution_cm1: float | None = None) -> dict:
    x, y = np.asarray(x, dtype=float), np.asarray(y, dtype=float)
    c = rm.classify(x, y, resolution_cm1=resolution_cm1)
    m = (x >= rm.WINDOW[0]) & (x <= rm.WINDOW[1])
    peaks, base, noise = rm.fit_peaks(x[m], y[m], (rm.HYDRATE_LARGE_CM1, rm.HYDRATE_SMALL_CM1, rm.GAS_CM1), (2.7, 3.6, 0.9))
    return {"label": c.label, "kind": "inferred", "evidence": c.evidence, "large_cavity_snr": c.large_cavity_snr, "resolution_ok": c.resolution_ok,
            "peaks": [{k: float(v) for k, v in p.items()} for p in peaks], "baseline": float(base), "noise": float(noise),
            "limitations": ["reference positions from Chen, Pinho & Hartman 2017 (532 nm, 1800 gr/mm)",
                            "2915 (hydrate) and 2916 (gas) bands are 1 cm-1 apart: only the 2904 large-cavity band discriminates",
                            "no dissolved-methane band is used", "classification is an inference, not a direct measurement"]}


EQUILIBRIUM_MODEL_REVISION = 1          # raise when the curve data or the model behind t_eq_c changes


def equilibrium_model(gas: str | None) -> dict | None:
    """The gas-specific hydrate equilibrium model behind t_eq_c, with an identifier and version to record with a result."""
    key = equilibrium_key(gas)
    if key is None:
        return None
    return {"gas": key, "id": f"{key}-water-LHV-Klauda-Sandler-P2F", "version": f"{key.lower()}-eq-r{EQUILIBRIUM_MODEL_REVISION}",
            "reference": equilibrium_reference(gas)}
