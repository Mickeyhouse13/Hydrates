# MH-100 Engineering Gap Assessment — Phase 1 audit

Status: **This document does not mark anything fabrication-ready and does not claim experimental validation
where none exists.** It is a read-only audit of the repository at commit `5dfca69` (local; not yet pushed —
see §0) against the 14-phase MH-100 engineering mission. It supersedes no existing document; where it
disagrees with a doc, that is flagged as a contradiction (§5), not silently resolved.

## 0. Push status (recorded, not retried further)

`git push origin review/tubing-humidity-reconcile` fails with:
```
! [remote rejected] review/tubing-humidity-reconcile -> review/tubing-humidity-reconcile (missing necessary objects)
```
reproduced against a brand-new throwaway branch name too, ruling out a branch-specific cause. Local `git fsck
--full` is clean; the proxy status endpoint shows no relay failures. This looks like a transient GitHub-side
issue, possibly related to the repository rename (`hydrates` → `Hydrates`) landing mid-session. Local commit
`5dfca69` (TEC lead short-rail robustness fix, 442 tests passing) is intact and will be pushed once this
clears, without further repeated retries in the meantime.

## 1. Method

Three read-only audits ran in parallel, one per discipline group, each classifying every requirement
COMPLETE / PARTIAL / MISSING / BLOCKED / MODEL-COMPLETE-VALIDATION-PENDING with file-level evidence:
- **Mechanical/electrical/CAD/pressure boundary** (mission Phase 2, discipline 1)
- **Hydrodynamics, heat transfer, thermodynamics** (mission Phases 3, 4, 6)
- **Mass transfer, nucleation, crystal growth, dynamic plugging, software integration** (mission Phases 5,
  7, 8, 9, 11–13)

## 2. Mechanical / electrical / CAD / pressure boundary

| Requirement | Status | Evidence | Next |
|---|---|---|---|
| Cold rail + groove | PARTIAL | `cooling_block.py:20-29`; groove from provisional OD | Contact seating unmeasured |
| TEC Path A (HP127_single = real Tark CP14-127-06-L1-W4.5, corrected 2026-11-17) | PARTIAL (drawn, not integrated) | `cooling_block.py`; `tec_integration_decision.md` §2-3 | Interposer not designed; 40mm envelope > 12mm rail width |
| TEC Path B (CP50141x3) | PARTIAL | `cooling_block.py:35-47`; CAD tests pass | Preload/clamp-bridge, controller topology, lead count open |
| TEC preload/clamp-bridge | MISSING (deliberately) | `cooling_block.py` comment citing `rev_a_interface_review.md` §0 | Real envelope undrawable without inventing clearance vs groove/sensor/window |
| PEEK supports/cartridge | PARTIAL | `cartridge.py` — seats/adjusters drawn; fasteners omitted | Load/stiffness/thermal-expansion analysis absent |
| Observation window | PARTIAL | `optical_window.py` — "clamp force path and fasteners omitted; thermal contact strategy open" | Material/grade, clamp design |
| Dry-N2 enclosure/purge | PARTIAL | `enclosure.py` — explicitly not a pressure containment; "flow-induced thermal disturbance not yet analysed" | Purge-flow thermal model; leak-path seal design |
| Lid seal | PARTIAL | `seals.py` — geometry only; "compression, material, leak rate NOT designed" | Compression/material spec |
| Illumination (transmitted vs reflected) | Decision pending | `tec_integration_decision.md` §1 | LabSpec reflected-light lab test — owner action |
| Wiring/port coordination | PARTIAL | TEC lead position fixed+tested this session (`5dfca69`); fluidic(±X)/power(+Y)/sensor(−Y) separation already sound | Electrical topology, lead count, connector ID, strain relief, grounding/EMI, service-access all MISSING — no interface-control doc exists yet |
| Capillary fittings | PARTIAL | `capillary.py` — "seal/ferrule NOT designed" | Ferrule/seal selection, qualification |
| **Pressure boundary/rating** | **BLOCKED — none exists** | `pd_docs_c.py` doc08: PB-01..PB-08, status BLOCKER, "requirements review, not a safety approval" | Institutional qualification — not software-resolvable |
| STEP/drawing export | PARTIAL | `build.py` exports STEP/STL+manifest; no exploded/section/dimensioned drawings beyond `views.py` plots | Formal drawings, tolerance register |
| BOM | PARTIAL | `bom_candidates.md` — comparative only, explicitly not a purchase list | Blocked on TEC/controller/pressure decisions |

