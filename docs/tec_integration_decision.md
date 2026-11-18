# TEC integration decision — Path A vs Path B, and the illumination-architecture reassessment

Status: **PRELIMINARY — neither TEC path, nor an illumination architecture, is fabrication-ready.** This
document consolidates three rounds of owner direction (2026-11-16) with the CAD geometry and the existing
engineering docs. It supersedes the standalone recommendation in `docs/cooling_comparison.md` §8 but does not
delete that document; it is still the primary source for the underlying manufacturer numbers.

## 0. How we got here (chronology, so the reasoning is traceable)

1. The CAD audit found the cooling block's TEC part (`tec_envelope`, a single generic box) had never had a
   module selected — `docs/cooling_comparison.md`, `docs/rev_a_interface_review.md`, `docs/tec_selection_curves.md`,
   `docs/phase7_fluid_temperature_tec.md`, and `docs/physics_design/07_thermal_tec_configuration.md` had already
   analyzed Path A (Wenqi's existing TE Technology HP-127-1.4-1.5-74, 62×62 mm) vs Path B (3× Same Sky CP50141,
   15×15×4.0 mm, centres −15.6/0/+15.6 mm) in detail but left the choice open.
2. **Owner decision 1:** provisionally select Path B as the Rev A default, retain Path A as a documented
   fallback, and treat five items as open blockers (TEC A dimensions/controller compatibility; Path B
   transmitted illumination; the 675 N preload/clamp-bridge load path; A-vs-B uniformity/cost comparison;
   a CAD+BOM comparison for both). Path B was drawn as three discrete, correctly-dimensioned/positioned
   modules (`tec_module_1/2/3` in `cooling_block.py`); Path A was drawn as a comparison-only envelope
   (`tec_envelope_HP127_single`) that is **not** integrated into the cartridge/base.
3. **Owner decision 2 (revision):** do not freeze either architecture. Prioritize Path A for an initial
   bench-validation prototype (lower integration risk) while retaining Path B as the efficiency candidate for
   a later custom stage; design and compare actual 3D assemblies for both; demonstrate optical access; design
   the Path B clamp bridge without loading the capillary/PEEK supports; confirm Path A's controller/voltage/
   current/preload; keep everything PRELIMINARY.
4. **Owner decision 3 (optical-architecture correction):** the mandatory-transmitted-illumination assumption
   itself needs re-examination. The HORIBA microscope's actual illumination mode in use has not been confirmed;
   reflected-light (Köhler, coaxial through the Raman objective) may be adequate and needs no slot through the
   cooling stack, in which case the split-TEC / through-stage-aperture work this document was about to recommend
   is unnecessary. Transmitted illumination becomes an optional provision rather than a requirement, pending a
   lab check (image a glass capillary under LabSpec 6's white-light reflected mode and see if the gas-liquid
   interface resolves).

Section 1 below addresses decision 3 first, because it changes what "optical access" means for the TEC
comparison in Section 2.

## 1. Illumination architecture — reassessed

**This was already an open decision in the repo, not something newly discovered:**
`docs/phase5_instrumentation_hotside.md` §8 "Illumination finding" (written before this TEC work started)
already states: "reflected Köhler passes through the objective and needs no extra CAD. Transmitted (Abbe
condenser) light would need a through-aperture under the capillary, which the opaque rail/TEC/heat block/base
stack does not have. Not modelled; open design decision (slot through the stack vs. reflected-only)." And
`docs/phase6_architecture.md` §(O1/O2) already concluded: "the CAD keeps a continuous rail: no slot through the
TEC or hot-side plate until this architecture is confirmed." So the owner's decision 3 above is picking up a
thread the repo had already flagged, not creating a new one.

**What the CAD confirms today** (`mh100.cad.imaging.imaging_checks`, run against both TEC paths, both
objectives, 2026-11-16):

