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

STEPS = ["fig1", "fig1b", "fig1c", "fig1d", "fig2", "fig3", "fig4", "fig5", "fig6", "fig7", "fig8", "fig9",
         "fig10", "fig11", "fig12", "fig13", "fig14", "fig15",
         "pres1", "pres2", "pres3", "pres4", "pres5", "glb", "viewer", "schedule", "index", "pdf"]
# pres1-5 = presentation hero set (figures4.py), each rendered white + dark, 4K: views 1,2,3,4,5
# of the 18-view spec. Slow (~2.5 min each x2 colors); run selectively while iterating.
PRESENTATION_STEPS = {"pres1": "closed", "pres2": "closed_opposite", "pres3": "hero_lid_removed",
                       "pres4": "hero_transparent", "pres5": "hero_exploded"}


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
    if step in ("fig1", "fig1b", "fig1c", "fig1d"):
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
    if step == "fig7":
        return F3.fig7()
    if step in ("fig8", "fig9"):
        from . import figures5 as F5
        return getattr(F5, step)()
    if step in ("fig10", "fig11", "fig12", "fig13"):
        from . import figures6 as F6
        return getattr(F6, step)()
    if step in ("fig14", "fig15"):
        from . import figures7 as F7
        return getattr(F7, step)()
    if step in PRESENTATION_STEPS:
        from . import figures4 as F4
        fn = getattr(F4, PRESENTATION_STEPS[step])
        p_white = fn(dark=False)
        p_dark = fn(dark=True)
        return f"{p_white.name}, {p_dark.name}"
    if step == "glb":
        from . import glb
        return glb.export()
    if step == "viewer":
        from . import viewer
        return viewer.build()
    if step == "schedule":
        from . import schedule_doc
        return schedule_doc.write()
    if step == "index":
        from . import rendering_index
        return rendering_index.write()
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
