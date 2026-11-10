# MH-100 Rev A — Real-Time Hydrate Monitoring: Requirements and Architecture

**Status: PRELIMINARY. No camera, relay optics, illumination hardware or objective has been selected or purchased.** Primary precedent: Chen, Pinho & Hartman 2017 (doi 10.1039/C7LC00645D): microscopy of the propagation front at 15 fps with 2.78 µm/pixel (rate accuracy 0.20 µm/s) and in situ Raman (532 nm, 48 mW, 10×/0.25 NA/10.6 mm WD, 1800 g/mm, 10 s exposure). Reproduce: `python -m mh100.validation.imaging_report`, `python -m mh100.cad.build`. Code: `src/mh100/imaging/` (analysis, Raman, sync, metadata, video I/O), `calculations/imaging_access.py`, `cad/imaging.py`. Tests: 23 imaging + 8 imaging-CAD.

## 0. Gate: identify the existing Raman microscope before any hardware choice (UNKNOWN)
Do not assume bright-field imaging and Raman acquisition can run simultaneously. Information needed (none of it is known to the project yet):
1. Microscope model and stand (camera/video port, beam splitter ratio, whether a camera view stays live during Raman acquisition).
2. Existing camera (model, sensor size, pixel pitch, interface, frame rate, trigger I/O) and any relay/tube-lens magnification.
3. Illumination: epi/coaxial source, transmitted option, LED or halogen, intensity control, TTL gating.
4. Objective turret: positions, parfocality, whether 5×/10× fit alongside the LCPLN50XIR, the correction-collar setting.
5. Raman system: spectrometer, grating, excitation, acquisition software and its automation interface (SDK/script/API), timestamps and trigger outputs.
6. Available acquisition interfaces (USB3, GigE, CoaXPress, Camera Link, TTL/analog I/O) and PC resources.
Until these are known: no camera specification is finalized, and FOV (mm) and pixel scale (µm/px) stay UNRESOLVED.

## 1. Requirements and design response
| # | Requirement | Design response | Status |
|---|---|---|---|
| 1 | Optical access for wide-field imaging and localized Raman | Top window 30×8 mm (frame) and 34×8 mm (lid, derived); vertical 50× path. A simultaneous oblique wide-field path is NOT practical (section 4) | Vertical path checked on solids; wide-field must be time-multiplexed or come from another port |
| 2 | Keep the Olympus LCPLN50XIR 50×/0.65 | NA cone and the stepped objective envelope (Olympus drawing, conservative WD 3.76 mm) kept clear; margin 1.06 mm vs the 1.0 mm placeholder | Met (preliminary) |
| 3 | Evaluate 5×/10× objectives, WD, window, camera FOV, stage movement | Table in §2; 10× (Chen: 0.25 NA, WD 10.6 mm) removes the stack-height limit; 5× model unknown; camera FOV unresolved | Partly; needs camera and datasheets |
| 4 | ≥30 fps, preferably 100 fps | §3: 30 fps tracks 196 µm/s at 6.5 µm/frame with sub-pixel fits; 100 fps resolves 2 µm steps; ≤5 ms exposure for 1 µm blur | Specification only; compatibility unchecked |
| 5 | LED illumination, minimal obstruction by enclosure and cooling block | An oblique LED needs about 72° (lid opening 28 mm for the cone): impractical; **transmitted illumination from below is blocked** by cold rail, TEC, heat block and base | Open: epi source unknown; under-capillary port conflicts with the rail |
| 6 | Mounting and access without disturbing capillary or cooling | Objective, camera and LED are imaging envelopes parked before cartridge removal; vertical removal path clear | Concept; fixtures not designed |
| 7 | Synchronized video, Raman, T, P, flow | `imaging/sync.py`: single monotonic time base, hardware timestamps preferred, measured offsets, drift, drops, resampling without extrapolation | Software scaffold, tested on synthetic data |
| 8 | OpenCV-based pipeline for detection time, front position, velocity, morphology, projected area | `imaging/analysis.py` (numpy/scipy core, tested) + `video_io.py` (OpenCV I/O, optional) | Core tested on synthetic video; OpenCV 5.0.0.93 installed, video round-trip tested |
| 9 | Continuous long recording plus high-speed growth capture | §3 data budget: slow continuous + ring buffer + event-triggered burst (`RingBuffer`) | Strategy; trigger logic not implemented |
| 10 | Timestamps, calibration metadata, uncertainty; direct vs inferred separated | `metadata.py`: `Calibration`, `FrameMeta`, `Quantity(kind="direct"|"inferred")`; inferred items must state a basis | Implemented and tested |

