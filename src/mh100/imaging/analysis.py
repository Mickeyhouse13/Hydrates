"""Image analysis for hydrate nucleation and front propagation. Core algorithms use numpy/scipy so they run and test without OpenCV;
OpenCV is used only for video I/O (video_io.py) and may replace the morphology helpers later.

Pipeline: calibrate -> (optional drift correction) -> ROI along the capillary axis -> nucleation detection (persistent change) ->
sub-pixel front tracking -> velocity fit with uncertainty -> projected area / morphology.
Direct observations (times, positions, velocities, areas) are kept apart from inferences (phase identity)."""
from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np
from mh100._lazy import lazy, lazy_attr

ndi = lazy("scipy.ndimage")
ConvexHull = lazy_attr("scipy.spatial", "ConvexHull")

from .metadata import Calibration, FrameMeta, Quantity, Report


@dataclass(frozen=True)
class ROI:
    y0: int
    y1: int
    x0: int
    x1: int

    def crop(self, frame):
        return frame[self.y0:self.y1, self.x0:self.x1]


def axial_profile(frame, roi: ROI):
    """Mean intensity across the capillary cross-section for each position along x (x = flow axis, columns)."""
    return roi.crop(frame).astype(float).mean(axis=0)


def front_position_px(profile, smooth_sigma=2.0, edge_margin=3):
    """Sub-pixel x of the strongest intensity step (the front) using the Gaussian-smoothed gradient and a parabolic peak refinement."""
    g = np.gradient(ndi.gaussian_filter1d(profile, smooth_sigma))
    a = np.abs(g)
    a[:edge_margin] = 0
    a[-edge_margin:] = 0
    i = int(np.argmax(a))
    if 0 < i < len(a) - 1:
        y0, y1, y2 = a[i - 1], a[i], a[i + 1]
        den = y0 - 2 * y1 + y2
        d = 0.5 * (y0 - y2) / den if den != 0 else 0.0
        return i + float(np.clip(d, -1, 1)), float(a[i])
    return float(i), float(a[i])


def estimate_shift(ref, img):
    """Global (dy, dx) translation of img relative to ref by FFT phase correlation with parabolic sub-pixel refinement."""
    f1, f2 = np.fft.fft2(ref - ref.mean()), np.fft.fft2(img - img.mean())
    c = np.fft.ifft2(f1 * np.conj(f2)).real                 # plain cross-correlation (no whitening: whitening amplifies noise)
    iy, ix = np.unravel_index(np.argmax(c), c.shape)

    def refine(i, n, line):
        a, b, d = line[(i - 1) % n], line[i], line[(i + 1) % n]
        if a > 0 and b > 0 and d > 0:                       # Gaussian (log-parabola) interpolation: exact for a Gaussian correlation peak
            a, b, d = math.log(a), math.log(b), math.log(d)
        den = a - 2 * b + d
        return (0.5 * (a - d) / den if den != 0 else 0.0)
    dy = iy + refine(iy, c.shape[0], c[:, ix])
    dx = ix + refine(ix, c.shape[1], c[iy, :])
    if dy > c.shape[0] / 2:
        dy -= c.shape[0]
    if dx > c.shape[1] / 2:
        dx -= c.shape[1]
    return float(-dy), float(-dx)          # shift of img relative to ref (img = ref moved by (dy,dx))


def detect_nucleation(frames, roi: ROI, baseline_n=20, z=6.0, persist=3):
    """First frame of a PERSISTENT change inside the ROI.
    Statistic S_k = mean |frame_k - baseline_mean|; threshold = mean_b + z sigma_b from the first baseline_n frames; the change must
    hold for `persist` consecutive frames (single-frame noise and bubble passages shorter than that are rejected).
    Returns (index or None, threshold, stat array). This is an OPTICAL DETECTION time, not a nucleation time."""
    crops = np.stack([roi.crop(f).astype(float) for f in frames])
    half = baseline_n // 2
    base = crops[:half].mean(axis=0)                       # reference from the first half of the baseline ...
    s = np.abs(crops - base).mean(axis=(1, 2))
    held = s[half:baseline_n]                              # ... noise statistics from the OTHER half (out of sample, like later frames)
    mu = held.mean()
    sd = max(held.std(ddof=1), 0.02 * mu, 1e-9)            # floor: 2 % of the noise level (non-stationarity, finite baseline)
    thr = mu + z * sd
    above = s > thr
    for k in range(baseline_n, len(s) - persist + 1):
        if above[k:k + persist].all():
            return k, thr, s
    return None, thr, s


