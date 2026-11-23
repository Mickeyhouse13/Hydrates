"""60 s captioned assembly animation (steps 1-9) of the KIMBLE V2 stack.

V2 parts (aluminium cold block, split keeper with no viewing slot, 1.6 mm pocket with no height shim, lowered
window) come from outputs/kimble_stack_v2/stl; unchanged parts from the Rev B STLs. The lid is the Rev B lid
(its snout is re-cut once the objective nose diameter is measured).
Outputs: outputs/presentation/assembly_v2_steps_1-9.mp4 (1920x1080, 30 fps, burned-in captions)
         outputs/presentation/assembly_v2_steps_1-9.srt (same captions as a sidecar subtitle file)
The 90 s Rev B video (assembly_steps_1-10.mp4) is kept as the superseded record.
Each step: new parts drop into place, then their labels appear; earlier parts stay greyed. Slow camera orbit.
Requires ffmpeg on PATH (frames are piped, no temp files).
Usage: .venv-cad/Scripts/python.exe scripts/render_assembly_video.py [--preview 5,20,88]
"""
from __future__ import annotations

import argparse
import math
import pathlib
import shutil
import subprocess
import sys
import textwrap

import numpy as np
import vtk
from vtk.util.numpy_support import vtk_to_numpy

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import render_presentation_views as RV  # noqa: E402
from mh100.cad import kimble_stack as K  # noqa: E402
from mh100.cad import kimble_stack_v2 as V  # noqa: E402

W, H, FPS = 1920, 1080, 30
INTRO, STEP_S, OUTRO = 0.0, 6.0, 6.0          # starts at step 1: 9 x 6 + 6 = 60 s
DROP_S, DROP_MM, LABEL_S = 1.6, 45.0, 0.5
OUT = RV.OUT / "assembly_v2_steps_1-9.mp4"
V2_STL = RV.ROOT / "outputs" / "kimble_stack_v2" / "stl"
ALIASES = {"platform_v2_PRINT": "platform_v2", "cold_block_v2_AL": "cold_block_v2", "keeper_v2_AL": "keeper_v2",
           "ledge_ring_v2": "window_carrier_v2", "window_v2_REF": "window_v2_REF",
           "mp2444_thermistor_2_REF": "mp2444_thermistor_2_REF"}


def load_v2() -> None:
    for alias, stem in ALIASES.items():
        r = vtk.vtkSTLReader(); r.SetFileName(str(V2_STL / f"{stem}.stl")); r.Update()
        c = vtk.vtkCleanPolyData(); c.SetInputConnection(r.GetOutputPort()); c.Update()
        RV._poly[alias] = c.GetOutput()


