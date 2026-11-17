"""Figures 10-13: fluidic, sensor-wiring and purge/seal views (views 11-14 of the rendering spec).

Figure 10 (view 11) -- coolant / heat-rejection: the liquid loop from the cold plate, through the shell wall, to the
external manifold (all on the +Y side, opposite the PT100/purge-inlet side).

Figure 11 (view 12) -- CH4/water inlet, mixing and outlet. Per the Chen et al./MH-100 flow scheme, methane (+Y) and
water (-Y) do not mix until the single tee_junction part: that is the one mixing point in the whole reactor, and
this figure calls it out explicitly, alongside the outlet path (pressure tap, warm block, stub to the BPR).

Figure 12 (view 13) -- sensor wiring, connectors and feedthroughs: the PT100 cable run (-Y side) from the rail
pockets, through the insulation and shell wall, to the external terminal block.

Figure 13 (view 14) -- dry-N2 purge and seals: the lid gasket loop, the split capillary notch seals at both shell
penetrations, the purge inlet/outlet, and the humidity/dew-point probe -- the parts that make the enclosure a
sealed, purgeable dry-N2 volume (all PLACEHOLDER: none of the compression, material or leak rate is designed).
"""
from __future__ import annotations

import numpy as np

from . import annot as an, meshes as M, raster as R, schedule as S
from .figures import SIZE, SS, P10, _paths, centre, top_point, iso_camera, ortho_cam
from .figures2 import _lab

ALL_PARTS = frozenset(n for g in S.GROUPS for n in g[2])


def _crop(keep, az_deg, el_deg, size=(2000, 1300), margin=190, shift=(0, 0), alpha_override=None):
    hide = tuple(ALL_PARTS - keep)
    ms = M.build_meshes(P10, "scenarioA", hide=hide, alpha_override=alpha_override or {})
    pts = np.vstack([m.V for m in ms])
    cam = iso_camera(pts, az_deg=az_deg, el_deg=el_deg, size=size, margin=margin, shift=shift)
    img = R.render(cam, ms, ss=SS)
    return cam, img


# ---------------------------------------------------------------------------------------------------- Figure 10 (view 11)
def fig10():
    live = M.part_meta(P10)
    keep = {"cold_rail", "liquid_cold_plate", "coolant_line_supply", "coolant_line_return", "external_coolant_manifold",
            "cold_plate_spring_1", "cold_plate_spring_2", "cold_plate_spring_3", "cold_plate_spring_4"}
    W, H = 2000, 1300
    cam, img = _crop(keep, az_deg=-40, el_deg=22, size=(W, H), margin=190, shift=(0, -10))
    canvas = an.paste_panels([(img, 0, 0)], (W, H))

    def draw(ax, cam):
        items = [
            (centre(live, "liquid_cold_plate"), "liquid-cooled hot-side plate (envelope, no flow channels/ports)"),
            (centre(live, "coolant_line_supply"), "coolant supply line (envelope)"),
            (centre(live, "coolant_line_return"), "coolant return line (envelope)"),
            (centre(live, "external_coolant_manifold"), "external manifold / quick-connect (envelope): pump and chiller NOT selected"),
            (centre(live, "cold_plate_spring_2"), "preload springs (x4, envelope)"),
        ]
        an.margin_callouts(ax, cam, items, W, H, top=130, bottom=130, col_w=340)
        ax.text(24, H - 44, "Heat path: rail -> TEC hot face (Figures 8-9) -> liquid cold plate -> these two lines -> external manifold.", fontsize=7.8, color="#6a1b1b")
        ax.text(24, H - 20, "Hose, fitting and penetration-seal design are open items (docs/tec_integration_decision.md); flow channels in the plate itself do not exist yet.", fontsize=7.8, color="#6a1b1b")

    png, pdf = _paths("fig10_coolant_heat_rejection")
    an.compose(canvas, cam, draw, png, pdf, title="Figure 10 - Coolant / heat-rejection path (view 11): cold plate to external manifold",
               subtitle="+Y side of the enclosure (opposite the PT100/purge-inlet side, Figure 12). All parts shown are placeholder envelopes, not fabrication-ready.")
    return png