| Check | 10× | 50× | TEC-path dependence |
|---|---|---|---|
| `transmission_from_below_blocked_by` | `base, cold_rail, liquid_cold_plate, pt100_mid`, + the TEC part (`tec_module_2` for Path B / `tec_envelope_HP127_single` for Path A) | same | **None** — blocked identically either way; it is a property of the rail/cold-plate/base stack, not the TEC choice |
| `oblique_bundle_blocked_by` (72° wide-field camera/LED port, `imaging_config="full"`) | `[]` (unobstructed by the stack) | `[]` | None |
| `oblique_bundle_hits_objective_envelope` | `False` | `True` (already-documented: the 50× stepped nose needs ≥71° and a 46 mm lid opening, `docs/imaging_requirements.md`) | None |

Two findings follow directly from this, and neither was obvious before running the checks:

1. **The "TEC blocks transmitted light" problem is not a Path A vs Path B question.** Both paths block the
   vertical from-below ray identically, because the obstruction is the rail/cold-plate/base, not the specific
   TEC module. Path B's earlier-identified center module (`tec_module_2`, centred at x=0, directly under the
   capillary) adds nothing new here — Path A's single envelope blocked the same ray before any module was
   selected. So TEC selection should **not** be decided on this axis; it was never a differentiator.
2. **Reflected/coaxial illumination through the objective is unaffected by TEC choice or the stack below the
   capillary** — it only interacts with the objective envelope and the cover/window above, both of which are
   already checked and pass for both objectives (the existing `test_10x_objective_has_more_clearance...` /
   `test_objective_cone_not_vignetted_over_scan` tests, unaffected by this TEC work).

**Decision, pending the lab check below:** adopt reflected-light (top-down, coaxial with the Raman objective)
as the Rev A default illumination assumption. Keep a transmitted-illumination provision in the design notes
(the open lid window and `imaging_config="full"` oblique port already provide *some* wide-field option without
further CAD work) but do not pursue the split-TEC/sapphire-insert architecture (`docs/phase6_architecture.md`
options O1/O2) unless the lab check below shows reflected light is inadequate. This removes a substantial,
previously-identified source of mechanical complexity (a TEC gap + sapphire insert, neither of which has ever
been drawn or dimensioned in this repo) from both paths.

**Owner action items — these require the physical lab and cannot be resolved from this repository.**
`docs/unresolved_dependencies.md` item 4 already lists the installed condenser type as OPEN/lab-only; the
protocol below is the specific, executable version of closing that item, defined 2026-11-16:

**MH-100 optical verification protocol** (not yet run):
1. Mount an unpressurized fused-silica capillary under the existing HORIBA microscope, ideally in a
   representative copper support.
2. Select the 10× objective and activate reflected white-light illumination in LabSpec 6, without activating
   the Raman laser.
3. Introduce a visible air–water interface using a safe, unpressurized test and determine whether both phases
   and the meniscus can be clearly distinguished.
4. Repeat with the proposed upper optical window, including its intended thickness and spacing.
5. Record video and determine the actual camera frame rate, field of view, pixel calibration, image contrast
   and focus stability.
6. Repeat with the 50× objective if mechanically and optically compatible, checking its shorter working
   distance.

**Decision criteria:**
- *If reflected illumination works:* retain top-down microscopy as the Rev A baseline; compare Path A and
  Path B on thermal, mechanical, electrical and integration performance (§2) without reopening the optical
  architecture. Note that a successful air–water test demonstrates static interface visibility only — a
  later hydrate-growth imaging test is still needed to establish whether the system can track a moving
  crystalline front, which is a different (slower, lower-contrast) imaging problem.
- *If contrast is insufficient:* investigate top-side oblique or dark-field illumination (the existing
  `imaging_config="full"` 72° oblique camera/LED port already in the CAD, unobstructed by the stack per the
  check above) before reopening transmitted-light / split-TEC redesign.

The evidence to bring back from the lab: a LabSpec 6 screenshot and a short microscope video showing the
air–water interface in the capillary under reflected illumination. That is what lets this document move from
"illumination mode assumed" to "illumination mode confirmed."

## 2. TEC path comparison (Path A vs Path B), with the illumination axis now removed

