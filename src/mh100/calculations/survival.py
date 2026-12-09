"""Survival statistics for induction times: runs that never formed hydrate are right-censored, and Raman onsets are known only
to lie between two spectra (interval-censored).

  kaplan_meier     product-limit estimate of P(no hydrate yet by t), Greenwood variance, log-log CI, median with its CI
                   (Brookmeyer & Crowley 1982: read off where the CI band crosses 0.5).
  log_rank         k-sample log-rank (Mantel-Haenszel) test, chi-square on k-1 degrees of freedom.
  exponential_mle  constant nucleation rate lambda (memoryless). Exact and right-censored times only: lambda = d / T and the exact
                   Epstein interval (induction_statistics.exponential_mean_ci). With interval-censored onsets: maximum likelihood,
                   CI from the profile likelihood.
  weibull_mle      shape k and scale with the same censoring. k > 1: the hazard rises with time (e.g. a slow approach to the
                   set temperature, or ageing of the surface); k ~ 1: memoryless; k < 1: a sub-population nucleates early.

Interval data are (lo, hi) with 0 <= lo < hi: the event happened after lo and by hi. lo == hi is an exact time.
All times in seconds. Runs must be independent (see the memory-effect note in induction_statistics).
"""
from __future__ import annotations

import math
from typing import Iterable, Sequence

import numpy as np
from scipy import optimize, stats

from . import induction_statistics as ind

Z95 = stats.norm.ppf(0.975)
CHI2_1_95 = stats.chi2.ppf(0.95, 1)


# -- Kaplan-Meier ---------------------------------------------------------------------------------------------------------

def kaplan_meier(times: Sequence[float], events: Sequence[bool], alpha: float = 0.05) -> dict:
    """Steps at each distinct event time: n at risk, events, survival and its (1 - alpha) log-log band. Censored times are
    returned separately (for tick marks). The median is None ("not reached") when S never falls to 0.5."""
    t = np.asarray(times, float)
    e = np.asarray(events, bool)
    if t.size != e.size:
        raise ValueError("times and events differ in length")
    z = stats.norm.ppf(1 - alpha / 2)
    steps = []
    s, gw = 1.0, 0.0
    for u in np.unique(t[e]):
        n = int(np.sum(t >= u))
        d = int(np.sum((t == u) & e))
        s *= 1 - d / n
        gw += d / (n * (n - d)) if n > d else math.inf
        if 0 < s < 1 and math.isfinite(gw):
            se = math.sqrt(gw) / abs(math.log(s))
            lo, hi = math.exp(-math.exp(math.log(-math.log(s)) + z * se)), math.exp(-math.exp(math.log(-math.log(s)) - z * se))
        else:
            lo, hi = (0.0, 0.0) if s == 0 else (1.0, 1.0)
        steps.append({"t": float(u), "n_risk": n, "events": d, "s": s, "lo": lo, "hi": hi,
                      "se": s * math.sqrt(gw) if math.isfinite(gw) else None})

    def first(key):
        return next((st["t"] for st in steps if st[key] <= 0.5), None)

    return {"n": int(t.size), "events": int(e.sum()), "censored_times": sorted(float(x) for x in t[~e]),
            "steps": steps, "median": first("s"), "median_ci": [first("lo"), first("hi")]}


# -- log-rank ---------------------------------------------------------------------------------------------------------------

def log_rank(groups: dict[str, tuple[Sequence[float], Sequence[bool]]]) -> dict:
    """k-sample log-rank test. groups: name -> (times, events). Returns chi2, df, p and observed/expected events per group."""
    names = list(groups)
    if len(names) < 2:
        raise ValueError("need at least two groups")
    t = [np.asarray(groups[g][0], float) for g in names]
    e = [np.asarray(groups[g][1], bool) for g in names]
    all_ev = np.unique(np.concatenate([ti[ei] for ti, ei in zip(t, e)])) if any(ei.any() for ei in e) else np.array([])
    k = len(names)
    o_minus_e = np.zeros(k)
    obs = np.zeros(k)
    exp_ = np.zeros(k)
    v = np.zeros((k, k))
    for u in all_ev:
        n_j = np.array([np.sum(ti >= u) for ti in t], float)
        d_j = np.array([np.sum((ti == u) & ei) for ti, ei in zip(t, e)], float)
        n, d = n_j.sum(), d_j.sum()
        if n < 1:
            continue
        ex = d * n_j / n
        obs += d_j
        exp_ += ex
        o_minus_e += d_j - ex
        if n > 1:
            f = d * (n - d) / (n * n * (n - 1))
            v += f * (np.diag(n_j * n) - np.outer(n_j, n_j))
    vv = v[:-1, :-1]
    if all_ev.size == 0 or np.linalg.matrix_rank(vv) < k - 1:
        chi2 = None
        p = None
    else:
        u_ = o_minus_e[:-1]
        chi2 = float(u_ @ np.linalg.solve(vv, u_))
        p = float(stats.chi2.sf(chi2, k - 1))
    return {"chi2": chi2, "df": k - 1, "p": p,
            "groups": [{"group": g, "observed": float(obs[i]), "expected": float(exp_[i])} for i, g in enumerate(names)]}


# -- parametric fits ----------------------------------------------------------------------------------------------------------

