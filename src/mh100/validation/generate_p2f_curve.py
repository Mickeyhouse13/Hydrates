"""Generate the cached P2F Klauda-Sandler CH4 + water curve and provenance. MUST run in the pinned Python 3.12 env:
    .venv312/Scripts/python.exe -m mh100.validation.generate_p2f_curve   (PYTHONPATH=src)
"""
import datetime
import hashlib
import json
import platform
import pathlib
from importlib.metadata import version

import numpy as np
from mh100.calculations import equilibrium as eq

ROOT = pathlib.Path(__file__).resolve().parents[3]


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
    main()