**CORRECTED 2026-11-17:** Path A's real module is the **Tark Thermal Solutions CP14-127-06-L1-W4.5**
(MFG P/N 56760-505, owner-supplied manufacturer datasheet) -- NOT the TE Technology HP-127-1.4-1.5-74
previously assumed from the Chen et al. 2017 source paper. The table below has been updated to the real
part's numbers; rows unrelated to Path A's module identity (Path B, the clamp-bridge item, etc.) are
unchanged.

| | Path A — Tark CP14-127-06-L1-W4.5 | Path B — 3× Same Sky CP50141 |
|---|---|---|
| Hardware status | Owner-supplied datasheet (SOURCED); physical possession/installation status not otherwise stated in this repo | Not purchased; shortlist only (`docs/phase7_fluid_temperature_tec.md` §4) |
| Active area | 40×40 mm, 3.81 mm thick (SOURCED, manufacturer datasheet) | 3×(15×15) mm, 46.2 mm span (centres −15.6/0/+15.6) |
| Capacity vs 0.51–0.93 W design-load range | 34–74× oversized (`docs/phase7_fluid_temperature_tec.md`, COP 0.4–1.0 at this duty) | 16–19× (COP better, exact value module-current-dependent) |
| Fits current T2 cartridge (60×12 mm rail) | **No** — the module (40 mm wide) is far wider than the rail (12 mm); needs the cartridge/base redesigned around a heat-spreading interposer; not drawn | Yes, as drawn (`tec_module_1/2/3`), subject to item 3 below |
| Preload / mechanical load path | Not characterized by this module's mounting; no compression/preload figure sourced for this part in this repo | ~225 N/module, 675 N total (1 MPa assembly compression, **SOURCED from the Same Sky CP50141 datasheet**); clamp-bridge concept identified (`docs/rev_a_interface_review.md` §0) but **not drawn** (see §3) |
| Controller | **TE Technology TC-720 OR TC-24-25-family — two real candidates, one-glance physical check needed** (docs/integration_architecture.md Sec.4); TC-720's 20 A / ≤36 V capacity comfortably covers this module's 6.0 A / 13.9 V rating | Same controller candidates; compatibility with 3×5A/2.1V modules in series/parallel still unconfirmed |
| Illumination | No longer a differentiator (§1) | No longer a differentiator (§1) |
| Integration risk for a first bench prototype | **Lower** — module and controller both now identified with real datasheet/protocol data; only the interposer/mount is new engineering | Higher — new procurement, new controller sizing/verification, new preload mechanism |
| Efficiency / long-term custom-stage fit | Poor COP, grossly oversized for the design loads, but real and sourced | Better COP, compact, matches the compact custom-stage goal, but everything about it is still unverified |