## 2. Objectives, field of view, resolution (550 nm; `outputs/calculations/imaging_objectives.csv`)
| Objective | Rayleigh | Object pixel ≤ | Field | Front leaves field (196 µm/s / 3.1 µm/s) | Fields for 30 mm |
|---|---|---|---|---|---|
| LCPLN50XIR 50×/0.65 | 0.516 µm | 0.26 µm (camera pixel ≤ 12.9 µm direct) | 0.44 mm | 2.2 s / 2.4 min | 68 |
| MPlanN 10×/0.25 (Chen) | 1.34 µm | 0.67 µm (camera pixel ≤ 6.7 µm) | 2.2 mm (**OFN assumed 22**) | 11 s / 12 min | 14 |
| 5× | UNKNOWN model | – | – | – | – |
The 0.516 µm figure is the ideal Rayleigh limit; curvature of the coated capillary, the cover/window glass, camera sampling and focus reduce it. The 50× can show the first optically resolvable change, not the molecular nucleation event. **Report three distinct times:** induction time (state established → first detection), optical detection time (first persistent change in the ROI), Raman confirmation time (first spectrum assigned to hydrate). They need not coincide.

## 3. Frame rate, exposure, uncertainty, data
- Front displacement per frame at 196.3 µm/s: 6.54 µm (30 fps), 1.96 µm (100 fps); at 3.1 µm/s: 0.10 µm and 0.03 µm. Slow fronts need a long fit baseline, not frame-to-frame differences.
- Exposure for ≤1 µm blur at 196.3 µm/s: ≤5.1 ms (≤2.5 ms for 0.5 µm).
- Velocity uncertainty of a straight-line fit: σ_v = σ_x √(12/(N(N²−1))) · fps (validated by Monte Carlo). With σ_x = 0.3 µm, 29 frames at 30 fps (1 s of travel) give 0.2 µm/s, equal to Chen's quoted rate accuracy; with σ_x = 1 µm, 90 frames give 0.12 µm/s.
- Raw data (EXAMPLE 1920×1200, 8 bit): 2.3 MB/s at 1 fps (199 GB/24 h), 230 MB/s at 100 fps (19.9 TB/24 h). Strategy: continuous 0.2–1 fps for induction, pre-trigger ring buffer (8 GB ≈ 35 s at 100 fps), event-triggered 100 fps burst: ≈268 GB raw per 24 h with five 60 s bursts.

