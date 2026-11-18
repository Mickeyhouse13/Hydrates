"""Presentation-grade hero renders (views 1, 2, 4, 5 of the MH-100 18-view rendering package).

Distinct from the engineering figures in figures.py/figures2.py/figures3.py: these carry no
dimension lines, callouts or component schedules -- clean full-resolution (3840x2160) shots
in a white "engineering set" background and a dark "presentation set" background, matching
the two deliverable sets the rendering spec asks for. The underlying geometry and camera
logic is shared with figures.py; only the material opacity, resolution and annotation layer
differ.

"Closed" and "closed, opposite side" (views 1-2) use NO alpha overrides and NO hidden parts
-- every part renders at its own PALETTE material opacity, so the enclosure shell/lid/insert
(enclosure_polymer, alpha 1.0) are solid and the window glass is translucent only because
glass genuinely is, not because of a manual override. This is the most literal "complete
closed instrument" available from the current CAD.
"""
from __future__ import annotations

import pathlib

import numpy as np

from . import annot as an, meshes as M, raster as R
from .figures import PRESENTATION_SIZE, P10, SS, OUT, iso_camera

STEM_TITLE = {
    "closed": ("fig01e_assembly_closed", "View 1 - MH-100 Rev A: complete closed instrument (isometric)"),
    "closed_opposite": ("fig01f_assembly_closed_opposite", "View 2 - MH-100 Rev A: complete closed instrument (opposite-side isometric)"),
    "hero_lid_removed": ("fig01g_hero_lid_removed", "View 3 - cartridge and optical region (lid removed)"),
    "hero_transparent": ("fig01h_hero_transparent_enclosure", "View 4 - transparent enclosure: internal thermal assembly"),
    "hero_exploded": ("fig02_hero_exploded", "View 5 - complete exploded mechanical assembly"),
}

FOOTER = ("Presentation render from the committed STEP parts (10x, T2 cartridge, scenario A, "
          "scenarioA coated OD 363 um provisional). Preliminary design, not fabrication-ready.")
FOOTER_PROVISIONAL = (FOOTER + "  Diagonal-hatched parts are provisional/placeholder envelopes "
                       "(unselected hardware or unbuilt geometry) -- not completed engineering designs.")


def _paths(stem):
    OUT.mkdir(parents=True, exist_ok=True)
    return OUT / f"{stem}.png", OUT / f"{stem}.pdf"


def _hero(ms, az_deg, el_deg, stem, title, dark, margin=140, shift=(0, 0)):
    pts = np.vstack([m.V for m in ms])
    cam = iso_camera(pts, az_deg=az_deg, el_deg=el_deg, size=PRESENTATION_SIZE, margin=margin, shift=shift)
    bg = (0.035, 0.04, 0.05) if dark else (1.0, 1.0, 1.0)
    # hatch stays ON (default) even in presentation renders: provisional parts must never look
    # finished, in the engineering set or the premium set -- see Mesh.provisional / meshes.tessellate.
    img = R.render(cam, ms, ss=SS, background=bg)
    stem_full = stem + ("_dark" if dark else "")
    png, pdf = _paths(stem_full)
    footer = FOOTER_PROVISIONAL if any(getattr(m, "provisional", False) for m in ms) else FOOTER
    an.compose(img, cam, None, png, pdf, title=title, footer=footer, dark=dark)
    return png


def closed(dark=False):
    """View 1: complete closed instrument, isometric, no overrides."""
    ms = M.build_meshes(P10, "scenarioA")
    stem, title = STEM_TITLE["closed"]
    return _hero(ms, az_deg=-36, el_deg=27, stem=stem, title=title, dark=dark, margin=160)


def closed_opposite(dark=False):
    """View 2: complete closed instrument, opposite-side isometric (reveals the -Y side:
    dry-N2 purge inlet and PT100 cable exits, vs. the +Y coolant/TEC-power side shown by
    `closed`)."""
    ms = M.build_meshes(P10, "scenarioA")
    stem, title = STEM_TITLE["closed_opposite"]
    return _hero(ms, az_deg=144, el_deg=27, stem=stem, title=title, dark=dark, margin=160)


def hero_lid_removed(dark=False):
    """View 3 presentation hero: same geometry as fig01b (hidden_lid), no callouts, 4K."""
    hide = ("objective_10x_envelope", "enclosure_lid", "lid_port_insert_10x", "enclosure_window",
            "lid_gasket", "notch_seal_upper_inlet", "notch_seal_upper_outlet")
    ms = M.build_meshes(P10, "scenarioA", hide=hide)
    stem, title = STEM_TITLE["hero_lid_removed"]
    return _hero(ms, az_deg=-36, el_deg=27, stem=stem, title=title, dark=dark, margin=160)


def hero_transparent(dark=False):
    """View 4 presentation hero: same geometry as fig01c (transparent), no callouts, 4K."""
    alpha = {"enclosure_lid": 0.10, "lid_port_insert_10x": 0.10, "enclosure_window": 0.10, "enclosure_shell": 0.12}
    hide = ("objective_10x_envelope",)
    ms = M.build_meshes(P10, "scenarioA", alpha_override=alpha, hide=hide)
    stem, title = STEM_TITLE["hero_transparent"]
    return _hero(ms, az_deg=-36, el_deg=27, stem=stem, title=title, dark=dark, margin=160)


def hero_exploded(dark=False):
    """View 5 presentation hero: same exploded offsets as fig2, no numbered schedule, 4K."""
    from .figures import exploded_offsets
    ms = M.build_meshes(P10, "scenarioA", offsets=exploded_offsets(),
                        alpha_override={"enclosure_shell": 0.5, "enclosure_lid": 0.45, "lid_port_insert_10x": 0.45})
    stem, title = STEM_TITLE["hero_exploded"]
    return _hero(ms, az_deg=-46, el_deg=24, stem=stem, title=title, dark=dark, margin=90)


PRESENTATION_VIEWS = {
    "closed": closed,
    "closed_opposite": closed_opposite,
    "hero_lid_removed": hero_lid_removed,
    "hero_transparent": hero_transparent,
    "hero_exploded": hero_exploded,
}


def build_all():
    """Build every presentation view in both white and dark backgrounds."""
    out = {}
    for name, fn in PRESENTATION_VIEWS.items():
        out[name] = fn(dark=False)
        out[f"{name}_dark"] = fn(dark=True)
    return out