This table reflects the owner's stated framing directly: **Path A is prioritized for the first working
bench-validation prototype** (lower integration risk, reuses Wenqi's running equipment) while **Path B remains
the preferred candidate for the eventual compact custom stage**, pending the items in §3.

## 3. Open blockers (do not resolve by invented numbers)

These are carried forward from the owner's original five items, plus the items raised in the two follow-up
messages. None are resolved in this document or in the CAD; each needs either a lab measurement, a vendor
response, or an owner decision.

1. **Path A dimensions/controller/mounting — RESOLVED 2026-11-17 (dimensions/controller); mounting still open.**
   The real module is the Tark CP14-127-06-L1-W4.5: 40×40×3.81 mm active area, Imax 6.0 A, Vmax 13.9 V, module
   resistance 2.17 Ω (all SOURCED from the manufacturer datasheet, superseding the previous 62×62 mm
   HP-127-1.4-1.5-74 part-number estimate). The controller (TE Technology TC-720) and its communication protocol
   are also now resolved (item 4 below). The module's PHYSICAL MOUNTING interface to the rail is still not
   designed — see item 2.
2. **Path A thermal interposer.** Can a copper (or other) interposer carry the Tark module's 40×40 mm footprint
   down to the 60×12 mm rail without compromising the observation window (it sits at the same z-level as the
   groove/PT100 pockets) or introducing a temperature-uniformity penalty large enough to violate the ≤0.05 K
   axial criterion? **Not designed.** This is now the controlling question for whether Path A can ever be more
   than a bench-validation stopgap.
3. **Path B clamp-bridge load path.** `docs/rev_a_interface_review.md` §0 identifies that the ~675 N CP50141×3
   preload must be reacted through the rail thickness (not at the rail ends, and not through the capillary or
   the PEEK kinematic adjusters, which would creep/compress under that load). No bridge geometry is drawn: the
   rail-top z-level it would occupy already carries the capillary groove, the PT100 sensor pockets, and (above)
   the optical window/retaining-frame opening, so its real envelope and clearance to those features cannot be
   specified without inventing geometry this repo has not derived.
   _Update 2026-11-16:_ `docs/clamp_bridge_load_path.md` sharpens this (still without drawing a bridge, after a
   prior attempt caused real CAD interference): the frame's clear 8 mm aperture on the 12 mm rail leaves only
   two 2 mm solid strips as non-optical rail-top real estate, the TEC/PT100 x-centres overlap only at the centre
   module, and -- new finding -- the CAD as currently assembled has no bridge at all, so the 675 N would in fact
   load the rail through the PEEK end carriers exactly as the review's rejected 309 µm case. Two undrawn concepts
   are laid out (a local frame-strip boss competing with objective-WD stack budget; a side yoke outside the rail
   footprint that avoids the optical stack entirely) and a third is considered and set aside (the kinematic
   cartridge's seats are positioning features, not sized for this load, and don't get this for free under T2).
4. **Controller — IDENTIFIED 2026-11-16, then REVISED to two real candidates 2026-11-17 (same day).** The
   controller was first identified as the **TE Technology TC-720**, from the source paper (Chen et al.,
   *Lab Chip* 2017, 17, 3051, which names a "TE Technology RS485" controller and a "TE Technology MP-2444"
   thermistor; the MP-2444 is a TC-720-compatible thermistor). That identification left a real loose end:
   the paper's "RS485" wording does not match the TC-720's own manual, which documents USB/FTDI
   communication, not RS-485, and this repo's own "observed address 99" note does not fit the TC-720's
   addressless, point-to-point packet structure at all. **Second finding, same day:** TE Technology's
   TC-24-25-family controllers (TC-24-10, TC-24-25, TC-36-25-RS485, etc.) are genuinely RS-485, and that
   family's own manual documents address "99" as a specific, named jumper-set (JP1-4/JP1-1) code used "to
   set-up a newly added controller to the serial link" — exactly the kind of multi-drop addressing an RS-485
   chain needs and a USB point-to-point link does not. MP-2444 is ALSO a documented thermistor option for
   this family (and for the TC-48-20), so the thermistor pairing in the source paper cannot disambiguate
   between the two candidates. **Net effect: this is no longer "the TC-720, with one open wording
   discrepancy" — it is two real, equally-documented candidates**, settled only by a one-glance physical
   check (the unit's nameplate, or a USB-B port vs an RS-485 screw-terminal/RJ11 port on its rear panel),
   not by a lab measurement (see docs/unresolved_dependencies.md item 24). Both protocols are implemented
   and tested (`backend/mh100_app/adapters/tc720_protocol.py`, `te_rs485_protocol.py`); `LiveTETemperatureController(protocol_family=...)`
   switches between them. Against Path B: the TC-720's 20 A / ≤36 V (≫ 0.76 A operating / 5 A full; 6.3 V
   series ceiling fits) is not a constraint either way; the TC-24-25 family's ratings have not been
   transcribed into this repo. Against Path A's real module (Tark CP14-127-06-L1-W4.5, 6.0 A / 13.9 V):
   the TC-720 also comfortably covers it. Two specifics carried forward from the TC-720 analysis (not yet
   re-derived for the RS-485 candidate, which this repo has not transcribed the full command/control-mode
   table for): (a) the ≈0.3 mA / 10 mK current resolution is reachable only in the TC-720's **analog-output
   linear mode** with a programmable linear supply, not its default 337 Hz PWM; (b) the TC-720 **controls
   on a thermistor, not a PT100**, so the repo's PT100 rail design must be reconciled (use a thermistor for
   control + PT100 for monitoring, or pick a PT100-input controller and lose the reuse advantage — see
   `docs/tec_electrical_topology.md` §4–§5). Residual needing the lab either way: the end-to-end rail
   stability actually achieved in linear mode (no ±0.05 K / 10 mK claim until measured).
   _Update 2026-11-16:_ the resolvable part of Path B's electrical topology is now analysed in
   `docs/tec_electrical_topology.md` — **series / thermally-parallel** array, 2 external leads + 2 internal
   jumpers, operating point ≈1.05 V / 0.76 A / 0.80 W, ≈0.3 mA control resolution. The wiring layout is in
   `docs/interface_control_port_map.md` (TEC power on +Y, PT100 sensing on −Y, 54 mm apart).
   _Update 2026-11-17:_ the communication PROTOCOL question (Modbus RTU vs proprietary) is RESOLVED to "one
   of two real, documented, non-Modbus candidates" — see above. **BPS-305 role also RESOLVED 2026-11-17:**
   modelling the real Tark module's operating current at V1's design loads (`src/mh100/calculations/tec_model.py`)
   gives 0.40-0.85 A across all four design cases, comfortably within the Lavolta BPS-305's 0-5 A nominal
   rating (~6x margin) — the module's 6.0 A absolute-max rating is not the number to compare the supply
   against, and this is not a real constraint.