# ---------------------------------------------------------------------------------------------------- Figure 11 (view 12)
def fig11():
    live = M.part_meta(P10)
    keep_in = {"tee_junction", "methane_feed_stub", "water_feed_stub", "fitting_inlet", "capillary_silica", "capillary_coating",
               "pressure_transducer_upstream", "end_bracket_inlet", "notch_seal_lower_inlet", "notch_seal_upper_inlet"}
    keep_out = {"pressure_tap", "pressure_tap_stub", "warm_downstream_block", "outlet_stub_to_bpr", "fitting_outlet", "capillary_silica",
                "capillary_coating", "pressure_transducer_downstream", "end_bracket_outlet", "notch_seal_lower_outlet", "notch_seal_upper_outlet"}
    W, H = 2000, 1500
    w_panel, h_panel = 2000, 620
    cam_in, img_in = _crop(keep_in, az_deg=-50, el_deg=24, size=(w_panel, h_panel), margin=110)
    cam_out, img_out = _crop(keep_out, az_deg=-50, el_deg=24, size=(w_panel, h_panel), margin=110)
    y_in, y_out = 150, 150 + h_panel + 90
    canvas = an.paste_panels([(img_in, 0, y_in), (img_out, 0, y_out)], (W, H))
    ci, co = an.OffsetCam(cam_in, 0, y_in), an.OffsetCam(cam_out, 0, y_out)

    def draw(ax, _):
        ax.text(24, y_in - 8, "A  INLET and MIXING: methane (+Y) and water (-Y) feed stubs join at the tee -- the single mixing point before the capillary", fontsize=8.5, color="#102030", fontweight="bold")
        ax.text(24, y_out - 8, "B  OUTLET: pressure tap, warm downstream block (keeps the line above hydrate stability), stub to the back-pressure regulator", fontsize=8.5, color="#102030", fontweight="bold")
        an.margin_callouts(ax, ci, [
            (centre(live, "methane_feed_stub"), "CH4 feed (reference stub to MFC/regulator)"),
            (centre(live, "water_feed_stub"), "water feed (reference stub to metering pump)"),
            (centre(live, "tee_junction"), "TEE JUNCTION: methane + water MIX HERE (low-dead-volume placeholder; internal geometry not designed)"),
            (centre(live, "fitting_inlet"), "inlet fitting (bore = larger-OD bound + 0.1 mm; ferrule/seal NOT designed)"),
            (centre(live, "pressure_transducer_upstream"), "upstream pressure transducer (WIKA A-10 historical reference)"),
            (centre(live, "notch_seal_lower_inlet") + np.array([0, 0, -3]), "capillary notch seal (shell penetration, see Figure 13)"),
        ], W, y_in + h_panel, top=y_in + 30, bottom=30, col_w=340, fs=7.6)
        an.margin_callouts(ax, co, [
            (centre(live, "fitting_outlet"), "outlet fitting"),
            (centre(live, "pressure_tap"), "pressure tap (differential-pressure location; transducer omitted here)"),
            (centre(live, "warm_downstream_block"), "warm downstream block (temperature-controlled; heater omitted)"),
            (centre(live, "outlet_stub_to_bpr"), "stub to back-pressure regulator / collection / approved vent"),
            (centre(live, "pressure_transducer_downstream"), "downstream pressure transducer"),
        ], W, y_out + h_panel, top=y_out + 30, bottom=H - (y_out + h_panel) + 10, col_w=340, fs=7.6)

    png, pdf = _paths("fig11_ch4_water_inlet_mixing_outlet")
    an.compose(canvas, None, draw, png, pdf, title="Figure 11 - CH4/water inlet, mixing and outlet (view 12)",
               subtitle="Methane and water do not mix until the tee junction (panel A) -- the reactor's one mixing point. All fittings/tap/block are placeholder envelopes.")
    return png


