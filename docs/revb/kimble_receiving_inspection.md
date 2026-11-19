# MH-100 Rev B — KIMBLE 34500-99 receiving-inspection procedure

Purpose: resolve the K1/K2 dimensional ambiguity (`dimensional_scenarios.md`) on the **actual
received tubes**, because the published records cannot (ECR §2, §16). Until this is completed and
recorded, the design stays parametric and no glass geometry is cut for fabrication.

This is a **nonpressurized dimensional/optical inspection only**. It does not qualify the tube for
methane or any pressure service (ECR §13).

## 0. Before measuring — request manufacturer clarification

Contact DWK Life Sciences with the lot/catalog number (34500-99) and ask for an authoritative
drawing or a written statement of whether the 1.5–1.8 mm figure is ID or OD, and the tolerance on
ID, OD and wall. Record the response (or non-response) in the lot record. A manufacturer drawing, if
obtained, supersedes the measurements below for the nominal — but a measured batch still governs the
tubes actually used.

## 1. Sample

- Inspect at least **10 tubes** drawn at random from the received vial(s), plus any visibly atypical
  ones. Record the lot number and vial.
- Discard (do not measure) tubes with visible chips, bends > ~0.5 mm over the length, or necking.

## 2. Instruments

- Calibrated digital micrometer or optical comparator for **OD** (resolution ≤ 0.01 mm).
- Pin gauges or a calibrated microscope reticle for **ID** (resolution ≤ 0.01 mm). The reactor's own
  microscope + a stage micrometer is acceptable for ID if the calibration (`µm/px`) is recorded.
- Calibrated length scale for the 100 mm length.

## 3. Measurements per tube (record all; do not average away the spread)

| Quantity | Method | Positions | Record |
|---|---|---|---|
| OD | micrometer / comparator | both ends + mid | 3 values/tube |
| ID | pin gauge or calibrated microscope | both ends | 2 values/tube |
| Wall | (OD − ID)/2, and direct at a cut end if available | both ends | derived + direct |
| Length | length scale | — | 1 value/tube |
| Ovality | max − min OD at one station | mid | 1 value/tube |

## 4. Acceptance / scenario resolution

1. Compute the batch mean and min–max for OD, ID and wall.
2. **Resolve the scenario:** if the measured **ID** falls in 1.5–1.8 mm ⇒ **K1 confirmed**; if the
   measured **OD** falls in 1.5–1.8 mm (ID ≈ 1.1–1.4 mm) ⇒ **K2 confirmed**. If the batch matches
   neither, record the actual measured values as a new measured scenario — do **not** force it into
   K1 or K2.
3. Set `cad/revb_capillary.py` to the measured values for fabrication, and change the tube's
   dimensional status from `PUBLISHED-UNVERIFIED` to `MEASURED (lot …, date …, inspector …)`.
4. Flag any tube whose wall deviates from 0.20 mm by more than the measured batch spread — the wall
   drives the glass thermal resistance (ECR §7I) and the seating/clearance (ECR §6).

## 5. Record

Store, per lot: the raw per-tube table, batch statistics, the resolved scenario (or measured
values), the DWK clarification (or its absence), inspector, date, and instrument calibration IDs.
This record is the authoritative dimensional basis that supersedes the published scenarios for the
tubes actually built with — and only for that lot.

## 6. What this does NOT establish

- Pressure integrity of the glass or the assembled system (separate engineering + institutional
  review, ECR §13).
- Seal integrity of any glass-to-PEEK connection (`glass_peek_connection_assessment.md`).
- Optical/thermal fit in the cartridge (separate nonpressurized bench checks).
