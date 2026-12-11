# MH-100 stage humidity: bench procedure

**Status: DRAFT, written before the parts were bought.** Part numbers, flows and times below are placeholders
until the parts are checked against `WIRING_IO_MAP.md`. Nothing here has been run yet.

The bench proves two things before Auto is allowed:
1. **The viewing area stays clear** (no fog, dew or frost on the window, capillary or block top) through the
   cool-down, the **longest planned hold** and the warm-up.
2. **The purge does not disturb the sample temperature**: the independent sample-location trace stays within the
   agreed tolerance of the no-purge baseline.

Every step is a **Lab Controller run**: you create it in Protocols & Run Control, the app records every channel and
the purge events, and you export the package at the end. The report is generated from those packages.

## 0. Before any run

### Agree the tolerances (write them here, then sign)

| Tolerance | Value | Agreed by / date |
|---|---|---|
| Minimum dew/frost margin anywhere on the stage (`--min-margin-k`) | ___ K | |
| Allowed sample-location difference, purge vs baseline (`--max-sample-delta-k`) | ___ K | |
| Clear margin to end the warm-up purge (`clear_margin_k`) | ___ K | |
| Longest planned hold (time at the coldest setpoint) | ___ min | |
| Coldest setpoint for the bench | ___ °C | |

Without the first two, the report says "not assessed" for those criteria: it never passes them by default.

### Hardware checks (`WIRING_IO_MAP.md`, Sign-off table)
- [ ] Every part checked against its datasheet: valve rating, the MOSFET driver, a fused 12 V supply, and the flow sensor's range and output.
- [ ] Wiring checked against the pin map **before power**. Common ground. The valve supply is separate from the USB supply.
- [ ] With the board **unpowered**, the valve is closed: no flow at the outlet with the line pressurized at the set regulator pressure.
- [ ] Process CO₂ is isolated (valve closed and tagged). This is an **unpressurized dummy run**.
- [ ] The purge, process and chiller circuits are physically separate. No purge tubing touches the capillary or the viewing path.
- [ ] Firmware flashed (`firmware/stage_purge/README.md`). Write down the version that `ID?` reports: ______.
- [ ] `USB_KEY` in `Controller/stage_purge.py` is set to this board's USB ID. The Lab Controller finds it on its own COM port, separate from the TE controller's.

### Probes
- [ ] PT100 offset at the ice point (stirred ice/water, 10 min). Record it: s1 ___ K, s2 ___ K.
- [ ] **s1** clamped with thermal paste on the block surface, beside the capillary.
- [ ] **s2**, the independent sample-location probe, at the sample position, as close to it as the stage allows. It is
      logged as `stage_surface_2_c`. Set `surfaces_fitted` to 2 on the Stage Purge page.
- [ ] SHT45 inside the cover near the outlet, out of the direct jet from the diffuser.
- [ ] Room T/RH probe (optional): if it is fitted, set `room_fitted` to 1. Without it, the operator ends the warm-up purge.
- [ ] Probe locations typed on the Stage Purge page and saved with **Save locations**. They are recorded with each run.
- [ ] Photograph the probe positions and the cover. Add the photos to the first run as evidence.

### Lab Controller
- [ ] The Stage Purge page shows the board connected, every probe reading, and mode Off with the valve closed.
- [ ] The board reports *restarted* after power-up: press **Acknowledge faults**.
- [ ] Settings read back from the board match the table above (`margin_warn_k`, `clear_margin_k`, `t_prepurge_s`,
      `flow_confirm_slpm`, ...). Any value still at its default is noted in the run notes as *unvalidated default*.
- [ ] The TE controller runs its own loop as usual. Nothing in this procedure sends it a command except the setpoints you choose.

### During every run, as run notes (Run Control → note)
- Each time you look through the microscope: **time, where** (window / capillary / block top / none), and **what**
  (clear / fog / dew / frost). A note "clear" is evidence too: note it at least every 10 min during the hold.
- Anything you change by hand: needle valve setting, regulator pressure, cover position.

## Step 1. Baseline, purge off

Purpose: the stage's own behaviour, and the reference sample-location trace.

1. Mode **Off** (valve closed). Cover fitted.
2. Start the run "Bench 1: baseline, purge off".
3. Hold at room temperature for 10 min, then cool to the coldest setpoint, hold for the longest planned hold, then warm back to room temperature.
4. Note when fog or frost first appears, and where. **Stop cooling if condensation reaches the capillary or the TE
   electronics**: warm up, and note that the baseline was cut short.
5. Finish the run and export the package.

Expect: the margin falls below the threshold. The page says *not confirmed dry*, and fog or frost appears. This is the
case the purge must prevent.

## Step 2. Steady purge, including the longest hold

Purpose: does a steady low purge keep the stage clear without moving the sample temperature? Find the lowest flow that passes.

1. Set the needle valve to the first flow to try: ___ sL/min (start high, e.g. 2 sL/min).
2. **Manual low purge**. Check that measured flow reaches the setting, *airflow confirmed* appears, and the
   "purge airflow confirmed" event is in the run.
