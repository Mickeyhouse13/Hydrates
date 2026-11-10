"""Real-time imaging requirements: resolution, field of view, frame rate, exposure, uncertainty, data budget, two-scale access.
Run: PYTHONPATH=src python -m mh100.validation.imaging_report

CAMERA AND RELAY OPTICS ARE UNKNOWN. Any sensor figures below are explicit EXAMPLES to show the calculation, not selections.
OFN of the 10x (and 5x) objective is assumed 22 mm for FOV arithmetic only (TO VERIFY).
"""
import math
import pathlib

import pandas as pd

from mh100.imaging import requirements as rq
from mh100.calculations import imaging_access as ia
from mh100.cad.parameters import Params

OUT = pathlib.Path(__file__).resolve().parents[3] / "outputs"
(OUT / "calculations").mkdir(parents=True, exist_ok=True)
EX_PIXEL_UM, EX_W, EX_H, EX_SENSOR_MM = 3.45, 1920, 1200, 12.8     # EXAMPLE sensor: NOT a selection
LAM = 550.0


def optics_table():
    rows = []
    for key, obj in rq.OBJECTIVES.items():
        if obj.na is None:
            rows.append({"objective": obj.name, "status": obj.status}); continue
        res = rq.rayleigh_um(LAM, obj.na)
        ofn = obj.ofn_mm or 22.0
        fov = rq.object_field_mm(ofn, obj.mag)
        rows.append({"objective": obj.name, "mag": obj.mag, "NA": obj.na, "WD_mm": obj.wd_mm, "Rayleigh_um_550nm": round(res, 3),
                     "max_object_pixel_um": round(rq.max_object_pixel_um(res), 3), "max_camera_pixel_at_mag_um": round(rq.max_object_pixel_um(res) * obj.mag, 2),
                     "object_field_mm": round(fov, 3), "OFN_assumed": obj.ofn_mm is None,
                     "t_leave_fov_fast_s": round(rq.time_to_leave_fov_s(fov * 1e3, rq.V_FAST), 1), "t_leave_fov_slow_min": round(rq.time_to_leave_fov_s(fov * 1e3, rq.V_SLOW) / 60, 1),
                     "fields_to_tile_30mm": round(rq.fields_to_tile(30.0, fov), 1), "fields_to_tile_50mm": round(rq.fields_to_tile(50.0, fov), 1), "status": obj.status})
    df = pd.DataFrame(rows)
    df.to_csv(OUT / "calculations" / "imaging_objectives.csv", index=False)
    print("== 1. Objectives: resolution, field, time to leave the field, tiling (550 nm)")
    for r in rows:
        if "mag" in r:
            print(f"  {r['objective']:34s} {r['mag']:.0f}x NA {r['NA']}: Rayleigh {r['Rayleigh_um_550nm']} um -> object pixel <= {r['max_object_pixel_um']} um (camera pixel <= {r['max_camera_pixel_at_mag_um']} um at the sensor); "
                  f"field {r['object_field_mm']} mm{' (OFN assumed)' if r['OFN_assumed'] else ''}; front leaves it in {r['t_leave_fov_fast_s']} s (196.3 um/s) / {r['t_leave_fov_slow_min']} min (3.1 um/s); {r['fields_to_tile_30mm']} fields for 30 mm")
        else:
            print(f"  {r['objective']}: {r['status']}")


def framerate_table():
    print("\n== 2. Frame rate, exposure and velocity uncertainty (Chen 3.1-196.3 um/s)")
    rows = []
    for v in (rq.V_SLOW, 50e-6, rq.V_FAST):
        for fps in (1, 15, 30, 100, 200):
            rows.append({"v_um_s": v * 1e6, "fps": fps, "dx_per_frame_um": rq.frame_displacement_um(v, fps)})
    df = pd.DataFrame(rows)
    df.to_csv(OUT / "calculations" / "imaging_framerate.csv", index=False)
    for fps in (30, 100):
        print(f"  {fps:3d} fps: front moves {rq.frame_displacement_um(rq.V_FAST, fps):.2f} um/frame at 196.3 um/s, {rq.frame_displacement_um(rq.V_SLOW, fps)*1e3:.0f} nm/frame at 3.1 um/s")
    print(f"  Exposure for <= 1 um motion blur at 196.3 um/s: <= {rq.max_exposure_ms(1.0, rq.V_FAST):.1f} ms (<= 0.5 um: {rq.max_exposure_ms(0.5, rq.V_FAST):.1f} ms) -> illumination must support ms-scale exposures")
    for sx in (0.3, 1.0):
        for fps, n in ((30, 30), (30, 90), (100, 100)):
            print(f"  position sigma {sx} um, {n} frames at {fps} fps: velocity sigma {rq.velocity_uncertainty_um_s(sx, n, fps):.2f} um/s (Chen's stated rate accuracy 0.20 um/s)")
    print(f"  Frames needed for sigma_v = 0.2 um/s at sigma_x = 0.3 um, 30 fps: {rq.frames_for_velocity_precision(0.3, 30, 0.2)} ({rq.frames_for_velocity_precision(0.3, 30, 0.2)/30:.1f} s of front travel)")
    print("  Slow fronts (3.1 um/s) move 0.1 um/frame at 30 fps: use a longer baseline (fit over seconds) rather than frame-to-frame differences.")
    print("  30 fps is adequate for tracking at the fast end if sub-pixel localization is used; 100 fps resolves sub-2 um steps and rapid events (bubble coalescence, shattering) and shortens the blur-limited exposure budget.")


