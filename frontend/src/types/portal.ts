/** Experimental Portal (Step 3): shapes returned by /api/portal. */

export type PortalSource = 'SIMULATION' | 'CSV_IMPORT' | 'LAB_CONTROLLER' | 'LEGACY';

export interface PortalRow {
  key: string;                       // canonical run id, or the experiment id for a legacy record
  run_id: string | null;
  experiment_id: string;
  title: string;
  date_utc: string;
  protocol: { id: string; name: string } | null;
  source_mode: PortalSource;
  source_revision: number | null;
  source_label: string;
  status: string;
  legacy: boolean;
  evidence: { images: number; raman: number };
  needs_review: boolean;
  /** MH100-YYYYMMDD-HHMMSSZ-NNNN: creation date, UTC time and running number; null for a legacy record */
  serial?: string | null;
  /** the study and group the run belongs to; null for an exploratory or legacy record */
  study?: { id: string; group: string } | null;
  /** whether every outcome of the run has a Run Review verdict */
  review_status?: 'not_reviewed' | 'partly_reviewed' | 'reviewed' | 'needs_review';
  /** the run's capillary as recorded at creation: registry id, coating label and reuse cycle */
  capillary?: { id: string | null; coating: string; cycle: number | null; kind: string | null };
  /** each result's status under the shared eligibility rule (only when the list is asked for it) */
  eligibility?: RowEligibility;
}

export type OutcomeKey = 'detectable_onset' | 'front_propagation_rate' | 'measured_subcooling';
export interface RowEligibility {
  rule_version: string; cohort: boolean; cohort_codes: string[]; simulated: boolean;
  results: Record<OutcomeKey, { status: 'eligible' | 'not_eligible' | 'needs_review'; codes: string[]; first_reason: string | null }>;
}
export interface CohortSummary {
  rule_version: string; runs: number; capillaries: number; in_cohort: number;
  results: Record<OutcomeKey, { eligible: number; not_eligible: number; needs_review: number }>;
}

export interface Annotation {
  id: number; kind: 'note' | 'flag'; text: string; flag_type: string | null;
  created_utc: string; resolved_utc: string | null; open: boolean; actor?: string | null;
  /** present when the note was pinned to a monitoring chart selection */
  monitor?: MonitorSelection;
}

export interface MonitorSelection {
  run_id: string | null; source_revision: number | null; chart: 'thermal' | 'pt' | 'overview'; channel: 'temperature' | 'pressure' | 'both';
  time_basis: 'elapsed' | 'source_timestamp'; selection: 'point' | 'interval'; x_from: number; x_to: number; link: string;
}

export interface PortalStep {
  index: number; id: string; title: string; status: string; operator_confirmed: boolean;
  deviations: string; notes: string; elapsed_s: number | null;
}

export interface ReviewSummary {
  available: boolean; stored?: boolean; reason?: string;
  source_revision?: number; n_samples?: number;
  first_source_timestamp_utc?: string | null; last_source_timestamp_utc?: string | null;
  rail_temperature_c?: { min: number; max: number } | null; upstream_pressure_bar?: { min: number; max: number } | null;
}

