# Hydrate onset from Raman spectra (CO₂), and the coated vs uncoated comparison

Method `raman-onset-v1`. Code: `backend/mh100_app/onset.py` (detector, review API, comparison),
`backend/mh100_app/capillaries.py` (capillary registry), `src/mh100/calculations/equilibrium.py` (CO₂ curve),
`src/mh100/calculations/confinement.py` (pore estimate). UI: Raman & Microscope → *Hydrate onset*;
Experimental Portal → *Hydrate onset by capillary coating*; Run Control → *New run* → capillary picker.

## What the study needs from the app

The comparison is bare glass vs SBA-15 vs SBA-16 coated capillaries, with CO₂ supplied in **continuous flow**. With flow,
the pressure does not drop when hydrate forms, so pressure is used only as a *condition* (for T_eq), never as an onset
signal. The onset signal is Raman. For each run the app reports:

| quantity | definition |
|---|---|
| onset | the first spectrum with the hydrate signature, and the **bracket** before it (the last spectrum without it) |
| induction time | from the moment the recorded temperature first reached T_eq(P) to the onset; reported as an interval |
| censored | no onset by the run's last spectrum: the run gives a lower bound on the induction time, not a missing value |
| subcooling at onset | T_eq(P) − T at the onset spectrum (bulk curve) |
| subcooling vs the pores | the same, against the Gibbs–Thomson estimate of T_eq inside the coating's pores (SBA only) |
| capillary | coating, pore size, and which use of that capillary this run is (for the memory effect) |

## Indicators and why each is there

The lab's spectra cover **either** the CO₂ window (about 1100–1500 cm⁻¹) **or** the O–H window (about 2800–4200 cm⁻¹),
never both, so each indicator stands alone and agreement is judged over time.

1. **O–H bonded ratio** I(3150)/I(3400) (from `raman_peaks.measure_oh`). Hydrate (and ice) order the water network and
   raise the 3150 cm⁻¹ component. Robust z against the location's baseline: z = (r − median) / max(1.4826·MAD, 15 % of
   the median). The 15 % floor is the repeatability of one spot; without it a quiet baseline turns noise into a "step".
2. **O–H band at 3080–3200 cm⁻¹** resolved with S/N ≥ 5 appearing after the baseline: corroborates (1).
3. **CO₂ Fermi dyad position.** Gas-like ≈ 1285 / 1388 cm⁻¹; aqueous or enclathrated ≈ 1275 / 1381 cm⁻¹ (split at 1280 and
   1384.5). Dissolved and hydrate CO₂ overlap, so a dyad change **alone is only a candidate**, never counted as hydrate.

Ice raises (1) the same way hydrate does: an onset at a temperature below 0 °C is flagged *ice possible*.

## Locations ("tracks")

The O–H ratio of plain water ranged 0.6–8.5 across one capillary in the 06.08 data, far more than any change in time at
one spot. Comparing spectra from different spots would therefore manufacture onsets, and on the 06.08 data it did, before
tracks were split by stage position. A track is:

- one position of a depth/line scan, else
- the LabSpec **Site** folder the spectrum was auto-saved to **and** the stage position LabSpec recorded in the file
  (X, Y, Z µm, grouped within 5 µm), else
- the whole run (flagged).

The LS6 reader now reads the stage position of single spectra: a `namm` record holding "X (µm)", "Y (µm)" or "Z (µm)",
followed by a `Ûal}` record with the coordinate as float64. Checked against Z offsets written in the 06.08 file names
(500 → 800 → 1000 µm for "300" and "500 µm deeper"). **Caution:** the 06.08 and 09.22 files have X = Y = 0 at spots the
names place hundreds of µm apart. The stage was most likely re-zeroed at each spot. Spots that differ only in X/Y then
look like one location. Either don't re-zero during a run, or save each spot to its own LabSpec Site.

## LabSpec settings

The LS6 reader also reads LabSpec's *Acquisition options* and *Instrument setup* from every file: objective, grating,
ND filter, laser, hole, spectrometer range, detector, spectral range and windows, acquisition time, accumulations,
spike filter, dark / ICS / denoise corrections, readout mode, binning, detector temperature. They are `namm` (name) and
`Ûal}` (value) records. Under Acquisition options the value comes first, then the name. Under Instrument setup the name
comes first, then the value, then a `pos` record with its number. Strings longer than 7 characters are references
(address, length + 1) to text pooled in a later data block. Checked against LabSpec's panels and over all 223 files in
Data_Erfan (221 of them carry every core setting).

Objective, grating, laser, hole, spectral range and the dark / ICS / denoise corrections change the O–H ratio by
themselves: they change the sampled volume, the band shape or the background. A location's O–H spectra are therefore
split wherever one of these changes, and each part is analysed against its own baseline. An onset is never placed
across a settings change. ND filter, acquisition time, accumulations and the spike filter are reported but do not split
the series. The CO₂ and O–H windows alternating at one spot is not counted as a change. The existing data has such
changes at the same stage position: 09.22 (objective x10 → x4) and 06.08 (x10 → x100 and back).

