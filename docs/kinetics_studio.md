# MH-100 Kinetics & Figure Studio

Status: **module complete, model + evidence-driven, monitoring-only**. Reproduces Chen,
Pinho & Hartman (2017) Figs. 3-8 from the repository's own calculation modules, extends
the growth-kinetics engine with an honestly-labeled alternative heat-transfer bound,
fits a *separate* MH-100-specific model from MH-100 measurements only, computes
residual diagnostics against that benchmark, and exports CSV/SVG/PNG/PDF + metadata.

## 1. What it is and isn't

- A **figure dispatcher** (`src/mh100/kinetics/figures.py`) that builds each of 11
  figure panels on request, each tagged with where its numbers came from.
- Six of the eleven figures (3a, 6a, 6b, 6c, 8a, 8b) are **calculable directly** from
  the repository's existing equations/tables (`mh100.calculations.chen_model`,
  `mh100.calculations.equilibrium`) — always available, no run data needed.
- Five (3b is a schedule illustration; 4, 5a, 5b, 8c need actual evidence) **require
  original measurements** — Raman spectra, video front-tracking, or recorded protocol
  evidence. When that evidence hasn't been recorded yet, the figure says so plainly
  (empty series + a note) rather than fabricating a stand-in number. This mirrors the
  Protocol Explorer's own rule: nothing here invents a measurement.
- Nothing in this module commands any instrument. Front-tracking (`POST
  /api/kinetics/track`) takes an *already-extracted* `(t_s, x_um)` series — e.g. from
  `mh100.imaging.analysis.track_front()` run against recorded video, or from existing
  lab acquisition software — and only computes the regression (velocity + uncertainty).
  It never opens a camera or a video file itself.

## 2. Code layout

```
src/mh100/kinetics/
  model.py        # Eq. 10 benchmark (published, Table 2 fitted constants) + the
                   # heat-transfer-only alternative bound; Figs. 6a/6b/6c/8a/8b/8c
  mh100_fit.py     # the SEPARATE MH-100-specific power-law fit (v = K*dT^n), fit
                   # only to MH-100 measurements -- never to Chen's fitted constants
  figures.py       # dispatcher: build(fig_id, ...) for all 11 figures, incl. 3a/3b
                   # (model+table overlay / illustrative schedule) and the evidence-
                   # driven figures (4/5a/5b/8c)
  export.py        # CSV, SVG/PNG/PDF (matplotlib, Agg backend), metadata JSON

src/mh100/protocols/analysis.py   # growth_from_run_state() / collect_growth_measurements():
                                   # extracts (pressure, subcooling, measured velocity) from a
                                   # completed Protocol D run's d1_conditions target + d3_video
                                   # video_analysis evidence -- same "read back recorded evidence,
                                   # never recompute a measurement" rule as equilibrium_from_replicates

backend/mh100_app/kinetics_api.py  # GET /api/kinetics/figures, GET .../figures/{id},
                                    # GET .../figures/{id}/export/{csv,svg,png,pdf,json},
                                    # POST /api/kinetics/track, POST /api/kinetics/mh100_fit

backend/mh100_app/protocol_api.py::all_run_states()   # small addition: merges live + stored
                                                         # run snapshots, filterable by template id,
                                                         # so the Studio can aggregate across many
                                                         # Protocol D runs without mutating any of them

frontend/src/pages/KineticsStudio.tsx   # figure tabs, pressure/subcooling controls,
                                          # a dependency-free multi-series SVG chart (needed
                                          # because Fig. 3a overlays series of different
                                          # lengths/x -- a shared-x charting library would
                                          # force fabricating alignment that was never there),
                                          # export buttons, and the MH-100 fit panel
```

## 3. The published benchmark vs the separate MH-100 model

Chen's Eq. 10 (`r_total` in `chen_model.py`) needs 5 apparatus-dependent fitted
quantities per pressure (`h'`, `k'`, `kC`, `Cm`, plus the shared exponent `n=2.5`),
tabulated **only at the 6 published Table 2 pressures** — never interpolated, since the
paper doesn't publish a continuous P-dependence of these fitted constants.
`kinetics.model.published_point(p_bar, subcooling_k)` raises `KineticsError` for any
other pressure rather than guessing.

With only a handful of MH-100 growth measurements (Protocol D runs), there usually
isn't enough independent information to re-derive all of Chen's mechanistic terms
separately for the 100 µm capillary. `kinetics.mh100_fit.fit_power_law` therefore fits a
deliberately simpler, honestly-labeled empirical model,

```
v = K * dT^n
```

