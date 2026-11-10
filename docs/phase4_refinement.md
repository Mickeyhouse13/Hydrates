# MH-100 Rev A — Phase 4: Engineering Model Refinement

**Status: PRELIMINARY. Thermal numbers are sensitivity studies on ASSUMED inputs** (h_amb, contact arc, gap, conductivities, insulation k are not measured or cited). Reproduce: `python -m mh100.validation.phase4_report` (any env), `python -m mh100.cad.sensitivity` (CAD env). Tests: 112 pass / 7 skip (CAD env), 89 pass / 1 skip (pinned P2F env).

## 1. Biggest result: fluid temperature is not stage temperature
Per-length network rail → (groove contact) → coated wall → fluid, with heat gain from the enclosure gas and hydrate heat (3.89 mW over 50 mm, full-conversion upper bound). Design case 50 bar, 2 K subcooling (fluid 4.57 °C), scenario A, h = 10 W/m²K, 60° contact arc:

| Contact strategy | R′contact | offset from ambient gain | + hydrate heat | total | range over h 5–30, arc 30–120° |
|---|---|---|---|---|---|
| dry gas film (k 0.024) | 10.96 K·m/W | 1.23 K | 0.96 K | **2.19 K** | 0.79–9.3 K |
| thermal paste/pad k = 1 | 0.26 | 0.16 K | 0.13 K | 0.29 K | 0.10–1.2 K |
| paste/pad k = 3 | 0.09 | 0.14 K | 0.11 K | 0.26 K | 0.09–1.1 K |

