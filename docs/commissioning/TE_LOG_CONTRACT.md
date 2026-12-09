# TE Technology temperature log → MH-100 (read-only file handoff)

**Status: log contract PENDING. No untouched log sample has been inspected.** The reader and tests were built
against a labelled fixture ("FIXTURE – not a real TE log"). The column mapping is *required configuration* and is
never guessed; with no mapping set, the log reader is not enabled.

Path: TE controller (COM9, address 99) → TE software on the Lenovo ThinkCentre (owns COM9) → timestamped log →
(local folder, or lab-network share/transfer of complete files) → MH-100 backend → Thermal & Pressure + run record.
MH-100 never opens COM9 when the log is configured and never writes to the controller or the log. The direct serial reader
(`MH100_LIVE_TE_CONTROLLER_PORT`, no default any more) and the log reader are mutually exclusive: setting both stops start-up with an error.

## First acceptance test (needs the lab)
One real log sample appears correctly on Thermal & Pressure, survives reopening the run, and is traceable to the original file.

## What to capture from the ThinkCentre (untouched files; do not open and re-save in Excel)
1. The log file exactly as written (copy it; keep the original). Enable logging in the TE software if it is off, run ~10 min with a setpoint change.
2. Where it is written (folder/name pattern) and how often a row is added.
3. Whether it **appends** rows or **replaces** the whole file; whether a new file starts per session/day.
4. Header line (or a statement that there is none — headerless logs are not supported yet and would need a code change).
5. Delimiter, decimal separator, encoding if known.
6. Timestamp text exactly as shown, plus the ThinkCentre's clock/time zone and whether it is synced (note the Windows time next to a wall clock).
7. Units (°C or °F) and which column is the **control-sensor temperature** and which is the **setpoint**.
8. Photo of the TE software window at the same moment (e.g. 24.73 °C reading, 10.00 °C setpoint) to compare with the row.
9. Where the control sensor is physically. Confirmed by the lab (2026-12-08): the MP-2444 thermistor in the copper
   cold block. It is shown as *Copper cold-block temperature (TE MP-2444)* and never as rail temperature;
   `t_rail_c` stays reserved for a verified rail measurement.

## Configuration (once the above is known)
```
MH100_MODE=LIVE
MH100_LIVE_TE_LOG_PATH=<path to the log>
MH100_LIVE_TE_LOG_TIME_COL=<timestamp column>   MH100_LIVE_TE_LOG_TEMP_COL=<control-sensor column>   MH100_LIVE_TE_LOG_SETPOINT_COL=<setpoint column>
# optional: MH100_LIVE_TE_LOG_DELIMITER (, ; tab; default auto-detected)  MH100_LIVE_TE_LOG_TIME_FORMAT (strptime; default ISO-8601 or epoch)
#           MH100_LIVE_TE_LOG_TZ (IANA zone for naive timestamps)  MH100_LIVE_TE_LOG_STALE_AFTER_S (30)  MH100_LIVE_TE_LOG_CLOCK_TOLERANCE_S (120)
```
If the backend runs on a different PC, the path must be a share/synced copy that always contains complete rows.
Values are assumed to be in °C; confirm against the TE display before trusting them.

## Behaviour
Only complete rows are used; half-written last lines are ignored; a shorter file or changed header is treated as a restart.
Progress is tracked by **byte offset**, so rows that look identical (same timestamp text and values) are still distinct rows; a row's identity is
`<file generation>:<byte offset>` and the export lists each identity once (retries do not duplicate). Rows written between polls are all
recorded; a batch above the per-poll cap drains over the following polls (the cursor only advances through rows handed to the recorder).
A truncated, replaced or rotated file (or a header change) is detected before the cursor resets: a **gap event** is saved with the run
(shown after reopening, `event=gap` in the export) and the new file is read from its start. Complete but unparseable lines also produce
a gap event. The cursor is checkpointed (`MH100_LIVE_TE_LOG_CHECKPOINT`, default `<data dir>/te_log_checkpoint.json`); after a backend restart the
reader resumes from it, and a checkpoint that no longer matches the file records a gap. A first start with no checkpoint reports only the newest
row. Logs must be UTF-8/single-byte text with newline-terminated rows (UTF-16 is rejected). Each sample keeps the log's own timestamp
and the backend receipt time separately. A log timestamp
more than the clock tolerance from the host clock is flagged ("CLOCK DISCREPANCY") and the reading marked stale; a row that
stops changing for the stale limit, or a missing file, is stale/unavailable. Recorded under the active run:
`telemetry_samples.jsonl`, `GET /api/portal/runs/{id}/temperature-log`, and `run/temperature_log.csv` in the run package.

| Check | Result |
|---|---|
| Real log inspected; columns, units, time zone, append/replace recorded | Pending |
| Dashboard and logged values vs TE display | Pending |
| Recorded run reopened; traces and exported rows match the source log | Pending |
