"""Small dependency-free software rasteriser (numpy z-buffer) for the design renderings.

Why not a GPU/VTK stack: the project must regenerate its figures anywhere (no OpenGL, no extra binary wheels). Features: orthographic and perspective cameras, smooth Lambert
shading with two lights, per-part colour/alpha, back-to-front blending of transparent parts, section-cap hatching, depth/part-id edge outlines, super-sampling, and a projection
function so annotations can be drawn in the same pixel space.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np


@dataclass
class Mesh:
    name: str
    V: np.ndarray                      # (n, 3) mm
    F: np.ndarray                      # (m, 3) int
    N: np.ndarray                      # (n, 3) vertex normals
    color: tuple                       # rgb 0..1
    alpha: float = 1.0
    cap: np.ndarray | None = None      # (m,) bool: triangle lies on a section plane OR belongs to a provisional part (both get the same diagonal-hatch texture)
    fid: np.ndarray | None = None      # (m,) int: CAD face index of each triangle (outlines are drawn along face boundaries)
    group: str = ""
    outline: bool = True
    provisional: bool = False          # True if this whole part is a placeholder/envelope (Part.provisional); every rendering must show this distinctly, never as finished geometry


@dataclass
class Camera:
    kind: str                          # 'ortho' | 'persp'
    eye: np.ndarray
    target: np.ndarray
    up: np.ndarray = field(default_factory=lambda: np.array([0.0, 0.0, 1.0]))
    fov_deg: float = 28.0
    scale: float = 8.0                 # ortho: px per mm at FINAL resolution
    size: tuple = (2400, 1500)
    center_px: tuple | None = None     # image point the target maps to (default: centre)

    def basis(self):
        f = self.target - self.eye
        f = f / np.linalg.norm(f)
        r = np.cross(f, self.up)
        r = r / np.linalg.norm(r)
        u = np.cross(r, f)
        return r, u, f

    def project(self, P, ss=1.0):
        """Project world points (n,3) -> (n,2) pixels (final-resolution units * ss) and view depth."""
        P = np.atleast_2d(np.asarray(P, float))
        r, u, f = self.basis()
        d = P - self.eye
        x, y, z = d @ r, d @ u, d @ f
        W, H = self.size
        cx, cy = self.center_px if self.center_px else (W / 2, H / 2)
        if self.kind == "ortho":
            t = P - self.target
            px = cx + (t @ r) * self.scale
            py = cy - (t @ u) * self.scale
        else:
            fl = (H / 2) / np.tan(np.radians(self.fov_deg) / 2)
            px = cx + fl * x / z
            py = cy - fl * y / z
        return np.stack([px, py], axis=1) * ss, z


def fit_camera(cam: Camera, points: np.ndarray, margin_px=60, shift=(0.0, 0.0)) -> Camera:
    """Scale (ortho) or distance (persp) so that the point cloud fits the frame; the cloud centre is placed at the frame centre (+ shift px)."""
    W, H = cam.size
    ctr = (points.min(0) + points.max(0)) / 2
    cam.target = ctr
    r, u, f = cam.basis()
    if cam.kind == "ortho":
        t = points - ctr
        ex = np.abs(t @ r).max() * 2
        ey = np.abs(t @ u).max() * 2
        cam.scale = min((W - 2 * margin_px) / ex, (H - 2 * margin_px) / ey)
        cam.eye = ctr - f * 1000.0
    else:
        dist = 50.0
        for _ in range(60):
            cam.eye = ctr - f * dist
            px, z = cam.project(points)
            ok = z > 1e-3
            if not ok.all():
                dist *= 1.5
                continue
            sx = max(px[:, 0].max() - W / 2, W / 2 - px[:, 0].min())
            sy = max(px[:, 1].max() - H / 2, H / 2 - px[:, 1].min())
            fit = min((W / 2 - margin_px) / sx, (H / 2 - margin_px) / sy)
            if abs(fit - 1) < 0.003:
                break
            dist /= fit
    cam.center_px = (W / 2 + shift[0], H / 2 + shift[1])
    return cam


LIGHTS = [(np.array([-0.45, 0.55, 0.70]), 0.62), (np.array([0.6, -0.1, 0.5]), 0.25)]     # in camera space (x right, y up, z towards the viewer)


def _shade(n_cam, base, spec=0.18):
    n = n_cam / np.maximum(np.linalg.norm(n_cam, axis=-1, keepdims=True), 1e-9)
    n = np.where((n[..., 2:3] < 0), -n, n)                                  # two-sided
    inten = np.full(n.shape[:-1], 0.34)
    sp = np.zeros(n.shape[:-1])
    for L, w in LIGHTS:
        Ln = L / np.linalg.norm(L)
        inten = inten + w * np.clip(n @ Ln, 0, 1)
        h = Ln + np.array([0, 0, 1.0])
        h = h / np.linalg.norm(h)
        sp = sp + w * np.clip(n @ h, 0, 1) ** 24
    col = np.clip(base[None, :] * inten[..., None] + spec * sp[..., None], 0, 1)
    return col


def render(cam: Camera, meshes: list[Mesh], ss: int = 2, background=(1.0, 1.0, 1.0), outlines=True, hatch=True, shadow_floor=False):
    W, H = cam.size
    Ws, Hs = W * ss, H * ss
    color = np.ones((Hs, Ws, 3)) * np.array(background)[None, None, :]
    depth = np.full((Hs, Ws), np.inf)
    ids = np.full((Hs, Ws), -1, dtype=np.int32)
    r, u, f = cam.basis()
    Rm = np.stack([r, u, -f])
    prep = []
    face_off, mesh_of_face = [], []
    off = 0
    for mi, m in enumerate(meshes):
        fid = m.fid if m.fid is not None else np.zeros(len(m.F), dtype=np.int32)
        face_off.append(off)
        mesh_of_face += [mi] * (int(fid.max()) + 1 if len(fid) else 0)
        off += int(fid.max()) + 1 if len(fid) else 0
    mesh_of_face = np.array(mesh_of_face + [0], dtype=np.int32)
    for mi, m in enumerate(meshes):
        P2, z = cam.project(m.V, ss)
        Nc = m.N @ Rm.T
        prep.append((P2, z, Nc))
    yy_cache = {}

    def raster(mi, ti, blend_alpha=None):
        m = meshes[mi]
        P2, z, Nc = prep[mi]
        tri = m.F[ti]
        pz = z[tri]
        if (pz <= 1e-3).any():
            return
        p = P2[tri]
        x0, y0 = np.floor(p.min(0)).astype(int)
        x1, y1 = np.ceil(p.max(0)).astype(int)
        x0, y0 = max(x0, 0), max(y0, 0)
        x1, y1 = min(x1, Ws - 1), min(y1, Hs - 1)
        if x1 < x0 or y1 < y0:
            return
        (ax, ay), (bx, by), (cx, cy) = p
        den = (by - cy) * (ax - cx) + (cx - bx) * (ay - cy)
        if abs(den) < 1e-12:
            return
        xs = np.arange(x0, x1 + 1) + 0.5
        ys = np.arange(y0, y1 + 1) + 0.5
        X, Y = np.meshgrid(xs, ys)
        w0 = ((by - cy) * (X - cx) + (cx - bx) * (Y - cy)) / den
        w1 = ((cy - ay) * (X - cx) + (ax - cx) * (Y - cy)) / den
        w2 = 1 - w0 - w1
        inside = (w0 >= -1e-6) & (w1 >= -1e-6) & (w2 >= -1e-6)
        if not inside.any():
            return
        if cam.kind == "persp":
            iz = w0 / pz[0] + w1 / pz[1] + w2 / pz[2]
            zz = 1.0 / iz
            wp0, wp1, wp2 = (w0 / pz[0]) * zz, (w1 / pz[1]) * zz, (w2 / pz[2]) * zz
        else:
            zz = w0 * pz[0] + w1 * pz[1] + w2 * pz[2]
            wp0, wp1, wp2 = w0, w1, w2
        sub_d = depth[y0:y1 + 1, x0:x1 + 1]
        vis = inside & (zz < sub_d - 1e-7) if blend_alpha is None else inside & (zz < sub_d + 1e-7)
        if not vis.any():
            return
        base = np.array(m.color)
        nt = Nc[tri]
        flat = np.allclose(nt[0], nt[1], atol=1e-6) and np.allclose(nt[0], nt[2], atol=1e-6)
        if flat:
            col = np.broadcast_to(_shade(nt[0][None, :], base)[0], (int(vis.sum()), 3))
        else:
            n = wp0[vis][:, None] * nt[0] + wp1[vis][:, None] * nt[1] + wp2[vis][:, None] * nt[2]
            col = _shade(n, base)
        if hatch and m.cap is not None and m.cap[ti]:
            stripe = (((X[vis] + Y[vis]) / (1.6 * ss)).astype(int) % 2 == 0)
            # Contrast-aware stripe: a fixed multiplicative darken is invisible on already-dark materials
            # (e.g. the near-black TEC envelopes), which defeats the point of hatching a provisional part.
            # Lighten dark surfaces, darken light ones, so the hatch reads on every material.
            lum = col[:, 0] * 0.299 + col[:, 1] * 0.587 + col[:, 2] * 0.114
            dark = lum < 0.5
            hatched = np.where(dark[:, None], col * 0.45 + 0.50, col * 0.72)
            col = np.clip(np.where(stripe[:, None], hatched, col), 0, 1)
        sub_c = color[y0:y1 + 1, x0:x1 + 1]
        if blend_alpha is None:
            sub_c[vis] = col
            sub_d[vis] = zz[vis]
            ids[y0:y1 + 1, x0:x1 + 1][vis] = face_off[mi] + (int(m.fid[ti]) if m.fid is not None else 0)
        else:
            sub_c[vis] = blend_alpha * col + (1 - blend_alpha) * sub_c[vis]

    for mi, m in enumerate(meshes):
        if m.alpha >= 0.999:
            for ti in range(len(m.F)):
                raster(mi, ti)
    if outlines:
        dz = np.zeros_like(depth)
        d = np.where(np.isfinite(depth), depth, 0)
        gx = np.abs(np.diff(d, axis=1, prepend=d[:, :1]))
        gy = np.abs(np.diff(d, axis=0, prepend=d[:1, :]))
        scale_ref = max(float(np.nanmax(np.where(np.isfinite(depth), depth, np.nan))) - float(np.nanmin(depth)), 1e-6) if np.isfinite(depth).any() else 1.0
        edge = (gx > 0.012 * scale_ref) | (gy > 0.012 * scale_ref)
        idg = (np.diff(ids, axis=1, prepend=ids[:, :1]) != 0) | (np.diff(ids, axis=0, prepend=ids[:1, :]) != 0)
        # no outline on parts flagged outline=False
        flags = np.array([m.outline for m in meshes] + [True])
        part_idx = np.where(ids >= 0, mesh_of_face[np.clip(ids, 0, len(mesh_of_face) - 1)], len(meshes))
        edge = (edge | idg) & flags[part_idx]
        k = np.ones((2, 2))
        from numpy.lib.stride_tricks import sliding_window_view
        e = edge.astype(float)
        e = np.pad(e, 1)
        e = sliding_window_view(e, (2, 2)).max(axis=(2, 3))[:Hs, :Ws]
        color = np.where(e[..., None] > 0, color * 0.35, color)
    # transparent parts, far to near
    tl = []
    for mi, m in enumerate(meshes):
        if m.alpha < 0.999:
            P2, z, Nc = prep[mi]
            for ti in range(len(m.F)):
                tl.append((float(z[m.F[ti]].mean()), mi, ti))
    tl.sort(reverse=True)
    for _, mi, ti in tl:
        raster(mi, ti, blend_alpha=meshes[mi].alpha)
    img = color.reshape(H, ss, W, ss, 3).mean(axis=(1, 3))
    return (np.clip(img, 0, 1) * 255).astype(np.uint8)
