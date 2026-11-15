"""Brief section 3.2: tubing comparison (uncoated fused silica, TSU Teflon-AF-coated silica, PFA, Teflon AF tubing).

Compares the candidates on the quantities that can be computed from sourced data at the Rev A design point:
  * methane loss by permeation through the wetted wall, against the methane feed and the methane held in the cooled length
  * water loss by permeation (Teflon AF only: the datasheet gives an H2O permeability)
  * elastic hoop-stress factor (Lame) and, for polymers only, an indicative tensile margin (NOT a pressure rating)
  * refractive-index mismatch with water (wall lensing) and radial wall thermal resistance
  * inner-wall wettability (water contact angle) as reported, not as a prediction of hydrate morphology

Permeation through a cylindrical wall (steady, Fickian, permeability independent of pressure):
    N = 2 pi L P_m dp / ln(r_o / r_i)            [mol/s]
with P_m in mol m / (m2 s Pa); 1 Barrer = 1e-10 cm3(STP) cm / (cm2 s cmHg) = 3.348e-16 mol m / (m2 s Pa).

Evidence status is carried per value (see TUBE_DATA). Dimensions of PFA and Teflon AF tubes at 100 um ID are HYPOTHETICAL
(availability at that ID is not verified); the permeation result scales only as 1/ln(r_o/r_i), so the conclusion is
insensitive to the wall thickness chosen (see wall_sensitivity()).
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field

from . import mechanical as mech

BARRER_SI = 1e-10 * 1e-6 / 22.414e-3 * 1e-2 / 1e-4 / 1333.22   # cm3(STP) cm/(cm2 s cmHg) -> mol m/(m2 s Pa)
N_WATER = 1.333   # refractive index of water, sodium D line, ~20 C (textbook; temperature/wavelength dependence ignored)


@dataclass(frozen=True)
class Value:
    value: float | tuple | None
    status: str
    source: str = ""


@dataclass
class Tube:
    key: str
    name: str
    wetted: str
    r_i: float                 # m
    r_o_wall: float            # m, outer radius of the PRESSURE/PERMEATION wall (silica for coated tube)
    dims_status: str
    perm_ch4_barrer: Value
    perm_h2o_barrer: Value
    n_wall: Value
    contact_angle_deg: Value
    k_wall: Value
    tensile_MPa: Value | None = None
    notes: list[str] = field(default_factory=list)


def _tubes() -> dict[str, Tube]:
    silica_k = Value(1.4, "assumed-textbook", "repo materials.yaml (unsourced, A7)")
    silica_n = Value(1.458, "assumed-textbook", "fused silica n_D (textbook; not re-sourced here)")
    silica_ca = Value((5.0, 41.0), "reported-range",
                      "GLASS (not fused-silica) capillary: 41 deg after basic clean, 5 deg after O2 plasma (arXiv:1202.6582 SI); "
                      "fused-silica value at operating P,T under CH4 not found; depends on cleaning history; measure in the capillary")
    silica_perm = Value(0.0, "assumed-negligible", "dense fused silica: CH4 permeation treated as zero (textbook; not quantified here)")
    af2400_ch4 = Value(545.0, "derived",
                       "H2 2400 Barrer (Alentiev 1997, as cited in US 7811362) / H2:CH4 selectivity 4.4 (US 6896717, composite AF2400 membrane)")
    return {
        "TSU100375": Tube(
            "TSU100375", "Molex TSU100375, fused silica + external Teflon AF coating (approved Rev A tube)", "fused silica",
            50e-6, 166.5e-6, "supplier-confirmed (Molex 2026-11-15): ID 100, coated OD 363 +/-10, glass target OD 333 um (A10)",
            silica_perm, Value(0.0, "assumed-negligible", "silica wall"), silica_n, silica_ca, silica_k,
            notes=["The Teflon AF coating is OUTSIDE the silica: it is not wetted, is not the gas barrier and does not change permeation.",
                   "Coating index (1.29-1.31) is below water and silica: an index-matching medium outside should match silica, not the coating."]),
        "silica_bare": Tube(
            "silica_bare", "Uncoated (or polyimide-coated) fused silica, 100 um ID, same silica wall as TSU", "fused silica",
            50e-6, 166.5e-6, "assumed equal to TSU silica wall for comparison",
            silica_perm, Value(0.0, "assumed-negligible", "silica wall"), silica_n, silica_ca, silica_k,
            notes=["Polyimide-coated silica is opaque in the visible/UV; only bare or windowed sections are imageable."]),
        "PFA": Tube(
            "PFA", "PFA tubing, 1/16 in OD, 100 um ID (HYPOTHETICAL size)", "PFA",
            50e-6, 0.79375e-3, "HYPOTHETICAL (availability at 100 um ID not verified)",
            Value((0.77, 5.4), "bounded",
                  "upper bound = measured O2 in PFA film 5.4 Barrer (MIT labnetwork test report); CH4 < O2 in fluoropolymers. "
                  "Lower value = O2 scaled by the vendor N2/O2 ratio 91/637 (Fluorotherm), taking CH4 ~ N2 (ASSUMED)"),
            Value(None, "unknown", "no H2O permeability found"),
            Value(1.344, "vendor", "Fluorotherm PFA properties, n_D 25"),
            Value(None, "unknown", "no PFA water contact angle in the sources read"),
            Value(0.209, "vendor", "Fluorotherm PFA properties"),
            Value((28.0, 31.0), "vendor", "Fluorotherm PFA properties, 23 C")),
        "AF2400": Tube(
            "AF2400", "Teflon AF2400 tubing, 100 um ID, 50 um wall (HYPOTHETICAL size)", "Teflon AF2400",
            50e-6, 100e-6, "HYPOTHETICAL",
            af2400_ch4, Value(4026.0, "vendor", "Teflon AF datasheet (DuPont/Chemours), AF2400 H2O"),
            Value(1.29, "vendor", "Teflon AF datasheet"), Value(105.0, "vendor", "Teflon AF datasheet"),
            Value(None, "unknown", "datasheet gives no thermal conductivity"), Value(26.4, "vendor", "Teflon AF datasheet, 23 C")),
        "AF1600": Tube(
            "AF1600", "Teflon AF1600 tubing, 100 um ID, 50 um wall (HYPOTHETICAL size)", "Teflon AF1600",
            50e-6, 100e-6, "HYPOTHETICAL",
            Value(545.0 * 130.0 / 490.0, "estimated", "AF2400 CH4 value scaled by the datasheet N2 ratio AF1600/AF2400 = 130/490 (ASSUMED scaling)"),
            Value(1142.0, "vendor", "Teflon AF datasheet, AF1600 H2O"),
            Value(1.31, "vendor", "Teflon AF datasheet"), Value(104.0, "vendor", "Teflon AF datasheet"),
            Value(None, "unknown", "datasheet gives no thermal conductivity"), Value(26.9, "vendor", "Teflon AF datasheet, 23 C")),
    }


TUBE_DATA = _tubes()


def permeation_mol_s(perm_barrer: float, length_m: float, dp_pa: float, r_i: float, r_o: float) -> float:
    """Steady permeation through a cylindrical wall [mol/s]."""
    if r_o <= r_i or length_m <= 0:
        raise ValueError("need r_o > r_i and length > 0")
    return 2.0 * math.pi * length_m * perm_barrer * BARRER_SI * dp_pa / math.log(r_o / r_i)


def gas_inventory_mol(r_i: float, length_m: float, gas_fraction: float, c_gas_mol_m3: float) -> float:
    """Methane held as gas in a tube length [mol] (no-slip gas fraction unless a holdup is supplied)."""
    if not 0.0 <= gas_fraction <= 1.0:
        raise ValueError("gas fraction must be in [0, 1]")
    return math.pi * r_i**2 * length_m * gas_fraction * c_gas_mol_m3


def wall_resistance_per_m(r_i: float, r_o: float, k: float) -> float:
    """Radial conduction resistance per unit length [K m / W]: ln(ro/ri)/(2 pi k)."""
    return math.log(r_o / r_i) / (2.0 * math.pi * k)


def hoop_stress_Pa(p_pa: float, r_i: float, r_o: float) -> float:
    return mech.lame_hoop_inner(p_pa, r_i, r_o)


def index_mismatch(n_wall: float, n_fluid: float = N_WATER) -> float:
    return n_wall - n_fluid


def _mid(v):
    return 0.5 * (v[0] + v[1]) if isinstance(v, tuple) else v


def compare(p_pa: float, ch4_feed_mol_s: float, c_gas_mol_m3: float, gas_fraction: float, p_h2o_pa: float,
            water_feed_mol_s: float, length_m: float = 0.05) -> list[dict]:
    """One row per tube at a design state. dp for CH4 = full absolute pressure (purged enclosure, ~0 CH4 outside).
    dp for H2O = p_h2o_pa (saturated water inside, dry purge outside)."""
    rows = []
    for t in TUBE_DATA.values():
        pc = t.perm_ch4_barrer.value
        lo, hi = (pc if isinstance(pc, tuple) else (pc, pc))
        n_lo = permeation_mol_s(lo, length_m, p_pa, t.r_i, t.r_o_wall) if lo else 0.0
        n_hi = permeation_mol_s(hi, length_m, p_pa, t.r_i, t.r_o_wall) if hi else 0.0
        inv = gas_inventory_mol(t.r_i, length_m, gas_fraction, c_gas_mol_m3)
        ph = t.perm_h2o_barrer.value
        nw = permeation_mol_s(ph, length_m, p_h2o_pa, t.r_i, t.r_o_wall) if ph else (0.0 if ph == 0.0 else None)
        row = {
            "tube": t.key, "wetted": t.wetted, "dims_status": t.dims_status,
            "perm_CH4_barrer": pc, "perm_status": t.perm_ch4_barrer.status,
            "CH4_loss_mol_s": (n_lo, n_hi), "CH4_loss_over_feed": (n_lo / ch4_feed_mol_s, n_hi / ch4_feed_mol_s),
            "gas_inventory_mol": inv,
            "inventory_turnover_s": (inv / n_hi if n_hi else math.inf, inv / n_lo if n_lo else math.inf),
            "H2O_loss_over_feed": (nw / water_feed_mol_s) if nw is not None else None,
            "hoop_factor": mech.lame_hoop_factor(t.r_i, t.r_o_wall),
            "hoop_stress_MPa": hoop_stress_Pa(p_pa, t.r_i, t.r_o_wall) / 1e6,
            "tensile_MPa": t.tensile_MPa.value if t.tensile_MPa else None,
            "n_wall": t.n_wall.value, "dn_vs_water": index_mismatch(t.n_wall.value),
            "contact_angle_deg": t.contact_angle_deg.value,
            "R_wall_K_m_per_W": wall_resistance_per_m(t.r_i, t.r_o_wall, _mid(t.k_wall.value)) if t.k_wall.value else None,
        }
        if row["tensile_MPa"]:
            row["tensile_over_hoop"] = _mid(row["tensile_MPa"]) / row["hoop_stress_MPa"]
        rows.append(row)
    return rows


def wall_sensitivity(perm_barrer: float, length_m: float, dp_pa: float, r_i: float, ratios=(1.5, 2.0, 4.0, 16.0)) -> dict:
    """Permeation for several r_o/r_i: shows the 1/ln(ratio) weak dependence on wall thickness."""
    return {k: permeation_mol_s(perm_barrer, length_m, dp_pa, r_i, k * r_i) for k in ratios}
