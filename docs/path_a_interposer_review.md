# Path A monolithic T-spreader interposer — independent review and provisional integration

Status: **PROVISIONAL, GEOMETRY-ONLY. NOT fabrication-ready. NOT validated.** This integrates an
owner-submitted concept into the parametric CAD as an explicit opt-in option
(`path_a_interposer_thickness`, default `0.0` = off), per instruction: "Do not blindly replace existing
components... Identify what can be integrated, what needs redesign, and what remains unverified... do
not mark it fabrication-ready."

Source: `mh100_interposer_concept/` (committed alongside this doc, unmodified from the owner's submission
— README.md, `mh100_pathA_coldspreader.py`, `geometry_check.json`, STEP/STL exports). Submitted
2026-11-17, referenced against this repo at commit `f571422`.

## 1. Provenance check — is the submitted concept's own math right?

Independently re-ran `mh100_pathA_coldspreader.checks()` from its own source (not trusting the shipped
`geometry_check.json` at face value): **every one of the 9 reported values reproduces bit-for-bit.**
Nothing in the submission is stale or hand-edited after the fact.

Cross-checked the concept's claimed repo constants against the live `src/mh100/cad/parameters.py` /
`cooling_block.py` / `enclosure.py` at the current state of this branch (not taken on the submitter's
word):

