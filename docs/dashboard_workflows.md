> **Status note.** This is the *target* lab workflow for the dashboard. Not every step below is implemented yet. As built today:
> - **P-T Trajectory** has the plan clock, tolerances, phase diagram, time charts and a CSV export. The CSV contains elapsed time, step, measured and planned values, deviations, subcooling and the data mode. A `#`-prefixed header also records the run ID (when an experiment is active), plan name and revision fingerprint, tolerances, clock speed and the equilibrium-curve source (an indicative Kamath fit).
> - **Formation Kinetics** is a literature-based *simulation* (after Yin et al., 2018), not the run-data fitting tool described below. **Reactor Map** opens on the stage the selected run used; the simulated sand reactor is a separate section below it.
> - Run-ID linkage across pages, interval marking, annotations and the run package export depend on the Protocols & Run Control and Experimental Portal pages and are only partly present.
>
> The dashboard is monitoring and planning only; it does not command the TEC, pumps or back-pressure regulator.

# MH-100 Lab Monitor workflows

The dashboard follows one experimental run from setup through analysis. Start with a **run ID** in **Protocols & Run Control**, then use that same ID to tie together telemetry, images, Raman spectra, notes, and exported figures. During a run, **Overview** is the main watch screen. **P-T Trajectory**, **Live Imaging**, and **Raman** help investigate specific events.

**Simulation workflow:** Instrument Setup → Protocols & Run Control → Overview and live monitoring → Experimental Portal → Analysis & Models.

## Live monitoring

| Section | What the lab user does | What the section produces |
|---|---|---|
| **Overview** | Open the active run. Check the data source, latest update time, run step, temperature, pressure, and alerts. Open the relevant detail page when an alert appears. | A live run summary and a record of alerts to investigate. |
| **P-T Trajectory** | Select a plan, check its steps and tolerances, start the plan clock, and compare the measured point and time traces with the targets. Export the comparison when finished. | Time-aligned planned and measured values, deviations, and a CSV. |
| **Thermal & Pressure** | Select a time window. Inspect rail temperature and upstream pressure, checking for drift, excursions, and missing samples. Mark intervals for follow-up. | Temperature and pressure traces with timestamped events. |
| **Live Imaging** | Open the camera stream or recording. Verify the field of view and scale, then mark candidate onset and follow the visible hydrate front over time. | Timestamped frames or clips, onset annotations, and front positions. |
| **Raman** | Import spectra from LabSpec, attach acquisition timestamps and sample locations, inspect the raw spectra, then apply and record any baseline correction or peak fitting. Compare with the reference spectrum. | Raw and processed spectra, peak locations, and acquisition metadata linked to the run. |
| **Hydrodynamics** | Review inlet flow readings where available, label the observed flow pattern from imaging, and calculate residence time using the entered geometry and flow assumptions. | A flow-regime record and a residence-time estimate with its assumptions. |

### Live monitoring and the run timeline

Overview, P-T Trajectory and Thermal & Pressure share one run, one bound source revision and one time axis. The run, the time basis (`basis=elapsed` or `timestamp`), the window (`from`/`to`, in seconds) and the time cursor (`at`) are part of the page address, so they survive a reload and travel through the links between the three pages and the Experimental Portal.

