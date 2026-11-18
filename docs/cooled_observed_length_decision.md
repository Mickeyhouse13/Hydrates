# Cooled vs. observed length — comparison, not yet decided

Status: **PRELIMINARY — no CAD default is changed by this document.** This compares the three options the
owner asked for against numbers already derived in the repo. It surfaces a real trade-off for owner sign-off
rather than silently picking one, because the choice is consequential and touches the TEC path, the lid/seal
geometry, and residence time — the same reason the TEC path decision went to the owner rather than being
picked here.

## 0. The contradiction this resolves

`docs/physics_design/01_requirements_matrix.md` §2.1 derives a hard design rule from the project's own 10%
induction-time-bias tolerance: **cooled length − observed length ≤ 2.5 mm**. The same document states
plainly: "the Rev A baseline (50 mm cooled, 27 mm observed) leaves 23 mm unobserved" — roughly 9× over its own
limit. `docs/capillary_routing.md` independently adds that the PEEK carrier itself hides ≈9 mm/side of
hydrate-capable wall, and that at Chen-range flows (20–80 µL/min) the fluid can stay below equilibrium
temperature for 1.4–7 cm past the rail — into the unobserved free span and up to the outlet fitting. Hydrate
can currently nucleate or be missed in all of these zones.

## 1. Option A — Shrink the cooled length to match the observed length (~27 mm)

Bring `cooled_length` down toward `visible_length` (27 mm) so the unobserved margin is small by construction.

**What this breaks, concretely (not hypothetical):** `rail_length = cooled_length + rail_margin`. At
`cooled_length=27`, `rail_length=37` mm, `stack_x = min(heat_block[0]=60, rail_length)=37` mm (T2 default),
half-span 18.5 mm. The CP50141×3 row needs a module half-extent of 23.1 mm for the two outer modules — they
would not fit (confirmed: `Params(cooled_length=27...).tec_fitted_centers_x` would include only the centre
module). Path B's whole reason for being a 3-module row — meeting the ≤0.05 K axial-uniformity criterion
(`docs/tec_selection_curves.md`) — would be lost; it would become, in effect, a single-module design, which is
a different TEC decision than the one just made.

**Also affects:** residence time at a given flow rate drops with a shorter cooled length, which interacts with
R-01's flow range and the pump's minimum-flow limit (not re-derived here — would need checking against
whatever that limit is).

## 2. Option B — Extend the window, retain the 50 mm cooled length

Increase `window_length` (currently 30 mm, giving `visible_length=27` mm) toward ~48–50 mm so the observed
span covers nearly all of the 50 mm cooled length, leaving ≤2.5 mm unobserved without touching `cooled_length`
or the TEC geometry at all.

**What this does NOT break:** the CP50141×3 fit (unaffected — `stack_x` depends on `rail_length`, which is
unchanged), the TEC decision just made, the module-uniformity criterion.

**What this reopens, and is software-checkable now without lab data:** a much larger lid opening and window
means a longer purge/seal perimeter. `docs/phase5_instrumentation_hotside.md` §6's lid-seal budget ("perimeter
gap ≲35 µm total for a −20°C dew point at 0.2 sL/min") and `docs/humidity_dewpoint.md`'s model were both sized
against the current ~30 mm opening; they would need rerunning against the larger opening, not re-derived from
scratch — the model exists, it just hasn't been run at this geometry. Also reopens whether the 50× objective's
narrower NA cone still clears a longer scan length (`cone_radius_at_z`/`scan_limit_frame` already compute this
mechanically — would need checking at the new `window_length`, not assumed to pass).

## 3. Option C — Segmented/alternative thermal layout (deepest cooling only where observed)

Keep the cooled zone at its current overall length but argue that nucleation is concentrated in a sub-span
that happens to coincide with the observed window, with the rest acting as pre-cooling rather than the
active nucleation zone.

**Why this is not available yet, honestly:** this argument requires an axial temperature profile to show
*where* along the rail the fluid actually reaches its coldest/most-supercooled point. The current thermal
model (`thermal_network.py`, `fluid_temperature.py`) is **steady and lumped, not axial** (confirmed in
`docs/mh100_engineering_gap_assessment.md` §3 — this is roadmap item 4, not yet built). Picking Option C today
would mean asserting an axial profile the repo cannot yet compute — exactly the kind of invented-tolerance
move the owner has repeatedly flagged against. Option C becomes assessable once the axial/transient
heat-transfer model (gap-assessment roadmap item 4) exists; it is not ruled out, just not yet checkable.