Recommended LabSpec practice for onset runs:
- XY coordinates **Absolute**, not Relative, so a spot keeps its position in the files.
- Keep the objective, hole, grating and range fixed for the whole run.
- Turn the spike filter on, or take 2 accumulations: one cosmic ray can push a single spectrum past the threshold.

## The rule

- Baseline: the spectra of the location taken before the run entered the stability zone (at least 3); if there are
  fewer, the location's first 3 spectra, flagged *baseline may already be in the stability zone*.
- Onset: the first later spectrum with z ≥ 4 that is followed by **2 more** spectra of the same location with z ≥ 4.
  A one-spectrum blip, or a change in the last two spectra of a run, is not an onset (yet).
- Confidence: *corroborated* when the 3150 cm⁻¹ band appeared, the CO₂ dyad moved at the same location, or a second
  location changed too; otherwise *single indicator*. A CO₂-only change is a *candidate*.
- The run's onset is the earliest corroborated-or-single O–H onset over its locations.

## Conditions

- Gas from the run record. CO₂ uses the Klauda–Sandler L–H–V curve (P2F-HydrateCalcLib, cached 15–44.5 bar; MODEL ONLY,
  not yet checked against CO₂ data in this repo). Above ~44.5 bar is the Q₂ quadruple point region: no T_eq is given, and
  the card says so. CH₄ keeps its curve; CO₂ runs never get CH₄ values.
- Pressure: the median of the measured upstream pressure (bar abs) over the run; else the template's declared pressure,
  labelled as such.
- Temperature: the copper cold-block (Lab Controller) or rail temperature, matched to each spectrum within 30 s.
- Pore estimate (SBA only): Gibbs–Thomson, ΔT = 4·γ·cosθ·T_b·v_w·n / (d·ΔH) with γ = 0.010–0.040 J m⁻² (central 0.020),
  cosθ = 1, ΔH from the curve's Clausius–Clapeyron slope. Example at 26.5 bar: 7.8 nm pores → about 4.4 K lower T_eq
  (2.2–8.7 K). It is an **estimate**, shown apart from the bulk subcooling.

## Review

Confirm, reject (no hydrate: the run becomes censored), set (name the first spectrum showing hydrate) or go back to
automatic. Every review is stored in the run's folder (`onset_reviews.json`) with who, when and a note. A recomputation
never overwrites a review. If the automatic result later moves away from a confirmed one, the card says the confirmation
is stale.

## What the existing data shows (checked 2026-12-09, thresholds not tuned to it)

| data set | result |
|---|---|
| 05.08, "hydrate 370psi", "CO2 water @370psi" | CO₂ window only; every dyad gas-like (1284.8 / 1387.7 cm⁻¹): no candidate |
| 06.08 | before stage tracks: a false O–H "onset" at the move from the channel centre to 150 µm from the edge. With stage tracks: none |
| 09.22, 09.23 (ice investigation) | spot surveys: no location has the 6 O–H spectra over time a decision needs |

None of these is a time series at one fixed spot through cooling, which is what an onset needs. Suggested protocol:
pick 1–3 fixed spots (interface, bulk water, wall), keep the stage un-zeroed, and take an O–H spectrum at each every
1–2 min from above T_eq through the hold (≥ 3 before T_eq). Add a CO₂-window spectrum at the same spots every few cycles.
A repeated depth scan through the interface works as well, since each scan position is its own track.

## Known gaps

- Protocol templates B, C and D now take the gas: a CO₂ run is created at its own pressure (15–44.5 bar abs) and its
  targets come from the CO₂ curve. Protocol A stays CH₄-only (it replicates Chen's CH₄ table).
- The CO₂ curve is model-only until compared with published CO₂ L–H–V data.
- Induction statistics (survival curves with censoring) are the next build; the medians shown use onsets only.

## Roadmap (after this build)

1. Induction statistics, coated vs uncoated: Kaplan–Meier with censoring, log-rank test, nucleation rate J (exponential
   / Weibull with CIs) per water volume and per coated wall area, J vs subcooling (classical nucleation theory), and a
   repeat-count planner.
2. Onset from camera images, combined with the Raman onset (optical vs Raman lag).
3. Growth after onset: front along the capillary (kymograph), hydrate layer thickness from repeated depth scans.
4. Dissociation and memory: dissociation on heating as a temperature check; induction time vs capillary use and time
   since the last dissociation.
5. Raman quantification: Voigt fits of the CO₂ dyad against reference spectra, hydrate fraction along a scan, Si 520.7
   cm⁻¹ calibration check per session.
6. Confinement: measured dissociation temperature in coated capillaries vs the Gibbs–Thomson prediction.
7. Comparison dashboard and publication figures (Figure Studio), run report with provenance.
8. CH₄: onset from the 2905 cm⁻¹ large-cage band, cage occupancy.
9. Data-quality guards: LabSpec PC vs controller clock offset, fluid vs block temperature lag, too few spectra.