- **Three times, kept apart.** *Observed* time is when the source says the sample was taken: seconds since the run start for a simulation, the file's own timestamps (UTC, unchanged) for imported data, or its elapsed offsets when it has none. *Received* time is when the application got the sample (imported files have none). *Plan time* is the P-T plan clock, a separate rehearsal clock that is never an x axis of recorded data.
- **Finished runs and other sources.** A finished run opens from its own saved record, so it reads the same whatever source is active now. An open run whose bound source is no longer active keeps the existing source-mismatch warning. "Only this run's data" applies to runs that are still open.
- **Overview** shows the run ID, state, protocol step, bound revision, latest temperature and pressure, and keeps stream connection, sample freshness and imported-data availability as separate badges. Alerts (source mismatch, no samples, stale or disconnected stream, data gaps, and deviations from the tracked plan) each link to the matching chart window. A deviation is a comparison with the plan, not a safety limit. A plan comparison exists only when the operator has chosen **Track this plan for the run** on P-T Trajectory; the plan clock alone never produces an Overview alert.
- **P-T Trajectory** has a time cursor (slider, Prev/Next, "Return to latest"). Inspected values are labelled with their sample time; the plan clock and current step do not move. Equilibrium results stay hidden unless the pressure basis is known to be absolute.
- **Plan tracking.** The plan clock stays a local rehearsal. **Track this plan for the run** saves the plan, its tolerances, a revision fingerprint and a time origin with the run (application database only, never an instrument). A simulated run uses its start as the origin; for an imported run the operator aligns the origin to the sample under the time cursor, it is never guessed. Overview and P-T Trajectory then compare the run's own latest sample with the same stored target, so they show the same numbers, with P-T closed or after a reload. When the latest sample is before or after the plan window, the time axes differ, or there is no sample, the page says **Plan comparison unavailable** with the reason; pressure is compared only on a known absolute basis. Tracking start and stop appear in the portal timeline and the run package (`run/plan_tracking.json`).
- **Thermal & Pressure** shows aligned temperature and pressure charts with follow-latest and fixed-window modes, a shared cursor, shaded data gaps, and a note on a point or interval (drag, or Mark start / Mark end with the keyboard). Notes are saved to the run record only (`POST /api/portal/runs/{run}/monitoring-annotations`; validated against the run's own samples, idempotent on `request_id`). They appear in the portal timeline with an "Open chart interval" link and in the run package (`run/notes.json`, `monitoring_annotations` in the manifest).

These pages read instruments and write nothing but those notes.

## Experiment

| Section | What the lab user does | What the section produces |
|---|---|---|
| **Protocols & Run Control** | Create a run from a protocol. Record gas, liquid, capillary configuration, and protocol revision. Select the data source, confirm the checklist, then start, pause, or finish the simulated run or recording session. | The run ID, protocol snapshot, and timestamped run log. |
| **Experimental Portal** | Open a run record. Review its telemetry, images, spectra, deviations, and notes. Add observations and flag incomplete records before exporting or comparing runs. | One traceable record per experiment and a run package for review. |

### Reactor pressure read by eye

No pressure sensor feeds the Lab Controller, so the reactor pressure can be logged from a gauge while a run records.

1. **Protocols & Run Control → Reactor pressure by eye → Register a gauge.** Give its name, where it is, unit, full scale, smallest
   division, accuracy and calibration. Tick the box only if it reads the reactor itself, with no closed valve or regulator in between.
2. During the run, type what the gauge shows and press **Log gauge reading**. The app saves the time of the press, the name in **Read by**,
   and the absolute pressure. Enter the barometric pressure if you have it; otherwise 1.013 bar is used and marked as assumed.
3. A reminder shows when the next reading is due: every 10 minutes and at each new protocol step. In the desktop window, *Gauge
   reading due* appears at the top of every page.
4. A reading cannot be edited. **Withdraw** a wrong one with a reason; both stay in the run log.

**When readings count as measured reactor pressure.** All of these are needed:
- the gauge has a stated accuracy and calibration, and is confirmed to read the reactor;
- there are at least two readings;
- no more than 15 minutes pass between readings in the analysis window, with one within 7.5 minutes of each end.

Otherwise the readings are kept for reference, and Run Review says what is missing. A reading keeps the gauge's details as they were
when it was logged: correcting the gauge later does not change earlier readings. A recorded pressure sensor always takes precedence.

**How they are shown.** Run Review draws separate points labelled *gauge, read by eye*, never a line. The pressure used is the median
of the readings. Its uncertainty combines the gauge's accuracy, half a division, 0.03 bar if the atmosphere is assumed, and the spread
of the readings, and is given in kelvin of subcooling. That is the pressure's share only: temperature and the equilibrium model are not
included. The run package holds `run/gauge_readings.csv`, and home mode applies the same rule.

**What gauge readings cannot do.** They do not show what happened between two readings, so they cannot catch a fast change or a plug.
Protocol E stage checks, the conditions shown beside a front fit, and the safety interlock still need a pressure sensor.

![Logging gauge readings during a run (simulated data)](screenshots/gauge_readings_run.png)

### Cooling-and-hold runs (protocol E)

One cycle per run: **Baseline → Stabilization → Cooling → Hold and observe → Finish and review**. Nothing is commanded; you set the
temperature and pressure yourself, and the app checks the readings against the plan.

1. **Protocols & Run Control → New run**, template **E**. Set the cooling rate, hold, tolerances and stabilization window. The
   defaults are planning values, not approved limits. Without a verified reactor pressure, switch on **Unpressurized bench test**.
2. Each stage shows the measured temperature and pressure beside the target, the time in the stage, and what is still missing.
   **Confirm step** opens once the criteria are met; you decide when to move on. Two exceptions need a written reason: skipping a
   stage, and ending the hold early.
3. Missing or stale pressure (older than 10 s) blocks entering or confirming stabilization, cooling and hold. ISCO pump pressure is
   never used as reactor pressure. The Lab Controller has no verified reactor-pressure channel yet, so there only the bench test runs.
4. **P-T Trajectory** shows the planned and measured path, where each stage started, missing data, the largest deviation and the
   spectra and frames of each stage. Time zero is the start of cooling.
5. Two statements stay separate: *entered the region where hydrate is thermodynamically favored* (the model, judged at each
   sample's own pressure) and *hydrate detected* (your verdict in **Run Review**).
6. The run package holds `run/pt_stages.json` and `run/pt_trajectory.csv`; **Open Run Package** draws the same view at home.

For imported data, start a review session with template E and mark where each stage starts on P-T Trajectory. In simulation the
simulated stage follows the plan. The equilibrium curve always belongs to the run's gas: CO₂ from the CO₂ model (15–44.5 bar abs,
not yet checked against experiments), CH₄ from the Kamath fit, and none for a gas without a curve.

## Run evidence: saved frames and Raman spectra

Open **Live Imaging** or **Raman**, pick a saved run (the `?run=` address reopens it) and review its stored evidence. Nothing here commands an
instrument; saved frames and spectra open with the camera and spectrometer disconnected. Importing and marking need the Operator role.

| Where | What the lab user does | What is stored |
|---|---|---|
| **Live Imaging, Run evidence** | Import a PNG or JPEG (up to 20 MB, 40 megapixels) or save the current preview frame. Select a frame, click it to place **Candidate onset** or **Front position**, add a note, save. | The original file byte for byte, a provenance sidecar, and each mark as image-pixel coordinates (with the frame size). |
| **Raman, Run evidence** | **Import LabSpec export**: choose the text file, read the accepted-format notice and the preview, enter acquisition time and sample location if known, save. Switch **Raw / Processed**, optionally show reference bands, run the basic baseline and peak-suggestion workflow, place peak markers, and confirm one with an assignment. | The original text, the raw spectrum (`wavenumber_cm1,intensity`), each saved processed result with its method, parameters and raw-file hash, and peak markers. |
| **Experimental Portal, Evidence and Log & Notes** | Open an item (the address `?tab=evidence&item=...` reopens the exact frame or spectrum). Follow **Open chart interval** where it exists. | Nothing new: the portal shows what was saved, and the run package carries it. |

**Time.** Acquisition time (when the frame or spectrum was taken) is entered by the operator and stored separately from the import time, which the server records. A date inside a LabSpec header is shown as written (its time zone is unknown) and is never used as the acquisition time. A timestamp without a UTC offset is refused. **Align to this run's chart** stores the operator's offset and the original timestamp; only aligned evidence and its observations link to the matching Thermal & Pressure interval (30 s either side). Unaligned evidence is still reviewable.

**Scale.** A scale bar and physical distances appear only for a frame with a verified pixel scale: µm per pixel, its uncertainty and a calibration reference, all entered together. Otherwise only pixel coordinates are shown.

**Peaks.** A marker is *manual* (operator-placed), *suggested* (found by the algorithm) or *confirmed* (the operator reviewed it and wrote the assignment). An algorithm suggestion never confirms itself.

**Accepted LabSpec export.** A plain-text file with two numeric columns, Raman shift in cm⁻¹ then intensity, separated by tab, semicolon, comma or spaces, decimal point only. Optional `#` / `;` header lines (`key = value`) are kept as instrument metadata, unparsed. Optional single column-name row such as `Raman shift (cm-1)<TAB>Intensity (counts)`. Without the unit row the preview says units are not stated and saving needs the operator's confirmation. Rejected with a message and no record: non-numeric or non-finite values, a row with other than two columns, an axis that is not strictly monotonic, units other than cm⁻¹, fewer than 5 or more than 200,000 points, binary files, files over 5 MB.

### Open a run on another computer

**Experiment > Open Run Package** (also the button at the top of the Lab Controller window) opens a run package downloaded from the Experimental Portal on another computer. Choose the `.zip`.

To go on analysing runs at home, start the Lab Controller in [home mode](home_mode.md): there an opened run joins a separate home workspace. The rest of this section is about a lab computer, where a package is only read.

**Checks on opening:**
- Every evidence file and run file is checked against the package's SHA-256 manifest.
- A package that was changed after export is refused, and the refusal names the file that changed.
- Reopening the same package again shows the copy already reopened.

**What the reopened run shows, read-only and exactly as exported:**
- the Run Review verdicts and onset reviews;
- the onset result;
- the analysis eligibility;
- every evidence file, which opens as exported;
- each saved figure, drawn from the data file exported with it.

A reopened package is kept apart in `reopened_packages/` in the data folder. It is never added to this computer's run list or lab record, and nothing in it can be reviewed or changed there: review the run where it was recorded.

## Analysis & models

| Section | What the lab user does | What the section produces |
|---|---|---|
| **Hydrate Growth** | Select a calibrated image sequence. Confirm the onset frame, mark the front in successive frames, and review position versus elapsed time. | Onset time, a front-position series, and propagation rate over a selected interval. The equilibrium and growth calculators are under **Reference Models**. |
| **Formation Kinetics** | Choose runs or intervals with usable measurements. Define the response variable and time origin, fit the selected model, and inspect residuals and parameter uncertainty. | Fitted parameters, uncertainty, and a record of the data and assumptions used. |
| **Reactor Map** | Open the configuration used in the run. Locate the viewing window, Raman spot, and sensor positions. Link observations to those locations. | A spatial record showing where each measurement was taken, with unknown positions listed as unknown. |
| **Kinetics & Figure Studio** | Select runs and outputs, align their time origins, set axes and legends, and assemble comparison figures. Export figures with the plotted data. | Reproducible figures, the underlying data and the recipe for meetings or manuscripts. |

### Onset review outcomes, measured vs planning, and analysis eligibility

**Pressure basis.** Equilibrium, the induction clock and subcooling count as measurements only with verified absolute reactor pressure (recorded with the run on a declared absolute basis) and a defined temperature basis. A pressure declared in the run's template still gives an estimate, shown as **PLANNING ESTIMATE** and never used for measured subcooling, induction statistics or pressure-conditioned comparisons. The Lab Controller has no verified reactor-pressure source yet, so its runs get planning estimates only. ISCO pump pressure is its own channel and is never reactor pressure. An optical or Raman onset can still be reviewed with these channels missing.

**Review records (Experimental Portal > run > Run Review).** One timeline with a shared cursor shows the run's telemetry, Raman spectra, microscope frames and events. When they were recorded, it also shows block surface temperature, enclosure humidity and dew point, dry-air purge flow and purge valve events, so fog, frost, lost visibility or a purge-related temperature shift can be seen. Gaps in a channel are shaded. A table states the time basis of each source; a spectrum timed only by its file's arrival is flagged.

Each outcome gets one of four verdicts. Every verdict needs a reason and links to evidence:

| Verdict | Also required |
|---|---|
| **Onset confirmed** | The first positive observation; how it was detected (Raman-supported, optical candidate, or a front first seen entering the field of view); confidence; method. Name the last usable **negative** observation when there is one: the onset is kept as the interval between the two. Without one, the lower bound stays unknown. |
| **No onset through the last usable observation** | That observation, and an explicit confirmation. The run is right-censored there, linked to that evidence. |
| **Inconclusive** | The category: frost or fog, loss of visibility, missing frames, ambiguous spectra, uncertain timing, or other. |
| **Invalid** | Which analyses it affects: detectable onset, front propagation rate, measured subcooling. The run stays available for the others. |

**Rejecting an automatic candidate** is its own record (with an optional category such as frost). It is not an outcome: the run is not counted as right-censored until a separate no-onset verdict says so. Records are appended, never edited; each keeps who, when and its revision number. A verdict recorded under the earlier rules stays readable and is shown as **Needs review** with what it lacks. The automatic-onset card on the Raman page keeps its own suggestion review; eligibility and the reviewed kinetics read Run Review verdicts only.

**Analysis eligibility** is one backend rule (`eligibility-3`). The same result appears in Run Review, in the reviewed kinetics comparison, on each front-rate comparison row, and in the run package (`run/analysis_eligibility.json`). Three results are judged independently:

- **Detectable onset.** Needs usable evidence and a verdict under the current rules. Reactor pressure and temperature are not required.
- **Front propagation rate.** Needs a saved front fit with a compatible pixel calibration, timestamped frames, a capillary axis defined on the frame, and a usable fit interval. It does not need the induction time.
- **Measured subcooling and matched-condition kinetics.** Needs:
  - verified absolute reactor pressure, recorded by a sensor or [read by eye from a qualifying gauge](#reactor-pressure-read-by-eye);
  - a temperature labelled by where it is measured;
  - both channels covering the analysis window without a gap (losing valid pressure inside the window is caught);
  - a gas-specific equilibrium model, whose identifier and version are recorded.

**Reviewed induction statistics** need a detectable onset, a protocol-defined time zero and measured subcooling. Time zero follows the study plan's rule: stability-zone entry, the start of a named step, or run start. Where time zero is unavailable, the evidence is kept and the reason is shown. **Planning estimates** carry declared pressure and modelled values with their provenance.

Each result has a status (**eligible**, **not eligible** or **needs review**), reason codes with a plain explanation, and links to the evidence; click a link to move the review cursor there. Study results default to completed, reviewed runs from experimental sources. Simulated runs stay labelled; tick **Include simulated runs** in Formation Kinetics to use them for testing. Being ready to record (Run Control) is a separate check. Nothing is dropped silently.

### Study cohorts: Portal, Formation Kinetics and Compare My Runs

**Experimental Portal.** The run list filters by study, review status (including **Needs review**), capillary, coating and reuse cycle. Each run shows:
- its capillary, coating and cycle;
- the status of each result under the shared rule (onset, front rate, subcooling): hover for the reason code and text, click to open Run Review.

A line above the list counts the runs, the distinct capillaries, how many are in the study cohort, and how many are eligible for each result. The run summary shows the full eligibility card; clicking a reason's evidence opens Run Review with the cursor on it.

**Run Control.** A finished run links straight to its Run Review ("Review this run").

**Formation Kinetics.** The reviewed induction-time comparison stays the first view. Each group shows runs and distinct capillaries. A capillary used more than once is named, and a guard says its cycles are related observations, so tests and fitted rates are exploratory. The Kaplan–Meier curve is labelled as an approximation (each onset at the middle of its interval). **Export CSV** writes every run with its onset interval as from/to, the censor time for no-onset runs, the review revision, and every excluded run with its reason and codes. The matching line lists the declared criteria (gas, group factors, study) and the measured ones (subcooling and pressure bins).

**Method Comparison > Compare My Runs.** Uncoated (bare glass) against coated capillaries. For each group it shows:
- runs and distinct capillaries;
- reviewed onsets and censored runs;
- the Kaplan–Meier median in each matched subcooling and pressure cell;
- the mean front rate of the eligible fits;
- the hold subcooling and pressure the group was held at.

Set the subcooling and pressure tolerances that count as matched. Every run left out is listed with the result it was left out of and why. The Chen et al. (2017) comparison stays below as a literature reference.

### Run Analysis: hydrate front propagation

**Hydrate Growth > Run Analysis** measures how fast the front moved from the front marks saved on a run's images (Live Imaging, above). Choose the run; every saved front mark is listed in acquisition order and can be included or left out. Review the **candidate onset** (it sets time zero; without one, time zero is the first included frame). The plot shows position along the capillary axis against elapsed time, the fitted line over the chosen interval, and the residuals. The axis is the image x axis unless you click two points along the capillary.

A rate in µm/s appears only when all of these hold; otherwise positions and a px/s rate stay in pixels and the reasons are listed: you declared that the frames share one spatial reference (same field of view and axis origin); every fitted frame has a verified pixel scale, the same one; every fitted frame has an acquisition timestamp. Frames without a timestamp are listed but not fitted. The uncertainty shown is the fit scatter and the pixel-scale calibration combined (1-sigma), with a 95 % interval. **Save analysis to this run** stores the inputs and result; it reopens from the saved list or the `analysis=` address, and the run package gets `run/front_propagation/analysis_<id>.json` (interval, rate, uncertainty, source frame ids) and `analysis_<id>_points.csv` (every plotted point with its residual).


The tab opens here, on the run in focus (or the one in the `run=` address) and its newest saved analysis; a line above the plot says which saved analysis is shown, or that your changes are not saved yet. **Annotated frames** shows each frame with its front mark and the capillary axis, marked off in µm when the pixel scale is verified and in px otherwise; clicking a point on the plot selects its frame. **Counts as a front propagation rate?** is the shared eligibility verdict with its reasons, and names the saved analysis it judged.

### Reactor Map: where each measurement was taken

The map draws one axis, in mm from the upstream edge of the cooled block, from the stage revision stored with the run. Enter the microscope field of view, Raman spots and sensors with their position and uncertainty. A field of view linked to a calibrated frame takes its width from that frame. **Correct** adds a new entry that replaces an earlier one; the earlier one stays in the record. **Field of view** zooms in.

Front and onset marks are placed on the axis only when their frame has a field of view entered on that axis (its own, or that of a frame a saved analysis declares to share the same spatial reference), a verified pixel scale, and the stated direction of the image along the capillary. A spectrum is placed only by a Raman spot entry linked to it. Everything else is listed under **Position unknown** with the reason, including sensors that recorded data but have no position entered.

### My Run Figures: what a saved figure keeps

Choose runs and channels, a named event to line them up on, an offset, and optionally the time range to keep. **Hydrate front position** plots a run's saved front analysis as points at the frames' acquisition times (in the exported figure, filled points are the fitted ones); saving fixes which analysis was used.

The recipe keeps the run IDs, channel units, offsets, time ranges and filters, plus each run's review revision with its evidence links, the fit window of any front analysis, its eligibility results, and the versions of the rules and methods. Reopening a figure says what has changed since it was saved, such as a newer review revision. Figures saved before this was recorded say so. **Figure + data + recipe (ZIP)** still downloads all three together.

### Conditions during a fit, and rate against subcooling

A saved analysis shows **Conditions during the fit interval**: the span of run time its fitted frames cover, the measured pressure and rail temperature there (mean, range, sample count), flow read-backs when the run recorded any, and how fully the telemetry covers the window (a "full" or "partial" label plus the longest gap and the gaps at both edges). **Open this window in Thermal & Pressure** appears only when every fitted frame was explicitly aligned to the run when it was imported; unaligned frames never get a chart link or conditions, because the app does not guess where an image sits on the run's timeline. The alignment offsets must also agree with the frames' acquisition times to within 1 s.

Subcooling is calculated only when the run's pressure basis is declared **absolute** and the repository's equilibrium model returns a temperature at the measured pressure. It is shown on two labelled bases: the **rail** temperature (measured by the rail sensor, not in the fluid) and the **fluid** temperature (ESTIMATED as rail + 0.34 K, the unvalidated Phase 7 offset). The ± is the spread of the per-sample subcooling over the interval (fluid basis: combined with the 0.08 K offset estimate); sensor accuracy and the equilibrium model's own uncertainty are not included.

**Kinetics & Figure Studio > Front rate vs subcooling** compares every saved analysis of every run: propagation rate (µm/s, ±1σ including the pixel-scale calibration) against subcooling, with bars on both axes. Only analyses with a physical rate and an established subcooling are plotted; a px/s rate, an uncalibrated frame, a gauge or unknown pressure basis, or a flow outside the comparison range keeps the row in the table with the reason, and never in the plot. Choose the subcooling basis, and optionally a water or methane flow range to compare like with like (a run with no flow read-back is excluded rather than assumed comparable; imported records carry none). **Export CSV** writes every analysis, plotted or not, with run and analysis IDs, fit interval, window, rate and its uncertainty parts, pixel scale and calibration reference, conditions, and links back to the source frames and the chart window. The same conditions are written into each analysis file of the run package.


Real-data acceptance of the Raman import, the pixel-scale calibration and known-speed recovery is tracked in `docs/commissioning/STEP8_LAB_DATA_ACCEPTANCE.md` (all checks Pending until the lab files exist).

### Stage thermal: thermal identification and heat-release onset

The Experimental Portal's **Stage thermal** tab works only from what the run recorded; it never commands an instrument.

**Thermal identification.** Every setpoint change in a recording is a step test of the temperature loop. For each step the tab
gives dead time, t63, 10-90 % rise, overshoot, settling time (to ±0.1 K or 3 noise widths) and steady error. Where the
controller's drive was recorded (output power %, or TEC current), it fits the stage as a plant,
`tau dT/dt = (T_free - T) + K u(t - delay)`, and reports tau, the gain per unit of drive, the free-running temperature and the
delay, with R². Holds at two or more setpoints give the heat-leak line: holding drive per kelvin below the free-running
temperature. The sensor is the controller's own cold-block thermistor, so these numbers describe the stage, not the fluid.
Drive stays in the controller's units: converting to watts needs the module's characteristics, which are not recorded.
**All recorded runs** gives medians over every run (simulated runs only when switched on).

**Heat-release onset.** Hydrate formation is exothermic. The design thermal model puts the fluid's warming at about 0.1 K
(paste contact) to 1 K (dry contact) for the 3.9 mW upper-bound heat. The controller cannot show this: it holds the cold
block, and its output changes in steps of 0.2 % of full power. A thermistor on the capillary's outer wall at the viewing
spot can, read by the TE controller's **input 2** (0.01 K resolution) and recorded as *Capillary wall temperature*. The tab
tracks wall minus cold block during settled holds only, so setpoint changes are never mistaken for heat. A CUSUM test on the
excess over the hold's baseline flags the event. The onset is where the excursion began, also given as time into the hold.
Peak warming, signal-to-noise and the warming integral (K·s) are reported. A hold with no event reports its detection
limit (3 noise widths). The integral becomes heat only after the probe's conductance is calibrated, for example with a
known heater pulse.

**Fitting the probe:** a small bead thermistor of the type input 2 is configured for, bonded to the capillary at the
observation zone with a thin layer of thermal paste, its leads strain-relieved. When nothing is fitted the controller
reports sensor 2 open and the channel is recorded as missing, never as a value. The probe has not been fitted or tested on
the rig yet: the detector has been verified on simulated records only.

### Safety interlock

The Lab Controller's software interlock (Control > Safety Interlock) stops instruments when a limit is crossed. The
dashboard only shows it: the Overview lists a trip, a limit exceeded, or an interlock that is not running, and every
trip, stop, reset and limit change while a run records becomes a run event in the Experimental Portal timeline. Arming,
limits and reset are in the Lab Controller window only. Rules and limitations: `Controller/README.md`. Verified on
simulated instruments only.

### Nucleation cycling (simulation only)

The Lab Controller can cool, wait for hydrate, melt and repeat on simulated instruments. While a run records, each cycle's
outcome becomes a run event, and the run's **Stage thermal** tab shows the survival curve, the mean and median waiting time
with 95 % intervals, the Weibull shape, and warnings when the numbers should not be trusted. The card appears only for runs
that have cycles. Method and limitations: `docs/nucleation_cycling.md`.

## System

| Section | What the lab user does | What the section produces |
|---|---|---|
| **Instrument Setup** | Select simulated or imported data, assign channel names and units, check timestamp alignment, and load available calibration records. Save the configuration with the run. | A versioned configuration showing how each signal was acquired or imported. |
| **Rev B Stage Files** | Open the stage assembly, drawings, and part files. Check revision and inspection status, then attach the exact revision used to the run. | A traceable link between the experiment and the physical assembly revision. |
| **Update Connections** (Lab Controller, System group) | Bring everything online and up to date in one click (launching the Lab Controller does the same): connects every instrument that is not connected (connecting only reads; no setpoint, output or valve changes), starts the dashboard if it is not running, restarts it when its code or pages were updated (never while a run is running or paused), and reopens its view if closed. A table then follows each connection live. | One light per instrument and for the dashboard, with status and port. |
| **System Status** | Check whether telemetry is connected and fresh, confirm camera and file-import status, and inspect recent errors or gaps. | Connection status, last-update timestamps, and diagnostic history. |

## P-T Trajectory screen, step by step

1. **Read the status banner.** Confirm **SIMULATION** and check the connection status. The plan is a reference path for monitoring and planning.
2. **Select the plan.** Open **Plan clock** and choose **Yin 2018 (7 steps)**, **Capillary demo**, or **Custom**. Review the **Trajectory steps** table. For a custom plan, add or edit steps and check the total duration.
3. **Set the comparison.** Enter the plan-clock speed and temperature and pressure tolerances. Use **Pause** and **Reset** to review the plan timing.
4. **Read the KPIs and phase diagram together.** The KPI cards show the size and direction of the deviations. The diagram shows where the measured point sits relative to the current setpoint, the full planned path, and the equilibrium curve. For analysis, retain the source and version of the equilibrium curve with the run.
5. **Find when a deviation began.** Use the temperature and pressure time charts to locate the event, then check images or spectra at the matching timestamp.
6. **Export the comparison.** Save the CSV with the run ID, plan revision, elapsed time, measured and planned values, and tolerance settings.
