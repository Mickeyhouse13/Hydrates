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


def run(scenario: str, render=True, objective: str = "10x"):
    """Rev A PRIMARY = 10x MPlanN (published) + T2 cartridge; objective='50x' builds the PROVISIONAL 50x variant (focus/WD/cover correction unvalidated).
    scenario 'A' = active 363 um coated OD; 'B' = legacy 393 um sensitivity only (not active)."""
    p = Params.for_objective(objective, od_scenario=scenario)
    tag = f"scenario{scenario}" + ("" if objective == "10x" else f"_{objective}_provisional")
    parts = A.build_parts(p)
    inter = A.interference(parts)
    cone = A.cone_vignetting(p, parts)
    barrel = A.barrel_collisions(p, parts)
    clr = A.clearance_summary(p, parts)
    A.export(p, parts, tag=tag)
    df = pd.DataFrame(A.schedule(p, parts))
    OUTC.mkdir(parents=True, exist_ok=True)
    df.to_csv(OUTC / f"cad_dimension_schedule_{tag}.csv", index=False)
    pd.DataFrame(p.as_table(), columns=["parameter", "value"]).to_csv(OUTC / f"cad_parameter_table_{tag}.csv", index=False)
    if render:
        views.render_all(p, parts, tag=tag)
    res = {"scenario": scenario, "objective": objective, "thermal_topology": p.thermal_topology, "n_parts": len(parts), "interference": inter, "cone_vignetting": cone,
           "barrel_collisions": barrel, "clearance": clr, "provisional_items": PROVISIONAL,
           "status": "PRELIMINARY: OD provisional (363 um coated); groove/ferrule/seal/cartridge details provisional; no tolerances; not for fabrication"}
    (OUTC / f"cad_checks_{tag}.json").write_text(json.dumps(res, indent=2, default=str), encoding="utf-8")
    return res


VARIANTS = (("A", "10x"), ("B", "10x"), ("A", "50x"))


def main(clean=True):
    from . import clean as C
    expected, variants = set(), []
    for s, obj in VARIANTS:
        r = run(s, objective=obj)
        tag = f"scenario{s}" + ("" if obj == "10x" else f"_{obj}_provisional")
        parts = A.build_parts(Params.for_objective(obj, od_scenario=s))
        exp = C.expected_files(tag, [x.name for x in parts])
        for v in exp.values():
            expected.update(v)
        variants.append({"tag": tag, "scenario": s, "objective": obj, "thermal_topology": r["thermal_topology"], "n_parts": r["n_parts"]})
        print(s, obj, "parts:", r["n_parts"], "| interference:", r["interference"], "| cone hits:", r["cone_vignetting"],
              "| barrel hits:", r["barrel_collisions"], "| clearance:", {k: round(v, 3) if isinstance(v, float) else v for k, v in r["clearance"].items()})
    moved = C.archive_stale(expected) if clean else []
    man = C.write_manifest(variants, expected, moved)
    print(f"manifest: {man['n_files']} current files; archived {len(moved)} superseded files to outputs/cad/archive_superseded")


if __name__ == "__main__":
    import sys
    main(clean="--no-clean" not in sys.argv)