export interface PortalRecord {
  key: string;
  run_id: string | null;
  serial?: string | null;
  experiment_id: string | null;
  title: string | null;
  legacy: boolean;
  /** Rev B stage file set frozen into the run at creation (null when the run recorded none). */
  stage_revision?: { id: string; label: string; n_files: number; manifest_sha256: string; status: string; captured_utc: string } | null;
  header: {
    source_mode: string | null; source_label: string | null; bound_revision: number | null;
    run_status: string | null; experiment_status: string | null; status: string | null;
  };
  review: { needs_review: boolean; open_flags: number; notes: number };
  summary: {
    protocol: {
      id: string; name: string; version: string | null; summary: string | null; historical_reference: boolean | null;
      params: Record<string, unknown>; steps: PortalStep[];
    } | null;
    setup: {
      revision: number; mode: string; filename: string | null; pressure_basis: string;
      timestamp_basis: { kind?: string; unit?: string; stored_as?: string } | null;
      channel_mapping: unknown; n_samples: number | null; config_hash: string | null;
      active_revision: number | null; differs_from_current_setup: boolean;
    } | null;
    calibration: Record<string, { reference?: string | null; status?: string }>;
    meta: { gas: string | null; liquid: string | null; capillary: { id?: string; kind?: string; label?: string } | null; operator: string | null };
    timing: { created_utc: string | null; started_utc: string | null; ended_utc: string | null; paused_total_s: number | null; elapsed_s: number | null };
    experiment: {
      id: string; title: string; mode: string; status: string; operator: string; notes: string;
      sample: Record<string, unknown>; conditions: Record<string, unknown>; data_sources: Record<string, unknown>;
    } | null;
    review_summary: ReviewSummary | null;
  };
  evidence_counts: { images: number; raman: number };
  annotations: Annotation[];
  missing: { item: string; reason: string }[];
  scope: { hardware_commands: boolean; note: string };
}

export interface PortalSample {
  channels?: Record<string, { value: number | null; quality: string; source: string; collected_utc: string | null }>;
  t_s: number | null; t_run_s: number | null; source_timestamp_utc: string | null;
  rail_temperature_c: number | null; upstream_pressure_bar: number | null; kind: string | null;
}

export interface PortalTelemetry {
  run_id: string | null; experiment_id: string | null;
  available: boolean; reason: string | null;
  source_mode: string; label: string; bound_revision: number | null; pressure_basis: string;
  time_basis: { kind: 'elapsed' | 'source_timestamp' | 'unknown'; label: string };
  units: { rail_temperature: string; upstream_pressure: string };
  samples: PortalSample[]; n_samples: number;
  offset?: number; chart?: PortalSample[]; downsampled?: boolean; chart_points?: number;
  window?: { from_utc: string | null; to_utc: string | null };
  excluded?: { other_revision: number; outside_window: number };
  /** Lab Controller runs only. */
  channel_units?: Record<string, string>;
  instruments?: Record<string, { identity?: string; port?: string }>;
}

export interface EvidenceAlignment {
  kind: 'operator_offset'; time_basis: 'elapsed' | 'source_timestamp'; offset_s: number; original_timestamp_utc: string | null;
  x: number; set_utc: string; set_by: string | null;
}

export interface EvidenceCalibration { um_per_px: number; um_per_px_sigma: number; reference: string }

export interface StageRevisionRef { id: string; label: string; status: string; n_files: number; manifest_sha256?: string; captured_utc?: string }
export type LocationKind = 'viewing_window' | 'raman_spot' | 'sensor';
export interface ReactorLocation { id: number; supersedes: number | null; superseded: boolean; created_utc: string; actor: string | null; kind: LocationKind; label: string;
  reference: string; x_mm: number; y_mm: number | null; uncertainty_mm: number | null; origin: string; width_mm?: number | null; height_mm?: number | null;
  spot_um?: number | null; channel?: string; evidence_id: string | null; open_link: string | null; note: string | null; stage_revision: string | null;
  /** measured from the stage axis datum, so it is drawn on the map's one axis */
  on_axis?: boolean;
  /** field of view only: how its size is known, and which way the image's x axis runs along the capillary (null = not stated) */
  size_basis?: string | null; image_direction?: 'with_flow' | 'against_flow' | null }
/** A front or onset mark, or a spectrum, of the run. x_mm is null when the record does not establish it; `reason` says why. */
export interface MappedObservation { id: string; kind: 'front_position' | 'candidate_onset' | 'spectrum'; label: string; evidence_id: string; open_link: string;
  acquired_utc: string | null; x_mm: number | null; uncertainty_mm: number | null; basis: string | null; reason: string | null }
