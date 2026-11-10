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
OBJ_UNRESOLVED = ["actual WD for this objective version/configuration", "safe clearance margin", "WD-vs-cover curve", "front-lens recess depth and clear aperture"]
OBJ_WD_CONSERVATIVE_MM = 3.76          # decision: conservative preliminary clearance reference (current Evident listing minimum)

# Olympus Microscope Components Guide p.15, LCPLN-IR dimensional drawing (https://www.lri.se/pdf/olympus/Objective_lenses.pdf).
# Measured from the supplied drawing: dimensions below the 45 mm parfocal seat; BRACKETED values on the drawing are reference dimensions.
# Axial positions are heights h above the NOSE FRONT PLANE (40.5 mm body length below the shoulder). The nose-tip depth of the front lens and
# the optical clear aperture are NOT given and are NOT invented; the 17.7 mm front feature is recorded but not used to shrink the envelope.
OBJ_PARFOCAL_MM = 45.0
OBJ_BODY_LEN_MM = 40.5                 # (40.5) reference; 40.45 also printed
OBJ_THREAD_NECK = (20.32, 4.6)         # RMS W20.32 x 0.706 neck: diameter, height above the shoulder
OBJ_FRONT_FEATURE_D_MM = 17.7          # recorded, NOT used as a clearance reduction
# (diameter, h_lower, h_upper) segments of the stepped envelope; the nose chamfer is a cone from D_front at h=0 to D_lower at h=1.85
OBJ_D_FRONT, OBJ_D_LOWER, OBJ_D_COLLAR, OBJ_D_UPPER = 25.0, 29.5, 31.0, 28.0
OBJ_H_CHAMFER = OBJ_BODY_LEN_MM - 38.65        # 1.85 mm
OBJ_H_COLLAR = (OBJ_BODY_LEN_MM - 25.0, OBJ_BODY_LEN_MM - 19.8)   # 15.5 .. 20.7
OBJ_PROFILE_RH = [(0.0, 0.0), (OBJ_D_FRONT / 2, 0.0), (OBJ_D_LOWER / 2, OBJ_H_CHAMFER), (OBJ_D_LOWER / 2, OBJ_H_COLLAR[0]),
                  (OBJ_D_COLLAR / 2, OBJ_H_COLLAR[0]), (OBJ_D_COLLAR / 2, OBJ_H_COLLAR[1]), (OBJ_D_UPPER / 2, OBJ_H_COLLAR[1]),
                  (OBJ_D_UPPER / 2, OBJ_BODY_LEN_MM), (OBJ_THREAD_NECK[0] / 2, OBJ_BODY_LEN_MM),
                  (OBJ_THREAD_NECK[0] / 2, OBJ_BODY_LEN_MM + OBJ_THREAD_NECK[1]), (0.0, OBJ_BODY_LEN_MM + OBJ_THREAD_NECK[1])]


# ---- Olympus MPlanN 10x / NA 0.25 / WD 10.6 mm: the historical Raman objective (Chen 2017). NO DRAWING IS AVAILABLE. ----
OBJ10_NA = 0.25
OBJ10_WD_MM = 10.6
OBJ10_PARFOCAL_ASSUMED_MM = 45.0         # ASSUMED standard Olympus RMS parfocal length (verify)
OBJ10_D_MAX_ASSUMED_MM = 31.0            # ASSUMED upper bound = the 50x maximum diameter (verify against a drawing)
OBJ10_OFN_MM = None                      # UNKNOWN: Chen does not give it; FOV tables use labelled candidate values
_L10 = OBJ10_PARFOCAL_ASSUMED_MM - OBJ10_WD_MM
OBJ10_PROFILE_RH = [(0.0, 0.0), (OBJ10_D_MAX_ASSUMED_MM / 2, 0.0), (OBJ10_D_MAX_ASSUMED_MM / 2, _L10), (OBJ_THREAD_NECK[0] / 2, _L10),
                    (OBJ_THREAD_NECK[0] / 2, _L10 + OBJ_THREAD_NECK[1]), (0.0, _L10 + OBJ_THREAD_NECK[1])]
OBJECTIVE_PROFILES = {"50x": OBJ_PROFILE_RH, "10x": OBJ10_PROFILE_RH}
OBJECTIVE_PROFILE_STATUS = {"50x": "from the Olympus drawing (published)", "10x": "PLACEHOLDER: bounding cylinder from assumed parfocal length and maximum diameter; NOT a drawing"}


