"""Subcooling operating points 30-80 bar abs x dT = 1..5 K from the PRIMARY equilibrium model.

Run: PYTHONPATH=src python -m mh100.validation.subcooling_points   (live P2F in the pinned env, else cached curve)
"""
import pathlib
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

from mh100.calculations import equilibrium as eq

OUT = pathlib.Path(__file__).resolve().parents[3] / "outputs"
(OUT / "calculations").mkdir(parents=True, exist_ok=True)
(OUT / "plots").mkdir(parents=True, exist_ok=True)
PRESSURES_BAR = tuple(range(30, 81, 5))
SUBCOOLING_K = (1, 2, 3, 4, 5)


def operating_points(model=None):
    model = model or eq.primary_model()
    chen = eq.chen2017_measured()
    rows = []
    for Pb in PRESSURES_BAR:
        P = Pb * 1e5
        te = model.t_eq(P)
        for dT in SUBCOOLING_K:
            tf = te - dT
            row = {"P_bar_abs": Pb, "Teq_K": round(te, 3), "Teq_C": round(te - 273.15, 3), "dT_sub_K": dT,
                   "T_fluid_K": round(tf, 3), "T_fluid_C": round(tf - 273.15, 3),
                   "below_273.15K_ice_risk": bool(eq.below_freezing(tf)),
                   "model": model.name, "validation_status": eq.VALIDATION_STATUS}
            if chen.p_min <= P <= chen.p_max:
                row["Teq_Chen2017_interp_K"] = round(chen.t_eq(P), 3)
                row["Teq_model_minus_Chen_K"] = round(te - chen.t_eq(P), 3)
            rows.append(row)
    return pd.DataFrame(rows)


def main():
    model = eq.primary_model()
    df = operating_points(model)
    df.to_csv(OUT / "calculations" / "subcooling_operating_points.csv", index=False)
    print(f"Model: {model.name}\nStatus: {eq.VALIDATION_STATUS}")
    pv = df.pivot(index="P_bar_abs", columns="dT_sub_K", values="T_fluid_C")
    pv.insert(0, "Teq_C", df.groupby("P_bar_abs").Teq_C.first())
    print("\nT_fluid [degC] for dT_sub = 1..5 K (Teq_C = equilibrium):\n" + pv.to_string())
    print("\nOperating points below 273.15 K (ice/supercooling risk):",
          int(df["below_273.15K_ice_risk"].sum()), "of", len(df))

    Pg = np.linspace(30e5, 80e5, 101)
    Tg = np.array([model.t_eq(P) for P in Pg])
    fig, ax = plt.subplots(figsize=(6, 4.5))
    ax.plot(Tg - 273.15, Pg / 1e5, "k-", label="T_eq (Klauda-Sandler, P2F)")
    cm = plt.get_cmap("viridis")
    for i, dT in enumerate(SUBCOOLING_K):
        s = df[df.dT_sub_K == dT]
        ax.plot(s.T_fluid_C, s.P_bar_abs, "o", color=cm(i / 4), ms=4, label=f"dT_sub = {dT} K")
    ax.axvline(0.0, color="b", ls=":", lw=1)
    ax.set(xlabel="T [degC]", ylabel="P [bar abs]", title="Subcooling operating points (UNVERIFIED model status: partial)")
    ax.legend(fontsize=7); fig.tight_layout(); fig.savefig(OUT / "plots" / "subcooling_operating_points.png", dpi=150)


if __name__ == "__main__":
    main()
