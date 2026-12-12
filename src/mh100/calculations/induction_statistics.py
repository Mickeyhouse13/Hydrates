"""How many runs an induction-time measurement needs (survival statistics, right-censored runs).

Exponential model (memoryless nucleation, rate lambda): with d observed events and total exposure time T_tot (events and censored
runs both contribute their observed time), the MLE is lambda = d / T_tot and the exact two-sided (1-alpha) interval on the mean
1/lambda is  [2 T_tot / chi2_{1-alpha/2, 2d+2},  2 T_tot / chi2_{alpha/2, 2d}]  (Epstein 1960).
Weibull(k, scale): CV = sqrt(Gamma(1+2/k)/Gamma(1+1/k)^2 - 1); runs for a relative half-width eps on the mean at level z:
    n = (z CV / eps)^2   (large-sample, uncensored).  k = 1 gives the exponential (CV = 1).
Censoring: a run cut at t_c sees an event with probability 1 - exp(-(t_c/scale)^k); expected run duration
    E[min(T, t_c)] = scale * gamma_lower(1 + 1/k, (t_c/scale)^k) + t_c * exp(-(t_c/scale)^k).
Memory effect: Chen's protocol forms hydrate from melt (ice -> 273.65 K); runs are not independent draws from the fresh-water
distribution unless the water is renewed or fully dissociated with a hold. These formulas assume independent runs.
"""
from __future__ import annotations

import math

from mh100._lazy import lazy

special, stats = lazy("scipy.special"), lazy("scipy.stats")


def exponential_mean_ci(d_events: int, t_total: float, alpha: float = 0.05) -> tuple[float, float, float]:
    if d_events < 1:
        raise ValueError("need at least one event")
    lo = 2.0 * t_total / stats.chi2.ppf(1 - alpha / 2, 2 * d_events + 2)
    hi = 2.0 * t_total / stats.chi2.ppf(alpha / 2, 2 * d_events)
    return t_total / d_events, lo, hi


def events_for_relative_halfwidth(eps: float, alpha: float = 0.05, max_d: int = 5000) -> int:
    """Smallest number of observed events for which the exact exponential CI half-width (upper side) <= eps of the mean."""
    for d in range(1, max_d):
        mean, lo, hi = exponential_mean_ci(d, float(d))
        if (hi - mean) / mean <= eps:
            return d
    raise RuntimeError("not reached")


def weibull_cv(k: float) -> float:
    return math.sqrt(special.gamma(1 + 2 / k) / special.gamma(1 + 1 / k) ** 2 - 1.0)


def runs_for_mean(eps: float, k: float = 1.0, alpha: float = 0.05) -> int:
    z = stats.norm.ppf(1 - alpha / 2)
    return math.ceil((z * weibull_cv(k) / eps) ** 2)


def event_probability(t_c: float, scale: float, k: float = 1.0) -> float:
    return 1.0 - math.exp(-((t_c / scale) ** k))


def expected_run_duration(t_c: float, scale: float, k: float = 1.0) -> float:
    x = (t_c / scale) ** k
    return scale * special.gamma(1 + 1 / k) * special.gammainc(1 + 1 / k, x) + t_c * math.exp(-x)


def campaign(mean_induction: float, t_c_multiple: float, eps: float, k: float = 1.0, alpha: float = 0.05) -> dict:
    scale = mean_induction / special.gamma(1 + 1 / k)
    t_c = t_c_multiple * mean_induction
    p_ev = event_probability(t_c, scale, k)
    d_needed = events_for_relative_halfwidth(eps, alpha) if k == 1.0 else runs_for_mean(eps, k, alpha)
    n_runs = math.ceil(d_needed / p_ev)
    return {"t_c": t_c, "p_event": p_ev, "events_needed": d_needed, "runs": n_runs,
            "expected_run_s": expected_run_duration(t_c, scale, k), "campaign_s": n_runs * expected_run_duration(t_c, scale, k)}