def plate_spherical_aberration_waves(t_mm, n, na, wavelength_nm):
    """Primary spherical aberration W040 of a plane-parallel plate in the converging beam, in waves:
    W040 = t (n^2 - 1) NA^4 / (8 n^3). A corrected 'collar' objective compensates it; an uncorrected one does not."""
    return t_mm * 1e6 * (n**2 - 1) * na**4 / (8 * n**3) / wavelength_nm


def strehl_from_sa(w040_waves, refocused=True):
    """Marechal-type Strehl from primary SA: RMS = W040/(6 sqrt5) with best refocus, W040/(3 sqrt5) without; Strehl = exp(-(2 pi RMS)^2)."""
    import math
    rms = w040_waves / (6 * math.sqrt(5) if refocused else 3 * math.sqrt(5))
    return math.exp(-((2 * math.pi * rms) ** 2))


def dof_wave_um(wavelength_nm, na, n=1.0):
    """Wave-optics depth of focus n lambda / NA^2 [um] (detector term ignored; the manufacturer gives 0.65 um for the 50x)."""
    return n * wavelength_nm * 1e-3 / na**2


def paraxial_focus_shift_mm(t_mm, n):
    """Focus moves deeper by t (1 - 1/n) when a glass plate of thickness t is added in the beam (paraxial)."""
    return t_mm * (1.0 - 1.0 / n)


def objective_radius_at(h_mm, profile=None):
    """Envelope radius [mm] at height h above the nose front plane (piecewise from the drawing; 0 above the thread neck)."""
    pts = profile or OBJ_PROFILE_RH
    r = 0.0
    for (r0, h0), (r1, h1) in zip(pts[1:-2], pts[2:-1]):
        if h0 <= h_mm <= h1:
            if h1 == h0:
                return max(r0, r1)
            r = max(r, r0 + (r1 - r0) * (h_mm - h0) / (h1 - h0))
    return r


def wd_at_cover(cover_mm, wd=OBJ_WD_GLASS_MM, cover_range=OBJ_COVER_RANGE_MM):
    """WD for a given cover thickness by LINEAR interpolation between the two published end values.
    ASSUMPTION: the datasheet gives only the endpoints (5.09 mm at 0 mm cover, 4.35 mm at 1.2 mm); the curve is not published."""
    c0, c1 = cover_range
    if not (c0 <= cover_mm <= c1):
        raise ValueError(f"cover {cover_mm} mm outside correction range {cover_range}")
    return wd[1] + (wd[0] - wd[1]) * (cover_mm - c0) / (c1 - c0)


#  Published working distance vs correction-collar / cover-glass thickness [mm]. THREE SOURCES DISAGREE; none is validated for this objective
#  version, wavelength or sample geometry. Edmund page also states: wavelength range 700-1300 nm (an IR-corrected objective), depth of field
#  0.65 um, resolving power 0.52 um, focal length 3.6 mm, entrance pupil 4.68 mm, FOV 0.44 mm.
WD_MODELS = {
    "guide_1100nm": ((0.0, 4.5), (0.6, 4.3), (1.2, 4.1)),            # Olympus components guide (owner): 1100 nm
    "evident_edmund_glass": ((0.0, 4.5), (1.2, 3.76)),                # current Evident / Edmund listing, glass
    "evident_china": ((0.0, 5.09), (1.2, 4.35)),                      # regional Evident listing
}
OBJ_DOF_UM = 0.65                       # manufacturer depth of field (Edmund listing)
OBJ_WAVELENGTH_RANGE_NM = (700, 1300)   # corrected range: visible imaging / 532 nm Raman performance UNVERIFIED


def wd_model_mm(collar_mm, model="evident_edmund_glass"):
    """Working distance at a correction-collar setting by piecewise-linear interpolation of the published points of `model`."""
    pts = WD_MODELS[model]
    if not (pts[0][0] <= collar_mm <= pts[-1][0]):
        raise ValueError(f"collar {collar_mm} outside {pts[0][0]}..{pts[-1][0]} mm")
    for (c0, w0), (c1, w1) in zip(pts[:-1], pts[1:]):
        if c0 <= collar_mm <= c1:
            return w0 + (w1 - w0) * (collar_mm - c0) / (c1 - c0)


def front_plane_alt_mm(wd_mm, glass_above_focus_mm):
    """Alternative front-plane height above the focus: WD (lens to first glass surface) + glass thickness the collar is set for
    (geometric lens-to-sample distance for a sample directly under the glass). Larger than the conservative cover-top + WD placement."""
    return wd_mm + glass_above_focus_mm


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