5. **Same Sky preload rating — RESOLVED 2026-11-16 (magnitude only).** The 1 MPa assembly-compression figure behind
   the 225 N/module, 675 N/3-module preload is the Same Sky CP50141 datasheet's own SPECIFICATIONS-table value
   (SOURCED; the same figure recurs across the CP50/CP39H/CP90H family, so it is the manufacturer's stated assembly
   pressure, not our assumption — single value, no tolerance band). What remains open is **not the number but the
   clamp-bridge load path** (item 3) that must apply 675 N without reacting it through the capillary or PEEK, plus
   the separate manufacturer question of whether reduced compression with a thermal interface material is acceptable.
   _(Superseded note, kept for history: previously flagged "not confirmed with Same Sky" since
   `docs/physics_design/07_thermal_tec_configuration.md` §4 first raised it.)_
6. **Illumination mode** (§1): confirm reflected-light adequacy in the lab before deciding whether either path
   needs a through-stage optical aperture.
7. **Simulated vs actual temperature uniformity, cooling response, and cost** for both paths — the comparisons
   in `docs/tec_selection_curves.md` and `docs/physics_design/07_thermal_tec_configuration.md` are model-based
   (MODELLED + SOURCED curves), not measured.

The TEC decision does not stand alone — these broader, already-tracked fabrication blockers apply regardless
of which TEC path is chosen, and gate the final Rev A release independently:

| Open item | Required evidence | Already tracked at |
|---|---|---|
| Capillary support (thermal contact, retention) | Measured contact seating/offset, bend radius, sealing method | `docs/phase7_fluid_temperature_tec.md` §10 ("Molex finished OD/bend radius/sealing method... measured"); `src/mh100/validation/pd_docs_d.py` capillary_total_length row (OPEN) |
| Pressure fittings | Manufacturer qualification and approved pressure testing | `src/mh100/validation/pd_docs_d.py` "pressure relief / vent / pump limit" row (status: BLOCKER); constraint #9 of the original CAD assignment ("do not invent pressure fittings, seals, manufacturer ratings, or mechanical tolerances") |
| Environmental enclosure | Dew-point, sealing and purge validation | `docs/phase5_instrumentation_hotside.md` §6 (lid-seal budget is MODELLED; "penetration seals, material, compression NOT designed; do not fabricate") |