P2, N2 = V.V2, K.nominal_stack(V.V2)
_rb = {s[0]: s for s in RV.STEPS}
_cy = P2.center_y
STEPS = [
    ("Platform: tested PlatformV5 + SI-001 interface",
     "PETG/ASA print. Tested V5 receivers unchanged; 4 heat-set inserts and a 1.6 mm floor pocket sized to the heat sink.",
     ["platform_v2_PRINT"],
     [("4x M3 heat-set inserts (SI-001)\nreserved for future pressure cartridge", [(x, y, 15.5) for x in P2.insert_xs for y in P2.insert_ys]),
      ("1.6 mm floor pocket (z 11 -> 9.4)\nsized to the heat sink: no shim", [(9.0, _cy, N2["pocket_floor"])]),
      ("Outlet sleeve gap 12.6 mm\n(tested V5 geometry)", [(9.0, 48.0, 11.0)]),
      ("Inlet sleeve seat + nub stop", [(9.0, -52.0, 11.0), (9.0, -66.5, 19.0)]),
      ("Mounting flange 102 x 102 mm", [(55.0, -38.0, 4.0)])]),
    _rb["Connector sleeves (tested, unchanged)"],
    ("Water block (heat sink)",
     "40 x 80 x 12 mm water block sits directly on the pocket floor: no height shim. Nozzles exit at the open channel end.",
     ["water_block_40x80x12_REF", "water_block_nozzles_REF"],
     [("Water block 40 x 80 x 12\nseated on the pocket floor, no shim", [("top", "water_block_40x80x12_REF")]),
      ("Coolant nozzles\n(inlet sleeve sits between)", [("centre", "water_block_nozzles_REF")])]),
    _rb["Peltier (TEC)"],
    ("Aluminium cold block + 2 thermistors",
     "6061-T6 aluminium. Open groove holds the capillary in grease; MP-2444 #1 (+X) and #2 (-X) end 0.6 mm from the groove.",
     ["cold_block_v2_AL", "mp2444_thermistor_REF", "mp2444_thermistor_2_REF"],
     [("Aluminium cold block 40 x 40 mm", [("edge", "cold_block_v2_AL")]),
      ("Capillary groove 2.6 mm wide\n(grease to centreline, glass never bottoms)", [(9.0, 12.0, N2["cb_top"])]),
      ("MP-2444 #1 (+X) and #2 (-X)\ntips 1.9 mm from capillary axis", [("centre", "mp2444_thermistor_REF"), ("centre", "mp2444_thermistor_2_REF")])]),
    _rb["KIMBLE capillary (floating)"],
    ("Split aluminium keeper (no slot)",
     "Two pads screwed to the block either side of the 12 mm observation zone: nothing above the viewed glass, never touching it.",
     ["keeper_v2_AL"],
     [("Keeper pads 12 x 9 x 1 (2x)\ncapillary lift stop", [(9.0, _cy - 10.5, N2["keeper_top"]), (9.0, _cy + 10.5, N2["keeper_top"])]),
      ("Open observation zone 12 mm\nno slot: full NA 0.65 cone", [(9.0, _cy, N2["cb_top"])])]),
    _rb["Spring clamp (stop-limited)"],
    ("Purged observation lid",
     "Dry-N2 purge; fused-silica window on a 0.3 mm metal ledge with heater; foam seal. Lid snout re-cut after the objective is measured.",
     RV.group("lid_standoff") + ["gasket_FOAM", "lid_PRINT", "ledge_ring_v2", "window_v2_REF"],
     [("Fused-silica window 12.7 x 1.0\non 0.3 mm metal ledge + heater", [("top", "window_v2_REF")]),
      ("Printed lid with observation well", [("edge", "lid_PRINT")]),
      ("Dry N2 purge inlet", [(48.0, 0.0, 25.0)]),
      ("Foam seal (gasket)", [("edge", "gasket_FOAM")])]),
]
FOCAL = np.array([9.0, -6.0, 24.0])
BASE = np.array([260.0, -330.0, 240.0])
SCALE = 78.0                                  # parallel scale (mm): leaves room for text
WIN_CENTER = (0.30, -0.16)                    # shifts the model left of the label panel

INTRO_CAP = "Assembly of the KIMBLE V2 capillary stage: nine steps on the tested PlatformV5."
OUTRO_CAP = "Complete V2 stack: floating capillary, aluminium cold block, split keeper, no shim, dry-N2 purged lid."
F_TITLE, F_PANEL, F_CAP, F_PROG, F_BIG, F_FOOT = 50, 30, 34, 30, 64, 17


def ease(x: float) -> float:
    x = min(max(x, 0.0), 1.0)
    return 1 - (1 - x) ** 3


def wrap(s: str, n: int) -> str:
    return "\n".join(textwrap.wrap(s, n, break_on_hyphens=False))


def text(ren, s, x, y, size, bold=False, color=(0.08, 0.13, 0.24), just="left", vjust="top", bg=None):
    t = vtk.vtkTextActor(); t.SetInput(s)
    p = t.GetTextProperty(); p.SetFontSize(size); p.SetBold(bold); p.SetColor(*color); p.SetFontFamilyToArial()
    {"left": p.SetJustificationToLeft, "right": p.SetJustificationToRight, "center": p.SetJustificationToCentered}[just]()
    {"top": p.SetVerticalJustificationToTop, "bottom": p.SetVerticalJustificationToBottom,
     "center": p.SetVerticalJustificationToCentered}[vjust]()
    if bg is not None:
        p.SetBackgroundColor(*bg[:3]); p.SetBackgroundOpacity(bg[3])
        p.SetFrame(0)
    p.SetLineSpacing(1.15)
    t.SetDisplayPosition(int(x), int(y)); ren.AddActor2D(t)
    return t


