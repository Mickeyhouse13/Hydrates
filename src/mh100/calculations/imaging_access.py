"""Optical access geometry for a second (oblique) wide-field view and for illumination, in the plane across the capillary (y-z).

The 50x objective occupies the space directly above the window. Its nose profile is UNKNOWN; the only published envelope is a 31.0 mm
maximum diameter (Edmund) and the NA 0.65 light cone (half-angle 40.5 deg). Three envelopes are compared:
  conservative : 31 mm cylinder starting at the front-lens plane  (nose half-angle 0)
  hypothetical : nose cone of half-angle alpha from the cone radius at the front lens, widening to 15.5 mm radius (alpha UNKNOWN)
A straight chief ray from the focus toward the camera, thickened by a bundle radius, must clear the envelope AND pass the frame and
lid openings. Geometry only: no aberration, vignetting by the macro lens, or illumination uniformity.
"""
from __future__ import annotations

import math


def nose_radius(h_above_front_mm, r0_mm, alpha_deg, r_max_mm=15.5):
    """Envelope radius at height h above the front-lens plane."""
    if alpha_deg <= 0:
        return r_max_mm
    return min(r0_mm + h_above_front_mm * math.tan(math.radians(alpha_deg)), r_max_mm)


def ray_clears_stepped(theta_deg, z_front_mm, r_bundle_mm, h_top_mm=45.1):
    """Same test against the REAL stepped objective profile (optics.OBJ_PROFILE_RH): chief ray from the focus at theta from vertical."""
    from mh100.calculations import optics as o
    t = math.tan(math.radians(theta_deg))
    h = 0.0
    while h <= h_top_mm:
        if (z_front_mm + h) * t < o.objective_radius_at(h) + r_bundle_mm:
            return False
        h += 0.25
    return True


def min_oblique_angle_stepped_deg(z_front_mm, r_bundle_mm):
    for th in [x * 0.25 for x in range(20, 355)]:      # 5 .. 88.75 deg
        if ray_clears_stepped(th, z_front_mm, r_bundle_mm):
            return th
    return None


def ray_clears_objective(theta_deg, z_front_mm, r0_mm, alpha_deg, r_bundle_mm, r_max_mm=15.5, h_top_mm=40.5):
    """True if a chief ray at theta from vertical (in y-z, from the focus at z=0) stays outside the objective envelope plus the bundle."""
    t = math.tan(math.radians(theta_deg))
    h = 0.0
    while h <= h_top_mm:
        y = (z_front_mm + h) * t
        if y < nose_radius(h, r0_mm, alpha_deg, r_max_mm) + r_bundle_mm:
            return False
        h += 0.25
    return True


def min_oblique_angle_deg(z_front_mm, r0_mm, alpha_deg, r_bundle_mm, r_max_mm=15.5):
    for th in [x * 0.5 for x in range(10, 178)]:           # 5 .. 88.5 deg
        if ray_clears_objective(th, z_front_mm, r0_mm, alpha_deg, r_bundle_mm, r_max_mm):
            return th
    return None


def opening_half_width_needed_mm(theta_deg, z_plane_mm, r_bundle_mm):
    """Half-width of an opening at height z_plane (above the focus) so the oblique bundle passes."""
    return z_plane_mm * math.tan(math.radians(theta_deg)) + r_bundle_mm


def feasible(theta_deg, z_frame_top, z_lid_top, frame_half_w, lid_half_w, r_bundle):
    return {"frame_needs_mm": opening_half_width_needed_mm(theta_deg, z_frame_top, r_bundle),
            "lid_needs_mm": opening_half_width_needed_mm(theta_deg, z_lid_top, r_bundle),
            "frame_ok": opening_half_width_needed_mm(theta_deg, z_frame_top, r_bundle) <= frame_half_w,
            "lid_ok": opening_half_width_needed_mm(theta_deg, z_lid_top, r_bundle) <= lid_half_w}


def foreshortening(theta_deg):
    """Apparent length of a feature across the capillary (y) seen at theta from vertical: cos(theta)."""
    return math.cos(math.radians(theta_deg))
