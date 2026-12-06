> **Status note.** This is the *target* lab workflow for the dashboard. Not every step below is implemented yet. As built today:
> - **P-T Trajectory** has the plan clock, tolerances, phase diagram, time charts and a CSV export. The CSV contains elapsed time, step, measured and planned values, deviations, subcooling and the data mode. A `#`-prefixed header also records the run ID (when an experiment is active), plan name and revision fingerprint, tolerances, clock speed and the equilibrium-curve source (an indicative Kamath fit).
> - **Formation Kinetics** and **Reactor Map** are literature-based *simulations* (after Yin et al., 2018), not the run-data fitting and measurement-location tools described below.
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

## Experiment

| Section | What the lab user does | What the section produces |
|---|---|---|
| **Protocols & Run Control** | Create a run from a protocol. Record gas, liquid, capillary configuration, and protocol revision. Select the data source, confirm the checklist, then start, pause, or finish the simulated run or recording session. | The run ID, protocol snapshot, and timestamped run log. |
| **Experimental Portal** | Open a run record. Review its telemetry, images, spectra, deviations, and notes. Add observations and flag incomplete records before exporting or comparing runs. | One traceable record per experiment and a run package for review. |

## Analysis & models

| Section | What the lab user does | What the section produces |
|---|---|---|
| **Hydrate Growth** | Select a calibrated image sequence. Confirm the onset frame, mark the front in successive frames, and review position versus elapsed time. | Onset time, a front-position series, and propagation rate over a selected interval. |
| **Formation Kinetics** | Choose runs or intervals with usable measurements. Define the response variable and time origin, fit the selected model, and inspect residuals and parameter uncertainty. | Fitted parameters, uncertainty, and a record of the data and assumptions used. |
| **Reactor Map** | Open the configuration used in the run. Locate the viewing window, Raman spot, and sensor positions. Link observations to those locations. | A spatial record showing where each measurement was taken. |
| **Kinetics & Figure Studio** | Select runs and outputs, align their time origins, set axes and legends, and assemble comparison figures. Export figures with the plotted data. | Reproducible figures and the underlying data for meetings or manuscripts. |

## System

| Section | What the lab user does | What the section produces |
|---|---|---|
| **Instrument Setup** | Select simulated or imported data, assign channel names and units, check timestamp alignment, and load available calibration records. Save the configuration with the run. | A versioned configuration showing how each signal was acquired or imported. |
| **Rev B Stage Files** | Open the stage assembly, drawings, and part files. Check revision and inspection status, then attach the exact revision used to the run. | A traceable link between the experiment and the physical assembly revision. |
| **System Status** | Check whether telemetry is connected and fresh, confirm camera and file-import status, and inspect recent errors or gaps. | Connection status, last-update timestamps, and diagnostic history. |

## P-T Trajectory screen, step by step

1. **Read the status banner.** Confirm **SIMULATION** and check the connection status. The plan is a reference path for monitoring and planning.
2. **Select the plan.** Open **Plan clock** and choose **Yin 2018 (7 steps)**, **Capillary demo**, or **Custom**. Review the **Trajectory steps** table. For a custom plan, add or edit steps and check the total duration.
3. **Set the comparison.** Enter the plan-clock speed and temperature and pressure tolerances. Use **Pause** and **Reset** to review the plan timing.
4. **Read the KPIs and phase diagram together.** The KPI cards show the size and direction of the deviations. The diagram shows where the measured point sits relative to the current setpoint, the full planned path, and the equilibrium curve. For analysis, retain the source and version of the equilibrium curve with the run.
5. **Find when a deviation began.** Use the temperature and pressure time charts to locate the event, then check images or spectra at the matching timestamp.
6. **Export the comparison.** Save the CSV with the run ID, plan revision, elapsed time, measured and planned values, and tolerance settings.
