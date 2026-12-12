"""A separate, MH-100-specific growth-kinetics model, fit ONLY to MH-100 measurements.

Chen et al.'s Eq. 10 has 5 apparatus-dependent fitted quantities per pressure (h', k', kC,
Cm, plus the shared exponent n=2.5) extracted from an apparatus this repository does not
have fitted data for in the capillary geometry. With only a handful of MH-100 growth
measurements (Protocol D runs), there is not enough independent information to re-derive
all of those terms separately for the 100 um capillary -- so this module does NOT attempt
to re-fit Chen's mechanistic form term-by-term. Instead it fits a minimal, honestly-labeled
empirical power law,

    v = K * dT^n

(the same functional form as Chen's own heat-transfer term, Eq. 3, generalized to let both
K and n float) to MH-100 measurements at ONE pressure. This is deliberately a simpler model
than Eq. 10 -- it is a first-order empirical characterization of the new capillary, to be
refined once more measurements (spanning pressure and flow) exist, not a mechanistic
re-derivation of Chen's resistances.

Chen's own fitted constants are NEVER used as a starting point or constraint here -- see
the module docstring of model.py for why Chen's benchmark and the MH-100 fit must stay
numerically independent.
"""
from __future__ import annotations

import numpy as np
from mh100._lazy import lazy_attr

curve_fit = lazy_attr("scipy.optimize", "curve_fit")

MH100_FIT_LABEL = ("MH-100-specific empirical power-law fit (v = K * dT^n), estimated only from "
                    "MH-100 measurements -- independent of Chen 2017's fitted apparatus constants.")


class FitError(ValueError):
    pass


def _power_law(dt, K, n):
    return K * np.power(dt, n)


def fit_power_law(points: list[dict]) -> dict:
    """Fit v = K * dT^n to MH-100 (subcooling_k, v_um_s[, sigma_v_um_s]) points at a single
    pressure. Requires >= 3 points (2 free parameters; a 3rd point to see a residual at all)
    and at least 2 distinct subcooling values (otherwise K and n are not separable).
    """
    if len(points) < 3:
        raise FitError(f"need >= 3 MH-100 growth measurements to fit K and n; have {len(points)}")
    dts = np.array([float(p["subcooling_k"]) for p in points])
    vs = np.array([float(p["v_um_s"]) for p in points])
    if len(set(np.round(dts, 6))) < 2:
        raise FitError("need measurements at >= 2 distinct subcoolings to separate K and n")
    if np.any(vs <= 0) or np.any(dts <= 0):
        raise FitError("growth velocity and subcooling must both be positive for a power-law fit")
    sigmas = np.array([float(p.get("sigma_v_um_s") or 0.0) for p in points])
    use_sigma = np.all(sigmas > 0)

    # Linearized (log-log) initial guess, refined by nonlinear least squares in the original units
    # (so the reported fit is to v and dT directly, not to log v / log dT).
    log_fit = np.polyfit(np.log(dts), np.log(vs), 1)
    n0, K0 = log_fit[0], float(np.exp(log_fit[1]))
    try:
        popt, pcov = curve_fit(
            _power_law, dts, vs, p0=[K0, n0],
            sigma=sigmas if use_sigma else None, absolute_sigma=use_sigma, maxfev=10000,
        )
    except RuntimeError as e:
        raise FitError(f"nonlinear fit did not converge: {e}")
    K, n = (float(v) for v in popt)
    perr = np.sqrt(np.diag(pcov))
    sigma_K, sigma_n = float(perr[0]), float(perr[1])

    pred = _power_law(dts, K, n)
    resid = vs - pred
    ss_res = float(np.sum(resid ** 2))
    ss_tot = float(np.sum((vs - vs.mean()) ** 2))
    r_squared = 1.0 - ss_res / ss_tot if ss_tot > 0 else float("nan")

    return {
        "K": K, "n": n, "sigma_K": sigma_K, "sigma_n": sigma_n, "r_squared": r_squared,
        "n_points": len(points), "used_measurement_uncertainty": bool(use_sigma),
        "points": [
            {"subcooling_k": float(dt), "measured_v_um_s": float(v), "predicted_v_um_s": float(p),
             "residual_um_s": float(r)}
            for dt, v, p, r in zip(dts, vs, pred, resid)
        ],
        "source": MH100_FIT_LABEL,
    }
