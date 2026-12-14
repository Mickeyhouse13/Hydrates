/** Pure helpers of the Experimental Portal (kept out of the component files so they can be unit tested). */
import type { PortalSample, PortalTelemetry, TimelineItem } from '../../types/portal';
import { fmtTs } from './format';

const PAGE_NAME: Record<string, string> = { thermal: 'Thermal & Pressure', pt: 'P-T Trajectory', overview: 'Overview' };
function fmtMonitorX(x: number, basis: string): string {
  return basis === 'source_timestamp' ? new Date(x * 1000).toISOString().replace('.000Z', 'Z') : `${+x.toFixed(1)} s`;
}

export function describe(i: TimelineItem): { label: string; text: string; color: string; link?: string; itemLink?: string } {
  const d = i.detail as Record<string, unknown>;
  const s = (k: string) => (d[k] === undefined || d[k] === null ? '' : String(d[k]));
  switch (i.kind) {
    case 'created': return { label: 'Run created', text: `Protocol ${s('template')}, source revision ${s('source_revision')} (${s('source_mode')})`, color: 'gray' };
    case 'checklist': return { label: d.confirmed ? 'Checklist confirmed' : 'Checklist unconfirmed', text: s('label'), color: 'gray' };
    case 'started': return { label: d.review_session ? 'Review started' : 'Run started', text: d.review_session ? 'Imported data (review session)' : d.source_mode === 'LAB_CONTROLLER' ? 'Lab Controller' : 'Simulation', color: 'green' };
    case 'paused': return { label: 'Workflow paused', text: 'Connection and samples unaffected', color: 'orange' };
    case 'resumed': return { label: 'Workflow resumed', text: '', color: 'green' };
    case 'step_confirmed': return { label: `Step ${(i.step_index ?? 0) + 1} confirmed`, text: `${s('title')}${d.notes ? ` — ${s('notes')}` : ''}`, color: 'teal' };
    case 'step_skipped': return { label: `Step ${(i.step_index ?? 0) + 1} skipped`, text: s('reason'), color: 'orange' };
    case 'stage_criteria_met': return { label: 'Stage criteria met', text: `Stage ${(i.step_index ?? 0) + 1}`, color: 'teal' };
    case 'stage_criteria_lost': return { label: 'Stage criteria lost', text: `Stage ${(i.step_index ?? 0) + 1}${Array.isArray(d.reasons) ? `: ${d.reasons.join(' ')}` : ''}`, color: 'orange' };
    case 'stage_mark': return { label: 'Stage start marked', text: `${s('title')} at ${(Number(d.t_s) / 60).toFixed(1)} min`, color: 'gray' };
    case 'step_changed': return { label: 'Step changed', text: `Moved to step ${Number(d.to) + 1}`, color: 'gray' };
    case 'gauge_reading': return { label: 'Gauge reading', text: `${d.value} ${d.unit} = ${Number(d.bar_abs).toFixed(2)} ± ${Number(d.uncertainty_bar).toFixed(2)} bar abs, gauge ${(d.gauge as { id?: string } | undefined)?.id ?? ''}, read by eye${d.read_by ? ` (${d.read_by})` : ''}`, color: 'teal' };
    case 'gauge_reading_withdrawn': return { label: 'Gauge reading withdrawn', text: s('reason'), color: 'orange' };
    case 'note': return { label: 'Run note', text: s('note'), color: 'blue' };
    case 'finished': return { label: 'Run finished', text: s('final_notes'), color: 'blue' };
    case 'interrupted': return { label: 'Run interrupted', text: s('reason'), color: 'red' };
    case 'deviation': return { label: `Deviation (step ${(i.step_index ?? 0) + 1})`, text: `${s('title')}: ${s('deviation')}`, color: 'orange' };
    case 'monitor_note': {
      const m = d.monitor as { chart: string; channel: string; time_basis: string; selection: string; x_from: number; x_to: number; link: string; source_revision: number | null } | null;
      if (!m) return { label: 'Chart note', text: s('text'), color: 'indigo' };
      const when = m.selection === 'point' ? `at ${fmtMonitorX(m.x_from, m.time_basis)}` : `${fmtMonitorX(m.x_from, m.time_basis)} → ${fmtMonitorX(m.x_to, m.time_basis)}`;
      return { label: 'Chart note', text: `${s('text')} — ${PAGE_NAME[m.chart] ?? m.chart}, ${m.channel === 'both' ? 'temperature and pressure' : m.channel}, ${when}, source revision ${m.source_revision ?? '—'}`, color: 'indigo', link: m.link };
    }
    case 'evidence_imported': {
      const kind = s('evidence_kind') === 'image' ? 'frame' : 'spectrum';
      const when = d.acquired_utc ? `acquired ${fmtTs(String(d.acquired_utc))}` : 'acquisition time not recorded';
      const aligned = d.chart_link ? 'time aligned' : 'time alignment unknown';
      return { label: `Saved ${kind}`, text: `${s('file')} (${s('source').replace(/_/g, ' ')}); ${when}; ${aligned}`, color: 'violet', link: (d.chart_link as string) || undefined, itemLink: s('open_link') || undefined };
    }
    case 'evidence_observation': {
      const data = d.data as { x_px?: number; y_px?: number; position_cm1?: number } | undefined;
      const what = d.observation === 'peak' ? `Peak marker ${(data?.position_cm1 ?? 0).toFixed(1)} cm⁻¹ (${s('status')}${d.assignment ? `: ${s('assignment')}` : ''})`
        : `${d.observation === 'candidate_onset' ? 'Candidate onset' : 'Front position'} at x ${data?.x_px} px, y ${data?.y_px} px`;
      return { label: 'Evidence observation', text: `${what} on ${s('file')}${d.note ? ` — ${s('note')}` : ''}`, color: 'grape', link: (d.chart_link as string) || undefined, itemLink: s('open_link') || undefined };
    }
    case 'review_note': return { label: 'Review note', text: s('text'), color: 'indigo' };
    case 'review_flag': return { label: 'Flagged for review', text: s('text'), color: 'orange' };
    case 'plan_tracking_started': return { label: 'Plan tracking started', text: `${s('plan_name') || 'plan'} (rev ${s('plan_revision')}), ±${s('tol_t')} K / ±${s('tol_p')} bar, plan start ${d.origin_kind === 'run_start' ? 'is the run start' : 'aligned by the operator'}`, color: 'cyan' };
    case 'plan_tracking_stopped': return { label: 'Plan tracking stopped', text: `rev ${s('plan_revision')}`, color: 'gray' };
    case 'review_flag_resolved': return { label: 'Flag resolved', text: s('text'), color: 'green' };
    case 'experiment_event': return { label: s('label') || 'Experiment event', text: s('detail'), color: 'gray' };
    case 'spectrum_acquired': return { label: d.arrival_time_only ? 'Spectrum (arrival time only)' : 'Spectrum acquired',
      text: `${s('file')}; ${d.arrival_time_only ? `file arrived ${fmtTs(s('acquired_utc') || s('captured_utc'))}, LabSpec's acquisition time unknown`
        : `acquired ${fmtTs(s('acquired_utc'))} (${s('time_basis').replace(/_/g, ' ')})`}`, color: 'violet' };
    case 'purge_command': return { label: 'Purge command sent', text: `${s('text')} · Lab Controller ${fmtTs(s('received_utc'))}`, color: 'cyan' };
    case 'purge_command_applied': return { label: 'Purge controller applied command', text: `${s('text')} · board time ${fmtTs(s('acquired_utc'))}`, color: 'cyan' };
    case 'purge_first_airflow': return { label: 'Purge airflow confirmed', text: `${s('text')} · board time ${fmtTs(s('acquired_utc'))}`, color: 'teal' };
    case 'purge_fault': return { label: 'Purge fault', text: s('text'), color: 'red' };
    case 'purge_fault_cleared': return { label: 'Purge fault cleared', text: s('text'), color: 'green' };
    case 'interlock_trip': return { label: 'Interlock tripped', text: s('text'), color: 'red' };
    case 'interlock_stop_failed': return { label: 'Interlock stop NOT delivered', text: s('text'), color: 'red' };
    case 'interlock_stop_confirmed': return { label: 'Interlock stop confirmed', text: s('text'), color: 'green' };
    case 'interlock_trip_reset': return { label: 'Interlock reset', text: s('text'), color: 'green' };
    case 'data_gap': return { label: `Data gap: ${s('source')}`, text: `no new reading for over ${s('threshold_s')} s; last ${fmtTs(s('last_reading_utc'))}`, color: 'orange' };
    case 'data_resumed': return { label: `Data resumed: ${s('source')}`, text: d.gap_s !== undefined ? `after ${s('gap_s')} s` : '', color: 'green' };
    default:
      if (i.kind.startsWith('cycling_')) return { label: `Cycling: ${i.kind.slice(8).replace(/_/g, ' ')}`, text: s('text'), color: i.kind === 'cycling_aborted' ? 'red' : 'teal' };
      if (i.kind.startsWith('interlock_')) return { label: `Interlock ${i.kind.slice(10).replace(/_/g, ' ')}`, text: s('text'), color: 'orange' };
      if (i.kind.startsWith('purge_')) return { label: `Purge ${i.kind.slice(6).replace(/_/g, ' ')}`, text: s('text'), color: 'cyan' }; return { label: i.kind.replace(/_/g, ' '), text: '', color: 'gray' };
  }
}

export function parseSpectrum(csv: string): { x: number; y: number }[] {
  return csv.split(/\r?\n/).slice(1).map((l) => l.split(',')).map(([a, b]) => ({ x: Number(a), y: Number(b) })).filter((p) => Number.isFinite(p.x) && Number.isFinite(p.y));
}

export function xOf(s: PortalSample, kind: PortalTelemetry['time_basis']['kind']): number | null {
  if (kind === 'source_timestamp') {
    const ms = s.source_timestamp_utc ? Date.parse(s.source_timestamp_utc) : NaN;
    return Number.isFinite(ms) ? ms / 1000 : null;
  }
  return s.t_run_s ?? s.t_s;
}

