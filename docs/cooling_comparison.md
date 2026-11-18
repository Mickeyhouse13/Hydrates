# MH-100 — Cooling Hardware Comparison: Existing TE Technology vs Proposed Rev A

Status: **DRAFT** (2026-11-16). Numbers from `docs/phase6_architecture.md` §2–3 and `config/equipment.yaml`.

**CORRECTED 2026-11-17:** the owner has supplied the manufacturer datasheet for the real TEC module in
use, the **Tark Thermal Solutions CP14-127-06-L1-W4.5** (MFG P/N 56760-505) -- this supersedes the
HP-127-1.4-1.5-74 identification below, which traced back to the Chen et al. 2017 source paper rather
than a datasheet for the module actually in hand. The controller's protocol is also now resolved (Sec.2).

## 1. Question

The existing laboratory uses a Tark Thermal Solutions CP14-127-06-L1-W4.5 TEC (40×40 mm, 49.3 W rated at
ΔT=0/Thot=27°C), with a controller that is one of two real candidates -- a TE Technology TC-720 (USB) or a
TC-24-25-family unit (RS-485); narrowed 2026-11-16/17, `docs/integration_architecture.md` Sec.4 -- not the
TE Technology HP-127-1.4-1.5-74/RS485-PID-of-unknown-model combination this document originally assumed
from the source paper. The owner confirms the TEC module is the current hardware (2026-11-17 datasheet
upload); the controller candidates are narrowed but not confirmed to one model.

The MH-100 Rev A design (phase6_architecture.md §3) found that 30×30 mm modules are **grossly oversized**
for the MH-100 cold load (~0.84 W at ΔT ≈ 19 K) and suggested 15 mm class modules for better COP. The
40×40 mm existing TEC is also oversized for this load (`docs/phase7_fluid_temperature_tec.md`: 34–74×
capacity margin), though less extremely than the previously-assumed 62×62 mm part.

**Should MH-100 replace the existing TEC, or retain it?**

## 2. Existing Hardware

| Item | Value | Provenance |
|---|---|---|
| TEC module | Tark Thermal Solutions CP14-127-06-L1-W4.5 (MFG P/N 56760-505) | OWNER_CONFIRMED_REUSE (datasheet supplied 2026-11-17); corrects the previous HP-127-1.4-1.5-74 identification below |
| Active area | 40 × 40 mm, 3.81 mm thick | SOURCED (manufacturer datasheet) |
| Rated Qmax | 49.3 W (ΔT=0, Thot=27°C); Imax 6.0 A, Vmax 13.9 V, 2.17 Ω | SOURCED (manufacturer datasheet) |
| Thermistor | MP-2444 (from the original Chen et al. 2017 identification; not reconfirmed against the Tark module) | OWNER_CONFIRMED_REUSE |
| Controller | TE Technology TC-720 OR TC-24-25-family | Two real candidates, narrowed 2026-11-16/17, settled by a one-glance physical check not yet performed (docs/integration_architecture.md Sec.4) |
| Observed setpoint/reading | 10.00 / 9.82 °C | OBSERVED_SOFTWARE_SETTING |

### Superseded identification (kept for traceability, not current)

| Item | Value | Provenance |
|---|---|---|
| TEC module | TE Technology HP-127-1.4-1.5-74 | Traced to the Chen et al. 2017 source paper, never a verified datasheet for the module actually in hand -- SUPERSEDED 2026-11-17 |
| Active area | 62 × 62 mm (est. from part number) | PART-NUMBER ESTIMATE, not a verified datasheet figure -- SUPERSEDED 2026-11-17 |
| Rated Qmax | 65 W | MANUFACTURER_DOCUMENT (for the superseded part, not the real one) |
| Controller | RS485 PID (model unknown) | PARTIALLY SUPERSEDED 2026-11-17 by the narrowed candidates above -- the RS-485-family candidate actually carries this description forward rather than replacing it outright |

## 3. MH-100 Thermal Requirements

From phase6_architecture.md §2:

- Design cold load: **0.84 W** (rail at 2 °C, T2 topology, 1.5× margin applied)
- Actual cold load at 5 °C rail: ~0.48 W (T2) to 0.39 W (T1)
- Required ΔT: ~17–22 K (rail 2–5 °C, hot side 20–25 °C)
- Target uniformity: ≤ 0.1 K across the observation zone (benchmark from Chen 2017)
- Cooled length: 50 mm capillary in the PEEK cartridge

## 4. Comparison

**CORRECTED 2026-11-17** to the real Tark CP14-127-06-L1-W4.5 numbers (`docs/phase7_fluid_temperature_tec.md`
§4 already modelled this module against the design-load range with the real datasheet):

