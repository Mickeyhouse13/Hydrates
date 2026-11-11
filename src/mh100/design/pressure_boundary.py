"""Pressure-boundary scenarios beyond the Rev A interface review (which supplies blockage, trapped-dissociation, rupture and the documented fitting ratings).
Adds: thermal expansion of a locked liquid, regulator / valve failure, pump-limit overshoot and capillary-breakage reaction. Order-of-magnitude BOUNDS to size requirements; they do not
qualify the assembled boundary (that is an independent safety requirement). ASSUMED inputs are named."""
from __future__ import annotations

import CoolProp.CoolProp as CP

from mh100.calculations import pressure_interfaces as pi


def locked_liquid_dp_bar(t_from_k, t_to_k, p_bar=50.0, n=200):
    """Pressure rise of a liquid-filled rigid volume heated from t_from to t_to: dP = integral (alpha / beta) dT (water, CoolProp; rigid walls and no gas pocket = UPPER bound)."""
    tot = 0.0
    dt = (t_to_k - t_from_k) / n
    for i in range(n):
        t = t_from_k + (i + 0.5) * dt
        a = CP.PropsSI("ISOBARIC_EXPANSION_COEFFICIENT", "T", t, "P", p_bar * 1e5, "Water")
        b = CP.PropsSI("ISOTHERMAL_COMPRESSIBILITY", "T", t, "P", p_bar * 1e5, "Water")
        tot += a / b * dt
    return tot / 1e5


def scenarios(p):
    enc = pi.enclosure_volume_ml(p)
    rows = [
        {"id": "S1", "scenario": "hydrate or ice plug blocks the capillary, pump continues", "bound": " / ".join(f"{pi.liquid_overpressure_rate_bar_s(1.0, v):.1f} bar/s" for v in (0.1, 1.0, 10.0)),
         "inputs": "Q = 1 uL/min, liquid volume 0.1 / 1 / 10 mL (water 4.6e-10 /Pa, rigid)", "requirement": "independent over-pressure trip + pump limit below the weakest documented element; relief"},
        {"id": "S2", "scenario": "trapped plug dissociates in a rigid liquid-full trap", "bound": " / ".join(f"+{pi.trapped_dissociation_bar(10, v):.1f} bar" for v in (1, 10, 100)) + "; 27 mm plug in 1 uL: +%.0f bar" % pi.trapped_dissociation_bar(27, 1),
         "inputs": "10 mm plug in 1 / 10 / 100 uL; ideal gas, nothing dissolved (upper bound)", "requirement": "no isolating valve between the reactor and the relief path unless the isolated volume is qualified"},
        {"id": "S3", "scenario": "locked liquid warms (stopped-flow mode, line isolated)", "bound": f"+{locked_liquid_dp_bar(278.15, 293.15):.0f} bar for 5 -> 20 C; +{locked_liquid_dp_bar(278.15, 298.15):.0f} bar for 5 -> 25 C",
         "inputs": "water-filled rigid segment between closed valves, 50 bar start", "requirement": "stopped-flow isolation needs thermal-expansion relief or a gas-cushion / compliant volume: NOT qualified"},
        {"id": "S4", "scenario": "back-pressure regulator or downstream valve fails closed", "bound": "same as S1 at the pump flow", "inputs": "regulator spring/diaphragm failure (ASSUMED mode)", "requirement": "relief upstream of the regulator; do not rely on the regulator as a relief"},
        {"id": "S5", "scenario": "regulator or valve fails open / capillary breaks downstream", "bound": "loss of back pressure; flow limited by pump and tube bore", "inputs": "100 um bore, 50 bar: flow ~ pump limit", "requirement": "pump flow limit; vent to a defined location; methane detection"},
        {"id": "S6", "scenario": "capillary breaks inside the sealed enclosure", "bound": " / ".join(f"{pi.stored_gas_energy_j(60, v):.0f} J, +{pi.enclosure_overpressure_bar(60, v, enc):.1f} bar" for v in (1, 10, 68)),
         "inputs": f"60 bar; connected gas 1 / 10 / 68 mL; enclosure {enc:.0f} mL", "requirement": "enclosure relief to an approved vent; limit connected methane inventory; fragment containment; flammable-gas management"},
        {"id": "S7", "scenario": "pump over-range", "bound": "ISCO 65DM range 690 bar vs documented 5000 psi (345 bar) union and 200 bar BPR", "inputs": "documented ratings (SOURCED)", "requirement": "pump pressure limit and relief set pressure below the lowest documented component rating, with the capillary rating still unknown"},
    ]
    return rows


QUALIFICATION_REQUIREMENTS = [
    ("PB-01", "Obtain the capillary pressure rating (or a qualification test plan) from Molex for the finished OD actually used.", "BLOCKER (not obtained)"),
    ("PB-02", "Obtain manufacturer ratings and compatible connection designs for every pressure-bearing element (fitting-to-capillary seal, tee, valves, regulator, transducers) at the working fluid (methane + water) and temperature.", "BLOCKER (partly sourced; capillary-OD compatibility unverified)"),
    ("PB-03", "Define the maximum allowable working pressure of the assembled boundary and set pump limit, trip and relief below it, each independent of the control software.", "BLOCKER"),
    ("PB-04", "Hydrate-blockage, trapped-pressure, locked-liquid expansion, regulator failure and capillary-breakage analyses reviewed by the facility safety authority.", "BLOCKER (bounds only in this repo)"),
    ("PB-05", "Qualify the assembled boundary (proof / leak test at the facility-approved procedure) independently of component ratings and elastic stress calculations.", "BLOCKER"),
    ("PB-06", "Isolation / relief strategy for each operating mode; stopped-flow (mode C) must not run before PB-03..PB-05 are met.", "BLOCKER for mode C"),
    ("PB-07", "Enclosure relief path, approved vent, methane detection and glass-fragment containment.", "BLOCKER (undesigned)"),
    ("PB-08", "Institutional safety approval before any pressurised operation.", "BLOCKER (not requested)"),
]
