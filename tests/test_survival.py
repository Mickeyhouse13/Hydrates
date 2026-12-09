"""Survival statistics for induction times, checked against published worked examples."""
from __future__ import annotations

import math

import numpy as np
import pytest

from mh100.calculations import induction_statistics as ind
from mh100.calculations import survival as sv

# Freireich et al. (1963) 6-MP vs placebo remission times (weeks), the standard worked example
# (e.g. Kleinbaum & Klein, Survival Analysis; Collett, Modelling Survival Data). False = censored.
MP6 = [(6, 1), (6, 1), (6, 1), (6, 0), (7, 1), (9, 0), (10, 1), (10, 0), (11, 0), (13, 1), (16, 1), (17, 0), (19, 0), (20, 0),
       (22, 1), (23, 1), (25, 0), (32, 0), (32, 0), (34, 0), (35, 0)]
PLACEBO = [1, 1, 2, 2, 3, 4, 4, 5, 5, 8, 8, 8, 8, 11, 11, 12, 12, 15, 17, 22, 23]


def test_kaplan_meier_matches_the_6mp_example():
    km = sv.kaplan_meier([t for t, _ in MP6], [bool(e) for _, e in MP6])
    s = {st["t"]: round(st["s"], 3) for st in km["steps"]}
    assert s == {6: 0.857, 7: 0.807, 10: 0.753, 13: 0.690, 16: 0.627, 22: 0.538, 23: 0.448}
    assert km["median"] == 23 and km["events"] == 9 and km["censored_times"][0] == 6
    first = km["steps"][0]
    assert first["se"] == pytest.approx(0.0764, abs=5e-4)          # Greenwood standard error at t = 6
    assert first["lo"] < first["s"] < first["hi"] <= 1
    assert km["median_ci"][0] == 13 and km["median_ci"][1] is None  # upper limit not reached


def test_log_rank_matches_the_6mp_example():
    lr = sv.log_rank({"6-MP": ([t for t, _ in MP6], [bool(e) for _, e in MP6]),
                      "placebo": (PLACEBO, [True] * len(PLACEBO))})
    assert lr["chi2"] == pytest.approx(16.79, abs=0.01) and lr["df"] == 1 and lr["p"] < 1e-4
    o = {g["group"]: (g["observed"], round(g["expected"], 2)) for g in lr["groups"]}
    assert o["6-MP"] == (9, 19.25) and o["placebo"] == (21, 10.75)


def test_log_rank_three_groups_and_no_difference():
    rng = np.random.default_rng(3)
    g = {k: (list(rng.exponential(100, 30)), [True] * 30) for k in "abc"}
    lr = sv.log_rank(g)
    assert lr["df"] == 2 and lr["p"] > 0.01


def test_exponential_with_exact_times_is_the_epstein_interval():
    ev = [(t, t) for t in (120.0, 300.0, 50.0)]
    r = sv.exponential_mle(ev, censored=[600.0, 600.0])
    mean, lo, hi = ind.exponential_mean_ci(3, 120 + 300 + 50 + 1200)
    assert r["mean_s"] == pytest.approx(mean) and r["mean_ci"] == pytest.approx([lo, hi]) and "Epstein" in r["method"]


def test_narrow_intervals_converge_to_the_exact_estimate():
    exact = sv.exponential_mle([(t, t) for t in (120.0, 300.0, 50.0)], censored=[600.0])
    narrow = sv.exponential_mle([(t - 0.5, t + 0.5) for t in (120.0, 300.0, 50.0)], censored=[600.0])
    assert narrow["lambda"] == pytest.approx(exact["lambda"], rel=2e-3)
    assert narrow["lambda_ci"][0] < narrow["lambda"] < narrow["lambda_ci"][1]


def test_interval_censored_rate_recovers_the_truth():
    rng = np.random.default_rng(7)
    lam = 1 / 400.0
    t = rng.exponential(1 / lam, 300)
    cut = 1500.0
    ev = [(math.floor(x / 60) * 60, math.floor(x / 60) * 60 + 60) for x in t if x < cut]   # a spectrum every minute
    r = sv.exponential_mle(ev, censored=[cut] * int(np.sum(t >= cut)))
    assert r["lambda_ci"][0] < lam < r["lambda_ci"][1]


def test_no_events_gives_only_an_upper_bound():
    r = sv.exponential_mle([], censored=[3600.0, 3600.0])
    assert r["lambda"] is None and r["lambda_ci"][0] == 0 and r["lambda_ci"][1] == pytest.approx(-math.log(0.05) / 7200, rel=1e-6)


def test_weibull_recovers_the_shape():
    rng = np.random.default_rng(11)
    k, eta = 2.0, 500.0
    t = eta * rng.weibull(k, 200)
    cut = 900.0
    r = sv.weibull_mle([(x, x) for x in t if x < cut], censored=[cut] * int(np.sum(t >= cut)))
    assert r["k_ci"][0] < k < r["k_ci"][1] and r["scale_s"] == pytest.approx(eta, rel=0.15)
    few = sv.weibull_mle([(10, 20), (30, 40)], censored=[100])
    assert few["k"] is None and "too few" in few["note"]