| Claim | Submitted value | Live repo value | Verdict |
|---|---|---|---|
| Rail geometry (60×12×4 mm) | matches | `rail_length`=60 (cooled_length 50 + margin 10), `rail_width`=12, `rail_thickness`=4 | **confirmed** |
| Real TEC footprint (40×40×3.81 mm) | matches | `tec_single_size`=(40.0, 40.0, 3.81) | **confirmed** |
| Rail-top Z (-0.0127 mm) | matches | `z_rail_top`= -0.0127 (same formula, same OD/groove constants) | **confirmed** |
| PT100 sensor x-positions (-22, 0, 22) | matches | `cooled_length/2 ∓ 3` = -22, 0, 22 | **confirmed** |
| Coolant line x-positions (-26, -16) | matches | `coolant_x`=(-26.0, -16.0) | **confirmed** |
| `heat_block=(60,30,6)` is 10 mm narrower than the 40 mm TEC | stated as a defect | `heat_block[1]`=30.0 vs TEC width 40.0 — **and** `cooling_block.py` already drew the TEC envelope at the full 40 mm width while the heat-rejection block beneath it was drawn at the raw 30 mm value (confirmed by reading the pre-existing source, not merely the concept's claim) | **confirmed, and it was already flagged in this repo's own code comment** ("the cartridge/base would still need redesigning around a heat-spreading interposer... which is NOT drawn here" — `cooling_block.py`, pre-existing) |
| Internal enclosure width = 62 mm | stated as the clearance envelope | `base[1]`=70, `enclosure_inset`=2 → outer 66; `enclosure_wall`=2 → inner 62.0 | **confirmed** |

The submission is unusually well-grounded: every real-geometry claim checks out against this repo's
actual live values, not approximations.

## 2. What integration means here

Added four new `Params` fields (`path_a_interposer_thickness` default `0.0`, `_width` default `50.0`,
`_bolt_xy`, `_bolt_hole_d`) and one new derived property (`z_spreader_bottom`). With the default
`thickness=0.0`, every existing z-level formula is **byte-identical** to its pre-existing value — this
option changes nothing for any existing configuration unless explicitly turned on. Verified by direct
comparison: `z_tec_bottom` with `thickness=0` reproduces the old single-term formula to machine
precision.

`__post_init__` raises if the option is combined with `thermal_topology="T2"` (the concept's own README:
mixing the rigid bolted spreader with T2's spring-loaded floating cold plate "would overconstrain the
assembly") or `tec_module="CP50141x3"` (the interposer targets the single 40×40 mm module, not the
3-module row). This is the "do not blindly replace" guard: the feature is reachable only through an
explicit, narrow opt-in.

When enabled (`thermal_topology="T1", tec_module="HP127_single", path_a_interposer_thickness=3.0`), the
full assembly build (58 parts) succeeds with no new OCC interference: `cold_spreader` vs
`insulation_lateral` and `insulation_lateral` vs `enclosure_shell` both report **0.0 mm³** intersection
volume (touching, not overlapping — see §5 on why that is tight, not comfortable). The new `cold_spreader`
part reproduces the submitted concept's own Z-stack exactly: rail top -0.0127, spreader bottom -7.0127,
hot-plate bottom -16.8227 mm, matching `geometry_check.json` to four decimal places.

As a secondary, more general fix (not specific to the interposer): `cooling_block.py`'s heat-rejection
block is now drawn at `stack_y_envelope` (the widest layer actually present — TEC row, heat_block, or the
spreader when active) instead of the raw `heat_block[1]` placeholder constant. This closes the
"heat_block 10 mm narrower than the TEC" defect for the plain `HP127_single` + T1 case too, not only when
the interposer is enabled.

## 3. Evaluation against the first message's five criteria

**Thermal uniformity.** The core problem the interposer addresses is real and now quantified from this
repo's own numbers, not asserted: the bare 12 mm rail sitting directly on the 40×40 mm TEC covers only
`12 × 40 = 480 mm²` of the module's `1600 mm²` active face — **30% nominal footprint overlap**. The
50 mm-wide spreader raises that to 100% nominal footprint coverage. This is a geometric precondition for
uniform heat spreading, not a thermal-resistance proof — the concept's own README correctly scopes its
three resistance estimates (axial overhang ≈0.011 K/end, through-plane spreader drop ≈0.004 K, fastener
bypass ≈0.47 W stainless / ≈0.21 W titanium "significant relative to ≈0.84 W cold load") as **isolated,
unvalidated placeholders**, not a coupled result. They have NOT been run through this repo's own thermal
network (`cooling_budget.py`, `thermal_network.py`) — that coupling is still open.

**Structural loading.** The four candidate M2 bolt positions (`path_a_interposer_bolt_xy=(27.0, 22.5)`)
reproduce the concept's own finding exactly: minimum edge ligament beyond a 4 mm washer is **0.5 mm** —
confirmed by direct re-computation against the live spreader geometry, not just the shipped JSON. This is
explicitly a dimensional feasibility candidate, not a fastener specification; it is too little margin to
release without real mechanical design (plate FEA, edge-distance code check), exactly as the submission
says.

**TEC compression.** Neither this interposer nor the pre-existing `HP127_single`/T1 path has a designed
preload or clamp-bridge load path — the same open item `cooling_block.py` already carries for the
CP50141×3 row (`docs/clamp_bridge_load_path.md`). The interposer adds a bolted joint but does **not**
add or resolve TEC preload; that remains a separate, still-open mechanical design item for either TEC
path.

**Microscope clearance.** The interposer sits entirely below `z_rail_bottom` — it does not touch any
z-level above the rail. Confirmed numerically: `z_front_lens` (the objective working-distance plane) is
identical with the interposer on or off, to machine precision, for both objectives. No interaction with
the optical stack.

**Tubing and wiring interfaces.** The interposer's bolt holes occupy the z-band strictly below
`z_rail_bottom`; the PT100 sensor pockets and cable routing occupy a z-band strictly within the rail's own
thickness (`zs`, rail mid-height) — these two z-bands do not overlap at all in 3D, which is a *stronger*
guarantee than the concept's own reported 2.2 mm *planar* clearance margin (computed as if projected onto
one plane). TEC leads and the hot-side strap exit above the spreader's z-band as well; unaffected.

## 4. New finding beyond the submission's own analysis: enclosure margin is tighter than reported

The submission compares the bare 50 mm copper spreader directly to the 62 mm internal enclosure width and
reports "6 mm clearance each side... no manufacturing/service margin left." That comparison omits the
6 mm-thick closed-cell lateral insulation (`insulation_thickness`) this repo wraps around the *entire*
cold-to-hot stack. Once the insulation is included — `insulation_outer` = `stack_y_envelope + 2×6` —
the footprint that actually has to fit inside the enclosure is **exactly 62.0 mm, identical to the
internal enclosure width itself.** That leaves not 6 mm/side but **zero** remaining clearance for the
insulation material to physically occupy, let alone any installation tolerance — a more severe version of
the submission's own "no margin left" finding, not a contradiction of it. (For comparison: today's
un-spread `HP127_single`+T1 baseline, with the general `stack_y_envelope` fix in §2 applied, needs 52 mm,
leaving 5 mm/side — tight but non-zero.) This is confirmed by direct OCC interference check
(`insulation_lateral` vs `enclosure_shell` = 0.0 mm³, i.e. touching, not clipped/overlapping only because
the two solids happen to be drawn to exactly coincident boundaries) and is a genuine open item for anyone
pursuing this interposer further: either shrink the spreader width, grow the enclosure, or thin the
insulation at this one axial station.