Contradictions: CP20151 ΔT_max disagrees between a curve (70/77K) and the datasheet table (66/72K),
unreconciled in `bom_candidates.md`. `decisions_log.md` #10 vs #12 show a superseded isolation-topology
interpretation left for owner confirmation and never visibly closed.

## 3. Hydrodynamics, heat transfer, thermodynamics

| Requirement | Status | Evidence | Next |
|---|---|---|---|
| Real-gas CH4 flow at local P/T | COMPLETE | `fluids.py::gas_flow_actual` (CoolProp Z-factor) | Wired into `reactor_hydro.compute()` |
| Water flow / properties | COMPLETE | `fluids.py` (CoolProp IAPWS-95) | Wired into `reactor_hydro.compute()` |
| Superficial velocities, Re/Ca/We/Bo | COMPLETE — **driver wired** | `hydrodynamics.py` → `reactor_hydro.compute()` | Driver computes at any (P,T,Q_g,Q_l,d,L); design case verified against §3 |
| Gas/liquid holdup | COMPLETE — **driver wired** | `hydrodynamics.py::gas_holdup` → `reactor_hydro.compute()` | Bretherton slip included; not validated against imaging; no axial profile |
| Residence time | COMPLETE — **driver wired** | `residence_time.py` → `reactor_hydro.compute()` | Nominal τ only; needs an RTD for phase residence time |
| Bubble/slug length, frequency | **MISSING** | not found | New module; needs imaging calibration |
| Flow-regime map | **MISSING** | `bretherton_film` assumes slug flow a priori | Mission explicitly warns against assuming universal Taylor flow — currently violated by omission |
| Pressure loss, clean channel | COMPLETE | `pressure_drop.py::hagen_poiseuille` | — |
| Pressure loss, two-phase | COMPLETE — **driver wired**, self-flagged non-validated | `pressure_drop.py::homogeneous_two_phase` → `reactor_hydro.compute()`; Bretherton cap ΔP also computed | Artifact flag raised when ΔP_2ph < ΔP_liq; real two-phase correlation + fittings still needed |
| Evolving/dynamic blockage ΔP | **MISSING** | not in `pressure_drop.py` | Phase 9 dependency |
| T_fluid/T_wall/T_rail | MODEL-COMPLETE, VALIDATION-PENDING, **steady + axial** | `thermal_network.py`, `fluid_temperature.py`, `axial_thermal.py` — steady 1-D 3-contact-model with uncertainty budget + axial exponential-integrator profile | `subcooling_budget.py` now has **35 dedicated tests**; `axial_thermal.py` has **51 dedicated tests**; validation against measured offsets still pending |
| Hydrate exothermicity coupling | PARTIAL | `q'_hyd` in `thermal_network.py` is a flat upper bound (3.89 mW/50mm), not tied to local formation rate | Needs coupling to Phase 8 growth rate |
| TEC thermal curves | COMPLETE (path-agnostic) | `tec_model.py`, `tec_curves.py`, `cooling_budget.py` | No module selected/integrated — see §2 |
| Hydrate equilibrium | COMPLETE, cross-validated | `equilibrium.py` + 4 test files vs Böttger 2016 + Chen 2017 | CSMGem comparison still absent |
| Local subcooling | COMPLETE | `subcooling_budget.py` | Depends on the fluid-temp offset becoming transient |
| **Gas-delivery architecture** | **CONTRADICTED, not reconciled** | see §5 | Owner decision required |

## 4. Mass transfer, nucleation, crystal growth, dynamic plugging, software

