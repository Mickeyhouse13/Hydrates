"""Validate the primary equilibrium model against published experimental CH4 + water L-H-V data.

Run in the pinned env:  PYTHONPATH=src .venv312/Scripts/python.exe -m mh100.validation.equilibrium_validation
Writes outputs/calculations/equilibrium_validation*.csv|json and outputs/plots/equilibrium_pt_curve.png.

DATASETS (status is explicit; nothing is called 'verified' unless every required dataset was compared):
  chen2017_measured  Chen, Pinho, Hartman, Lab Chip 2017 Table 1 (microscopy, +/-0.01 K repeatability, 6 points)  USED
  nist156_via_chen   NIST SRD #156 values as printed in the same table (6 points)                                USED (second experimental compilation; NOT independent of CSMGem/literature but independent of the model)
  boettger2016       Boettger, Kamps, Maurer, Fluid Phase Equilib. 407 (2016) 209-216, doi:10.1016/j.fluid.2015.03.041
                     Table 3, 13 points, 274.19-285.14 K (sigma_T 0.05 K, sigma_p ~0.1 %)  USED (independent, new measurements)
  csmgem             NOT AVAILABLE (licensed software).
"""
import json
import pathlib
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

from mh100.calculations import equilibrium as eq

ROOT = pathlib.Path(__file__).resolve().parents[3]
OUT = ROOT / "outputs"
(OUT / "calculations").mkdir(parents=True, exist_ok=True)
(OUT / "plots").mkdir(parents=True, exist_ok=True)
BOETTGER_CSV = ROOT / "config" / "validation" / "boettger2016_vlh.csv"  # columns T_K,P_Pa ; drop file here to activate


def datasets():
    ds = {"boettger2016": eq.boettger2016(), "chen2017_measured": eq.chen2017_measured(), "nist156_via_chen": eq.nist156()}
    status = {k: "used" for k in ds}
    status["csmgem"] = "NOT AVAILABLE (licensed software)"
    return ds, status


def p_model_at_T(model, T, lo=28e5, hi=95e5):
    """Model equilibrium pressure at temperature T (inverse of t_eq), by root finding."""
    from scipy.optimize import brentq
    return brentq(lambda P: model.t_eq(P) - T, lo, hi, xtol=1.0)


def errors(model, ds):
    rows = []
    for name, d in ds.items():
        for T, P in zip(d.T, d.P):
            row = {"dataset": name, "P_bar": P / 1e5, "T_exp_K": T}
            try:
                tm = model.t_eq(P)
                pm = p_model_at_T(model, T)
            except ValueError as e:  # outside model/cache range: report, do not hide
                rows.append(row | {"T_model_K": float("nan"), "error_K": float("nan"), "dP_rel_pct": float("nan"), "note": str(e)[:60]})
                continue
            rows.append(row | {"T_model_K": round(tm, 3), "error_K": round(tm - T, 3), "dP_rel_pct": round(100 * (pm - P) / P, 2)})
    return pd.DataFrame(rows)


def summarize(df):
    out = {}
    for name, g in df.groupby("dataset"):
        g = g.dropna(subset=["error_K"])
        e = g.error_K.to_numpy()
        dp = g.dP_rel_pct.to_numpy()
        out[name] = {"n": int(len(e)), "bias_K": float(e.mean()), "MAE_K": float(np.abs(e).mean()),
                     "RMSE_K": float(np.sqrt((e**2).mean())), "max_abs_K": float(np.abs(e).max()),
                     "pressure_equiv_bias_pct": float(dp.mean()), "pressure_equiv_MAE_pct": float(np.abs(dp).mean()),
                     "pressure_equiv_max_abs_pct": float(np.abs(dp).max())}
    return out


def boettger_fit_comparison(model):
    """Model vs Boettger's own correlation eq.(1) (his fit of his data; mean/max abs dev 0.034/0.076 MPa)."""
    T = np.linspace(274.5, 285.0, 22)
    dp = np.array([(p_model_at_T(model, t) - eq.boettger2016_eq1(t)) / 1e6 for t in T])
    return {"T_range_K": [float(T[0]), float(T[-1])], "mean_abs_dP_MPa": float(np.abs(dp).mean()),
            "max_abs_dP_MPa": float(np.abs(dp).max()), "bias_dP_MPa": float(dp.mean())}


def solver_robustness(live):
    """Same root from widely different initial guesses (library solves with fsolve; guess-dependence is a risk)."""
    rows = []
    for P in (30e5, 50e5, 80e5):
        for g in (270.0, 273.5, 276.0, 280.0, 284.0, 290.0):
            try:
                rows.append({"P_bar": P / 1e5, "guess_K": g, "T_K": live._solve(P, g)})
            except eq.EquilibriumError as e:
                rows.append({"P_bar": P / 1e5, "guess_K": g, "T_K": float("nan"), "note": "REJECTED: " + str(e)[:70]})
    return pd.DataFrame(rows)


