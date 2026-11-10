"""8.11 Optical field of view. Camera sensor / relay magnification are UNKNOWN: required inputs."""


def object_field(ofn_mm, magnification):
    """Max nominal object field = OFN / M [mm]."""
    return ofn_mm / magnification


def camera_fov(sensor_dim_mm, magnification, relay_mag=1.0):
    """Recorded field = sensor dimension / (objective M x relay M) [mm]."""
    return sensor_dim_mm / (magnification * relay_mag)


def um_per_pixel(pixel_um, magnification, relay_mag=1.0):
    return pixel_um / (magnification * relay_mag)


def abbe_limit_um(wavelength_nm, na):
    """lambda / (2 NA) [um] lateral diffraction limit (widefield)."""
    return wavelength_nm * 1e-3 / (2.0 * na)


def cone_half_angle_deg(na, n=1.0):
    """Marginal-ray half angle asin(NA/n) [deg]; n=1 for a dry objective."""
    import math
    return math.degrees(math.asin(na / n))


def cone_radius(depth_mm, na, n=1.0):
    """Radius of the illumination/collection cone at distance depth_mm from the focus toward the objective [mm].
    Geometric only: the objective barrel/nose outer diameter is NOT included (unknown)."""
    import math
    return depth_mm * math.tan(math.asin(na / n))


def fields_to_span(window_mm, field_mm):
    """Number of non-overlapping fields to tile a window length."""
    return window_mm / field_mm


# ---- Olympus/Evident LCPLN50XIR (specs supplied by user from Evident and Edmund Optics listings) ----
OBJ_M, OBJ_NA, OBJ_OFN_MM = 50.0, 0.65, 22.0
OBJ_WD_GLASS_MM = (4.35, 5.09)       # Evident (China, official): WD range for cover glass 0 ... 1.2 mm
OBJ_WD_EDMUND_CONFLICT_MM = (3.76, 4.50)  # Edmund/Evident-EU listing; DISAGREES, unresolved
OBJ_COVER_RANGE_MM = (0.0, 1.2)      # cover-glass correction-collar range
OBJ_BARREL_D_MAX_MM = 31.0           # Edmund spec: maximum external diameter (conservative collision cylinder)
OBJ_LENGTH_MM = 40.5                 # Edmund spec, excluding threads
OBJ_THREAD = "RMS W20.32 x 0.706"
OBJ_UNRESOLVED = ["nose/front-lens profile and diameter", "mechanical drawing", "safe clearance margin", "WD-vs-cover curve"]


def wd_at_cover(cover_mm, wd=OBJ_WD_GLASS_MM, cover_range=OBJ_COVER_RANGE_MM):
    """WD for a given cover thickness by LINEAR interpolation between the two published end values.
    ASSUMPTION: the datasheet gives only the endpoints (5.09 mm at 0 mm cover, 4.35 mm at 1.2 mm); the curve is not published."""
    c0, c1 = cover_range
    if not (c0 <= cover_mm <= c1):
        raise ValueError(f"cover {cover_mm} mm outside correction range {cover_range}")
    return wd[1] + (wd[0] - wd[1]) * (cover_mm - c0) / (c1 - c0)


def cone_radius_at_height(h_above_cover_mm, depth_focus_to_cover_mm, na=OBJ_NA):
    """Radius [mm] of the objective's marginal-ray cone at height h above the cover-glass top surface.
    CONSERVATIVE: straight air-cone from the focus (ignores refraction, which narrows the cone inside glass).
    depth_focus_to_cover = capillary-centre-to-cover-top distance = r_finished + air gap + cover thickness."""
    import math
    return (depth_focus_to_cover_mm + h_above_cover_mm) * math.tan(math.asin(na))


def max_feature_height_for_opening(width_mm, depth_focus_to_cover_mm, na=OBJ_NA):
    """Highest a plate/frame edge may sit above the cover top while an opening of `width_mm` still clears the cone."""
    import math
    return width_mm / (2.0 * math.tan(math.asin(na))) - depth_focus_to_cover_mm


def barrel_flat_zone_mm(visible_length_mm, barrel_d_mm=OBJ_BARREL_D_MAX_MM):
    """Conservative collision envelope: a 31 mm cylinder from the front-lens plane upward, translated along the
    visible length, sweeps a (visible_length + D) x D footprint. Anything inside it must stay below the front-lens plane."""
    return visible_length_mm + barrel_d_mm, barrel_d_mm