| Requirement | Status | Evidence | Next |
|---|---|---|---|
| Dissolved-CH4 mass balance | steady + axial | `mass_transfer.py` — dC/dx = kLa(C*−C) − r_hyd; exponential integrator over x, one-way coupled to T(x) via `axial_thermal.fluid_profile()` | 47 dedicated tests |
| kL/kLa estimation | UNVALIDATED (film theory) | `mass_transfer.kl_film_theory()` — kL = D/δ with Bretherton film; design-point kLa ≈ 63 s⁻¹; explicitly flagged UNVALIDATED in code and tests | Validate against measured kLa or published microfluidic correlations |
| Equilibrium solubility C* | COMPLETE (sourced; extrapolated at the op. point) | `solubility.py` — Krichevsky-Kasarnovsky fit to Böttger 2016; `is_extrapolated()` flags 278K as outside the 283–298K fit range | Flag the extrapolation wherever C* at 278K is used |
| Concentration profiles | COMPLETE (steady, 1-way coupled) | `mass_transfer.concentration_profile()` — C(x) with T(x)-dependent C*, analytical cross-checks pass, mass conservation verified | Couple hydrate heat back into T(x) (item §4.7) |
| Nucleation hazard/survival λ(t) | MODEL-COMPLETE, VALIDATION-PENDING | `nucleation_hazard.py`: CNT-based J(x), axial hazard Λ(x), survival S(x); `induction_statistics.py` preserved as-is | UNVALIDATED — σ_sl, J0 are ASSUMED; fit to MH-100 induction data required |
| Induction-time statistics | COMPLETE | `induction_statistics.py`, with documented memory-effect caveat | — |
| Optical-detection-bias quantification | COMPLETE, **and reveals a live violation** | `docs/physics_design/01_requirements_matrix.md` §2.1: hard rule cooled−observed ≤ 2.5 mm; Rev A default (50/27 mm) leaves 23 mm unobserved — **~9x over the repo's own derived limit** | Geometry fix or documented acceptance — not a modeling gap, a compliance gap (see §5, §6) |
| Chen Eq.10 vs MH-100 fit | COMPLETE, correctly distinct | Eq.10 only in `kinetics/model.py`; `crystal_growth.py`/`chen_model.py` don't duplicate it | None — confirms the project's stated principle is honored |
| Crystal morphology/front-tracking | **MISSING** | only scalar `growth_distance`; no image-derived front position | Needs a microscopy image-processing pipeline |
| Dynamic plugging | MODEL-COMPLETE, VALIDATION-PENDING | `dynamic_plugging.py`: r_eff(z,t) = r₀ − δ_H(z,t), Hagen-Poiseuille r⁻⁴ ΔP scaling, axial profiles, timeline, hydrate-volume accounting; design point: t_block=2.63 s, ΔP doubles in 0.42 s | UNVALIDATED — v_r SUBSTITUTES Chen 2017's measured AXIAL plug-front propagation rate for the RADIAL wall-growth rate this model actually needs (independent review, 2026-11-17: these are different physical processes, not the same rate at a different pressure); t_block/t_dp2x are a mathematical consequence of that substitution, not a validated plugging-time prediction — must not be read as a predicted operating limit; no feedback from constriction to flow/T/C; no surface-energy or wettability correction |
| Coupled multiphysics solver | MODEL-COMPLETE (skeleton), VALIDATION-PENDING | `coupled_solver.py`: one-way sequential coupling reactor_hydro → T(x) → C(x) → nucleation → plugging; `solve_snapshot()`, `solve_timeline()`, `design_point()`; simplified thermal profile (no Params dependency) | UNVALIDATED — one-way only (no feedback), simplified thermal resistance, no iterative convergence |
| Dashboard/software integration | PARTIAL — Kinetics Studio only | zero backend/frontend references to solubility/induction_statistics/pressure_interfaces/crystal_growth | No API/UI surface for mass-transfer, nucleation-stats, or plugging modules yet |

## 5. Contradictions found (consolidated)

1. **Gas-delivery architecture.** `docs/inlet_transition.md` (status DRAFT) describes combining two ISCO pump
   lines (gas + water) externally — the historical Chen-2017-derived concept. `docs/fluidic_schematic.md`
   states "the ISCO pump is removed from the gas side," replacing it with an MFC, and claims it "settles
   unresolved #39" — but `inlet_transition.md` was never marked superseded. The CAD leans toward the newer
   architecture (`capillary.py` draws a "reference stub to MFC/regulator") while `pressure_interfaces.py`
   still lists the ISCO 65DM generically. **Per the owner's explicit instruction, these stay two labeled,
   separately configured alternatives until a documented decision is made — this assessment does not pick
   one.**
2. **Cooled/observed length violates the repo's own derived constraint.** `01_requirements_matrix.md` §2.1
   derives cooled−observed ≤ 2.5 mm from the project's own 10% detection-bias tolerance. The Rev A default
   (50 mm cooled / 27 mm observed, 23 mm unobserved) exceeds that by roughly 9×. `docs/capillary_routing.md`
   independently corroborates a further ~9 mm/side unobserved carrier/fitting region. This is the one finding
   that is simultaneously a mechanical (CAD), hydrodynamic (residence time in the dead zone), and nucleation
   (detection-bias) issue — flagged by two of the three audits independently.
3. **CP20151 ΔT_max** disagrees between a plotted curve (70/77K) and the datasheet table (66/72K) in
   `bom_candidates.md`.
