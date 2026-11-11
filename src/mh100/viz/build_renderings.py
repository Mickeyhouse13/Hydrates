"""Regenerate every 3D design-review figure: `PYTHONPATH=src python -m mh100.viz.build_renderings [fig1 fig1b fig1c fig2 fig3 fig4 fig5 fig6 glb schedule pdf]`.
Set MH100_SS=1 for quick previews (default supersampling 2)."""
from __future__ import annotations

import sys
import time

STEPS = ["fig1", "fig1b", "fig1c", "fig1d", "fig2", "fig3", "fig4", "fig5", "fig6", "glb", "schedule", "pdf"]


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
    steps = list(argv if argv else sys.argv[1:]) or STEPS
    for s in steps:
        t = time.time()
        print(s, run(s), f"{time.time() - t:.1f}s", flush=True)


if __name__ == "__main__":
    main()
