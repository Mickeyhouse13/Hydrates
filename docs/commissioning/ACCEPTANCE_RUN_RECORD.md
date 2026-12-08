# Acceptance: one saved run record (simulation)

Tests: `backend/tests/test_acceptance_run_record.py` (API, always runs) and `test_acceptance_run_record_e2e.py` (built dashboard, needs `MH100_BROWSER_ARTIFACT`).

## Scenario
1. Simulated run on the Rev B stage configuration, with the current stage revision recorded.
2. Custom P–T plan ("Custom 4C hold") tracked against the recording.
3. A saved frame linked to an **observed** flow regime (calculator prediction kept as a separate "model result").
4. Analysis settings saved with the run: residence-time estimate, reactor-map location (linked to the frame), figure spec.
5. Run finished; the **active data source is switched** (CSV import); the page is reloaded.

## Verified (simulation)
| Check | Where |
|---|---|
| Original plan (name, revision, steps, tolerances) and source mode survive | API + portal record, `run/plan_tracking.json`, `run/run.json` |
| Stage revision survives | portal Summary (`summary-stage-revision`), `run/run.json`, reactor map |
| Flow-regime observation and its link open the saved frame | Evidence tab, `run/evidence_observations.json` |
| Residence estimate, reactor-map location, figure spec (and its data hash) survive | API, package |
| P–T CSV export of the reopened run uses the saved plan's setpoints and the run's own source, not the newly active one | browser test |

## Pending (needs real instrument data)
- Real TE log column mapping and recording against an untouched export.
- Harvard PHD Ultra `status` reply layout (bench comparison).
- Teledyne ISCO D-Series `G` / `G&` reply and pump-head model.
- Bronkhorst installation and a measured water mass flow.
- Reactor pressure channel (DAQ not yet identified).
- LabSpec export / watched-folder / time alignment with a real spectrum.
- Calibration image and known-speed image sequence for the front-rate check.