export interface UnknownPlace { what: string; channel?: string; reason: string }
/** A stage part measured from the revision's CAD file: a span along the capillary, or a point (a probe lying across it). */
export interface StageFeature { id: string; label: string; kind: 'cooled_length' | 'capillary' | 'fitting' | 'temperature_probe' | string; file: string;
  file_sha256: string | null; origin: string; from_mm?: number; to_mm?: number; length_mm?: number; at_mm?: number; extent_mm?: number }
export interface StageGeometry { available: boolean; reason?: string; source?: string; axis?: string; axis_reference?: string; features: StageFeature[];
  note?: string; current_revision?: string }
export interface ReactorMapRecord { run_id: string | null; run_serial?: string | null; stage_revision: StageRevisionRef | null; geometry?: StageGeometry;
  axis_reference?: string; coordinates: string; locations: ReactorLocation[]; observations?: MappedObservation[]; unknown?: UnknownPlace[] }

export interface KineticsFitInput { analysis_id: number; run_id: string | null; interval: { t_from_s: number | null; t_to_s: number | null }; time_origin: unknown;
  source_mode: string | null; pressure_mean_bar: number; subcooling_k: number; subcooling_basis: string; rate_um_s: number; rate_sigma_total_um_s: number | null;
  predicted_um_s: number; residual_um_s: number }
export interface KineticsFit { id?: number; created_utc?: string; actor?: string | null; model: string; response: string; x: string; label: string; pressure_range_bar: [number, number];
  inputs: KineticsFitInput[]; result: { K: number; n: number; sigma_K: number; sigma_n: number; r_squared: number; n_points: number; used_measurement_uncertainty: boolean; source: string } }

export interface FigureSeriesSpec { run: string; field: string; label?: string; offset_s: number; t_from_s?: number | null; t_to_s?: number | null;
  /** front positions only: the saved front analysis plotted (filled in when the figure is saved) */
  analysis_id?: number }
/** align_event: every series is placed so that this named event of its OWN run is t = 0 (plus its stated offset). */
export interface FigureSpec { title?: string | null; align_event?: string | null; series: FigureSeriesSpec[] }
export interface FigureEvent { name: string; t: number; utc: string; source: string }
export interface FigureFit { analysis_id: number; interval: { t_from_s: number | null; t_to_s: number | null }; window_on_figure_s: [number, number] | null;
  n_points: number; method: string; v_um_s: number; sigma_total_um_s: number; frames: string[] }
/** What a figure rests on: review revisions, fit windows, filters and rule versions (backend figure_runs_api.provenance). */
export interface FigureProvenance {
  runs: { run_id: string; run_serial?: string | null; reviews: { outcome: string; reviewed: boolean; verdict?: string; revision?: number | null; evidence?: unknown[] }[];
    front_fits: FigureFit[]; eligibility: { rule_version: string; results: Record<string, { status: string; codes: string[] }> } }[];
  filters: Record<string, string>; versions: Record<string, string | number> }
export interface RenderedSeries extends FigureSeriesSpec { run_id: string; run_serial?: string | null; source_mode: string | null; unit: string; time_zero: string;
  event?: { name: string; utc: string; source: string } | null; t_original_s: number[]; t_aligned_s: number[]; values: number[]; n: number; in_fit?: boolean[]; fit?: FigureFit }
export interface RenderedFigure { ok: true; title: string | null; align_event?: string | null; x_label: string; y_label: string; unit: string; series: RenderedSeries[] }
export interface SavedFigure { id: number; created_utc: string; actor: string | null; spec: FigureSpec;
  sources: { run_id: string; run_serial?: string | null; source_mode: string | null; source_revision: string | null; event?: { name: string; utc: string } }[];
  data_sha256: string; n_points: number; unit: string; provenance?: FigureProvenance }
export interface FigureEvents { runs: { run: string; run_id?: string; run_serial?: string | null; found: boolean; events: FigureEvent[] }[]; common: string[] }

