"""Methane solubility in water from Böttger, Kamps & Maurer 2016 (NIST ThermoML, 14 points at 283.14 and 298.15 K, 1.2-10.4 MPa).

Model (Krichevsky-Kasarnovsky form, molality scale):
    ln( f_CH4 / m ) = ln H(T) + v_inf * (P - p_w) / (R T),   ln H(T) = A + B / T
with f_CH4 = phi(P,T) * P from CoolProp's residual Gibbs energy (pure methane; water in the vapour neglected), v_inf = 35 cm3/mol
(partial molar volume of CH4 in water, literature order; ASSUMED here, the fit absorbs most of its effect at <= 10 MPa).
A and B are fitted to the two isotherms. The operating state 278 K is 5 K BELOW the data: an extrapolation along 1/T, flagged.
Hydrate-region states (P above the three-phase pressure) describe the metastable hydrate-free liquid.
"""
from __future__ import annotations

import functools
import math
import pathlib

import numpy as np

from mh100._lazy import lazy

CP, pd = lazy("CoolProp.CoolProp"), lazy("pandas")

R = 8.314462618
DATA = pathlib.Path(__file__).resolve().parents[3] / "config" / "validation" / "boettger2016_solubility.csv"
V_INF = 35e-6          # m3/mol, ASSUMED order (literature 32-37 cm3/mol near 283-298 K)
MW_W = 0.01801528


def fugacity_pa(p_pa: float, t_k: float) -> float:
    g_res = CP.PropsSI("Gmolar_residual", "T", t_k, "P", p_pa, "Methane")
    return p_pa * math.exp(g_res / (R * t_k))


@functools.lru_cache(maxsize=1)
def data() -> pd.DataFrame:
    return pd.read_csv(DATA, comment="#")


@functools.lru_cache(maxsize=1)
def fit() -> dict:
    d = data()
    y = np.array([math.log(fugacity_pa(p * 1e3, t) / m) - V_INF * p * 1e3 / (R * t) for t, p, m in zip(d.T_K, d.P_kPa, d.m_mol_kg)])
    X = np.c_[np.ones(len(d)), 1.0 / d.T_K]
    w = (d.m_mol_kg / d.u95_mol_kg).to_numpy() ** 2          # relative weights (ln m error ~ u/m)
    A = (X.T * w) @ X
    beta = np.linalg.solve(A, (X.T * w) @ y)
    pred = np.exp(X @ beta)
    m_pred = np.array([fugacity_pa(p * 1e3, t) / h / math.exp(V_INF * p * 1e3 / (R * t)) for t, p, h in zip(d.T_K, d.P_kPa, pred)])
    rel = (m_pred - d.m_mol_kg) / d.m_mol_kg
    return {"A": float(beta[0]), "B": float(beta[1]), "rel_rms": float(np.sqrt((rel**2).mean())), "rel_max": float(np.abs(rel).max()), "n": len(d)}


def henry_pa_kg_per_mol(t_k: float) -> float:
    f = fit()
    return math.exp(f["A"] + f["B"] / t_k)


def molality(p_pa: float, t_k: float) -> float:
    """mol CH4 per kg water at saturation (hydrate-free liquid)."""
    return fugacity_pa(p_pa, t_k) / henry_pa_kg_per_mol(t_k) / math.exp(V_INF * p_pa / (R * t_k))


def mole_fraction(p_pa: float, t_k: float) -> float:
    m = molality(p_pa, t_k)
    return m / (m + 1.0 / MW_W)


def concentration_mol_m3(p_pa: float, t_k: float, rho_w: float = 1000.0) -> float:
    return molality(p_pa, t_k) * rho_w


def is_extrapolated(t_k: float) -> bool:
    d = data()
    return not (d.T_K.min() - 0.5 <= t_k <= d.T_K.max() + 0.5)
