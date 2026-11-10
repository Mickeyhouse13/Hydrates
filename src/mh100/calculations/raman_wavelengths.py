"""Optical compatibility of the two Raman configurations over the three selectable excitation wavelengths (532, 633, 785 nm).

Configurations kept SEPARATE:  10x MPlanN (published benchmark with 532 nm, NA 0.25, WD 10.6 mm)  and  x50_Nir = Olympus LCPLN50XIR (NA 0.65, corrected 700-1300 nm,
Edmund/Evident listing).  What can be computed without the unknown objective dispersion data: Stokes wavelengths, whether excitation and Stokes light fall inside the
objective's stated corrected range, diffraction-limited spot and wave-optics axial scale, and the UNCORRECTED spherical aberration of a plane plate in the path
(the 50x correction collar, range 0-1.2 mm, is meant to cancel it at its design wavelength; its setting and its behaviour at other wavelengths are unverified).
NOT computed (unknown): objective transmission and chromatic focal shift at 532/633 nm, filter set, detector response of the installed Synapse BiDD, sample power.
"""
from __future__ import annotations

from . import optics as o

LASERS_NM = (532.0, 633.0, 785.0)
# Fused-silica refractive index (Malitson dispersion, textbook values) at the three excitation wavelengths
N_SILICA = {532.0: 1.4607, 633.0: 1.4570, 785.0: 1.4533}
BANDS_CM1 = {"CH4 in large cage (2904)": 2904.0, "CH4 in small cage (2915)": 2915.0, "water O-H stretch (~3400, broad)": 3400.0}
OBJECTIVES = {"10x MPlanN (published benchmark)": {"na": o.OBJ10_NA, "range_nm": None}, "x50_Nir LCPLN50XIR": {"na": o.OBJ_NA, "range_nm": tuple(o.OBJ_WAVELENGTH_RANGE_NM)}}


def stokes_nm(excitation_nm, shift_cm1):
    return 1.0 / (1.0 / excitation_nm - shift_cm1 * 1e-7)


def inside(range_nm, lam):
    return None if range_nm is None else (range_nm[0] <= lam <= range_nm[1])


def table(glass_mm=1.0):
    rows = []
    for obj, spec in OBJECTIVES.items():
        for lam in LASERS_NM:
            na = spec["na"]
            band, shift = list(BANDS_CM1.items())[0]
            ls = stokes_nm(lam, shift)
            sa = o.plate_spherical_aberration_waves(glass_mm, N_SILICA[lam], na, lam)
            rows.append({"objective": obj, "excitation_nm": lam, "excitation_in_corrected_range": inside(spec["range_nm"], lam),
                         "stokes_2904_nm": round(ls, 1), "stokes_in_corrected_range": inside(spec["range_nm"], ls),
                         "spot_radius_um": round(0.61 * lam * 1e-3 / na, 3), "axial_scale_um": round(o.dof_wave_um(lam, na), 2),
                         "uncorrected_SA_waves_at_1mm_silica": round(sa, 3), "strehl_uncorrected": round(o.strehl_from_sa(sa), 4),
                         "status": ("corrected range not stated in the sources used" if spec["range_nm"] is None else
                                    "inside the stated 700-1300 nm range" if inside(spec["range_nm"], lam) and inside(spec["range_nm"], ls) else
                                    "OUTSIDE the stated range for excitation and/or Stokes: validate focus, transmission, aberration"),
                         "note": "software option only; physical laser status and sample power unverified"})
    for lam in LASERS_NM:
        rows.append({"objective": "Stokes wavelengths (all objectives)", "excitation_nm": lam,
                     **{f"stokes_{k.split()[0].lower()}_{int(v)}_nm": round(stokes_nm(lam, v), 1) for k, v in BANDS_CM1.items()}})
    return rows