def main():
    ds, status = datasets()
    try:
        live = eq.P2FKlaudaSandler()
        model, mode = live, f"live p2f-HydrateCalcLib {live.version}"
    except eq.EquilibriumError as e:
        live, model, mode = None, eq.CachedCurve(), f"cached curve (live unavailable: {e})"
    print(f"Model: {model.name} [{mode}]")
    df = errors(model, ds)
    df.to_csv(OUT / "calculations" / "equilibrium_validation_points.csv", index=False)
    summ = summarize(df)

    # reference scale: disagreement between the two experimental compilations at the same pressures
    a, b, c = ds["chen2017_measured"], ds["nist156_via_chen"], ds["boettger2016"]
    exp_gap = np.array([a.t_eq(P) - b.t_eq(P) for P in a.P])
    summ["experimental_scatter_chen_minus_nist_K"] = {"mean": float(exp_gap.mean()), "max_abs": float(np.abs(exp_gap).max())}
    inside = [P for P in a.P if c.p_min <= P <= c.p_max]
    gapb = np.array([c.t_eq(P) - a.t_eq(P) for P in inside])
    summ["experimental_scatter_boettger_minus_chen_K"] = {"n": len(inside), "mean": float(gapb.mean()), "max_abs": float(np.abs(gapb).max())}

    extra = {"boettger_own_fit_comparison": boettger_fit_comparison(model)}
    if live is not None:
        rob = solver_robustness(live)
        rob.to_csv(OUT / "calculations" / "equilibrium_solver_robustness.csv", index=False)
        spread = rob.groupby("P_bar").T_K.agg(lambda s: float(s.max() - s.min()))
        extra["guesses_rejected_by_wrapper"] = rob[rob.T_K.isna()][["P_bar", "guess_K"]].to_dict("records")
        extra["solver_guess_spread_K"] = {str(k): float(v) for k, v in spread.items()}
        cached = eq.CachedCurve()
        offgrid = [31.3e5, 44.7e5, 57.9e5, 66.1e5, 73.3e5, 79.4e5, 88.2e5]
        d = [abs(cached.t_eq(P) - live.t_eq(P)) for P in offgrid]
        extra["cache_vs_live_max_abs_K_offgrid"] = float(max(d))
        extra["library_version"] = live.version

    result = {"model": model.name, "mode": mode, "dataset_status": status, "metrics": summ, **extra,
              "validation_status": eq.VALIDATION_STATUS,
              "not_compared": [k for k, v in status.items() if v != "used"]}
    (OUT / "calculations" / "equilibrium_validation.json").write_text(json.dumps(result, indent=2), encoding="utf-8")

    print(df.to_string(index=False))
    print(json.dumps({k: v for k, v in result.items() if k in ("metrics", "boettger_own_fit_comparison", "guesses_rejected_by_wrapper", "solver_guess_spread_K", "cache_vs_live_max_abs_K_offgrid", "not_compared")}, indent=1))

    # P-T curve and residuals
    Pg = np.linspace(29e5, 89e5, 121)
    Tg = np.array([model.t_eq(P) for P in Pg])
    fig, ax = plt.subplots(1, 2, figsize=(10, 4), gridspec_kw={"width_ratios": [1.6, 1]})
    ax[0].plot(Tg, Pg / 1e5, "k-", label="Klauda-Sandler (P2F)")
    Tb = np.linspace(274.19, 285.14, 50); ax[0].plot(Tb, [eq.boettger2016_eq1(t) / 1e5 for t in Tb], "r--", lw=0.8, label="Boettger eq.(1)")
    for name, mk in (("boettger2016", "^"), ("chen2017_measured", "o"), ("nist156_via_chen", "s")):
        ax[0].plot(ds[name].T, ds[name].P / 1e5, mk, mfc="none", label=name)
    ax[0].axvline(273.15, color="b", ls=":", lw=1); ax[0].text(273.2, 30, "273.15 K", color="b", fontsize=8)
    ax[0].set(xlabel="T [K]", ylabel="P [bar abs]", title="CH4 + pure water, L-H-V"); ax[0].legend(fontsize=8)
    for name, mk in (("boettger2016", "^"), ("chen2017_measured", "o"), ("nist156_via_chen", "s")):
        g = df[df.dataset == name]
        ax[1].plot(g.P_bar, g.error_K, mk + "-", mfc="none", label=name)
    ax[1].axhline(0, color="k", lw=0.8)
    ax[1].set(xlabel="P [bar abs]", ylabel="T_model - T_exp [K]", title="Residuals"); ax[1].legend(fontsize=8)
    fig.tight_layout(); fig.savefig(OUT / "plots" / "equilibrium_pt_curve.png", dpi=150)


if __name__ == "__main__":
    main()