None of these three are newly discovered here — they are carried forward from existing docs so this decision
record doesn't imply the TEC/illumination questions are the only things standing between Rev A and fabrication.

## 4. What this document does NOT do

- It does not select a final TEC. Both paths stay PRELIMINARY.
- It does not draw the Path A interposer or the Path B clamp bridge — both need design work this document only
  scopes (§3 items 2 and 3).
- It does not resolve the illumination mode — that is an owner-executed lab check (§1).
- It does not release any drawing for fabrication. `src/mh100/validation/pd_docs_d.py` and `eng_matrix.py` carry
  the per-dimension status (DRAWN/PRELIMINARY/OPEN) consistent with this document.

## 5. Next CAD/engineering steps, once the lab checks land

- If reflected-only is confirmed adequate: close the illumination-architecture question, drop the split-TEC
  (O1/O2) options from active consideration, and proceed to detail either the Path A interposer or the Path B
  clamp bridge (whichever path the bench-validation results favor) without further optical redesign.
- If transmitted illumination turns out to be required: reopen `docs/phase6_architecture.md` §(O1/O2) and
  design the split-TEC gap/sapphire-insert geometry properly (not as a provisional box), for whichever TEC path
  is still live at that point.
- Either way: produce the CAD+BOM comparison for both paths (§2 table is the preliminary version; a real BOM
  needs vendor quotes, which have not been obtained) once the controller/preload/interposer items in §3 are
  closed, and bring that to the owner for final Rev A sign-off. No sign-off has occurred yet.

## 6. Sensor architecture decision — PROVISIONAL (2026-11-16), reversible by the owner

`docs/tec_electrical_topology.md` §5 identified that the existing TC-720 controls on a **thermistor**, while
the port map's rail sensing (IN-03) is **PT100** — two sensor types, not automatically the same input. A choice
is needed before connector/terminal selection can proceed (different sensors need different terminations).
**Provisional decision, in the same spirit as the Path B TEC selection — adopted to let detailed design continue,
not a final answer:**

- **Thermistor (MP-2444 or equivalent) is the TC-720's control input**, placed at the rail centre (co-located
  with the existing `pt100_cable_mid` position, same −Y exit). This reuses the existing controller — the
  project's stated objective is to use as much of Wenqi's functioning equipment as reasonably possible — rather
  than sourcing a PT100-input controller and losing that reuse.
- **PT100 ×3 stays exactly as drawn, as an independent monitoring/characterization channel**, not the control
  loop. This is not a downgrade: a single-point thermistor control loop cannot itself verify the ≤0.05 K
  axial-uniformity design criterion (`docs/physics_design/07_thermal_tec_configuration.md` §4) — only a spatial
  array can, which is exactly what the 3-point PT100 design already provides. The pattern mirrors the source
  paper's own apparatus, which also used one control sensor (MP-2444 + PID) *and* a separate spatial
  characterization instrument (IR camera, 0.1033 K uniformity map) rather than one sensor doing both jobs.
- **Why this is reversible, not a hard commitment:** if the owner instead wants PT100 as the control input, a
  PT100-input controller replaces the TC-720 and the reuse advantage is lost — a real trade-off for the owner to
  weigh, not one this document resolves. Nothing drawn below depends on the control sensor choice surviving
  unchanged; it only needs *a* coherent pairing to let connector/terminal selection proceed.

**What is explicitly NOT done here:** the control thermistor's own physical envelope is not drawn. The only MP-2444
dimensions found (TE Technology TC-720 manual, Appendix A) are drawing callouts shared across three thermistor
styles in one figure (MP-2444/MP-3193/MP-2542) with no unambiguous per-model attribution in the extracted text —
the same "don't trust an ambiguous extracted figure" rule already applied to the CP20151 curve discrepancy
(`docs/tec_selection_curves.md`) and the CP50141 preload column. Confirming the probe's actual size against the
real datasheet page is a lab/vendor item, not invented here; `docs/interface_control_port_map.md` records the
control-thermistor port as co-located with the existing PT100-mid exit, envelope not drawn, pending that
confirmation.