def morphology(mask, calib: Calibration):
    """Projected area [um2], perimeter [um] (boundary pixels), equivalent diameter, solidity (area/convex-hull area), aspect ratio."""
    mask = np.asarray(mask, bool)
    n = int(mask.sum())
    if n == 0:
        return {"area_um2": 0.0, "perimeter_um": 0.0, "eq_diameter_um": 0.0, "solidity": float("nan"), "aspect": float("nan")}
    area = n * calib.um_per_px**2
    boundary = mask & ~ndi.binary_erosion(mask)
    per = boundary.sum() * calib.um_per_px
    ys, xs = np.nonzero(mask)
    pts = np.column_stack([xs, ys]).astype(float)
    solidity = float("nan")
    by, bx = np.nonzero(boundary)
    corners = np.concatenate([np.column_stack([bx + dx, by + dy]) for dx in (-0.5, 0.5) for dy in (-0.5, 0.5)]).astype(float)
    if len(corners) >= 4:
        try:
            solidity = min(n / ConvexHull(corners).volume, 1.0)      # pixel area / convex-hull area of the pixel outline
        except Exception:
            pass
    cov = np.cov(pts.T) if len(pts) > 2 else np.eye(2)
    ev = np.sort(np.linalg.eigvalsh(cov))
    aspect = float(math.sqrt(ev[1] / ev[0])) if ev[0] > 1e-12 else float("inf")
    return {"area_um2": area, "perimeter_um": per, "eq_diameter_um": 2 * math.sqrt(area / math.pi), "solidity": solidity, "aspect": aspect}


def fit_velocity(t_s, x_um, x_sigma_um=None):
    """Straight-line velocity [um/s] with 1-sigma uncertainty. Uses OLS; sigma from the stated per-point sigma, or the residual scatter if None.
    Also returns the Theil-Sen slope as a robustness check."""
    t, x = np.asarray(t_s, float), np.asarray(x_um, float)
    if len(t) < 3:
        raise ValueError("need >= 3 points")
    tc = t - t.mean()
    sxx = (tc**2).sum()
    v = (tc * (x - x.mean())).sum() / sxx
    resid = x - (x.mean() + v * tc)
    s = float(x_sigma_um) if x_sigma_um else float(np.sqrt((resid**2).sum() / (len(t) - 2)))
    sigma_v = s / math.sqrt(sxx)
    slopes = [(x[j] - x[i]) / (t[j] - t[i]) for i in range(len(t)) for j in range(i + 1, len(t)) if t[j] != t[i]]
    return {"v_um_s": float(v), "sigma_v_um_s": float(sigma_v), "theil_sen_um_s": float(np.median(slopes)), "resid_rms_um": float(np.sqrt((resid**2).mean())),
            "n": int(len(t))}


def track_front(frames, metas, roi: ROI, calib: Calibration, ref_roi: ROI | None = None, smooth_sigma=2.0):
    """x(t) of the front in um on the camera frame, optionally corrected for global camera/stage drift measured on a fixed feature."""
    xs, ts, strengths = [], [], []
    ref = frames[0][ref_roi.y0:ref_roi.y1, ref_roi.x0:ref_roi.x1].astype(float) if ref_roi else None
    for f, m in zip(frames, metas):
        xp, st = front_position_px(axial_profile(f, roi), smooth_sigma)
        xp += roi.x0                                   # profile index is relative to the ROI
        if ref is not None:
            _, dx = estimate_shift(ref, f[ref_roi.y0:ref_roi.y1, ref_roi.x0:ref_roi.x1].astype(float))
            xp -= dx
        xs.append(xp * calib.um_per_px)
        ts.append(m.t_s)
        strengths.append(st)
    return np.array(ts), np.array(xs), np.array(strengths)


