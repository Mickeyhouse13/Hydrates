# Rev B stage: thermistor-to-fluid offset calibration (procedure, not yet performed)

Status: PLANNING_ONLY. No measurement has been taken. Reference temperatures below are literature values to verify before use.

## Why this is needed

The MP-2444 thermistor sits in a 2.5 mm bore in the copper cold block. The bore ends 0.6 mm of copper from the capillary groove, and its tip is 1.9 mm from the capillary axis. It reads the copper, not the fluid. The capillary is coupled to the copper through a 0.3-0.5 mm grease gap, so there is an offset that grows with heat flow. Source: `outputs/kimble_stack_revb/ENGINEERING_REPORT.md` (sensor-to-sample offset paragraph).

## Constraint: the Rev B capillary is NONPRESSURIZED

Methane hydrate needs pressure to form, so a methane-hydrate dissociation point cannot be used on this stage. Use fixed points that work at atmospheric pressure. Do not pressurize the KIMBLE capillary or its sleeves.

## Fixed points (atmospheric pressure)

| Point | Reference temperature (verify) | Fill | Notes |
|---|---|---|---|
| Ice melt | 0.0 C | Deionised water | Freeze, then warm slowly; note the reading at the last crystal. |
| THF hydrate | about 4.4 C (congruent melting) | THF-water solution, about 19 wt % THF (5.6 mol %) | Forms at atmospheric pressure. THF is flammable and can form peroxides: small volume, ventilation, fresh stock. |
| Cyclopentane hydrate | about 7 C (literature spread, verify) | Cyclopentane-water | Flammable. Nucleation can be slow; chill below the point first. |

Three points give a slope as well as an offset. They span only 0 to about 8 C. Anything colder is extrapolated, so state that limit when quoting a corrected temperature.

## Procedure

1. Assemble per the engineering report (shim, TEC, cold block, MP-2444, capillary through sleeves, keeper, lid). Run the dry-N2 purge so the window stays clear. Confirm the capillary rotates freely.
2. Set the controller with the MP-2444 curve configured and the limits from the report. Do not energise until the controller model, limits, polarity and curve are confirmed (open item).
3. Fill the capillary with the fixed-point fluid. Keep it nonpressurized and vented.
4. Cool until the sample is fully frozen or crystallised (visible under the microscope), then hold.
5. Warm at a fixed slow ramp, 0.1 K/min or less near the point, so the copper and fluid stay close. Log thermistor temperature, TEC current and voltage, and the vent dew point at 1 Hz or faster, plus the microscope video with a timestamp.
6. Record the thermistor reading at the moment the last crystal disappears. That reading minus the reference temperature is the offset at that ramp rate.
7. Repeat at least 3 times per fixed point, and at two ramp rates (for example 0.1 and 0.5 K/min) to see how the offset depends on heat flow. Re-seat the capillary between some repeats to capture grease-gap variation.
8. Fit offset against temperature and ramp rate. Apply the correction in software, and record the uncertainty (spread of the repeats plus the thermistor accuracy).

## Acceptance

- Repeat spread at one fixed point and ramp rate: record it, do not assume it.
- Offset is stable between re-seats, or the re-seat spread is included in the stated uncertainty.
- Corrected reading agrees with all fixed points inside the quoted uncertainty.

## What this does not cover

- Temperatures below about 0 C and above about 8 C (extrapolated).
- Pressurized operation.
- Flowing fluid. Repeat the check with flow if flow is used.

## Optional: reference thermocouple for commissioning only

A fine thermocouple of 0.2 mm or less can be placed in the groove or greased to the glass to compare against the thermistor. This breaks the rule that only the sleeves touch the glass, can shade the optical view, and needs a small design change. Use it only if the fixed-point method is not enough.

## Results to record

Fill in after the first run (these become measured entries, not assumptions):

| Date | Fixed point | Ramp (K/min) | Thermistor reading (C) | Reference (C) | Offset (K) | Re-seat? |
|---|---|---|---|---|---|---|
| | | | | | | |
