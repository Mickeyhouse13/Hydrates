# MH-100 — Cooling Hardware Comparison: Existing TE Technology vs Proposed Rev A

Status: **DRAFT** (2026-11-16). Numbers from `docs/phase6_architecture.md` §2–3 and `config/equipment.yaml`.

## 1. Question

The existing laboratory uses a TE Technology HP-127-1.4-1.5-74 TEC (62×62 mm, 65 W rated), MP-2444 thermistor, and an RS485 PID controller (model unidentified). The owner confirms these are the current hardware.

The MH-100 Rev A design (phase6_architecture.md §3) found that 30×30 mm modules are **grossly oversized** for the MH-100 cold load (~0.84 W at ΔT ≈ 19 K) and suggested 15 mm class modules for better COP. The 62×62 mm existing TEC is even larger.

**Should MH-100 replace the existing TEC, or retain it?**

## 2. Existing Hardware

| Item | Value | Provenance |
|---|---|---|
| TEC module | TE Technology HP-127-1.4-1.5-74 | OWNER_CONFIRMED_REUSE |
| Active area | 62 × 62 mm (est. from part number) | PART-NUMBER ESTIMATE, not a verified datasheet figure (reconciled 2026-11-17 with `docs/tec_integration_decision.md`, which uses the same caveat for this number) |
| Rated Qmax | 65 W | MANUFACTURER_DOCUMENT |
| Thermistor | MP-2444 | OWNER_CONFIRMED_REUSE |
| Controller | RS485 PID (model unknown) | OWNER_CONFIRMED_REUSE |
| Observed setpoint/reading | 10.00 / 9.82 °C | OBSERVED_SOFTWARE_SETTING |

## 3. MH-100 Thermal Requirements

From phase6_architecture.md §2:

- Design cold load: **0.84 W** (rail at 2 °C, T2 topology, 1.5× margin applied)
- Actual cold load at 5 °C rail: ~0.48 W (T2) to 0.39 W (T1)
- Required ΔT: ~17–22 K (rail 2–5 °C, hot side 20–25 °C)
- Target uniformity: ≤ 0.1 K across the observation zone (benchmark from Chen 2017)
- Cooled length: 50 mm capillary in the PEEK cartridge

## 4. Comparison

| Criterion | Existing HP-127-1.4-1.5-74 (62×62) | Proposed 15 mm class modules |
|---|---|---|
| Thermal capacity | 65 W rated — 77× the design load | ~5–10 W — 6–12× the design load |
| COP at 0.84 W, ΔT 19 K | Very poor (~0.1–0.2 est.): back-conduction through 127 couples dominates | Better (~0.4–0.6): fewer couples, less parasitic conduction |
| Electrical power | ~4–8 W est. for 0.84 W pumped | ~0.5–1.5 W |
| Heat rejection (hot side) | ~5–9 W | ~1.4–2.3 W |
| Physical fit to PEEK cartridge | 62 mm square — wider than the 60×12 mm rail; does not fit the T2 cartridge geometry | 15 mm modules fit under the 12 mm wide rail (1 or 2 modules) |
| Controller compatibility | Existing RS485 PID drives this module directly | New modules need compatible current/voltage; controller may or may not drive them |
| Transmitted illumination | Continuous plate — no optical access below the rail | Small modules can be placed either side of a gap (split-TEC, phase6 §4 option O2) |
| Procurement | Already in the lab | Must source; 10–15 mm sealed modules with low-current rating are uncommon |
| Risk | Known working hardware | New modules introduce integration unknowns |

## 5. Assessment

The existing 62×62 mm TEC **does not fit the MH-100 PEEK cartridge geometry** (T2 topology). The T2 cartridge rail is 60×12 mm; the TEC sits below it in a 60×30 mm envelope. A 62×62 mm module is physically too large for this arrangement.

However, **the MH-100 customization scope is only the microsystem**. If the T2 cartridge is redesigned to accommodate the existing TEC footprint (or if a T1 arrangement is used where the rail sits directly on the TEC), the existing module works thermally — it's grossly oversized but functional, with the efficiency penalty of higher electrical power and heat rejection.

**Two paths forward:**

**Path A — Retain existing TEC:** Modify the cartridge/base to accept the 62×62 mm footprint. Accept the efficiency penalty (extra ~3–6 W electrical, ~4–7 W heat rejection). The existing controller, thermistor, and wiring stay as-is. No transmitted illumination below the capillary (unless the module is physically modified, which is not recommended). This is the lower-risk path.

**Path B — Size-matched modules:** Use 15 mm class modules that fit the T2 cartridge geometry. Better COP, lower heat rejection, and enables the split-TEC arrangement for transmitted illumination. Requires verifying controller compatibility with the new module's current/voltage, and sourcing the modules. This is the better-engineered path but introduces procurement and integration unknowns.

## 6. Recommendation

**Retain the existing TE Technology hardware unless the T2 cartridge geometry makes it physically impossible.** The design constraint from the owner is clear: "Do not specify a new TEC or chiller unless justified by compatibility and thermal calculations." The existing module works. The efficiency penalty (a few extra watts of electrical power and heat rejection) is inconsequential for a laboratory bench experiment.

If the T2 cartridge design **requires** a smaller TEC footprint for mechanical reasons (not efficiency), that is a justified replacement — document the geometric incompatibility and the selected replacement module. The existing controller and thermistor should still be retained if the replacement module is electrically compatible.

**Transmitted illumination** is a separate design decision. If it is required, the split-TEC arrangement (phase6 §4, option O2) forces smaller modules regardless of efficiency. That justification is mechanical/optical, not thermal.

## 7. Items NOT resolved by this comparison

- Exact controller model and protocol (Modbus RTU? proprietary?)
- Whether the existing controller can drive smaller modules (current/voltage range)
- T2 cartridge base dimensions — does the 62 mm module actually fit any feasible base layout?
- Liquid cold-plate sizing if the existing module is retained (higher Qh)
- Whether transmitted illumination is a hard requirement for MH-100 Rev A
