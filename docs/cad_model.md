# MH-100 Rev A — Preliminary Parametric CAD (Phase 3)

**Status: PRELIMINARY. Not for fabrication.** TSU finished OD unconfirmed; groove, fittings, seals, fasteners, wiring and all tolerances are provisional or omitted. No pressure rating is claimed; the purge enclosure is not pressure containment.

## Run
```
py -3.12 -m venv .venv-cad && .venv-cad\Scripts\python -m pip install -r requirements-cad.txt   # CadQuery 2.8.0 loads on 3.12
set PYTHONPATH=src
.venv-cad\Scripts\python -m mh100.cad.build      # builds scenarios A and B, runs checks, exports STEP/STL/PNG/CSV/JSON
.venv-cad\Scripts\python -m pytest               # 112 pass, 7 skip (live P2F tests need .venv312); Phase 4 checks: see phase4_refinement.md
```
CadQuery's OCP is blocked by Application Control on the default Python 3.14 only; it loads on 3.12. `.venv312` (P2F pins numpy 1.26.4) and `.venv-cad` are kept separate on purpose.

## Coordinates and stack (scenario A, mm)
X along the capillary (flow −X → +X), Y across, Z up; origin = capillary centreline at mid cooled length. Cold-rail top −0.013, rail bottom −4.013, TEC envelope to −7.513, heat-rejection block to −13.513, base top −15.513, base bottom −23.513; cover top +0.686, retaining-frame top +1.587, lid top +3.587, conservative front-lens plane +5.036 (cover top + 4.35 mm WD).

## Components (34 parts; `outputs/calculations/cad_dimension_schedule_scenario{A,B}.csv`)
Base (120×70×8, 4 mounting-hole placeholders) · insulation plate and lateral insulation (capillary relief channel, sensor pockets) · heat-rejection block and TEC envelope (generic; **no module selected**) · grooved cold rail 60×12×4 (rail length = cooled length + 10) · 3 PT100 envelopes in rail pockets (inlet/mid/outlet) · capillary as two solids (fused silica tube with 100 µm bore, Teflon AF coating) of the chosen OD scenario · 2 grooved catch posts · 2 L-brackets · 2 fitting blocks with bores · T-junction with methane and water reference stubs · pressure-tap block and stub · warm downstream block · outlet stub to BPR · optical cover (0.5 mm) and retaining frame (30×8 opening, cover pocket, capillary relief channel) · purge enclosure shell, serviceable lid, window glass (0.5 mm), purge inlet/outlet · dew-point probe port · upstream/downstream pressure-transducer markers.
The capillary is **not glued** and sits in a partial-contact groove (depth 0.6 × larger finished OD); it remains removable (lid, frame and cover lift off; bores and slots pass the tube).

## Checks run on the real solids (both OD scenarios)
- Pairwise interference of all 34 parts: **none** (after fixes below).
- Objective cone (NA 0.65 air cone from the focus, conservative) at three scan positions: **no part cuts it** (glass excepted).
- 31 mm barrel envelope swept over the visible length: **clear**; highest part in the footprint +3.39 mm vs front-lens plane +4.45 mm (cover top + conservative WD 3.76 mm) → **margin 1.06 mm** (placeholder required margin 1.0 mm; the true WD and margin are unknown). The envelope is the STEPPED profile from the Olympus drawing, swept over the visible length.
- Glass in the optical path: 0.5 mm cover + 0.5 mm enclosure window = 1.0 mm ≤ 1.2 mm correction range (capillary wall not counted).
- Exports: STEP assembly and per-part STEP (70 files per scenario incl. STL), round-trip volume test.
- Views (`outputs/plots/cad_*_scenario{A,B}.png`): isometric, plan, y=0 and x=0 sections, section zoom, exploded stack, window detail. Software-rendered from the solids, not drawings.

## Findings from building the model
1. **Capillary longer than the base.** 200 mm tube vs 120 mm base → 40 mm overhang each end. Fittings, T-junction, pressure tap and warm block sit outside the base on L-brackets (outlet bracket 82 mm). Strain relief, bending and thermal expansion of the overhangs are unanalysed.
2. **The 30 mm opening does not give a 30 mm scan.** At NA 0.65 the cone clips the frame edge: vignetting-free scan through a 30 mm opening is **27.6 mm** (1.4 mm frame); a full 30 mm scan needs a **32.4 mm** opening. The lid opening is derived from the cone: 34 × 8 mm. Default `visible_length` is now 27 mm.
3. **Interference caught during build** (fixed): PT100 envelopes intruded into the lateral insulation; the insulation block overlapped the capillary beyond the rail ends. Added sensor pockets and a capillary relief channel.
4. **Closed end-wall slots trapped the capillary** (found by the Phase 4 removal sweep); the shell now has open-top notches. **Optical stack is tight.** Lid top must stay below the front-lens plane; the frame/lid are thin (1.6/1.5 mm) and flush-ish by necessity; any raised clamp or fitting within the 61 × 31 mm swept footprint above +4.35 mm collides with the 31 mm barrel envelope.
5. **Both OD scenarios fit** the same stack (groove 0.473 mm vs 0.503 mm; cover bottom +0.187 vs +0.202 mm). Features are sized from the larger-OD bound; this is a placeholder, not a seal design.

## README §15 acceptance criteria
| Criterion | Status |
|---|---|
| Principal dimensions parameterized | Met (`Params`; regeneration tests for ID, cooled length, window, OD scenario) |
| Capillary at correct nominal scale | Met, two scenarios (OD unconfirmed) |
| Capillary removable | Met (not glued; bores/slots; lid/frame/cover removable) |
| Cold section and visible section separate | Met (`cooled_length` 50 / `visible_length` 27 / `window_length` 30) |
| Objective working clearance modeled | Met preliminary (cone and stepped envelope from the drawing; margin 1.06 mm vs a placeholder requirement; WD unverified) |
| Opening accessible from above | Met (30×8 frame opening, 34.1×8.1 lid opening) |
| Thermal support physically plausible | Partly: stack is plausible; contact resistance and TEC sizing open |
| Capillary not clamped or bent unrealistically | Met geometrically (straight, unclamped); overhang loads unanalysed |
| Inlet/outlet routed clear of microscope | Met (fittings at |x| ≥ 86 mm vs footprint ±29 mm) |
| Dry purge path | Represented (inlet, outlet, lid, shell); flow/thermal effect unanalysed; seals omitted |
| Sensor placements | Included (3 PT100, dew-point port, 2 pressure markers); PT100s measure rail, not fluid |
| STEP export | Met |
| Geometry and interference tests | Met (24 CAD tests) |
| Rationale for every critical dimension | Partly: see `parametric_design_spec.md`; supports/fittings are placeholders |
| Unknowns explicit | Met (provisional flags; OD scenarios; margin; nose profile) |
| No unsupported pressure rating | Met |
