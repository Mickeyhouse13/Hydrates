#!/usr/bin/env python3
"""Generate a small demo replay dataset for the MH-100 dashboard.

Run:  python -m mh100_app.fixtures.generate_demo
Writes to:  backend/mh100_app/fixtures/demo_run/
"""
import csv
import json
import math
import pathlib
import random

import numpy as np

HERE = pathlib.Path(__file__).parent / "demo_run"
HERE.mkdir(parents=True, exist_ok=True)

random.seed(42)
np.random.seed(42)

# -- telemetry.csv ----------------------------------------------------------
DT = 0.5          # sample interval s
DURATION = 300.0   # 5 min run
TAU_RAIL = 40.0
RAIL_START = 20.0
SETPOINT = 4.4
P_UP = 50.0
T_INDUCTION = 90.0  # s

rows = []
t = 0.0
while t <= DURATION:
    rail = SETPOINT + (RAIL_START - SETPOINT) * math.exp(-t / TAU_RAIL)
    t_fluid = rail + 0.34
    dp_base = 2.5 + 0.3 * math.sin(t * 0.05)
    # post-induction: dp rises as hydrate grows
    if t > T_INDUCTION:
        frac = min(1.0, (t - T_INDUCTION) / 180)
        dp_base += 15 * frac
    rows.append({
        "t_s": round(t, 2),
        "p_up_bar": round(P_UP + 0.02 * random.gauss(0, 1), 3),
        "p_down_bar": round(P_UP - dp_base / 1000 + 0.01 * random.gauss(0, 1), 3),
        "dp_mbar": round(dp_base + 0.1 * random.gauss(0, 1), 2),
        "t_rail_c": round(rail + 0.03 * random.gauss(0, 1), 3),
        "t_rail_setpoint_c": SETPOINT,
        "q_ch4_sccm": round(0.1 + 0.005 * random.gauss(0, 1), 4),
        "q_h2o_ul_min": round(1.0 + 0.02 * random.gauss(0, 1), 3),
    })
    t += DT

with open(HERE / "telemetry.csv", "w", newline="") as f:
    w = csv.DictWriter(f, fieldnames=rows[0].keys())
    w.writeheader()
    w.writerows(rows)

# -- telemetry.json ---------------------------------------------------------
with open(HERE / "telemetry.json", "w") as f:
    json.dump({"kind": "simulated", "source": "generate_demo.py", "offsets_s": {"raman": 0.0, "video": 0.0}}, f, indent=2)

# -- raman spectra ----------------------------------------------------------
RAMAN_DIR = HERE / "raman"
RAMAN_DIR.mkdir(exist_ok=True)
x = np.linspace(2880, 2940, 200)
for ts in [60.0, 120.0, 180.0, 240.0]:
    if ts < T_INDUCTION + 25:
        # gas only
        y = 40 * np.exp(-0.5 * ((x - 2916) / 3) ** 2) + np.random.normal(0, 0.5, len(x))
    else:
        # hydrate + gas
        amp_h = min(60, 15 + (ts - T_INDUCTION - 25) * 0.3)
        y = (amp_h * np.exp(-0.5 * ((x - 2904) / 2.5) ** 2)
             + 10 * np.exp(-0.5 * ((x - 2915) / 2) ** 2)
             + 30 * np.exp(-0.5 * ((x - 2916) / 3) ** 2)
             + np.random.normal(0, 0.5, len(x)))
    with open(RAMAN_DIR / f"{ts:.1f}.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["x_cm1", "y"])
        for xi, yi in zip(x, y):
            w.writerow([round(xi, 2), round(yi, 3)])

# -- events.jsonl -----------------------------------------------------------
events = [
    {"t_s": 0.0, "label": "experiment_start", "detail": "Demo run begins"},
    {"t_s": T_INDUCTION, "label": "nucleation_detected", "detail": "Optical detection: front visible"},
    {"t_s": T_INDUCTION + 25, "label": "raman_confirmation", "detail": "Hydrate large-cavity peak detected"},
    {"t_s": DURATION, "label": "experiment_stop", "detail": "Demo run ends"},
]
with open(HERE / "events.jsonl", "w") as f:
    for ev in events:
        f.write(json.dumps(ev) + "\n")

# -- video.npz (tiny synthetic: 60 frames 64x128 uint8) ---------------------
n = 60
h, w_px = 64, 128
frames = np.zeros((n, h, w_px), dtype=np.uint8)
for i in range(n):
    # simple moving front
    front_x = int(10 + i * 1.8)
    frames[i, 10:54, :front_x] = 180
    frames[i, 10:54, front_x:front_x+3] = 255
    frames[i] += np.random.randint(0, 5, (h, w_px), dtype=np.uint8)
t_vid = np.linspace(T_INDUCTION, T_INDUCTION + 6.0, n)
np.savez_compressed(HERE / "video.npz", frames=frames, t_s=t_vid, um_per_px=np.float64(0.86))

print(f"Demo dataset written to {HERE.resolve()}")
print(f"  telemetry: {len(rows)} rows, {DURATION}s")
print(f"  raman: {len(list(RAMAN_DIR.glob('*.csv')))} spectra")
print(f"  video: {n} frames")
print(f"  events: {len(events)}")