3. Pre-purge at room temperature until the cover dew point stops falling: at least `t_prepurge_s`, about ___ min.
4. Start the run "Bench 2.n: purge ___ sL/min". Same profile as Step 1: cool, hold the longest hold, warm up.
5. Keep the purge on through the warm-up until every surface is above the room dew point plus `clear_margin_k`
   (or until you judge it, without a room probe), then **Off**.
6. Finish and export. Repeat at lower flows (e.g. halve each time) until a run fails either criterion. **The lowest
   flow that passes both** is the operating flow. Record it, with its needle valve setting.

Pass for each flow:
- the smallest margin stays ≥ the agreed minimum through the whole run, and no fog/frost note was made;
- the sample-location offset during the hold (s2 minus the TE controller's sensor, at the coldest setpoint) differs
  from the same offset in the Step 1 baseline by no more than the agreed tolerance. The report works this out when
  it is given the baseline package (`--baseline`). Use the same setpoint profile as Step 1.

Then try the **same profile in Auto** at the operating flow (after commissioning, below). Auto should pre-purge, report
*ready to cool*, hold the purge through cold and warm-up, and end it by itself, or ask you to end it without a room probe.

## Step 3. Faults (the TE loop must carry on through all of them)

Run "Bench 3: faults", at a moderate cold setpoint (e.g. 5 °C), purge on (Manual). For each fault, write down the
time you caused it, what the page showed, and what the board did. In every case, check that the TE controller's
temperature and output keep updating on Thermal & Pressure.

| Fault | How | Expect | Seen |
|---|---|---|---|
| Missing block probe | Unplug s1 at its connector | Block surface blank (never the old value), BLOCK_PROBE fault, *dry* withdrawn, valve stays open in Auto | |
| Missing air probe | Unplug the SHT45 | AIR_PROBE fault, dew point blank, *dry* withdrawn | |
| No flow | Close the needle valve while the purge is commanded | NO_FLOW fault after `t_confirm_s`; "commanded, airflow not confirmed" on the Overview | |
| Flow with the valve closed | Mode Off, then crack the bypass (if fitted) or lift the valve | FLOW_WHEN_CLOSED fault | |
| Dashboard disconnect | Close the Lab Controller window (or unplug USB) for 2 min, then reopen | The board keeps its mode and purges on. After `host_timeout_s` it reports *host link lost* on reconnection; the run shows a data gap for the purge feed and its resumption | |
| Restart | Press the board's reset button (and, separately, power-cycle its 12 V) | Valve closes, mode Off, *restarted* fault. Auto needs **Acknowledge** and choosing Auto again | |
| Power loss | Remove the 12 V supply with the valve open | Valve closes (normally closed); the TE loop is unaffected | |

After each fault: reconnect, **Acknowledge faults**, check the page clears, and note it.

## Step 4. Timing

Run "Bench 4: timing", at room temperature.
1. Manual purge on; after 1 min, Off; repeat 5 times, about 1 min apart. Then 5 min of steady readings.
2. If LabSpec is running, take a few spectra during the run, so their timing is in the same record.
3. Finish, then **reopen** the run in the Experimental Portal. Check that the timeline has each *purge command sent*,
   *command applied* and *airflow confirmed* event in that order, and that the charts show the flow steps at
   those times.
4. Export the package. Open `run/timing.csv` and check that its rows are in time order and that each command row
   comes before the airflow row it caused. In `run/timing_summary.json`, write down each channel's update interval
   (median and p95) and the purge board's clock uncertainty.

## Commissioning Auto

Only after Steps 1–4 pass and the report below is signed:
1. Stage Purge page → **Commission Auto…** (confirm). The flag is stored on the board.
2. Run Step 2 once in Auto at the operating flow, as "Bench 2.A: auto".
3. Fill in the commissioning row of the Sign-off table in `WIRING_IO_MAP.md`.

**Withdraw commissioning** if anything in the purge path changes: valve, restrictor, cover, probe position, or firmware version.

## Report

```powershell
cd backend
..\.venv-backend\Scripts\python.exe -m mh100_app.bench_report <step2 and later packages> --baseline <step1 package> --min-margin-k <K> --max-sample-delta-k <K> --out ..\docs\stage_humidity\BENCH_REPORT.md
```

The report holds each run's smallest margin and the probe that set it, flow while the valve was open, faults,
sample-location differences, your viewing notes, timing per channel and the purge events. What a run did not record
says *not recorded*. Add by hand:
- the operating flow and its needle valve setting;
- the fault table from Step 3;
- photos of the probe positions;
- which items stay untested.

## Acceptance

| Criterion | Evidence | Result |
|---|---|---|
| Clear view through the longest hold | Step 2 viewing notes at the operating flow, Auto run | |
| Sample-location trace within tolerance | Report, sample-location criterion | |
| Margin never below the agreed minimum | Report, margin criterion | |
| All Step 3 faults behave as expected, TE loop unaffected | Step 3 table | |
| Timing run reopened and exported, events in order | Step 4 | |