def _split(intervals: Iterable[tuple[float, float]]) -> tuple[list[float], list[tuple[float, float]]]:
    exact, iv = [], []
    for lo, hi in intervals:
        lo, hi = max(0.0, float(lo)), float(hi)
        if hi < lo:
            raise ValueError(f"interval ({lo}, {hi}) has hi < lo")
        (exact.append(hi) if hi - lo <= 1e-9 * max(1.0, hi) else iv.append((lo, hi)))
    return exact, iv


def exponential_mle(events: Iterable[tuple[float, float]], censored: Sequence[float], alpha: float = 0.05) -> dict:
    """Constant rate lambda [1/s] from interval-censored events (lo, hi) and right-censored times. With no events, only a
    one-sided upper bound on lambda exists (the rate could be zero)."""
    exact, iv = _split(events)
    cens = [float(c) for c in censored]
    d = len(exact) + len(iv)
    exposure_min = sum(exact) + sum(lo for lo, _ in iv) + sum(cens)
    if d == 0:
        total = sum(cens)
        return {"events": 0, "lambda": None, "lambda_ci": [0.0, stats.chi2.ppf(1 - alpha, 2) / (2 * total) if total > 0 else None],
                "mean_s": None, "mean_ci": [None, None], "method": "no events: one-sided upper bound on the rate"}
    if not iv:
        total = sum(exact) + sum(cens)
        mean, lo, hi = ind.exponential_mean_ci(d, total, alpha)
        return {"events": d, "lambda": 1 / mean, "lambda_ci": [1 / hi, 1 / lo], "mean_s": mean, "mean_ci": [lo, hi],
                "method": "exact (Epstein chi-square interval)"}

    def ll(lam: float) -> float:
        out = len(exact) * math.log(lam) - lam * (sum(exact) + sum(cens))
        for lo, hi in iv:
            out += -lam * lo + math.log(-math.expm1(-lam * (hi - lo)))
        return out

    scale = max(exposure_min + sum(hi for _, hi in iv), 1e-9)
    res = optimize.minimize_scalar(lambda x: -ll(math.exp(x)), bounds=(math.log(1e-6 / scale), math.log(1e4 * d / scale)),
                                   method="bounded", options={"xatol": 1e-10})
    lam = math.exp(res.x)
    lmax = ll(lam)
    cut = stats.chi2.ppf(1 - alpha, 1) / 2

    def f(x):
        return lmax - ll(math.exp(x)) - cut

    lo_x = optimize.brentq(f, math.log(lam) - 30, math.log(lam)) if f(math.log(lam) - 30) > 0 else None
    hi_x = optimize.brentq(f, math.log(lam), math.log(lam) + 30)
    lam_ci = [math.exp(lo_x) if lo_x is not None else 0.0, math.exp(hi_x)]
    return {"events": d, "lambda": lam, "lambda_ci": lam_ci, "mean_s": 1 / lam,
            "mean_ci": [1 / lam_ci[1], (1 / lam_ci[0]) if lam_ci[0] > 0 else None],
            "method": "maximum likelihood with interval-censored onsets (profile-likelihood interval)"}


def _weibull_ll(k: float, eta: float, exact, iv, cens) -> float:
    out = 0.0
    for t in exact:
        t = max(t, 1e-9)
        out += math.log(k / eta) + (k - 1) * math.log(t / eta) - (t / eta) ** k
    for lo, hi in iv:
        a, b = (lo / eta) ** k, (hi / eta) ** k
        out += -a + math.log(-math.expm1(-(b - a)))
    for c in cens:
        out -= (c / eta) ** k
    return out


def weibull_mle(events: Iterable[tuple[float, float]], censored: Sequence[float], alpha: float = 0.05, min_events: int = 3) -> dict:
    """Weibull shape k and scale eta [s] by maximum likelihood, with a profile-likelihood interval on k."""
    exact, iv = _split(events)
    cens = [float(c) for c in censored]
    d = len(exact) + len(iv)
    if d < min_events:
        return {"events": d, "k": None, "k_ci": [None, None], "scale_s": None,
                "note": f"too few events for a shape estimate ({d}; {min_events} needed)"}
    ts = exact + [hi for _, hi in iv] + cens
    s0 = float(np.median([x for x in ts if x > 0]) or 1.0)

    def neg(p):
        k, eta = math.exp(p[0]), math.exp(p[1])
        try:
            return -_weibull_ll(k, eta, exact, iv, cens)
        except (ValueError, OverflowError):
            return 1e300

    res = optimize.minimize(neg, [0.0, math.log(s0)], method="Nelder-Mead", options={"xatol": 1e-8, "fatol": 1e-10, "maxiter": 4000})
    k, eta = math.exp(res.x[0]), math.exp(res.x[1])
    lmax = -res.fun
    cut = stats.chi2.ppf(1 - alpha, 1) / 2

    def prof(logk):
        r = optimize.minimize_scalar(lambda y: neg([logk, y]), bounds=(math.log(eta) - 15, math.log(eta) + 15), method="bounded")
        return lmax + r.fun - cut           # -r.fun is the profile log-likelihood

    def root(a, b):
        try:
            return math.exp(optimize.brentq(prof, a, b)) if prof(a) * prof(b) < 0 else None
        except ValueError:
            return None

    lk = math.log(k)
    return {"events": d, "k": k, "k_ci": [root(lk - 6, lk), root(lk, lk + 6)], "scale_s": eta,
            "note": "k > 1: hazard rises with time; k ~ 1: memoryless; k < 1: early sub-population"}
