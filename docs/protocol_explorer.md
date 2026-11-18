# MH-100 Experimental Protocol Explorer

Status: **module complete, monitoring-only**. This document explains what the module is,
how to run it, how it stays scientifically honest (published vs model-derived vs
measured), and how to extend it with a fifth template or a new evidence type.

## 1. What it is

A guided, four-template experiment runner layered on the existing MH-100 dashboard:

| Template | Purpose | Status |
|---|---|---|
| A — Chen et al. (2017) Reference Method | Historical replication of the published temperature-stepping procedure on the *original* silicon-Pyrex apparatus | Historical reference only, not an MH-100 procedure |
| B — MH-100 Continuous-Flow Hydrate Formation | The method adapted to the 100 µm-ID fused-silica capillary with independently fed CH4/H2O | Not yet validated for this geometry (by design — this module does the characterizing) |
| C — Hydrate Phase-Equilibrium Measurement | Repeated-observation determination of T_eq(P) with uncertainty, compared to the model and to Chen's table | Not yet validated |
| D — Hydrate Growth and Propagation Measurement | Time-resolved front tracking + Raman confirmation + morphology | Not yet validated |

It is a **monitoring and data-recording system**, not a process-control system. Nothing
in this module sends a command to the ISCO pumps, the BPR, or the TEC controller.
Pressure, flow, and temperature changes implied by a protocol step happen manually, at
the instrument, under existing lab procedures; the operator then records what happened.

## 2. Code layout

```
src/mh100/protocols/
  definitions.py   # the 4 templates: steps, targets, required evidence (pure data + builders)
  runner.py        # ProtocolRun: step navigation, evidence, operator confirmation (pure state machine)
  comparison.py    # Experimental Method Comparison: Chen 2017 vs MH-100, side by side

backend/mh100_app/
  storage.py        # + protocol_runs table (JSON snapshot per run, for durability/export)
  protocol_api.py   # FastAPI router: /api/protocols/... (templates, comparison, runs)
  main.py            # wires protocol_api into the app

frontend/src/
  pages/ProtocolExplorer.tsx    # guided run UI
  pages/MethodComparison.tsx    # Chen vs MH-100 comparison table
  utils/api.ts        # protocolApi.* thin wrappers
  types/index.ts       # ProtocolTemplateMeta / ProtocolRunDTO / ComparisonRow etc.

tests/test_protocols.py              # definitions/runner/comparison unit tests
backend/tests/test_protocol_api.py   # API integration tests
frontend/src/test/ProtocolExplorer.test.tsx
frontend/src/test/MethodComparison.test.tsx
```

## 3. Running it

Same as the rest of the app (see the main README / `backend/mh100_app/main.py` docstring):

```bash
cd backend && uvicorn mh100_app.main:app --reload --port 8100   # SIMULATION by default
cd frontend && npm run dev
```

Open **Protocol Explorer** in the sidebar, pick a template and a starting condition, and
create a run. Open **Method Comparison** for the Chen-vs-MH-100 side-by-side table.

Run tests:

```bash
PYTHONPATH=src python -m pytest tests/test_protocols.py
cd backend && PYTHONPATH=../src:. python -m pytest tests/test_protocol_api.py
cd frontend && npx vitest run
```

## 4. Why the numbers are trustworthy

- **Protocol A** (`definitions.equilibrium_point(p, published_only=True)`) reads T_eq
  **only** from `mh100.calculations.equilibrium.chen2017_measured()` — the digitized
  Chen 2017 Table 1 points (`config/equilibrium_chen2017_measured.csv`), interpolated
  between them, never extrapolated, and never substituted with the repository's own
  thermodynamic model. Dissociation target = T_eq + 1 K; growth target = T_eq −
  subcooling, exactly as published (verified against the worked example in the task
  spec: 60.8 bar, 3 K → 9.20 °C / 5.20 °C).
- **Protocols B, C, D** read T_eq from `equilibrium.primary_model()` (the repository's
  Klauda-Sandler implementation) because they describe *new* MH-100 conditions, not a
  replication of Chen's measurements. Protocol C's whole point is to put the measured,
  model, and (where available) published numbers side by side with uncertainty — never
  silently substituting one for another.
- **comparison.py** pulls Chen's own apparatus numbers from `mh100.calculations.chen_model`
  (`TABLE2`, `V_MIX`, `V_CRYST`, `FLOW_RANGE_ULMIN`, `V_PROP_RANGE`, `CLOG_*`, etc.) and
  MH-100's hydrodynamic prediction from `mh100.design.study.hydro()` — the same model
  `mh100_app.physics.hydro_summary()` already uses. No independent, parallel physics is
  introduced anywhere in this module.