def captions() -> list[tuple[float, float, str]]:
    cues = [(0.0, INTRO, INTRO_CAP)] if INTRO > 0 else []
    for k, (_, sub, _, _) in enumerate(STEPS):
        t0 = INTRO + k * STEP_S
        cues.append((t0, t0 + STEP_S, sub))
    t0 = INTRO + len(STEPS) * STEP_S
    cues.append((t0, t0 + OUTRO, OUTRO_CAP))
    return cues


def write_srt(path: pathlib.Path) -> None:
    def ts(t):
        ms = int(round(t * 1000)); h, ms = divmod(ms, 3600000); m, ms = divmod(ms, 60000); s, ms = divmod(ms, 1000)
        return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"
    lines = []
    for i, (a, b, s) in enumerate(captions(), 1):
        lines += [str(i), f"{ts(a)} --> {ts(b - 0.05)}", wrap(s, 60), ""]
    path.write_text("\n".join(lines), encoding="utf-8")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--preview", help="comma-separated times (s): save JPEG frames instead of encoding")
    ap.add_argument("--preview-dir", type=pathlib.Path, default=pathlib.Path("."))
    args = ap.parse_args()
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg and not args.preview:
        raise SystemExit("ffmpeg not found on PATH")

    load_v2()
    ren = vtk.vtkRenderer(); ren.SetBackground(1, 1, 1)
    ren.SetUseDepthPeeling(1); ren.SetMaximumNumberOfPeels(8); ren.SetOcclusionRatio(0.0); ren.UseFXAAOn()
    lk = vtk.vtkLightKit(); lk.SetKeyLightIntensity(0.85); lk.AddLightsToRenderer(ren)
    rw = vtk.vtkRenderWindow(); rw.SetOffScreenRendering(1); rw.SetSize(W, H); rw.AddRenderer(ren)

    acts: dict[str, tuple[vtk.vtkActor, int]] = {}
    for k, (_, _, new, _) in enumerate(STEPS):
        for n in new:
            a = RV.actor(RV.poly(n), RV.colour(n), 1.0)
            a.VisibilityOff(); ren.AddActor(a); acts[n] = (a, k)

    navy = (0.08, 0.13, 0.24)
    title = text(ren, "", 50, H - 36, F_TITLE, bold=True, color=navy, bg=(1, 1, 1, 0.85))
    panel = text(ren, "", W - 50, H - 150, F_PANEL, bold=True, color=(0.05, 0.05, 0.05), just="right", bg=(1, 1, 1, 0.88))
    progress = text(ren, "", 50, H - 112, F_PROG, bold=True, color=(0.30, 0.36, 0.50))
    cap = text(ren, "", W / 2, 92, F_CAP, bold=True, color=(1, 1, 1), just="center", vjust="bottom", bg=(0.06, 0.08, 0.14, 0.82))
    big = text(ren, "", W / 2, H / 2 + 60, F_BIG, bold=True, color=navy, just="center", vjust="center")

    cam = ren.GetActiveCamera(); cam.SetParallelProjection(1); cam.SetParallelScale(SCALE); cam.SetWindowCenter(*WIN_CENTER)
    w2i = vtk.vtkWindowToImageFilter(); w2i.SetInput(rw); w2i.SetInputBufferTypeToRGB(); w2i.ReadFrontBufferOff()

    total = INTRO + STEP_S * len(STEPS) + OUTRO
    cues = captions()
    if args.preview:
        frames = [int(float(x) * FPS) for x in args.preview.split(",")]
        proc = None
    else:
        frames = range(int(round(total * FPS)))
        proc = subprocess.Popen([ffmpeg, "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
                                 "-r", str(FPS), "-i", "-", "-c:v", "libx264", "-preset", "medium", "-crf", "17",
                                 "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(OUT)], stdin=subprocess.PIPE)

    for f in frames:
        t = f / FPS
        ang = math.radians(-14 + 22 * t / total + (35 * ease((t - (total - OUTRO)) / OUTRO) if t > total - OUTRO else 0))
        c, s = math.cos(ang), math.sin(ang)
        off = np.array([BASE[0] * c - BASE[1] * s, BASE[0] * s + BASE[1] * c, BASE[2]])
        cam.SetFocalPoint(*FOCAL); cam.SetPosition(*(FOCAL + off)); cam.SetViewUp(0, 0, 1)

        if t < INTRO:
            k, u = -1, t
        elif t < INTRO + STEP_S * len(STEPS):
            k = int((t - INTRO) // STEP_S); u = (t - INTRO) - k * STEP_S
        else:
            k, u = len(STEPS), t - (total - OUTRO)

        for n, (a, ks) in acts.items():
            pr = a.GetProperty()
            base_op = 0.55 if "capillary" in n else 0.35 if "window" in n else 1.0
            if k == len(STEPS):
                a.VisibilityOn(); a.SetPosition(0, 0, 0)
                pr.SetColor(*RV.colour(n)); pr.SetOpacity(0.25 if n == "lid_PRINT" else base_op)
            elif ks < k:
                a.SetVisibility(n != "lid_PRINT"); a.SetPosition(0, 0, 0)
                pr.SetColor(*RV.dim(RV.colour(n))); pr.SetOpacity(base_op)
            elif ks == k:
                a.VisibilityOn()
                a.SetPosition(0, 0, DROP_MM * (1 - ease(u / DROP_S)))
                pr.SetColor(*RV.colour(n))
                pr.SetOpacity((0.45 if n == "lid_PRINT" else base_op) * min(1.0, 0.15 + u / 0.6))
            else:
                a.VisibilityOff()

        caption = next((s_ for a_, b_, s_ in cues if a_ <= t < b_), cues[-1][2])
        cap.SetInput(" " + wrap(caption, 62).replace("\n", " \n ") + " ")
        if k == -1:
            big.SetInput("KIMBLE capillary stage V2\nAssembly sequence, steps 1-9")
            title.SetInput(""); panel.SetInput(""); progress.SetInput("")
        elif k == len(STEPS):
            big.SetInput(""); title.SetInput(" Complete V2 stack "); panel.SetInput(""); progress.SetInput("")
        else:
            big.SetInput("")
            name, _, _, labels = STEPS[k]
            title.SetInput(f" {name.split(' (')[0]} ")
            shown = int((u - DROP_S) / LABEL_S) + 1 if u > DROP_S else 0
            body = "\n\n".join(" " + lab.replace("\n", " \n ") + " " for lab, _ in labels[:shown])
            panel.SetInput(body)

        fade = min(1.0, u / 0.35, max(0.0, (STEP_S - u) / 0.25)) if 0 <= k < len(STEPS) else min(1.0, u / 0.35 + 0.0001)
        for ta in (title, panel, cap, big):
            ta.GetTextProperty().SetOpacity(fade)
            ta.GetTextProperty().SetBackgroundOpacity((0.82 if ta is cap else 0.86) * fade if ta is not big else 0.0)

        ren.ResetCameraClippingRange()
        rw.Render()
        w2i.Modified(); w2i.Update()
        frame = np.ascontiguousarray(vtk_to_numpy(w2i.GetOutput().GetPointData().GetScalars()).reshape(H, W, 3)[::-1])
        if proc is None:
            from PIL import Image
            im = Image.fromarray(frame); im.thumbnail((1000, 570)); im.save(args.preview_dir / f"v_{t:05.1f}.jpg", quality=40)
        else:
            proc.stdin.write(frame.tobytes())
            if f % 450 == 0:
                print(f"frame {f}/{len(frames)}", flush=True)

    if proc is not None:
        proc.stdin.close(); proc.wait()
        if proc.returncode:
            raise SystemExit(f"ffmpeg failed ({proc.returncode})")
        write_srt(OUT.with_suffix(".srt"))
        print(f"{OUT}  {total:.1f} s  {OUT.stat().st_size / 1e6:.1f} MB")


if __name__ == "__main__":
    main()