export type ObservationKind = 'candidate_onset' | 'front_position' | 'peak' | 'flow_regime';
export const FLOW_REGIMES = ['taylor_slug', 'bubbly', 'slug', 'annular', 'stratified', 'single_phase_liquid', 'single_phase_gas', 'other'] as const;
export type FlowRegime = typeof FLOW_REGIMES[number];

export interface ResidenceSource { label: string; source: 'pump_reported' | 'measured' | 'manual' | 'model'; channel: string | null; q_ul_min: number;
  sigma_q_ul_min: number | null; residence_time_s: number; sigma_residence_time_s: number | null; note: string | null }
export interface ResidenceEstimate { id: number; run_id: string | null; created_utc: string; actor: string | null;
  geometry: { inner_diameter_um: number; length_mm: number; dead_volume_ul: number; volume_ul: number };
  flow_sources: ResidenceSource[]; assumptions: string[]; method: string; label: string; note: string | null; stage_revision: string | null }

export interface EvidenceObservation {
  id: number; evidence_id: string; run_id: string | null; kind: ObservationKind;
  /** frame marks: operator_marked. Peak markers: manual | suggested | confirmed | rejected */
  status: 'operator_marked' | 'operator_observed' | 'manual' | 'suggested' | 'confirmed' | 'rejected';
  data: { x_px?: number; y_px?: number; image_width_px?: number; image_height_px?: number;
    position_cm1?: number; intensity?: number | null; view?: 'raw' | 'processed'; origin?: 'manual' | 'algorithm_suggestion'; processing_file?: string | null;
    regime?: FlowRegime; scope?: 'frame' | 'interval'; interval?: { t_from_s: number; t_to_s: number; time_basis: 'elapsed' } | null;
    model_prediction?: { regime: string; basis: string; label: 'model result' } | null };
  note: string | null; assignment: string | null; created_utc: string; actor: string | null;
  reviewed_utc: string | null; reviewed_by: string | null; open_link: string;
}

export interface ProcessedSpectrum {
  id: string; file: string; method: string | null; created_utc: string | null; actor: string | null; input_sha256: string | null;
  peak_suggestions: { position_cm1: number; intensity: number; prominence: number }[];
}

export interface PortalEvidence {
  id: string; kind: 'image' | 'raman'; file: string; media: string; size_bytes: number;
  captured_utc: string | null; t_s: number | null; acquired_utc: string | null; acquisition_timestamp_source: string | null; arrival_time_only?: boolean;
  source: string | null; data_kind: string | null; mode: string | null;
  requested_by: string | null; synchronization: 'hardware_synchronized' | 'not_hardware_synchronized';
  clock_basis: string | null; pixel_scale_calibrated: boolean | null;
  provenance: 'recorded' | 'missing'; provenance_note: string | null;
  origin: 'capture' | 'import'; run_id: string | null; experiment_id: string;
  imported_utc: string | null; imported_by: string | null; original_file: string | null; original_filename: string | null; sha256: string | null;
  time_basis: 'unaligned' | 'elapsed' | 'source_timestamp' | null; alignment: EvidenceAlignment | null;
  dimensions: { width_px: number; height_px: number; format: string; mode: string } | null;
  calibration: EvidenceCalibration | null; source_note: string | null;
  spectrum: { n_points: number; x_unit: string; y_unit: string | null; delimiter: string; order: string; units_stated: boolean; units_assumed: boolean } | null;
  instrument_metadata: Record<string, string> | null; sample_location: string | null; header_acquired_text: string | null;
  processing: ProcessedSpectrum[]; observations: EvidenceObservation[]; open_link: string; chart_link: string | null;
}

export interface RamanPreview {
  x: number[]; y: number[]; n_points: number; delimiter: string; column_names: string[] | null; x_unit: string | null; y_unit: string | null;
  units_stated: boolean; header: Record<string, string>; header_notes: string[]; x_min: number; x_max: number; y_min: number; y_max: number;
  order: string; warnings: string[]; saved: false;
}