## 5. Status: integrated, not released

`path_a_interposer_thickness` is now a live, working parametric option. It is **not** the default for any
existing configuration and cannot be reached without the explicit opt-in combination validated above. It
remains geometry-only: no thermal-contact verification, no FEA, no fastener specification, no
clamp-bridge/preload design, and (per §4) no enclosure-margin solution. Do not fabricate the
`cold_spreader` part as a functional component from this review alone — see
`outputs/prototype_v0_1/`'s print-readiness classification for how it is and is not allowed to be printed.

## 6. V0.2 thin-wall corrections (owner instruction, 2026-11-17) — two fixed, one genuine new finding

The owner's independent review of commit `c9bc5b7` found a separate problem this review did not capture:
thin-wall failures in `retaining_frame` (0.646 mm), `enclosure_shell` (0.400 mm), and `lid_port_insert_50x`
(0.300 mm) against the 0.8 mm print-wall-thickness threshold, with the instruction to redesign or provide
printer-specific validation for each while preserving optical, gasket, and connector geometry.

**`lid_port_insert_50x` — fixed.** The glass-seat-pocket's outer wall margin was a bare `0.8` constant
that produced 0.3 mm for the extended-window 50x config. Replaced with a named `lid_port_insert_wall_margin`
parameter (2.2 mm), growing only the insert/port's outer size, not the optical aperture or glass
dimensions. Verified: 0.9999 mm, stable across a 5000-sample independent re-check (no sliver, consistent
value — a real, non-marginal fix).

**`enclosure_shell` — one root cause fixed, a second, deeper one found and left genuinely unresolved.**
The originally-reported defect (the O-ring groove centred in the plain 2.0 mm wall) is fixed: a new
`enclosure_rim_wall` parameter locally thickens the top rim band only, built as an additive boss (not a
subtractive step — see the long comment on `enclosure_rim_wall` in `parameters.py` for why the first,
subtractive, construction was abandoned: it produced a different non-deterministic sliver at every margin
value tried, 4.0 mm through 9.0 mm, an OCC coincident-face robustness issue rather than a dimensional one).
Every `shell_cuts()` penetration and the capillary slots were deepened to match, since several left an
un-penetrated sliver of the new rim boss otherwise. This is a genuine, verified fix for the reported
defect.