def analyze(frames, metas, roi: ROI, calib: Calibration, baseline_n=20, hardware=None, ref_roi: ROI | None = None) -> Report:
    """Full pass. Direct: detection time, front track, velocity, area. Inferred: only the labelled statement that the change is
    CONSISTENT WITH hydrate; Raman confirmation is a separate step."""
    rep = Report(calibration=calib, hardware=hardware or {"microscope": None, "camera": None, "relay": None, "illumination": None})
    k, thr, s = detect_nucleation(frames, roi, baseline_n)
    if k is None:
        rep.notes.append("no persistent optical change detected")
        return rep
    t0 = metas[k].t_s
    dt = float(np.median(np.diff([m.t_s for m in metas])))
    rep.add(Quantity("optical_detection_time", t0, dt, "s", "direct", "first frame of a persistent change in the ROI (sigma = one frame interval)"))
    sub = [(f, m) for f, m in zip(frames, metas) if m.index >= k]
    ts, xs, st = track_front([a for a, _ in sub], [b for _, b in sub], roi, calib, ref_roi)
    good = st > 0.2 * np.median(st)
    if good.sum() >= 5:
        fit = fit_velocity(ts[good], xs[good])
        sig_cal = abs(fit["v_um_s"]) * calib.um_per_px_sigma / calib.um_per_px
        sigma_tot = math.hypot(fit["sigma_v_um_s"], sig_cal)
        rep.add(Quantity("front_velocity", fit["v_um_s"], sigma_tot, "um/s", "direct", f"linear fit over {fit['n']} frames; includes calibration uncertainty"))
        rep.add(Quantity("front_velocity_theil_sen", fit["theil_sen_um_s"], None, "um/s", "direct", "robust cross-check"))
    last = frames[-1]
    crop = roi.crop(last).astype(float)
    base = roi.crop(frames[0]).astype(float)
    mask = np.abs(crop - base) > (3 * max(np.std(roi.crop(frames[0]).astype(float) - roi.crop(frames[1]).astype(float)), 1e-9))
    mask = ndi.binary_opening(mask, iterations=1)
    morph = morphology(mask, calib)
    rep.add(Quantity("projected_changed_area_final", morph["area_um2"], None, "um2", "direct", "pixels differing from the first frame by > 3 sigma_noise"))
    rep.add(Quantity("hydrate_present", 1.0, None, "-", "inferred",
                     "optical contrast and front morphology consistent with hydrate; NOT confirmed until a Raman spectrum shows the 2904 cm-1 large-cavity band"))
    return rep


def synthetic_front_video(n_frames=400, fps=30.0, h=60, w=300, x0_px=40.0, v_px_s=0.0, t_start_s=3.0, noise=2.0, blur=1.5, seed=0,
                          bright=60.0, base=100.0, drift_px_per_s=0.0, ref_marker=True):
    """Synthetic video: a bright crystalline region grows from x0 along +x at v_px_s starting at t_start_s. Ground truth = x0 + v (t - t_start).
    A fixed dark vertical marker (capillary edge/scratch) near the left is added for drift tracking; the whole scene can drift."""
    rng = np.random.default_rng(seed)
    frames, metas, truth = [], [], []
    xx = np.arange(w)[None, :].repeat(h, axis=0).astype(float)
    for k in range(n_frames):
        t = k / fps
        shift = drift_px_per_s * t
        img = np.full((h, w), base) + 0.02 * (xx - w / 2)
        xf = x0_px + v_px_s * max(t - t_start_s, 0.0) + shift
        if t >= t_start_s:
            # smooth step edge (error function) = diffraction/defocus blur
            from math import erf
            edge = 0.5 * (1.0 - np.vectorize(lambda u: erf(u / (blur * 1.414)))(xx - xf))
            img = img + bright * edge
            truth.append(xf - shift)
        else:
            truth.append(float("nan"))
        if ref_marker:
            img = img - 30.0 * np.exp(-0.5 * ((xx - (w - 25 + shift)) / 1.5) ** 2) * (np.arange(h)[:, None] % 6 < 4)
        img = img + rng.normal(0, noise, (h, w))
        frames.append(np.clip(img, 0, 255))
        metas.append(FrameMeta(k, t))
    return frames, metas, np.array(truth)