def data_budget():
    print(f"\n== 3. Data budget (EXAMPLE sensor {EX_W}x{EX_H}, 8 bit, raw)")
    rows = []
    for fps in (1, 5, 30, 100):
        r = rq.data_rate_mb_s(EX_W, EX_H, 8, fps)
        rows.append({"fps": fps, "MB_per_s": r, "GB_per_hour": rq.storage_gb(r, 1), "GB_per_24h": rq.storage_gb(r, 24)})
    pd.DataFrame(rows).to_csv(OUT / "calculations" / "imaging_data_budget.csv", index=False)
    for r in rows:
        print(f"  {r['fps']:3d} fps: {r['MB_per_s']:6.1f} MB/s = {r['GB_per_hour']:7.1f} GB/h = {r['GB_per_24h']:8.0f} GB per 24 h")
    ring = rq.ring_buffer_seconds(8.0, rq.data_rate_mb_s(EX_W, EX_H, 8, 100))
    print(f"  An 8 GB ring buffer holds {ring:.0f} s at 100 fps; strategy: continuous 0.2-1 fps for the induction period + pre-trigger ring buffer + event-triggered 100 fps burst "
          f"(24 h at 1 fps + five 60 s bursts: {rq.induction_storage_gb(24, 1.0, EX_W, EX_H, 8, 60, 100, 5):.0f} GB raw vs {rq.storage_gb(rq.data_rate_mb_s(EX_W, EX_H, 8, 100), 24):.0f} GB continuous 100 fps)")


def two_scale():
    p = Params()
    zf = p.z_front_lens
    print("\n== 4. Two-scale imaging: can an oblique wide-field view coexist with the 50x objective? (stepped envelope from the Olympus drawing)")
    print(f"  Front plane +{zf:.2f} mm above the focus (cover top + conservative WD {p.obj_wd_min} mm; alternative placement +{p.z_front_lens_alt:.2f} mm). Nose face is 25 mm, barrel 29.5, collar 31.")
    for rb in (0.5, 1.0, 2.0):
        th = ia.min_oblique_angle_stepped_deg(zf, rb)
        print(f"  chief-ray bundle radius {rb} mm: theta >= {th:.1f} deg from vertical (foreshortening cos = {ia.foreshortening(th):.2f}); chief ray needs a half-opening of {p.z_frame_top*math.tan(math.radians(th)):.1f} mm at the frame and {p.z_lid_top*math.tan(math.radians(th)):.1f} mm at the lid")
    pf = Params(imaging_config="full")
    print(f"  With the converging camera cone (10 mm aperture at 60 mm) and LED cone at 72 deg the exact openings are: frame {pf.frame_opening_width:.1f} mm, lid {pf.lid_opening_width:.1f} mm "
          f"(the lid is {pf.base[1]-2*pf.enclosure_inset-2*pf.enclosure_wall:.0f} mm wide inside) -> practically no lid.")
    print("  => A simultaneous oblique wide-field view alongside the 50x is NOT practical with this window and enclosure. The real nose is no narrower than the old conservative cylinder where it matters (Ø25 face vs the 8.8 mm-radius NA cone).")
    print("     Options: time-multiplex the turret (10x/5x vs 50x, non-simultaneous); a microscope camera port (unknown); a low-magnification view from a position that does not share the 50x footprint (e.g. along the capillary axis); or wide-field with the 50x parked.")
    print("  Transmitted (bottom) illumination is blocked by the cold rail, TEC, heat block and base: use epi (through the objective, if the microscope has it, UNKNOWN) or an LED mounted on the microscope.")
    print("  The objective is corrected for 700-1300 nm (Edmund listing): visible bright-field and 532 nm Raman are outside that range; performance is UNVERIFIED and depends on the unknown laser.")


def main():
    optics_table()
    framerate_table()
    data_budget()
    two_scale()


if __name__ == "__main__":
    main()