However, raising the mesh check's own sample density (400 → 4000; see `v0_1_mesh_checks.py` — 400 samples
was missing this because its surface area is small relative to the whole shell) surfaced an **independent,
previously-undetected** near-miss: the IN-03 (PT100) cable gland hole's own curved wall comes within a
**fixed 0.0999 mm** of the O-ring groove's Z-start at its highest point, above each of the 3 PT100 holes.
This gap is set entirely by the rail height (`zs`, real hardware geometry) and the groove's own Z position
(real gasket geometry) — it is NOT a function of `enclosure_rim_wall` or the boss construction; every value
of `enclosure_rim_wall` tried (4.0 through 9.0) still fails here. This is a genuine interference between
two real, fixed features, not a construction defect, and resolving it needs an owner decision rather than
a blind CAD redesign:
  - relocate the PT100 cable exit further from the lid rim, or
  - accept a local deviation in the O-ring groove's path around each PT100 hole (adds a seal-path kink —
    increases leak risk, needs its own review), or
  - qualify it as printer/process-dependent (the same path §6's `retaining_frame` item below uses) if the
    actual print process is shown to bridge a sub-0.2 mm gap directly above a drilled hole without issue.

`enclosure_shell` is correctly reported **FAIL** in `v0_1_release.print_readiness_report()` for this reason
— the check was not weakened or bypassed to reach PASS.

**`retaining_frame` — deliberately not redesigned; routed to process validation instead.** Its thinness
(`cover_retention = z_frame_top - z_cover_top`, min 0.6457 mm) traces to `frame_thickness`, which is
*already* a documented, deliberate trade-off reducing from 1.6 mm to protect a separate, already-thin
1.0 mm margin for a different objective/config (`docs/cad_dimension_traceability.md`) — not an oversight.
Blindly increasing `frame_thickness` here risks silently violating that other budget. Per the owner's own
offered alternative ("provide printer-specific validation"), this is intentionally left to the real-printer
gate (owner instruction item 6 / V0.2 task tracking) rather than a CAD change: a real printer/process can
be shown to handle a 0.65 mm wall even where the generic 0.8 mm threshold is conservative, or it cannot —
that determination needs the owner's actual printer, not an invented one.

## 7. V0.2 item 3 — enclosure/interposer zero-clearance: trade study and fix (owner instruction, 2026-11-17)

§4 found the Path A interposer's lateral insulation footprint (`insulation_outer[1]` = 62 mm) exactly
equals the enclosure's internal cavity width (62 mm) — zero clearance for the insulation material itself,
confirmed by direct OCC interference (`insulation_lateral` vs `enclosure_shell` = 0.0 mm³, touching, not
overlapping, only because the solids were drawn to exactly coincident boundaries). The owner asked for a
comparison of enlarging the enclosure against using a narrower spreader, considering thermal and
mechanical effects, before resolving it.

**Option A: narrow the spreader.** The 50 mm width is not an arbitrary round number — the submitted
concept's own README gives its reasoning and its own caveat:
- The spreader must cover the full 40×40 mm TEC hot face (`tec_single_size`), so it cannot be narrower
  than 40 mm without leaving part of the module's hot face unsupported.
- At the *current* 50 mm width, the 4 candidate M2 bolt holes (`path_a_interposer_bolt_xy` y = ±22.5 mm)
  already leave, in the submitter's own words, "only 0.5 mm" edge ligament beyond a hypothetical 4 mm OD
  washer — explicitly flagged as "too little to release without proper mechanical design," at the width
  as submitted, before any narrowing.
- Narrowing the spreader below 50 mm therefore does one of two things, both bad: shrink that already-
  marginal edge ligament further (worse than the submitter's own flagged defect), or force the bolt
  pattern inward, which shrinks the structural flange that has to carry the TEC preload — compounding an
  already-open, unresolved fastener-design item (§3/§5: "no fastener specification, no clamp-bridge/preload
  design") rather than fixing the clearance problem.
- Thermally, the 5 mm of spreading margin per side (50 mm spreader − 40 mm TEC, halved) beyond the TEC's
  own footprint is already the minimum the concept's own axial-conduction estimate (§README: ~0.004 K
  through-plane drop over the 40×40 contact, ~0.011 K per end from a 5 mm rail overhang) was computed
  against — narrowing it further moves away from, not closer to, the concept's own margin.
- The concept's own text recommends the other direction: *"Either modify the enclosure/insulation... or
  use Path A initially as an unsealed bench stage."*

Option A is not taken: it has no slack to give without first fixing a different, already-flagged, still-
open defect (the bolt-pattern edge ligament), so it would compound two unresolved problems instead of
resolving one.

**Option B: enlarge the enclosure (taken).** `parameters.py` adds `interposer_enclosure_clearance` (2.0 mm
per side — a modest, explicit choice, smaller than the 6 mm/side insulation itself, meant to give real
assembly/service margin for the compressible insulation sheet, not to be generous) and `Params.__post_init__`
grows `base[1]` by exactly the shortfall needed to provide it — **only** when `path_a_interposer_thickness
> 0**. Verified: for every non-interposer configuration, `base` stays `(120.0, 70.0, 8.0)`, byte-identical
to before (confirmed by direct comparison, not assumed); for the interposer configuration, `base` becomes
`(120.0, 74.0, 8.0)` — a 4 mm growth in the enclosure's Y dimension — giving 2.0 mm/side real clearance.
Both the `enclosure_margin` gate and the direct OCC interference check now PASS (0.0 mm³ intersection with
genuine separation, not a coincident-boundary touch) in `v0_1_release.print_readiness_report()`.

Mechanical effect: the whole enclosure (shell, lid, base plate, retaining frame — everything downstream of
`base`) grows 4 mm in Y, only for this one opt-in configuration. This re-opens, but does not newly violate,
the still-unresolved question of whether the V0 base fits the real HORIBA stage/specimen-plate (task #79's
own finding: the earlier base-vs-stage check compared against the stage's XY travel range, not the real
plate/insert size, and was removed as invalid rather than resolved — it was already open and unmeasured at
the non-interposer 70 mm width; it remains open and unmeasured at 74 mm). Thermal effect: none — the
insulation thickness, the spreader, and the stack itself are all unchanged; only the surrounding enclosure
wall moved outward.