- A CSMGem comparison step exists in Protocol C but is marked deferred: CSMGem is
  licensed software not available in this repository.

## 5. Why a step can't fake completion

`runner.StepRecord.can_complete()` requires every `Evidence` key declared on that step
(`definitions.Evidence`) to be present in the step's evidence dict, `operator_confirmation`
included. `confirm_step()` is the *only* path that sets `operator_confirmation`, and it
requires `operator_confirmed=True` explicitly — there is no code path anywhere in
`runner.py` that marks a step complete from a temperature or pressure reading alone.
`tests/test_protocols.py::test_temperature_reaching_target_alone_never_completes_a_step`
and `test_run_cannot_complete_without_operator_confirmation_even_with_evidence` assert
this directly.

Navigating backward (`previous()`/`goto()`) is read-only with respect to prior results:
it moves the cursor, nothing else. Only an explicit `confirm_step()` / `attach_evidence()`
call against that step's index changes its recorded state.

## 6. Extending it

**A fifth template:** add a `protocol_e(...)` builder in `definitions.py` following the
pattern of A–D (a tuple of `ProtocolStep`s, each with `purpose`, `scientific_basis`,
`target`, `required_evidence`), register it in `TEMPLATE_BUILDERS`, and add its
`template_id` branch in `protocol_api.py::preview_template`/`create_run` if it takes
non-default parameters. No runner or storage change is needed — both are generic over
`ProtocolTemplate`.

**A new evidence type:** add a member to `definitions.Evidence`, reference it from the
relevant step(s)' `required_evidence`, and (optionally) add a frontend label in
`ProtocolExplorer.tsx`'s `EVIDENCE_LABEL` map.

**Actual pump/TEC/BPR control:** explicitly out of scope for this module (see §8 of the
original request and `ProtocolTemplate.safety_note` on every template). Before any
control path is added, the design basis requires verified hardware interfaces, an
approved experiment-control architecture, and independent safety protections — none of
which this module implements or assumes.

## 7. Exports and the Protocol C equilibrium analysis

- `GET /api/protocols/runs/{id}/export/{json,csv,summary}` — the CSV is one row per
  step (identity, status, timestamps, evidence as JSON, notes/deviations); the summary
  is a short human-readable report (template identity, status, per-step digest). Raw
  telemetry (temperature/pressure/flow history) stays in the experiment's own
  `telemetry.csv` from `storage.append_telemetry` — the protocol export is the
  step-by-step bookkeeping record, not a duplicate of the sensor history.
- `src/mh100/protocols/analysis.py::equilibrium_from_replicates` computes the actual
  mean/uncertainty T_eq from a Protocol C run's recorded `c3_replicate_*` evidence
  (requires >= 3 numeric replicates), and compares it against both the repository's
  model and the Chen 2017 table (when the pressure is in range). It is **computed only
  on request** (`GET /api/protocols/runs/{id}/equilibrium_analysis`, or the "Compute"
  button in the Protocol C panel) — never computed automatically as a side effect of
  confirming a step.
- The Protocol Explorer page also shows a live Raman spectrum (polled from
  `/api/raman/latest`, same cadence as the dedicated Raman page) and per-step elapsed
  time, polling the run every 2 s while it is `running` so the timer stays live.

## 8. Known gaps / left for the operator

- `protocol_api.py` keeps live `ProtocolRun` objects in memory for the process's
  lifetime; a restart loses live navigation state (a JSON snapshot survives in
  `protocol_runs` for listing/export, per `GET /api/protocols/runs/{id}` returning a
  `note` in that case). Resuming after a restart means starting a new run linked to the
  same `experiment_id`, not auto-resuming the old one.
- The frontend auto-fills a couple of evidence payloads (e.g. `pressure_stable` with the
  current `p_up_bar` reading) as a convenience, but the operator must still explicitly
  check the box and click "Confirm step complete" — the auto-fill never confirms the
  step by itself.
- No cross-run comparison or run-replay viewer yet (viewing a past run's step-by-step
  history works via `GET /api/protocols/runs/{id}` or the exports above; comparing two
  runs side by side does not).
- No separate operator/date fields on a `ProtocolRun` itself — only via a linked
  `experiment_id`'s `Experiment.operator`, if one is linked.

Completed Protocol D runs' recorded evidence (growth velocity, Raman spectra,
front-tracking data) feeds the **Kinetics & Figure Studio** (`docs/kinetics_studio.md`),
which reproduces Chen et al.'s Figs. 3-8, compares MH-100 measurements against that
published benchmark, and fits a separate MH-100-specific model.
