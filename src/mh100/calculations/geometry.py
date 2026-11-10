"""8.1 Geometry and capillary volume. SI units."""
import math


def area(d):
    """A = pi d^2 / 4  [m^2]"""
    if d <= 0:
        raise ValueError("diameter must be > 0")
    return math.pi * d**2 / 4.0


def volume(d, length):
    """V = A L  [m^3]"""
    if length <= 0:
        raise ValueError("length must be > 0")
    return area(d) * length


def volume_bounds(d, tol, length):
    """(V_min, V_nominal, V_max) from ID tolerance +/- tol [m]. Worst-case, not statistical."""
    return volume(d - tol, length), volume(d, length), volume(d + tol, length)


def relative_volume_uncertainty(d, tol):
    """First-order dV/V = 2 tol/d."""
    return 2.0 * tol / d


def finished_od(silica_od, coating_thickness):
    """D_finished = D_silica + 2 t_coat. Derived; supplier confirmation required."""
    return silica_od + 2.0 * coating_thickness


def wall_thickness(silica_od, d):
    return (silica_od - d) / 2.0


# ---- TSU100375 (Molex 106815-0140, datasheet 987651-3471, 2016.03) ----
TSU_ID, TSU_ID_TOL = 100e-6, 4e-6
TSU_OD_DATASHEET, TSU_OD_TOL = 363e-6, 10e-6
TSU_COATING = 15e-6                 # nominal per side
TSU_TEMP_RANGE_C = (-65.0, 125.0)   # datasheet operating temperature
OD_STATUS = "UNCONFIRMED: datasheet does not unambiguously say whether OD 363 um includes the coating"


TSU_NET_WEIGHT_PAGE = 0.198        # Molex product page 1068150140: "Net Weight 0.198/g" (unit basis NOT stated; per metre assumed)
RHO_SILICA = 2200.0                # kg/m3, textbook (assumed)
RHO_AF_RANGE = (1600.0, 2200.0)    # kg/m3, Teflon AF grades (assumed range; grade unknown)


def mass_per_length_g_per_m(silica_od, finished_od, d_id=TSU_ID, rho_af=2000.0, rho_si=RHO_SILICA):
    """Mass per metre [g/m] of silica tube + fluoropolymer coating (water-free)."""
    a_si = math.pi / 4 * (silica_od**2 - d_id**2)
    a_af = math.pi / 4 * (finished_od**2 - silica_od**2)
    return (rho_si * a_si + rho_af * a_af) * 1e3


def od_scenarios(od=TSU_OD_DATASHEET, tol=TSU_OD_TOL, coating=TSU_COATING, d_id=TSU_ID):
    """Two readings of the datasheet OD. Neither is verified; groove, ferrule and seal geometry must not be finalized.
    A: 'od' is the COATED outside diameter (datasheet figure appears to label it so) -> silica = od - 2 coating.
    B: 'od' is the bare silica OD (README assumption)                              -> finished = od + 2 coating."""
    out = {}
    for key, silica, finished in (("A_od_is_coated", od - 2 * coating, od), ("B_od_is_bare", od, od + 2 * coating)):
        out[key] = {"silica_od": silica, "finished_od": finished, "finished_od_min": finished - tol,
                    "finished_od_max": finished + tol, "wall": wall_thickness(silica, d_id), "status": OD_STATUS}
    return out