export interface ProcessingParams {
  baseline: { method: 'none' | 'polynomial'; order?: number; iterations?: number };
  peaks?: { method: string; prominence_fraction: number; min_separation_cm1: number };
}

export interface ProcessingResult {
  saved: boolean; x: number[]; raw: number[]; baseline: number[]; processed: number[];
  suggested_peaks: { position_cm1: number; intensity: number; prominence: number }[]; processing: ProcessingParams; file?: string; duplicate?: boolean;
}

export interface EvidenceFormats {
  image: { formats: string[]; max_bytes: number; max_megapixels: number };
  raman: { layout: string; delimiters: string[]; decimal: string; optional_header_lines: string; optional_column_names: string;
    x_headers: string[]; x_units: string[]; min_points: number; max_points: number; max_bytes: number; encodings: string[] };
}

export interface TimelineItem {
  ts_utc: string | null; source: 'run' | 'experiment' | 'review' | 'evidence'; kind: string; step_index: number | null;
  detail: Record<string, unknown>;
  /** the signed-in user who made this change (new records only; null for older records or an open bench) */
  actor?: string | null;
}

export interface MonitorSamples extends PortalTelemetry { n_window: number; reduced: boolean }

export interface PortalError { error: string; code: string }

/** A plan the operator explicitly tracks for a run (stored server-side; the P-T rehearsal clock is never stored). */
export interface PlanTracking {
  id: number; run_id: string | null; plan_revision: string; plan_name: string | null;
  plan: { id: string; name: string; t0C: number; t1C: number; p0Bar: number; p1Bar: number; minutes: number; note?: string }[];
  tol_t: number; tol_p: number; time_basis: 'elapsed' | 'source_timestamp'; origin_x: number; origin_kind: 'run_start' | 'operator_aligned';
  source_revision: number | null; created_utc: string; stopped_utc: string | null; active: boolean;
}

export interface FrontPoint {
  observation_id: number; evidence_id: string; frame_file: string; acquired_utc: string | null; t_s: number | null; x_px: number; y_px: number;
  position_px: number; position_um: number | null; usable_time: boolean; in_fit: boolean; residual_px: number | null; residual_um: number | null;
  exclusion_reason: string | null; calibration: EvidenceCalibration | null;
}

export interface FrontFit {
  available: boolean; reason?: string; n?: number; v_px_s?: number; sigma_fit_px_s?: number; theil_sen_px_s?: number; intercept_px?: number;
  resid_rms_px?: number; r2?: number | null; dof?: number; method?: string;
}

export interface FrontPhysical {
  available: boolean; reasons?: string[]; v_um_s?: number; sigma_fit_um_s?: number; sigma_cal_um_s?: number; sigma_total_um_s?: number;
  ci95_halfwidth_um_s?: number; um_per_px?: number; um_per_px_sigma?: number; calibration_reference?: string; direction?: string;
}

export interface FrontResult {
  axis: { defined_by: 'image_x_default' | 'operator_points'; origin: { x_px: number; y_px: number }; direction: { x_px: number; y_px: number } };
  time_zero: { source: string; observation_id?: number; evidence_id?: string; acquired_utc?: string | null; reason?: string };
  interval: { t_from_s: number | null; t_to_s: number | null };
  points: FrontPoint[]; shared_reference_declared: boolean; fit: FrontFit | null; physical: FrontPhysical | null;
}

export interface FrontAnalysisInputs {
  mark_ids: number[]; onset_mark_id: number | null; axis: { origin: { x_px: number; y_px: number }; through: { x_px: number; y_px: number } } | null;
  interval: { t_from_s?: number; t_to_s?: number } | null; shared_reference: boolean; note: string | null;
}