to MH-100 measurements **at one pressure only**, via `scipy.optimize.curve_fit`
(nonlinear least squares in the original units, not log-log), requiring >= 3
measurements at >= 2 distinct subcoolings. It never uses Chen's Table 2 values as a
starting point, constraint, or fallback — the two models stay numerically independent,
by design (see the module docstring for the full reasoning).

`kinetics.model.fig8c_residuals` then compares MH-100 measurements against **both**
Chen's published benchmark and the heat-transfer-only alternative, at the measurement's
own (pressure, subcooling) — giving the residual diagnostic the design brief asked for,
without conflating "the published apparatus's rate" with "this capillary's rate."

### The "alternative heat-transfer model" (Fig. 8b)

The design brief names Freer et al.'s model as the alternative to compare against.
Freer et al.'s fitted coefficients (and that paper's supporting information) are **not
available in this repository**. `kinetics.model.fig8b_alternative_heat_transfer` does
**not** claim to reproduce that paper; instead it computes the heat-transfer-*only*
limit of Chen's own Eq. 10 (`r_heat` alone, as if mass-transfer/crystallization offered
no resistance) as an honestly-labeled illustrative upper bound, and every result that
uses it carries that label (`kinetics.model.ALT_LABEL`) so it is never mistaken for a
literature-fitted alternative model.

## 4. Front-tracking: where automation stops

`mh100.imaging.analysis` already has a full, tested front-tracking pipeline
(`detect_nucleation`, `track_front`, `fit_velocity` with OLS + Theil-Sen cross-check and
calibration-uncertainty propagation) built for actual microscopy frames. The Kinetics
Studio's `POST /api/kinetics/track` endpoint is a thin wrapper over `fit_velocity`: give
it a `(t_s, x_um[, x_sigma_um])` series — already extracted from frames by
`track_front()` or by existing lab acquisition software — and it returns the regression
result plus a ready-to-attach Protocol D `video_analysis` evidence payload:

```json
{"v_um_s": ..., "sigma_v_um_s": ..., "theil_sen_um_s": ..., "track": {"t_s": [...], "x_um": [...]}, "method": "..."}
```

Attach that payload via `POST /api/protocols/runs/{id}/evidence` (`evidence_key:
"video_analysis"`) at the `d3_video` step, same as any other Protocol D evidence. Fig.
5(a) (front position vs. time) reads the optional `track` sub-object; Fig. 5(b)
(morphology) reads an optional `morphology` sub-object (e.g. from
`mh100.imaging.analysis.morphology()`) in the same evidence payload — both are entirely
optional, and both figures report "no data yet" plainly when absent, rather than
inferring a track/mask that was never actually measured.

## 5. Export pipeline

`GET /api/kinetics/figures/{id}/export/{fmt}`:

| fmt | content |
|---|---|
| `csv` | raw numbers: one row per `(series, x, y, provenance)` point, or per table row for 5b/8c |
| `svg` / `png` / `pdf` | the rendered plot (matplotlib, Agg backend) |
| `json` | metadata only: title, provenance per series, the figure's own notes, and the Chen 2017 citation |

An export for a figure with no plottable data (e.g. Fig. 4 before any Raman evidence is
recorded) returns a 400 with a clear error rather than an empty or fabricated image.

## 6. Known gaps / left for the operator

- Fig. 3(b)'s stage schedule uses Chen's single reported cooling rate (1.05 K/s) to size
  ramp segments and a 30 s placeholder hold for each plateau — Chen et al. do not
  publish absolute stage durations, so this is explicitly an illustration of the
  temperature *program*, not a recorded trace.
- `mh100_fit.fit_power_law` is a first-order empirical characterization (2 parameters).
  It intentionally does not attempt to separate heat-transfer from mass-transfer/
  crystallization resistance the way Chen's Eq. 10 does — that would need measurements
  spanning pressure and flow rate as well as subcooling, which Protocol D alone does not
  yet provide a cross-run way to vary and record.
- No UI control yet to pick *which* Protocol D runs feed `mh100_fit`/Fig. 8c beyond
  "all stored Protocol D runs" (the API supports a `run_ids` filter; the frontend panel
  does not expose it yet).
- Fig. 5(a)/5(b) and Fig. 4 depend entirely on evidence payload conventions
  (`video_analysis.track`, `video_analysis.morphology`, `raman_confirmation.spectrum`)
  that this module defines but the Protocol Explorer frontend does not yet populate
  automatically from a live Raman/video feed — an operator (or a future integration)
  must attach them via `POST /api/protocols/runs/{id}/evidence`.