# ---------------------------------------------------------------------------------------------------- Figure 12 (view 13)
def fig12():
    live = M.part_meta(P10)
    keep = {"cold_rail", "pt100_inlet", "pt100_mid", "pt100_outlet", "pt100_cable_inlet", "pt100_cable_mid", "pt100_cable_outlet",
            "pt100_terminal_block", "insulation_lateral", "enclosure_shell"}
    W, H = 2000, 1300
    cam, img = _crop(keep, az_deg=140, el_deg=20, size=(W, H), margin=170, alpha_override={"enclosure_shell": 0.15, "insulation_lateral": 0.25})
    canvas = an.paste_panels([(img, 0, 0)], (W, H))

    def draw(ax, cam):
        items = [
            (centre(live, "pt100_mid"), "PT100 sensors (x3: inlet/mid/outlet; measure RAIL, not fluid, temperature)"),
            (centre(live, "pt100_cable_mid"), "4-wire PT100 cables (manganin recommended; low conduction)"),
            (centre(live, "pt100_terminal_block"), "external terminal block (connector NOT selected)"),
            (top_point(live, "enclosure_shell") + np.array([0, -10, 0]), "enclosure shell wall penetration (one hole per cable; seal NOT designed)"),
            (centre(live, "insulation_lateral") + np.array([10, 0, 0]), "lateral insulation (cable pockets; shown transparent)"),
        ]
        an.margin_callouts(ax, cam, items, W, H, top=130, bottom=130, col_w=360)
        ax.text(24, H - 44, "-Y side of the enclosure (opposite the TEC-power/coolant side, Figure 10) -- the EMI power/sensor separation invariant (docs/interface_control_port_map.md).", fontsize=7.6, color="#6a1b1b")
        ax.text(24, H - 20, "Cable gauge, connector and penetration seal are all open items.", fontsize=7.6, color="#6a1b1b")

    png, pdf = _paths("fig12_sensor_wiring_feedthroughs")
    an.compose(canvas, cam, draw, png, pdf, title="Figure 12 - Sensor wiring, connectors and feedthroughs (view 13): PT100 cable run",
               subtitle="Rail pockets, through the insulation and shell wall, to the external terminal block. All cable/terminal parts are placeholder envelopes.")
    return png


# ---------------------------------------------------------------------------------------------------- Figure 13 (view 14)
def fig13():
    live = M.part_meta(P10)
    keep = {"enclosure_shell", "enclosure_lid", "lid_gasket", "notch_seal_lower_inlet", "notch_seal_upper_inlet",
            "notch_seal_lower_outlet", "notch_seal_upper_outlet", "purge_inlet", "purge_outlet", "humidity_dewpoint_probe",
            "capillary_silica", "base"}
    W, H = 2000, 1300
    cam, img = _crop(keep, az_deg=-36, el_deg=27, size=(W, H), margin=170,
                      alpha_override={"enclosure_shell": 0.18, "enclosure_lid": 0.18})
    canvas = an.paste_panels([(img, 0, 0)], (W, H))

    def draw(ax, cam):
        items = [
            (top_point(live, "enclosure_lid") + np.array([0, 20, 0]), "enclosure lid + shell shown transparent for context"),
            (centre(live, "lid_gasket") + np.array([0, 30, 0]), "lid gasket loop (flush O-ring/gasket; compression, material, leak rate NOT designed)"),
            (centre(live, "notch_seal_lower_inlet"), "capillary notch seal, inlet (split plug; lower half on shell, upper on lid)"),
            (centre(live, "notch_seal_lower_outlet"), "capillary notch seal, outlet"),
            (centre(live, "purge_inlet"), "dry-N2 purge inlet (0.2 sL/min design)"),
            (centre(live, "purge_outlet"), "purge vent / outlet"),
            (centre(live, "humidity_dewpoint_probe"), "humidity/dew-point probe (measures ENCLOSURE gas, not feed moisture; probe not selected)"),
        ]
        an.margin_callouts(ax, cam, items, W, H, top=130, bottom=130, col_w=360)
        ax.text(24, H - 44, "Pressure seal at the capillary notches is explicitly NOT modelled (schedule.py): these plugs are a provisional envelope only.", fontsize=7.6, color="#6a1b1b")
        ax.text(24, H - 20, "Gasket compression, probe selection and purge restrictor are all open items.", fontsize=7.6, color="#6a1b1b")

    png, pdf = _paths("fig13_purge_seals")
    an.compose(canvas, cam, draw, png, pdf, title="Figure 13 - Dry-N2 purge and seals (view 14): the enclosure's gas-tight boundary",
               subtitle="Lid gasket loop, capillary notch seals (both penetrations), purge inlet/outlet and the humidity probe. All parts shown are placeholder envelopes.")
    return png
