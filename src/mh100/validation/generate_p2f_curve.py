"""Generate the cached P2F Klauda-Sandler gas + water curves and provenance. MUST run in the pinned Python 3.12 env:
    .venv312/Scripts/python.exe -m mh100.validation.generate_p2f_curve [CH4|CO2]   (PYTHONPATH=src)
"""
import sys
import datetime
import hashlib
import json
import platform
import pathlib
from importlib.metadata import version

import numpy as np
from mh100.calculations import equilibrium as eq

ROOT = pathlib.Path(__file__).resolve().parents[3]


def main_co2(step_bar=0.5):
    """CO2 + water, L-H-V only: from just above the ice point to just below the Q2 quadruple point (eq.CO2_P_RANGE_BAR)."""
    lo, hi = eq.CO2_P_RANGE_BAR
    m = eq.P2FKlaudaSandler(component_id=eq.CO2_ID)
    m.p_min, m.p_max = lo * 1e5, hi * 1e5
    P = np.arange(lo, hi + 1e-9, step_bar) * 1e5
    T = np.array([m.t_eq(p) for p in P])
    assert np.all(np.diff(T) > 0), "T_eq must increase with P"
    assert T.min() > eq.WATER_FREEZE_K, "the low end must stay above the ice point"
    # a smooth curve: a point off the branch shows as a kink much larger than the curve's own bending
    d2 = np.abs(np.diff(T, 2))
    assert d2.max() < 0.02, f"kink of {d2.max():.3f} K near {P[int(d2.argmax()) + 1] / 1e5:.1f} bar: an off-branch root"
    eq.CO2_CACHE_CSV.write_text("T_K,P_Pa\n" + "".join(f"{t:.4f},{p:.1f}\n" for t, p in zip(T, P)), encoding="utf-8")
    meta = {
        "source": "p2f-HydrateCalcLib Klauda-Sandler, pure CO2 vapour + pure liquid water (L-H-V, structure I)",
        "generated_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
        "p2f_version": version("p2f-HydrateCalcLib"),
        "thermo": version("thermo"), "numpy": version("numpy"), "scipy": version("scipy"),
        "python": platform.python_version(),
        "call": "model.KlaudaSandler2003([7],[1.0],'P',temperature=guess,pressure=P_Pa)  # component ID 7 = CO2",
        "assumptions": ["pure CO2 vapour (y_CO2=1)", "lower bound 15 bar: at 14.0 bar the solver gave an off-branch root", "pure water, no salts/inhibitors", "absolute pressure in Pa",
                        "3 independent initial guesses must agree within 2 mK", "structure I, L-H-V only",
                        "upper bound below the Q2 quadruple point (~283 K, ~45 bar): above it CO2 is liquid and L-H-V does not apply",
                        "bulk water: no confinement (pore) correction"],
        "p_range_bar": [lo, hi], "step_bar": step_bar, "n_points": int(len(P)),
        "licence_note": "p2f-HydrateCalcLib is CC-BY-SA-4.0; this table is tagged as derived output, cite Kunneman & Sum 2025",
        "validation_status": eq.CO2_VALIDATION_STATUS,
    }
    eq.CO2_CACHE_JSON.write_text(json.dumps(meta, indent=2), encoding="utf-8")
    print(f"wrote {len(P)} CO2 points {lo}-{hi} bar; T_eq {T.min():.3f}-{T.max():.3f} K")


def main(p_lo_bar=28.0, p_hi_bar=95.0, step_bar=0.5):
    m = eq.P2FKlaudaSandler()
    P = np.arange(p_lo_bar, p_hi_bar + 1e-9, step_bar) * 1e5
    T = np.array([m.t_eq(p) for p in P])
    assert np.all(np.diff(T) > 0), "T_eq must increase with P"
    eq.CACHE_CSV.write_text("T_K,P_Pa\n" + "".join(f"{t:.4f},{p:.1f}\n" for t, p in zip(T, P)), encoding="utf-8")
    meta = {
        "source": "p2f-HydrateCalcLib Klauda-Sandler, pure CH4 vapour + pure liquid water (L-H-V, structure I)",
        "generated_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
        "p2f_version": version("p2f-HydrateCalcLib"),
        "thermo": version("thermo"), "numpy": version("numpy"), "scipy": version("scipy"),
        "python": platform.python_version(),
        "call": "model.KlaudaSandler2003([1],[1.0],'P',temperature=guess,pressure=P_Pa)  # component ID 1 = CH4",
        "assumptions": ["pure methane vapour (y_CH4=1)", "pure water, no salts/inhibitors", "absolute pressure in Pa",
                        "3 independent initial guesses must agree within 2 mK", "structure I, L-H-V only"],
        "p_range_bar": [p_lo_bar, p_hi_bar], "step_bar": step_bar, "n_points": int(len(P)),
        "licence_note": "p2f-HydrateCalcLib is CC-BY-SA-4.0; this table is tagged as derived output, cite Kunneman & Sum 2025",
        "validation_status": eq.VALIDATION_STATUS,
    }
    eq.CACHE_JSON.write_text(json.dumps(meta, indent=2), encoding="utf-8")
    print(f"wrote {len(P)} points {p_lo_bar}-{p_hi_bar} bar; T_eq {T.min():.3f}-{T.max():.3f} K")


if __name__ == "__main__":
    main_co2() if (sys.argv[1:] or ["CH4"])[0].upper() == "CO2" else main()