## 4. Two-scale imaging (wide-field + localized Raman) — geometry finding
The 50× objective sits directly above the window, so a second wide-field view must look past it. **The real nose profile is now known** (Olympus components guide, p.15, LCPLN-IR drawing): Ø25 nose face at the front plane, a 1.85 mm chamfer to the Ø29.5 barrel, a Ø31 collar 15.5–20.7 mm above the face, Ø28 upper body, Ø20.32 RMS neck (the Ø17.7 front feature is not used to shrink the envelope; no nose-tip depth or clear aperture is invented).
- The limiting feature is the **25 mm nose face directly above the window**, not the barrel. A chief ray from the capillary must clear it: **θ ≥ 71–73° from vertical** (bundle radius 0.5–2 mm), foreshortening cos θ ≈ 0.3, with the front plane at +4.45 mm (conservative WD 3.76 mm).
- The chief ray alone needs half-openings of 4.1–4.5 mm (frame) and 10–11 mm (lid). With the converging camera cone (10 mm aperture at 60 mm) and the LED cone the exact openings are **19.5 mm (frame) and 46 mm (lid)**, i.e. practically no lid. The earlier "conical nose, 50°, 12.4 mm lid" result is superseded: it assumed a nose far narrower than the real Ø25 face.
- **Conclusion:** a simultaneous oblique wide-field view alongside the 50× is not practical with this window and enclosure. Time-multiplex the turret (10×/5× vs 50×, non-simultaneous), use a microscope camera port or another unobstructed low-magnification view (existing microscope unknown), or take wide-field only with the 50× parked. Working distance is also uncertain (4.5/4.3/4.1 mm at collar 0/0.6/1.2 mm in the guide at 1100 nm; 4.50–3.76 mm in the Evident/Edmund listing; 5.09–4.35 mm regionally): the conservative 3.76 mm is used and the real WD and focus must be validated experimentally.
- **Wavelength:** the objective is corrected for **700–1300 nm** (Edmund listing); visible bright-field and a 532 nm Raman laser are outside that range, so focus shift, chromatic error and transmission are UNVERIFIED and depend on the unknown laser.
- Manufacturer figures for this objective: depth of field 0.65 µm, resolving power 0.52 µm, focal length 3.6 mm, entrance pupil 4.68 mm, field 0.44 mm.
- Moving the objective during recording may introduce artefacts; the pipeline therefore estimates drift from a fixed reference feature and reports velocities with calibration and drift uncertainty.

## 5. Software architecture
`FrameMeta`/`Calibration` → `track_front` (ROI profile, Gaussian-smoothed gradient, parabolic sub-pixel peak, optional FFT drift correction) → `detect_nucleation` (reference from the first half of the baseline, noise statistics from the other half, z-threshold, persistence) → `fit_velocity` (OLS σ_v plus Theil–Sen cross-check) → `morphology` (area, perimeter, equivalent diameter, solidity, aspect) → `Report` with `direct` and `inferred` lists. Synthetic-video tests (known ground truth): detection within 3 frames, sub-pixel tracking (<0.5 px RMS), velocity within 3σ, drift correction recovers a biased velocity, no false detections on noise.
- **Raman (`raman.py`, inference only):** Gaussian fits near 2904 (hydrate large cavity), 2915 (hydrate small cavity) and 2916 cm⁻¹ (gas) from Chen Fig. 4; because 2915 and 2916 are 1 cm⁻¹ apart the **2904 cm⁻¹ band is the discriminator**, and resolution ≤ ~1.5 cm⁻¹ is flagged as required. No dissolved-methane band is used (not given by Chen; add only from a verified source).
- **Direct vs inferred:** times, positions, velocities and areas are direct; "this is methane hydrate" is inferred and labelled "NOT confirmed until a Raman spectrum shows the 2904 cm⁻¹ band".

## 6. 3D representation (`cad/imaging.py`, simplified envelopes)
`imaging_config = "objective"` (default): `objective_50x_envelope`, the stepped rotational envelope revolved from the drawing profile and swept over the visible length for the collision check (front plane = cover top + conservative WD 3.76 mm, lowered by the 1.0 mm placeholder margin). `imaging_config = "full"` adds `widefield_lens`, `widefield_camera_body` (oblique, +Y) and `led_bar_oblique` (−Y) at 72°, and derives the openings (19.5 mm frame, 46 mm lid) so their cones pass; they then still intersect the real objective envelope for a 10 mm aperture. Configurable instrument specs (`imaging/interfaces.py`) hold camera, relay, illumination and Raman fields as `None` (UNKNOWN); derived FOV, µm/pixel and Nyquist checks return `None` with a reason until inputs exist, and `simultaneous_raman_video` stays `"UNVERIFIED"`.

## 7. Open items before any purchase
Existing microscope/camera/relay/illumination/acquisition interfaces (§0); objective nose drawing and WD conflict; 5×/10× datasheets (OFN, NA, WD); sensor, pixel pitch and trigger needs (§2–3 give the constraints); stage micrometer calibration procedure; whether Raman and bright-field can run together.