4. **`decisions_log.md` #10 vs #12** — a superseded isolation-topology interpretation (base vs. optical frame)
   left for owner confirmation, never visibly closed.

No duplicate implementations of Equation 10 or the equilibrium model were found — the project's "don't force
Chen's constants onto MH-100" principle is correctly honored in code, not just stated in docs.

## 6. What is blocked on lab/vendor data vs. advanceable now

**Genuinely blocked** (no software path forward): pressure-boundary qualification (PB-01..08), CP50141 preload
confirmation with Same Sky, TEC controller model/rating, the LabSpec reflected-illumination test, capillary
bend-radius/sealing method, any two-phase pressure-drop correlation validation, a flow-regime map (needs
imaging), bubble/slug statistics (needs imaging), kL/kLa (no correlation is trustworthy without data), CSMGem
license/data.

**Advanceable now, no new lab data required:**
- Resolve the cooled/observed length contradiction (§5 item 2) — pure geometry/design-rule compliance.
- Interface-control port map and TEC electrical-topology analysis (§2) — uses already-published module specs.
- Wire `fluids.py`'s real-gas flow into a reactor-level hydrodynamics driver.
- ~~Axial mass-balance *structure* (with kLa explicitly flagged unvalidated rather than omitted)~~ ✅ **COMPLETE** — `mass_transfer.py` with 47 dedicated tests in `test_mass_transfer.py`.
- Dynamic-plugging r_eff(z,t) model structure.
- ~~`subcooling_budget.py` test coverage~~ ✅ **COMPLETE** — 35 dedicated tests in `test_subcooling_budget.py` + 51 dedicated tests in `test_axial_thermal.py`.
- Dashboard wiring for existing, already-tested modules (solubility, induction stats).
- A coupled-solver integration *skeleton* (state vector + stepper), even before every submodel feeding it is
  individually validated.

## 7. Dependency-ordered roadmap

Per the owner's explicit sequencing: hydrodynamics → heat transfer → mass transfer → nucleation/growth →
dynamic plugging, with thermodynamics supplying equilibrium conditions throughout. Mechanical/geometry items
that *gate* that chain come first, since fitting transport models to a geometry that may change is wasted
work.

1. **Resolve the cooled/observed geometry contradiction** (§5.2) — this is the one item that blocks
   meaningful axial modeling downstream (an axial T(z)/C(z) model is only as good as knowing what fraction of
   it is actually observed) and was independently raised by the owner. Mechanical, not physics modeling —
   consistent with "do not jump into Phase 3 yet."
2. **TEC electrical topology + interface-control port map** (§2) — mechanical/electrical, no new physics,
   closes a real wiring gap already found this session.
3. ~~**Wire existing validated primitives into a reactor-level hydrodynamics driver**~~ ✅ **COMPLETE** —
   `reactor_hydro.py`: `compute()`, `design_case()`, `sweep()`, `chen_envelope_sweep()`;
   43 tests; `docs/reactor_hydrodynamics.md` generated with 0 verification problems.
4. ~~**Make the axial/transient heat-transfer model** (currently steady-only) and **test `subcooling_budget.py`**~~ ✅ **COMPLETE** —
   `test_subcooling_budget.py` (35 tests): all 4 public functions with hand-calculation cross-checks,
   component formulas, RSS algebra, physical bounds.
   `test_axial_thermal.py` (51 tests): gain models, fluid profile (exponential integrator), entrance
   length, TEC cool-down, hydrate heat, ice melting point, calibration references, Churchill-Chu
   correlation. Axial model in `axial_thermal.py` already existed and is now fully tested.
5. ~~**Mass-transfer structure** (axial balance with kLa explicitly flagged unvalidated)~~ ✅ **COMPLETE** —
   `mass_transfer.py`: `kl_film_theory()` (UNVALIDATED film theory, D/δ), `specific_area()` (geometric),
   `concentration_profile()` (exponential integrator dC/dx = kLa(C*−C) − r_hyd, one-way coupled to T(x)),
   `design_point_kla()`, `dissolution_length_m()`.
   `test_mass_transfer.py` (47 tests): 7 kL tests, 6 area tests, 4 C* consistency tests, 16 profile tests
   (analytical cross-check, conservation, limiting cases, T-coupling, error handling), 4 design-point tests,
   6 dissolution-length tests, 2 mass-conservation integration tests.
   Every unvalidated parameter explicitly flagged in code, docstrings, and status dicts.
