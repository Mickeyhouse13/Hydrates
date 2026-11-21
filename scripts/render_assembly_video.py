"""90 s captioned assembly animation (steps 1-10) of the KIMBLE Rev B stack.

Outputs: outputs/presentation/assembly_steps_1-10.mp4 (1920x1080, 30 fps, burned-in captions)
         outputs/presentation/assembly_steps_1-10.srt (same captions as a sidecar subtitle file)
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

W, H, FPS = 1920, 1080, 30
INTRO, STEP_S, OUTRO = 3.0, 8.2, 5.0          # 3 + 10 x 8.2 + 5 = 90 s
DROP_S, DROP_MM = 2.2, 45.0
OUT = RV.OUT / "assembly_steps_1-10.mp4"
FOCAL = np.array([9.0, -6.0, 24.0])
BASE = np.array([260.0, -330.0, 240.0])
SCALE = 78.0                                  # parallel scale (mm): leaves room for text
WIN_CENTER = (0.30, -0.16)                    # shifts the model left of the label panel

INTRO_CAP = "Assembly of the KIMBLE capillary stage: ten independent steps on the tested PlatformV5."
OUTRO_CAP = "Complete stack: floating capillary, Peltier cold block, stop-limited clamp and dry-N2 purged lid."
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
    cues = [(0.0, INTRO, INTRO_CAP)]
    for k, (_, sub, _, _) in enumerate(RV.STEPS):
        t0 = INTRO + k * STEP_S
        cues.append((t0, t0 + STEP_S, sub))
    t0 = INTRO + len(RV.STEPS) * STEP_S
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

    ren = vtk.vtkRenderer(); ren.SetBackground(1, 1, 1)
    ren.SetUseDepthPeeling(1); ren.SetMaximumNumberOfPeels(8); ren.SetOcclusionRatio(0.0); ren.UseFXAAOn()
    lk = vtk.vtkLightKit(); lk.SetKeyLightIntensity(0.85); lk.AddLightsToRenderer(ren)
    rw = vtk.vtkRenderWindow(); rw.SetOffScreenRendering(1); rw.SetSize(W, H); rw.AddRenderer(ren)

    acts: dict[str, tuple[vtk.vtkActor, int]] = {}
    for k, (_, _, new, _) in enumerate(RV.STEPS):
        for n in new:
            a = RV.actor(RV.poly(n), RV.colour(n), 1.0)
            a.VisibilityOff(); ren.AddActor(a); acts[n] = (a, k)

    navy = (0.08, 0.13, 0.24)
    title = text(ren, "", 50, H - 36, F_TITLE, bold=True, color=navy, bg=(1, 1, 1, 0.85))
    panel = text(ren, "", W - 50, H - 150, F_PANEL, bold=True, color=(0.05, 0.05, 0.05), just="right", bg=(1, 1, 1, 0.88))
    progress = text(ren, "", 50, H - 112, F_PROG, bold=True, color=(0.30, 0.36, 0.50))
    cap = text(ren, "", W / 2, 92, F_CAP, bold=True, color=(1, 1, 1), just="center", vjust="bottom", bg=(0.06, 0.08, 0.14, 0.82))
    text(ren, "KIMBLE Rev B stack  -  PLANNING_ONLY design for review - not fabrication-approved, nonpressurized",
         W - 30, 26, F_FOOT, color=(0.45, 0.45, 0.45), just="right", vjust="bottom")
    big = text(ren, "", W / 2, H / 2 + 60, F_BIG, bold=True, color=navy, just="center", vjust="center")

    cam = ren.GetActiveCamera(); cam.SetParallelProjection(1); cam.SetParallelScale(SCALE); cam.SetWindowCenter(*WIN_CENTER)
    w2i = vtk.vtkWindowToImageFilter(); w2i.SetInput(rw); w2i.SetInputBufferTypeToRGB(); w2i.ReadFrontBufferOff()

    total = INTRO + STEP_S * len(RV.STEPS) + OUTRO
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
        elif t < INTRO + STEP_S * len(RV.STEPS):
            k = int((t - INTRO) // STEP_S); u = (t - INTRO) - k * STEP_S
        else:
            k, u = len(RV.STEPS), t - (total - OUTRO)

        for n, (a, ks) in acts.items():
            pr = a.GetProperty()
            base_op = 0.55 if "capillary" in n else 0.35 if "window" in n else 1.0
            if k == len(RV.STEPS):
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
            big.SetInput("KIMBLE capillary stage\nAssembly sequence, steps 1-10")
            title.SetInput(""); panel.SetInput(""); progress.SetInput("")
        elif k == len(RV.STEPS):
            big.SetInput(""); title.SetInput(" Complete stack "); panel.SetInput(""); progress.SetInput("")
        else:
            big.SetInput("")
            name, _, _, labels = RV.STEPS[k]
            title.SetInput(f" STEP {k + 1} of {len(RV.STEPS)}:  {name} ")
            shown = int((u - DROP_S) / 0.6) + 1 if u > DROP_S else 0
            body = "\n\n".join(" " + lab.replace("\n", " \n ") + " " for lab, _ in labels[:shown])
            panel.SetInput(body)
            progress.SetInput("   ".join(("[ %d ]" if i == k else "%d") % (i + 1) for i in range(len(RV.STEPS))))

        fade = min(1.0, u / 0.35, max(0.0, (STEP_S - u) / 0.25)) if 0 <= k < len(RV.STEPS) else min(1.0, u / 0.35 + 0.0001)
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