| Criterion | Existing Tark CP14-127-06-L1-W4.5 (40×40) | Proposed 15 mm class modules |
|---|---|---|
| Thermal capacity | 49.3 W rated (ΔT=0, 27°C) — 34–74× the 0.51–0.93 W design-load range | ~5–10 W — 6–12× the design load |
| COP at design load | 0.4–1.0 (`docs/phase7_fluid_temperature_tec.md`) | Better (~0.4–0.6, comparable order): fewer couples, less parasitic conduction |
| Electrical power | 0.5–2.2 W (`docs/phase7_fluid_temperature_tec.md`, for the design-load range) | ~0.5–1.5 W |
| Heat rejection (hot side) | Not separately modelled here (Qh = Qc + Pin) | ~1.4–2.3 W |
| Physical fit to PEEK cartridge | 40 mm square — wider than the 60×12 mm rail; does not fit the T2 cartridge geometry as drawn | 15 mm modules fit under the 12 mm wide rail (1 or 2 modules) |
| Controller compatibility | TE Technology TC-720 OR TC-24-25-family (narrowed, not confirmed) — the TC-720's 6.0 A / 13.9 V operating point is comfortably within its 20 A / ≤36 V capacity; the TC-24-25 family's ratings are not transcribed here | New modules need compatible current/voltage; controller may or may not drive them |
| Transmitted illumination | Continuous plate — no optical access below the rail | Small modules can be placed either side of a gap (split-TEC, phase6 §4 option O2) |
| Procurement | Owner-supplied datasheet; possession/installation status not otherwise stated here | Must source; 10–15 mm sealed modules with low-current rating are uncommon |
| Risk | Real, sourced module and controller-protocol data; mounting still undesigned | New modules introduce integration unknowns |

## 5. Assessment

The existing 40×40 mm TEC **does not fit the MH-100 PEEK cartridge geometry as drawn** (T2 topology). The T2 cartridge rail is 12 mm wide; a 40 mm square module is physically much wider than that rail. This is a real, SOURCED mismatch (corrected 2026-11-17 from the earlier 62×62 mm estimate, which was wrong about the part but reached the same qualitative conclusion).

However, **the MH-100 customization scope is only the microsystem**. If the T2 cartridge is redesigned to accommodate the existing TEC footprint via a heat-spreading interposer (or if a T1 arrangement is used where the rail sits directly on the TEC), the existing module works thermally — it's grossly oversized but functional, with the efficiency penalty of higher electrical power and heat rejection than a size-matched module.

**Two paths forward:**

**Path A — Retain existing TEC:** Design a heat-spreading interposer to carry the 40×40 mm footprint down to the 12 mm rail (this interposer is the single biggest open item — see `docs/tec_integration_decision.md` §3 item 2, still NOT designed). Accept the efficiency penalty. The controller is one of two real, protocol-implemented candidates (TC-720 or TC-24-25-family, see Sec.4), narrowed but not confirmed to one model by a one-glance physical check that has not yet been performed; the thermistor (MP-2444, compatible with either candidate) and wiring are not reconfirmed against this specific module. No transmitted illumination below the capillary (unless the module is physically modified, which is not recommended). This is the lower-risk path.

**Path B — Size-matched modules:** Use 15 mm class modules that fit the T2 cartridge geometry. Better COP, lower heat rejection, and enables the split-TEC arrangement for transmitted illumination. Requires verifying controller compatibility with the new module's current/voltage, and sourcing the modules. This is the better-engineered path but introduces procurement and integration unknowns.

## 6. Recommendation

**Retain the existing TE Technology/Tark hardware unless the T2 cartridge geometry makes it physically impossible.** The design constraint from the owner is clear: "Do not specify a new TEC or chiller unless justified by compatibility and thermal calculations." The existing module works thermally. The efficiency penalty is inconsequential for a laboratory bench experiment.

If the T2 cartridge design **requires** a smaller TEC footprint for mechanical reasons (not efficiency), that is a justified replacement — document the geometric incompatibility and the selected replacement module. The existing controller should still be retained if the replacement module is electrically compatible (as the real Tark module already is, per Sec.4 above).

**Transmitted illumination** is a separate design decision. If it is required, the split-TEC arrangement (phase6 §4, option O2) forces smaller modules regardless of efficiency. That justification is mechanical/optical, not thermal.

## 7. Items NOT resolved by this comparison

- Controller model — **NARROWED to two real candidates 2026-11-16/17, NOT resolved to one** (TE Technology TC-720, USB, or a TC-24-25-family unit, RS-485; both protocols implemented and tested, docs/integration_architecture.md Sec.4). A one-glance physical check (nameplate, or USB-B vs RS-485 port) settles which, but has not been performed here. The paper's "RS485" wording now favors the TC-24-25-family candidate over the TC-720, which the earlier single-candidate identification had not accounted for.
- T2 cartridge base dimensions — does the 40 mm module actually fit any feasible base layout? **Still open** (the interposer design, docs/tec_integration_decision.md §3 item 2).
- Liquid cold-plate sizing if the existing module is retained (higher Qh)
- Whether transmitted illumination is a hard requirement for MH-100 Rev A
- Whether the MP-2444 thermistor (compatible with either controller candidate) and the Lavolta BPS-305 linear supply are actually the right/installed components for this specific Tark module -- the BPS-305's 0-5 A rating is confirmed sufficient for Path A's modelled 0.40-0.85 A operating current (RESOLVED 2026-11-17), but whether the BPS-305 itself is wired in for this role is not confirmed
