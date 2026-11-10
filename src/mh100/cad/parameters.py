"""MH-100 Rev A CAD parameters (mm). Every dimension that is not manufacturer-verified is flagged.

Coordinate system (fixed): X along the capillary, flow from -X (inlet) to +X (outlet); Y across; Z up.
Origin = capillary centreline at the middle of the cooled length. All other z-levels are derived from it.

The TSU finished OD is UNCONFIRMED (Molex datasheet ambiguous): the model is built for BOTH scenarios
  A: datasheet OD 363 um is the coated OD  -> silica 333 um, finished 363 um
  B: datasheet OD 363 um is bare silica    -> silica 363 um, finished 393 um
and sizes every OD-dependent feature (groove, bores, cover height) from the LARGER-OD bound of the chosen scenario.
Those features are PROVISIONAL placeholders: do not release groove, ferrule or seal drawings.
"""
from __future__ import annotations

import dataclasses
import math
from dataclasses import dataclass, field

from mh100.calculations import optics as o


@dataclass(frozen=True)
class Params:
    # ---- capillary (Molex TSU100375, datasheet 987651-3471) ----
    capillary_id: float = 0.100
    capillary_id_tol: float = 0.004
    datasheet_od: float = 0.363
    od_tol: float = 0.010
    coating: float = 0.015                      # per side, nominal
    od_scenario: str = "A"                      # "A" coated OD | "B" bare silica; UNCONFIRMED
    capillary_total_length: float = 200.0       # proposed
    cooled_length: float = 50.0                 # proposed
    visible_length: float = 27.0                # vignetting-free scan length supported by the 30 mm opening at NA 0.65 (derived, see scan_limit_frame)
    # ---- optical window (proposed, unvalidated) ----
    window_length: float = 30.0
    window_width: float = 8.0
    cover_thickness: float = 0.5                # within 0-1.2 mm collar range
    cover_margin: float = 5.0                   # glass overhang beyond the opening, each side
    cover_gap: float = 0.0                      # air gap capillary top -> cover bottom (best case)
    # ---- thermal stack (proposed envelopes; TEC NOT selected) ----
    rail_margin: float = 10.0                   # rail length = cooled_length + margin  (60 mm)
    rail_width: float = 12.0
    rail_thickness: float = 4.0
    groove_clearance: float = 0.05              # each side beyond the larger finished OD (provisional)
    groove_depth_fraction: float = 0.6          # of the larger finished OD (provisional; partial contact)
    tec_size: tuple = (60.0, 30.0, 3.5)         # generic envelope, not a selected module
    heat_block: tuple = (60.0, 30.0, 6.0)       # heat-rejection interface placeholder
    insulation_plate_t: float = 2.0
    insulation_thickness: float = 6.0           # DECISION: 6 mm closed-cell AF/ArmaFlex (k 0.036 W/m.K) laterally around the cold stack; grade/installation to verify
    insulation_length: float = 100.0            # along X (posts abut at +/-50 mm)
    # ---- base (proposed) ----
    base: tuple = (120.0, 70.0, 8.0)
    # ---- retaining frame / enclosure ----
    frame_width: float = 24.0
    frame_thickness: float = 1.6
    enclosure_wall: float = 2.0
    enclosure_lid_thickness: float = 1.5
    enclosure_lid_gap: float = 0.5              # frame top -> lid bottom
    enclosure_window_glass: float = 0.5
    enclosure_inset: float = 2.0                # shell outer = base - 2*inset
    enclosure_slot_open_top: bool = True        # open-top end notches allow vertical cartridge removal (closed slots trap the capillary)
    # ---- supports / fittings (simplified, provisional) ----
    post_x: float = 52.0
    post_size: tuple = (4.0, 6.0)
    bracket_length: float = 45.0                # beyond each base end
    fitting_block: tuple = (16.0, 12.0, 10.0)
    fitting_x_inner: float = 86.0
    tee_block: tuple = (10.0, 10.0, 10.0)
    tube_od: float = 1.5875                     # 1/16 in reference tubing
    tube_stub: float = 18.0
    warm_block: tuple = (30.0, 12.0, 8.0)
    # ---- objective: Olympus LCPLN50XIR (user-supplied from Evident/Edmund listings) ----
    obj_wd_min: float = o.OBJ_WD_GLASS_MM[0]
    obj_barrel_d: float = o.OBJ_BARREL_D_MAX_MM
    obj_margin: float = 1.0                     # UNKNOWN safe margin; placeholder

    # ---------------- derived ----------------
    def __post_init__(self):
        if self.od_scenario not in ("A", "B"):
            raise ValueError("od_scenario must be 'A' or 'B'")
        if self.capillary_id <= 0 or self.capillary_id >= self.silica_od:
            raise ValueError("capillary_id must be >0 and < silica_od")
        if self.rail_length < self.window_length + 2.0:
            raise ValueError("rail too short for the optical window")

    @property
    def insulation_outer(self):
        """(x, y) footprint of the lateral insulation: fixed length along X, TEC width + 2 x thickness across Y."""
        return (self.insulation_length, self.tec_size[1] + 2 * self.insulation_thickness)

    @property
    def silica_od(self):
        return self.datasheet_od - 2 * self.coating if self.od_scenario == "A" else self.datasheet_od

    @property
    def finished_od(self):
        return self.datasheet_od if self.od_scenario == "A" else self.datasheet_od + 2 * self.coating

    @property
    def finished_od_max(self):
        return self.finished_od + self.od_tol

    @property
    def r_max(self):
        return self.finished_od_max / 2

    @property
    def rail_length(self):
        return self.cooled_length + self.rail_margin

    @property
    def groove_width(self):
        return self.finished_od_max + 2 * self.groove_clearance

    @property
    def groove_depth(self):
        return self.groove_depth_fraction * self.finished_od_max

    # z-levels (mm); centreline z = 0
    @property
    def z_groove_bottom(self):
        return -(self.r_max + self.groove_clearance)

    @property
    def z_rail_top(self):
        return self.z_groove_bottom + self.groove_depth

    @property
    def z_rail_bottom(self):
        return self.z_rail_top - self.rail_thickness

    @property
    def z_tec_bottom(self):
        return self.z_rail_bottom - self.tec_size[2]

    @property
    def z_heat_bottom(self):
        return self.z_tec_bottom - self.heat_block[2]

    @property
    def z_ins_bottom(self):
        return self.z_heat_bottom - self.insulation_plate_t

    @property
    def z_base_top(self):
        return self.z_ins_bottom

    @property
    def z_base_bottom(self):
        return self.z_base_top - self.base[2]

    @property
    def z_cover_bottom(self):
        return self.r_max + self.cover_gap

    @property
    def z_cover_top(self):
        return self.z_cover_bottom + self.cover_thickness

    @property
    def z_frame_top(self):
        return self.z_rail_top + self.frame_thickness

    @property
    def z_lid_bottom(self):
        return self.z_frame_top + self.enclosure_lid_gap

    @property
    def z_lid_top(self):
        return self.z_lid_bottom + self.enclosure_lid_thickness

    @property
    def z_front_lens(self):
        """Conservative front-lens plane: cover top + minimum published WD."""
        return self.z_cover_top + self.obj_wd_min

    @property
    def cover_retention(self):
        """Frame material above the cover top (holds the cover down). Minimum acceptable value is an UNKNOWN placeholder (0.5 mm)."""
        return self.z_frame_top - self.z_cover_top

    @property
    def cone_tan(self):
        return math.tan(math.asin(o.OBJ_NA))

    def cone_radius_at_z(self, z):
        """Conservative air-cone radius at height z above the focus (capillary centreline)."""
        return z * self.cone_tan

    @property
    def scan_limit_frame(self):
        """Longest vignetting-free scan length through the retaining-frame opening (NA 0.65, top of frame)."""
        return self.window_length - 2 * self.cone_radius_at_z(self.z_frame_top)

    @property
    def window_length_for_visible(self):
        """Frame opening length needed for the full visible_length to be vignetting-free."""
        return self.visible_length + 2 * self.cone_radius_at_z(self.z_frame_top)

    @property
    def lid_opening_length(self):
        return self.visible_length + 2 * self.cone_radius_at_z(self.z_lid_top) + 1.0

    @property
    def lid_opening_width(self):
        return max(self.window_width, 2 * self.cone_radius_at_z(self.z_lid_top) + 2.0)

    @property
    def total_glass_in_path(self):
        return self.cover_thickness + self.enclosure_window_glass

    def replace(self, **kw) -> "Params":
        return dataclasses.replace(self, **kw)

    def as_table(self):
        rows = [(f.name, getattr(self, f.name)) for f in dataclasses.fields(self)]
        rows += [(n, getattr(self, n)) for n in ("silica_od", "finished_od", "finished_od_max", "rail_length", "groove_width",
                                                 "groove_depth", "z_rail_top", "z_cover_top", "z_frame_top", "z_lid_top",
                                                 "z_front_lens", "z_base_top", "z_base_bottom", "total_glass_in_path", "scan_limit_frame",
                                                 "window_length_for_visible", "lid_opening_length", "lid_opening_width")]
        return rows


PROVISIONAL = ["groove_width/depth (OD unconfirmed)", "fitting/bore sizes", "cover_gap (best case 0)", "obj_margin (unknown)",
               "TEC and heat-rejection envelopes (module not selected)", "all supports, brackets, posts, T-junction",
               "enclosure seals (omitted)", "wiring (omitted)"]