export interface ConditionStats { n: number; mean: number; min: number; max: number; sd: number; unit: string }
export interface FrontWindow {
  available: boolean; reasons: string[]; basis?: 'timestamp' | 'elapsed'; time_basis?: string; x_from?: number; x_to?: number; duration_s?: number;
  chart_link?: string; unit?: string; frame_ids?: string[];
}
export interface SubcoolingBasis { basis: 'rail' | 'fluid_estimate'; label: string; mean_k: number; spread_k: number; n: number; offset_k?: number; offset_sigma_k?: number }
export interface FrontConditions {
  available: boolean; reasons: string[]; window: FrontWindow;
  coverage?: { status: 'none' | 'partial' | 'full'; n_samples: number; window_s: number; fraction: number; max_gap_s: number | null; start_gap_s: number; end_gap_s: number };
  pressure_basis?: string; source_mode?: string; bound_revision?: number | null;
  pressure?: (ConditionStats & { basis: string; channel: string }) | null;
  temperature?: (ConditionStats & { label: string; kinds: string[] }) | null;
  flow?: { available: boolean; reason?: string; water?: ConditionStats; methane?: ConditionStats } | null;
  subcooling?: { available: boolean; reasons: string[]; equilibrium_reference?: string; t_eq_c_mean?: number; note?: string; rail?: SubcoolingBasis; fluid_estimate?: SubcoolingBasis } | null;
}

export interface SavedFrontAnalysis {
  id: number; run_id: string | null; experiment_id: string; created_utc: string; actor: string | null; inputs: FrontAnalysisInputs; result: FrontResult;
  computed_utc: string; open_link: string; conditions: FrontConditions | null;
}

export interface FrontCompareRow {
  plotted: boolean; exclusion_reason: string | null; source_mode: string | null; source_label: string; analysis_id: number; run_id: string | null; experiment_id: string; created_utc: string;
  interval: { t_from_s: number | null; t_to_s: number | null }; window: { basis: string; x_from: number; x_to: number } | null; n_fit_points: number | null;
  rate_um_s: number | null; rate_sigma_total_um_s: number | null; rate_ci95_halfwidth_um_s: number | null; rate_sigma_fit_um_s: number | null;
  rate_sigma_calibration_um_s: number | null; rate_px_s: number | null; um_per_px: number | null; um_per_px_sigma: number | null; calibration_reference: string | null;
  subcooling_basis: string | null; subcooling_k: number | null; subcooling_spread_k: number | null; subcooling_label: string | null; equilibrium_reference: string | null;
  pressure_mean_bar: number | null; pressure_basis: string | null; rail_temperature_mean_c: number | null; flow_water_ul_min: number | null; flow_methane_sccm: number | null;
  telemetry_samples: number | null; telemetry_coverage: number | null; frame_ids: string[]; frame_links: string[]; chart_link: string | null; analysis_link: string; key: string;
}
export interface FrontCompare { subcooling_basis: 'rail' | 'fluid_estimate'; source_filter: string | null; rows: FrontCompareRow[]; n_plotted: number; n_total: number; note: string }
export interface FrontCompareQuery { basis: 'rail' | 'fluid_estimate'; source: '' | 'SIMULATION' | 'CSV_IMPORT'; waterMin: string; waterMax: string; methaneMin: string; methaneMax: string }