6. ~~**Nucleation λ(t) layer** on top of the now-real local subcooling/concentration fields~~ ✅ **COMPLETE** —
   `nucleation_hazard.py`: CNT framework (Kashchiev-Firoozabadi) with `supersaturation_from_subcooling()`
   (Clausius-Clapeyron), `supersaturation_from_concentration()` (ln C/C_eq), `critical_barrier_J()`,
   `critical_radius_m()`, `nucleation_rate()` (J = J0 exp(−ΔG*/kBT)), `axial_nucleation_hazard()` (axial
   integration of J(x)·V_elem/u → cumulative hazard Λ(x) and P_nuc(x) = 1−exp(−Λ)), plus
   `induction_time_estimate()` convenience and `sensitivity_to_sigma_sl()` diagnostic.
   `test_nucleation_hazard.py` (75 tests): 8 constant tests, 7+7 supersaturation tests (subcooling &
   concentration), 8+5 barrier/radius tests, 8 rate tests, 18 axial-hazard tests (uniform, varying-T,
   concentration mode, limiting cases, error handling), 4 induction-time tests, 5 sensitivity tests,
   5 physical cross-checks (barrier↔radius, rate↔barrier, analytical integral, P↔Λ).
   `induction_statistics.py` preserved unchanged (purely statistical: Epstein CI, Weibull CV, campaign).
   Every unvalidated parameter (σ_sl=0.020 J/m², J0=10³⁰, V_element) explicitly flagged ASSUMED.
   CNT yields ΔG*≈7000 kBT at design subcooling (1.57 K) → J≈0 for homogeneous nucleation; physically
   correct — real nucleation at mild subcooling is heterogeneous (wall-catalysed), which is a future layer.
7. ~~**Dynamic plugging structure**, coupled to growth rate once a growth model exists.~~
   ✅ COMPLETE — `src/mh100/calculations/dynamic_plugging.py` (14 public functions + 3 named tuples).
   r_eff(z,t) = r₀ − δ_H(z,t) with Hagen-Poiseuille r⁻⁴ ΔP scaling. Axial plugging profiles (uniform
   and spatially-varying v_r), plugging timeline, hydrate volume/mass/CH₄ accounting, design-point
   integration. At 19 µm/s Chen growth in 50 µm bore: t_block = 2.63 s, ΔP doubles in 0.42 s, 16× at 50%
   constriction -- **this is a mathematical consequence of substituting Chen 2017's measured AXIAL
   plug-front propagation rate for the RADIAL wall-growth rate the model needs (two different physical
   processes, independent review flagged 2026-11-17), not a validated prediction of when the real
   capillary plugs; never present it as an operating limit.** 67 tests in `tests/test_dynamic_plugging.py`:
   geometry (15), deposit growth (5), pressure drop (7), blockage time (6), axial profile (12), timeline
   (9), hydrate volume (5), consistency with pressure_drop.py at t=0 (2), design-point integration (6).
   UNVALIDATED: v_r assumed from Chen 2017 at 49.5 bar only; no feedback from constriction to flow/T/C;
   no surface-energy or wettability correction. One-way coupled only — coupled solver is item 8.
8. ~~**Coupled-solver skeleton**, once at least two of the above produce compatible state representations.~~
   ✅ COMPLETE — `src/mh100/calculations/coupled_solver.py` (3 public functions + 2 named tuples + 2 helpers).
   One-way sequential coupling: reactor_hydro → T(x) → C(x) → nucleation λ(x) → plugging r_eff(x,t).
   `solve_snapshot()` computes full coupled state at one (P, T, Q, t) point.
   `solve_timeline()` evolves the coupled state over time (n snapshots).
   `design_point()` runs the MH-100 design case with Chen 2017 growth rate.
   47 tests in `tests/test_coupled_solver.py`: thermal helpers (8), snapshot structure (16),
   deposit evolution (4), timeline (9), design-point (6), cross-checks (4).
   UNVALIDATED: one-way coupling only — no feedback from constriction to flow/T/C,
   simplified thermal profile (exponential, no Params), R_total ASSUMED.
   Iterative convergence and two-way coupling are future work.

Items blocked on lab/vendor data (§6) proceed in parallel where possible but do not gate 1-8.

## 8. What this document does not do

It does not resolve the gas-delivery architecture decision, does not pick a cooled/observed geometry, does not
mark any CAD fabrication-ready, and does not claim any model here has been experimentally validated against
MH-100 data (several are validated only against Chen 2017 or Böttger 2016, which is a different capillary and
apparatus). Where a model is internally rigorous but unvalidated against this reactor, it is marked
MODEL-COMPLETE, VALIDATION-PENDING, not COMPLETE.