- Wall resistance is only 1.37 K·m/W (silica + Teflon AF over the contact arc); **the dry groove contact (80–90 % of the resistance) dominates.** With dry contact the offset is comparable to or larger than the 1–2 K subcooling target and the hydrate's own heat would raise the fluid by ~1 K, a self-limiting effect like Chen's heat-transfer-limited regime. With a conductive filler (paste/pad) the offset falls to ~0.3 K. **A thermal-contact strategy is mandatory for 1–2 K subcooling work**, and it conflicts with "do not glue the capillary": use a removable compliant pad or non-curing paste (not selected; outgassing/compatibility not assessed).
- Rail setpoints are in `outputs/calculations/rail_setpoints.csv` (e.g. 1 K at 50 bar: fluid 5.57 °C → rail 4.41 °C dry, 5.41 °C with paste).
- The fluid reaches wall temperature within 0.1–0.9 mm (thermal length), so there is no transit lag; the offset is a heat-gain offset. Rail axial gradient from conduction is ~5 mK, so rail uniformity is set by the TEC cold face and contacts (Chen's benchmark 0.10 K), which must be measured.
- Validation needed: an IR or embedded-sensor measurement of the stage; a PT100 beside the groove measures rail temperature, not fluid temperature.

## 2. Cooling load (module NOT selected)
Exposed cold metal 17.1 cm² (frame, cover, rail ends) plus insulation 12.1 cm² × 7 mm; assumed h 5–30 W/m²K, k_ins 0.03–0.25 W/m·K, ΔT 22–32 K: **total 0.31–3.0 W** (0.36–2.5 W at 26 K). Hydrate heat (3.9 mW) and sensible heat (0.4 mW) are under 1 %: **the cooler is sized by leaks, not by the chemistry**. A module needs Qc ≥ 1.5–2× load at a hot–cold difference of ~32–35 K (≈ 0.5–6 W, to narrow once h and the insulation are chosen). Cold mass 13.6 J/K (copper rail + aluminium frame; TEC plate excluded), so a 26 K pull-down takes ≥ 354 s at 1 W net, ≥ 177 s at 2 W.

## 3. Objective and camera clearance (CAD sensitivity, `outputs/calculations/cad_sensitivity.csv`)
Stack height budget: front-lens plane 4.45 mm (conservative WD 3.76 mm, current) − 1.0 mm margin (placeholder) − cover top 0.69 mm = 2.76 mm available above the cover; the lid top uses 2.70 mm, leaving **0.06 mm** (earlier version of this document used WD 4.35 mm and a 1.6 mm frame: 3.35 / 2.90 / 0.45 mm). One-at-a-time results (all rebuilt and checked):
- **Break the design:** frame 3.0 mm (cone vignetted, barrel collision, scan 24.9 mm < 27); enclosure lid gap 2.0 mm or lid 3.0 mm (barrel collision, margin −0.05 mm); WD 3.76 mm (margin 0.86 mm < placeholder); closed end slots (cartridge cannot be lifted out).
- **Flagged by the new cover-retention check (≥ 0.5 mm of frame above the cover):** frame 1.0 mm (0.30 mm) and cover gap ≥ 1.0 mm (cover protrudes). Cover thickness above 0.7 mm exceeds the 1.2 mm collar with the 0.5 mm enclosure window.
- **No effect on clearance:** capillary ID 0.05–0.20 mm, cooled length 30–70 mm, OD scenario, window width 5–8 mm. Window length 36 mm supports a full 30 mm scan; 45 mm supports 40 mm.
- Camera sensor and relay magnification remain unknown, so recorded FOV is not evaluated.

## 4. Assembly, replacement, maintenance (CAD)
Removal sequence checked as a vertical lift of the cartridge (capillary + two fitting blocks) after removing lid, window, frame and cover: **clear** (`cad/replacement.py`). The first model failed: closed end-wall slots trapped the capillary; the end walls now have open-top notches (the seal across each notch against purge leakage is not designed). Not modelled: tool/hand access, union and ferrule release, cleaning access to the groove and the cold surfaces.

## 5. Capillary routing and fluidic connections
Fittings, T-junction and taps sit at |x| ≥ 86 mm; the 31 mm barrel footprint reaches only ±29 mm, so tubing does not meet the objective. The 40 mm overhangs each end are cantilevers on brackets. **Dead volume dominates the fluid path:** an open fitting bore of 0.47–0.50 mm adds 0.18–0.20 µL per mm, i.e. 45–51 % of the 0.393 µL cooled volume per millimetre; 5 % allows ≤ 0.1 mm. The seal must reduce the wetted path to the capillary ID at the fitting face. IDEX P-888 would add 7.4 % (29 nL), UH-750 21 % (84 nL), compatibility unconfirmed. Zone volumes at 2.86 µL/min: inlet 75 mm 0.59 µL (12 s), cooled 0.39 µL (8.2 s), outlet 75 mm 0.59 µL (12 s).

## 6. Mechanical constraints (elastic; textbook constants unsourced; no allowable stress known)
- Bending: surface stress 243–265 MPa at R = 50 mm, 486–530 MPa at 25 mm. **The Molex datasheet gives no minimum bend radius or strength**; ask the supplier before routing any bend.
- Self-weight deflection is negligible (0.6 µm for the 34 mm post-to-fitting span; 51–60 µm for 104 mm unsupported; 11–13 µm for a 40 mm overhang).
- Copper rail vs silica: 25 µm mismatch over 60 mm at 26 K, so the capillary must slide in the groove (no glue or clamp along the rail).
- Two rigid fittings 172 mm apart on aluminium brackets: 8–39 µm mismatch for 2–10 K bracket temperature change (3–16 MPa if fully constrained): **keep one fitting floating**.

## 7. Revisions made to the CAD from these results
Open-top end notches (enclosure); cover-retention parameter and check; `visible_length` 27 mm with derived lid opening (Phase 3); sensitivity and replacement checks in the test suite.

## 8. New open items
Contact strategy selection and compatibility (paste/pad); real h_amb under purge flow and insulation material; TEC selection; seal design and union release; supplier minimum bend radius and strength; notch seal; hand and tool access; camera and relay optics; measured stage-to-fluid temperature.