/** Per-channel coverage of a saved run (GET /api/portal/runs/{key}/coverage). Times are run time (s) and UTC. */
export interface CoverageGap { from_s: number; to_s: number; duration_s: number; from_utc: string | null; to_utc: string | null; reason: string }
export interface ChannelCoverage {
  channel: string; unit: string; n_samples: number; n_valid: number; n_stale: number; n_missing: number; n_other: number; coverage_pct: number;
  first_valid: { t_run_s: number; collected_utc: string | null } | null;
  last_valid: { t_run_s: number; collected_utc: string | null; value: number } | null;
  gaps: CoverageGap[];
}
export interface RunCoverage {
  run_id: string | null; source_mode: string | null; window: { from_utc: string | null; to_utc: string | null } | null; available: boolean; reason?: string | null;
  started_unix?: number | null; duration_s?: number; n_samples?: number; median_interval_s?: number | null; gap_threshold_s?: number;
  frame_gaps: CoverageGap[]; channels: ChannelCoverage[];
}
/** Thermal identification of the cooling stage (backend thermal_id.py). Drive is in the controller's units (% or A). */
export interface ThermalStep {
  setpoint_c: number; start_c: number; step_k: number; duration_s: number; at_s: number; dead_time_s: number | null; t63_s: number | null;
  rise_10_90_s: number | null; overshoot_pct: number; settling_band_k: number; settling_s: number | null; steady_error_k: number | null;
  steady_drive: number | null; settled: boolean;
}
export interface PlantFit {
  usable: boolean; reason?: string | null; tau_s?: number; gain_k_per_unit?: number; t_free_c?: number; delay_s?: number; r2?: number;
  n_points?: number; sample_interval_s?: number; drive_explained_by_temperature?: number; tau_rel_se?: number | null; note?: string;
}
export interface HeatLeak {
  usable: boolean; reason?: string; n_setpoints: number; points?: { setpoint_c: number; drive: number }[]; drive_per_k?: number; zero_drive_c?: number | null;
}
export interface ThermalIdentification {
  run_id: string | null; source_mode: string | null; available: boolean; reason?: string | null; simulated?: boolean;
  channels?: { temperature: string; setpoint: string; drive: string | null; drive_unit: string | null }; sensor_note?: string;
  noise_k?: number; n_samples?: number; steps?: ThermalStep[]; step_summary?: Record<string, number | null>; plant?: PlantFit; heat_leak?: HeatLeak;
  design_comparison?: { available: boolean; note: string };
}
export interface ThermalCombined {
  n_runs: number; n_with_data: number; n_steps: number; include_simulated: boolean; heat_leak: HeatLeak | null;
  combined: { plant_tau_s: number | null; plant_gain: number | null; t_free_c: number | null; delay_s: number | null; n_plant_fits: number;
    t63_s: number | null; settling_s: number | null; overshoot_pct: number | null };
}

/** Heat-release onset from the capillary-wall probe (backend heat_release.py). */
export interface HeatEvent {
  onset_s: number; after_hold_start_s: number; alarm_s: number; peak_k: number; peak_s: number; snr: number; end_s: number; ended: boolean; area_k_s: number;
}
export interface HeatHold {
  from_s: number; to_s: number; baseline_s: number; analysed: boolean; reason?: string; baseline_k?: number; noise_k?: number;
  detection_limit_k?: number; event?: HeatEvent | null;
}
export interface HeatRelease {
  run_id: string | null; available: boolean; reason?: string | null; probe_channel: string; simulated?: boolean; reference_channel?: string;
  n_samples?: number; holds?: HeatHold[]; n_holds?: number; n_analysed?: number; onset_s?: number | null; first_event?: HeatEvent | null;
  n_events?: number; detection_limit_k?: number | null; series?: [number, number][]; method?: string; heat_note?: string;
}

/** Survival statistics of the nucleation cycles in one run (backend nucleation.py). */
export interface NucleationGroup {
  program: Record<string, number>; n: { nucleated: number; censored: number; void: number }; simulated: boolean;
  subcooling_k: number | null; subcooling_note: string; warnings: string[];
  survival: { steps: { t: number; s: number; lo: number; hi: number }[]; censored_times: number[]; median: number | null; median_ci: (number | null)[] } | null;
  rate: { mean_s: number | null; mean_ci: (number | null)[] } | null;
  weibull: { k: number | null; k_ci: (number | null)[] } | null;
  halves: { p: number | null } | null;
}
export interface Nucleation { available: boolean; reason?: string; groups: NucleationGroup[] }
