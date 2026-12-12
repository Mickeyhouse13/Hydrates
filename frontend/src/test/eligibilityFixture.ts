/** A complete eligibility reply (rule eligibility-2) for tests: a reviewed run with declared pressure only. */
import type { Eligibility, EligibilityItem } from '../types/eligibility';

const item = (analysis: EligibilityItem['analysis'], label: string, status: EligibilityItem['status'], reasons: [string, string][] = [], extra = {}): EligibilityItem => ({
  analysis, label, status, eligible: status === 'eligible', codes: reasons.map(([c]) => c),
  reasons: reasons.map(([code, text]) => ({ code, text, evidence: [] })), rule_version: 'eligibility-2', ...extra,
});

export function eligibilityFixture(over: Partial<Eligibility> = {}): Eligibility {
  const analyses: EligibilityItem[] = [
    item('detectable_onset', 'Detectable onset', 'eligible', [], { result: 'right_censored',
      verdict: { verdict: 'no_onset', reason: 'frost after 10:20', actor: 'op', utc: '2026-12-11T17:00:00Z', revision: 2,
        censored_at: { utc: '2026-12-11T10:20:00Z', evidence: { kind: 'spectrum', id: 'raman/s7.csv' } } },
      induction_time: { available: false, reason: 'time zero is entry into the stability zone, which needs measured subcooling', time_zero_utc: null, rule: 'stability_zone_entry' } }),
    item('front_propagation_rate', 'Front propagation rate', 'not_eligible', [['CALIBRATION_MISSING', 'a fitted frame has no verified pixel scale']], {}),
    item('measured_subcooling', 'Measured subcooling and matched-condition kinetics', 'not_eligible',
      [['PRESSURE_NOT_VERIFIED', 'pressure is not verified absolute reactor pressure: no reactor pressure was recorded with this run']],
      { temperature: { channel: 'te_control_temp_c', label: 'Copper cold-block temperature (TE MP-2444)', location: 'TE controller sensor in the copper cold block' },
        equilibrium_model: { gas: 'CO2', id: 'CO2-water-LHV-Klauda-Sandler-P2F', version: 'co2-eq-r1', reference: 'x' } }),
    item('induction_statistics', 'Induction-time statistics (reviewed)', 'not_eligible', [['INDUCTION_TIME_UNAVAILABLE', 'induction time is unavailable']]),
    item('planning_estimate', 'Planning estimate (declared or modelled inputs)', 'eligible', [], { basis: 'declared',
      inputs: [{ name: 'pressure', value_bar_abs: 26.5, provenance: "declared in the run's template (not measured): planning estimate only" }] }),
  ];
  return {
    rule_version: 'eligibility-2', run_id: 'r1', experiment_id: 'e1', key: 'r1',
    source: { mode: 'LAB_CONTROLLER', simulated: false, label: 'Lab Controller' }, run_status: 'ended', review_outcome: 'hydrate onset',
    time_zero: { rule: 'stability_zone_entry', step_id: null, defined_by: 'default for a run outside a study', available: false, utc: null, reason: 'needs measured subcooling' },
    window: { from_utc: '2026-12-11T10:00:00Z', to_utc: '2026-12-11T10:20:00Z', basis: 'run start (time zero unavailable) to the reviewed censor' },
    cohort: { included: true, reasons: [], codes: [], rule: 'study results default to completed, reviewed runs from experimental sources' },
    eligible: ['detectable_onset', 'planning_estimate'], not_eligible: ['front_propagation_rate', 'measured_subcooling', 'induction_statistics'], needs_review: [],
    analyses, onset_outcome: 'censored', note: '',
    evidence: { spectra: 8, frames: 4, usable_spectra: 7, usable_frames: 4, unreadable_spectra: ['raman/x.csv'], spectra_without_time: [], frames_without_time: [], front_marks_timed: 4 },
    ...over,
  };
}
