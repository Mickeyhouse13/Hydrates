"""Build, check and export the Rev A preliminary assembly for both OD scenarios.
Run (CAD env):  set PYTHONPATH=src && .venv-cad\\Scripts\\python -m mh100.cad.build
"""
import json
import pathlib

import pandas as pd

from . import assembly as A
from .parameters import Params, PROVISIONAL
from . import views

OUTC = A.ROOT / "outputs" / "calculations"


def run(scenario: str, render=True):
    p = Params(od_scenario=scenario)
    parts = A.build_parts(p)
    inter = A.interference(parts)
    cone = A.cone_vignetting(p, parts)
    barrel = A.barrel_collisions(p, parts)
    clr = A.clearance_summary(p, parts)
    A.export(p, parts, tag=f"scenario{scenario}")
    df = pd.DataFrame(A.schedule(p, parts))
    OUTC.mkdir(parents=True, exist_ok=True)
    df.to_csv(OUTC / f"cad_dimension_schedule_scenario{scenario}.csv", index=False)
    pd.DataFrame(p.as_table(), columns=["parameter", "value"]).to_csv(OUTC / f"cad_parameter_table_scenario{scenario}.csv", index=False)
    if render:
        views.render_all(p, parts, tag=f"scenario{scenario}")
    res = {"scenario": scenario, "n_parts": len(parts), "interference": inter, "cone_vignetting": cone,
           "barrel_collisions": barrel, "clearance": clr, "provisional_items": PROVISIONAL,
           "status": "PRELIMINARY: OD unconfirmed; groove/fittings/seals provisional; no tolerances; not for fabrication"}
    (OUTC / f"cad_checks_scenario{scenario}.json").write_text(json.dumps(res, indent=2, default=str), encoding="utf-8")
    return res


if __name__ == "__main__":
    for s in ("A", "B"):
        r = run(s)
        print(s, "parts:", r["n_parts"], "| interference:", r["interference"], "| cone hits:", r["cone_vignetting"],
              "| barrel hits:", r["barrel_collisions"], "| clearance:", {k: round(v, 3) if isinstance(v, float) else v for k, v in r["clearance"].items()})
