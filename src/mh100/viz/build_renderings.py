"""Regenerate every 3D design-review figure: `PYTHONPATH=src python -m mh100.viz.build_renderings [fig1 fig1b fig1c fig2 fig3 fig4 fig5 fig6 glb schedule pdf]`.
Set MH100_SS=1 for quick previews (default supersampling 2).

Every run first checks outputs/cad/MANIFEST.json against the current parametric CAD source
(mh100.cad.check_stale) and refuses to render from stale geometry.  This guards against the
failure mode found 2026-11-16: `viz/meshes.py` reads committed STEP files and never notices
if the CadQuery source moved on without a `python -m mh100.cad.build` regen.  Pass
--allow-stale to render anyway (e.g. while iterating on camera/annotation code where the
underlying geometry doesn't matter yet); never use it for a deliverable rendering."""
from __future__ import annotations

import sys
import time

STEPS = ["fig1", "fig1b", "fig1c", "fig1d", "fig2", "fig3", "fig4", "fig5", "fig6", "glb", "schedule", "pdf"]


def _check_geometry_fresh(allow_stale: bool):
    from mh100.cad import check_stale as S
    r = S.check()
    if not r["stale"]:
        print(f"[stale-check] CAD outputs current (manifest commit "
              f"{(r['manifest_commit'] or '?')[:7]}).", flush=True)
        return
    msg = "\n".join(f"  - {reason}" for reason in r["reasons"])
    if allow_stale:
        print(f"[stale-check] WARNING -- rendering from STALE geometry (--allow-stale set):\n{msg}", flush=True)
        return
    raise SystemExit(
        f"[stale-check] REFUSING to render: CAD geometry is stale.\n{msg}\n\n"
        f"Run:  PYTHONPATH=src python -m mh100.cad.build\n"
        f"then re-run this command.  (Pass --allow-stale to override, not for deliverables.)"
    )


def run(step):
    from . import figures as F, figures2 as F2, figures3 as F3
    if step.startswith("fig1"):
        return F.fig1({"fig1": "main", "fig1b": "hidden_lid", "fig1c": "transparent", "fig1d": "unlabeled"}[step])
    if step == "fig2":
        return F.fig2()
    if step == "fig3":
        return F2.fig3()
    if step in ("fig4", "fig5"):
        return getattr(F3, step)()
    if step == "fig6":
        from . import system_diagram
        return system_diagram.build()
    if step == "glb":
        from . import glb
        return glb.export()
    if step == "schedule":
        from . import schedule_doc
        return schedule_doc.write()
    if step == "pdf":
        from . import review_pdf
        return review_pdf.build()
    raise SystemExit(f"unknown step {step}")


def main(argv=None):
    args = list(argv if argv else sys.argv[1:])
    allow_stale = "--allow-stale" in args
    args = [a for a in args if a != "--allow-stale"]
    steps = args or STEPS
    _check_geometry_fresh(allow_stale)
    for s in steps:
        t = time.time()
        print(s, run(s), f"{time.time() - t:.1f}s", flush=True)


if __name__ == "__main__":
    main()
