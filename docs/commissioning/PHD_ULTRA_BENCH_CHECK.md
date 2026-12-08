# Harvard PHD ULTRA 4400 — read-only pump monitor: setup and bench check

**Status: bench check PENDING. The `status` reply layout is UNVERIFIED.**
Harvard's serial command reference could not be retrieved while this adapter was written. The parser
(`backend/mh100_app/adapters/phd_ultra_protocol.py`) implements an *assumed* layout and fails closed: anything
that does not match exactly is shown as unavailable/stale, never as a guessed number. Step 2 below replaces the
assumption with a captured real reply.

## What the adapter does
* LIVE mode only, and only when configured. It sends the single fixed query `status` and nothing else; one
  request in flight; the pump is operated from its front panel.
* Channels (kept separate from `q_h2o_ul_min`): `pump_rate_h2o_ul_min` (signed, + infuse / − withdraw),
  `pump_volume_ul`, `pump_state_code` (0 idle, 1 infusing, 2 withdrawing, 3 stalled), `pump_elapsed_s`,
  `pump_received_unix_s` (host receipt time). Each sample records its source and `received_unix_s`.
* fL/s → µL/min (× 6e-8) and fL → µL (× 1e-9).
* Timeout/malformed/partial reply → readings STALE (last value kept, flagged) or missing; port re-opened and
  retried with exponential backoff (1 s … 30 s).
* The dashboard shows it on **Hydrodynamics → Harvard PHD ULTRA 4400**: *Pump-reported water rate*,
  *Pump-reported volume*, *Pump state*, *Last update*.
* The run record gets it in `telemetry_samples.jsonl` and in the package file `run/pump_readings.csv`.

## Configuration (explicit; no defaults)
Serial (this process owns the port):
```
MH100_MODE=LIVE MH100_LIVE_PHD_PORT=COM5 MH100_LIVE_PHD_BAUD=<baud from the pump's Setup menu> ...
```
LabVIEW already owns the port (software cannot detect this reliably — check Task Manager / LabVIEW VI, or
whether another program can open the port; if LabVIEW has it open, use this mode): no second session is ever
opened. LabVIEW must export the pump columns under the canonical channel ids above (state as the numeric code)
into its CSV, and:
```
MH100_MODE=LIVE MH100_LIVE_PHD_LABVIEW_OWNS_PORT=1 MH100_LIVE_DAQ_CSV_PATH=<LabVIEW export.csv>
```
Setting both the port and the LabVIEW flag is rejected at start-up. In this mode the host receipt time is the
dashboard sampling time, not the pump read time.

## Bench check (open outlet, water only) — to be done in the lab
1. Record: pump serial number/firmware, syringe type/diameter, set rate, USB vs RS-232, COM port, baud, address.
2. **Capture one raw reply first.** With the dashboard stopped, send `status` once from a terminal program
   (and with the pump idle, infusing, withdrawing, and stalled/blocked if safe). Save the raw text. If it does not
   match the layout in `phd_ultra_protocol.py`, send it to us; the parser and tests are corrected before step 3.
3. Run the dashboard in LIVE mode with the port configured; start a run (recording on).
4. Water only, outlet open: infuse at three rates (e.g. 0.5, 1, 5 µL/min), then withdraw once. For each, photograph
   the pump display next to the dashboard and note both values at the same moment.
5. Pass criteria: rate agrees with the pump display to its displayed resolution; volume increments agree after
   unit conversion; state matches front-panel state (idle/infusing/withdrawing/stalled); unplugging the cable turns
   the card stale/unavailable within a few seconds and it recovers after replugging.
6. Export the run package: confirm `run/pump_readings.csv` rows (rate, volume, state, host receipt time, source)
   match what was displayed.

| Check | Result |
|---|---|
| Raw `status` replies captured and parser matches | Pending |
| Dashboard vs pump display (rate, volume, state) | Pending |
| Disconnect/reconnect behaviour on real hardware | Pending |
| Values present in exported run record | Pending |