## 4. Where this leaves the decision

Option A is checkable today but directly conflicts with the just-made TEC decision (reopens it). Option B is
checkable today, costs only a re-run of two already-existing models (lid-seal, humidity) against new
dimensions, and leaves the TEC decision untouched — the least disruptive path with what's in the repo right
now. Option C is the scientifically best fit for the stated goal (observe where nucleation actually
concentrates) but is blocked on the axial heat-transfer model, not on anything that can be shortcut.

**No default is changed here.** This needs an owner decision the same way the TEC path did, because — like
that one — it is consequential and not easily reversed once drawings depend on it.

## 5. V0.2 item 4 — closing the remaining gap (owner instruction, 2026-11-17)

The owner picked Option B (`window_variant="extended_48mm"`, `window_length`=48 mm). At the 50x objective
(this release's own configuration), that leaves `unobserved = cooled_length - scan_limit_frame` = 50 −
45.627 = **4.373 mm** — closer to the ≤2.5 mm rule than the Rev A baseline's 23 mm, but still over it. The
owner's item 4 instruction: close this against the 2.5 mm requirement, or keep any alternative that does
not meet it explicitly labelled an experimental geometry mockup.

`scan_limit_frame = window_length - 2*cone_radius_at_z(z_frame_top)`, where `cone_radius_at_z(z_frame_top)`
(the NA-0.65 vignetting cone's radius at the frame's top, 1.1865 mm) does **not** depend on `window_length`
— so the gap closes by growing `window_length` further, computed directly from the same real vignetting
formula already used for the 48 mm case, not assumed:

| `window_length` | `scan_limit_frame` | unobserved |
|---|---|---|
| 48.0 mm (previous) | 45.627 mm | 4.373 mm |
| 49.873 mm | 47.500 mm | 2.500 mm (exact) |
| **50.0 mm (chosen)** | **47.627 mm** | **2.373 mm** |

50.0 mm was chosen over the exact 49.873 mm because it is a plain, realistic machining dimension with a
small margin under the 2.5 mm target, not a false-precision number chased to meet the rule by the smallest
possible amount. Added as a new named preset, `extended_50mm` (`v0_print.WINDOW_VARIANTS`) — `extended_48mm`
itself is left unchanged (still 48.0 mm) since other, earlier V0 deliverable docs (e.g.
`docs/MH100_V0_printability_report.md`, `docs/MH100_V0_final_deliverables_package.md`) cite it by name and
value together and are not being rewritten here.

**Checked, not assumed, before adopting it:**
- `rail_length` (60 mm) must exceed `window_length + 2` (`Params.__post_init__`'s own guard) — 50.0 mm
  clears this with 8 mm to spare, unlike e.g. 58+ mm, which would not.
- The lid-seal perimeter budget this document's §2 flagged for re-running (`docs/phase5_instrumentation_hotside.md`
  §6, "lid perimeter gap ≲35 µm") turns out to be about the MAIN lid's own outer O-ring seal
  (`seal_leak.perimeter_m(p)`, computed from `base`/`enclosure_inset` only) — independent of `window_length`,
  which only changes the aperture cut INTO that lid, not the lid's own outer footprint or its O-ring groove
  perimeter. Confirmed by reading the actual formula, not assumed from the name: growing the window did not
  reopen this budget. (A conceptually separate, window-aperture-specific micro-seal is not modeled anywhere
  in this repo, at 48 mm or 50 mm — an existing gap, not introduced by this change.)
- Full `src/` test suite re-run after the change (979 passed, 8 skipped, 0 failed) and
  `v0_1_release.print_readiness_report()`'s `window_reconciliation` gate re-checked directly (now PASS,
  2.373 mm vs the 2.5 mm target) rather than inferred.

This closes the gap genuinely (a real geometry change, verified against the real formula and the
downstream checks it touches), not by narrowing the 2.5 mm rule itself or by excusing the shortfall as an
"experimental mockup" — the alternative the owner offered is not needed here because the requirement is
actually met.
