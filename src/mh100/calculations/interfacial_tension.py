"""Methane-water interfacial tension from published data (replaces the 0.07 N/m placeholder, assumptions register A6).

Data: Yasuda, Mori & Ohmura, Fluid Phase Equilib. 413 (2016) 170, pendant drop, 278-298 K, 0.4-10 MPa, at or below the
hydrate three-phase pressure (57 points, NIST ThermoML; config/validation/yasuda2016_ift.csv).

Model: weighted (1/u95^2) least squares, linear in P and T (the paper reports a nearly linear decrease with pressure):
    sigma(P, T) = s0 + sP * P[MPa] + sT * (T - 278.15 K)
Validity: inside the measured envelope. Operating states inside the hydrate region (P above the three-phase pressure at T) are
an EXTRAPOLATION of the hydrate-free interface; the interface after hydrate film formation is not described by this value.
"""
from __future__ import annotations

import functools
import pathlib

import numpy as np
from mh100._lazy import lazy

pd = lazy("pandas")

DATA = pathlib.Path(__file__).resolve().parents[3] / "config" / "validation" / "yasuda2016_ift.csv"
T_REF = 278.15


@functools.lru_cache(maxsize=1)
def data() -> pd.DataFrame:
    return pd.read_csv(DATA, comment="#")


@functools.lru_cache(maxsize=1)
def _columns():
    """The data as plain arrays (read without pandas: the design study needs the fit at import, and pandas takes ~1 s to load)."""
    rows = [line.split(",") for line in DATA.read_text(encoding="utf-8").splitlines() if line.strip() and not line.startswith("#")]
    return {name: np.array([float(r[i]) for r in rows[1:]]) for i, name in enumerate(rows[0])}


@functools.lru_cache(maxsize=1)
def fit():
    d = _columns()
    sig = d["sigma_N_m"]
    X = np.c_[np.ones(len(sig)), d["P_kPa"] / 1e3, d["T_K"] - T_REF]
    w = 1.0 / d["u95_N_m"] ** 2
    XtW = X.T * w
    A = XtW @ X
    beta = np.linalg.solve(A, XtW @ sig)
    r = sig - X @ beta
    s2 = (w * r**2).sum() / (len(sig) - 3)
    cov = np.linalg.inv(A) * s2
    return {"beta": beta, "cov": cov, "rms": float(np.sqrt((r**2).mean())), "max_abs": float(np.abs(r).max()), "n": len(sig)}


def sigma(p_pa: float, t_k: float) -> float:
    """Methane-water interfacial tension [N/m]."""
    b = fit()["beta"]
    return float(b[0] + b[1] * p_pa / 1e6 + b[2] * (t_k - T_REF))


def sigma_std_error(p_pa: float, t_k: float) -> float:
    """1-sigma standard error of the fitted mean [N/m] (excludes the ~2.5 mN/m single-point measurement uncertainty)."""
    x = np.array([1.0, p_pa / 1e6, t_k - T_REF])
    return float(np.sqrt(x @ fit()["cov"] @ x))


def in_measured_envelope(p_pa: float, t_k: float) -> bool:
    d = data()
    near = d[(d.T_K - t_k).abs() <= 2.6]
    return bool(len(near)) and near.P_kPa.min() * 1e3 <= p_pa <= near.P_kPa.max() * 1e3
