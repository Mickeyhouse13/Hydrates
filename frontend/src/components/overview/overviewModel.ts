/** What the bench Overview shows, worked out from the Lab Controller history, the instrument descriptions and the run.
 * Pure: every state the bench can be in (genuine zero, signed flow, stale, unavailable, no run) is decided here. */
import type { LabRun, RunEvent } from '../../types/runControl';
import type { Instruments, LabHistory } from '../lab/data';
import { clock } from '../lab/data';

export type Quality = 'fresh' | 'recorded' | 'stale' | 'unavailable';

export interface Card {
  id: string; title: string; value: string; unit: string; quality: Quality; dimmed: boolean;
  source: string; details: string[]; sample: string; link: { to: string; label: string };
}

/** at (unix s): the moment the item is about, so its link opens the chart there. */
export interface Attention { id: string; level: 'error' | 'warning' | 'info'; title: string; detail: string; to: string; label: string; at?: number | null }

const PUMP_STATES = ['Idle', 'Infusing', 'Withdrawing', 'Stalled'];
const minus = (s: string) => s.replace('-', '−');
/** Fixed decimals, signed with a real minus sign. Zero stays a number. */
export const fixed = (v: number, digits: number) => minus(v.toFixed(digits));
/** Up to three decimals without trailing zeros: 0 µL/min prints "0", never "—". */
export const compact = (v: number) => minus(String(+v.toFixed(3)));

interface Reading { value: number | null; quality: Quality; at: number | null }

/** One channel: a valid latest sample is fresh (or recorded, in a saved run); otherwise the last valid value is kept but marked stale. */
export function reading(history: LabHistory | null, channel: string, offline: boolean, saved: boolean): Reading {
  const latest = history?.latest[channel];
  const last = history?.last_valid[channel];
  if (!offline && latest?.quality === 'ok' && latest.value !== null && latest.value !== undefined) {
    return { value: latest.value, quality: saved ? 'recorded' : 'fresh', at: latest.collected_unix_s ?? null };
  }
  if (last) return { value: last.value, quality: 'stale', at: last.collected_unix_s ?? null };
  // No valid reading inside the window, but the controller's last (now stale) reading is known: keep it, marked stale.
  if (latest?.quality === 'stale' && latest.value !== null && latest.value !== undefined && latest.collected_unix_s) {
    return { value: latest.value, quality: 'stale', at: latest.collected_unix_s };
  }
  return { value: null, quality: offline || latest?.quality === 'stale' ? 'stale' : 'unavailable', at: null };
}

export function sampleText(r: Reading, now: number | null, saved: boolean): string {
  if (r.at === null) return 'No valid sample';
  if (r.quality === 'stale') {
    const sameDay = now !== null && now - r.at < 12 * 3600;
    return `Stale · last valid ${sameDay ? clock(r.at) : new Date(r.at * 1000).toLocaleString()}`;
  }
  if (saved || now === null) return `Recorded ${clock(r.at)}`;
  const s = Math.max(0, Math.round(now - r.at));
  return s < 90 ? `${s} s ago` : `${Math.round(s / 60)} min ago`;
}

export function cards(history: LabHistory | null, instruments: Instruments | null, offline: boolean, saved: boolean): Card[] {
  const now = history?.now ?? null;
  const cold = reading(history, 'te_control_temp_c', offline, saved);
  const sp = reading(history, 'te_setpoint_c', offline, saved);
  const out = reading(history, 'te_output_on', offline, saved);
  const rate = reading(history, 'pump_rate_h2o_ul_min', offline, saved);
  const state = reading(history, 'pump_state_code', offline, saved);
  const flow = reading(history, 'bronkhorst_water_mass_flow', offline, saved);
  const pressure = reading(history, 'p_up_bar', offline, saved);
  // Whether an instrument is simulated is a live fact: never added to a saved run's cards.
  const sim = (k: keyof Instruments, s: string) => (!saved && instruments?.[k]?.simulated ? `${s} · simulated` : s);
  const motor = state.value === null ? null : PUMP_STATES[state.value] ?? `state ${state.value}`;
  const card = (id: string, title: string, r: Reading, text: (v: number) => string, unit: string, source: string, details: string[], link: Card['link']): Card => ({
    id, title, unit, source, details, link, quality: r.quality, dimmed: r.quality === 'stale',
    value: r.value === null ? '—' : text(r.value), sample: sampleText(r, now, saved),
  });
  return [
    card('ov-card-temp', 'Copper cold-block temp.', cold, (v) => fixed(v, 2), '°C', sim('temperature', 'TE TC-36-25 · MP-2444'), [
      `Setpoint ${sp.value === null ? '—' : `${fixed(sp.value, 2)} °C`} · Output ${out.value === null ? '—' : out.value ? 'on' : 'off'}`,
    ], { to: '/thermal', label: 'Thermal & Pressure' }),
    pressure.value === null && pressure.quality === 'unavailable'
      ? { id: 'ov-card-pressure', title: 'Reactor pressure', value: '—', unit: 'bar', quality: 'unavailable', dimmed: false,
        source: 'Reactor-pressure DAQ', details: ['No verified pressure source'], sample: 'No valid sample', link: { to: '/thermal', label: 'Thermal & Pressure' } }
      : card('ov-card-pressure', 'Reactor pressure', pressure, (v) => fixed(v, 2), 'bar', 'Reactor-pressure DAQ', ['Upstream'], { to: '/thermal', label: 'Thermal & Pressure' }),
    card('ov-card-pump', 'Harvard current water rate', rate, compact, 'µL/min', sim('pump', 'PHD ULTRA 70-3005'), [
      `Pump-reported · ${motor ?? '—'}${rate.value !== null && rate.value < 0 ? ' · negative = withdraw direction' : ''}`,
    ], { to: '/hydrodynamics', label: 'Hydrodynamics' }),
    card('ov-card-flow', 'Bronkhorst mass flow', flow, (v) => fixed(v, 3), 'g/h', sim('flow', 'mini CORI-FLOW'), [
      `Measured · Signed flow${flow.value !== null && flow.value < 0 ? ' · below zero' : ''}`,
    ], { to: '/hydrodynamics', label: 'Hydrodynamics' }),
  ];
}

const SOURCES: [keyof Instruments, string][] = [['temperature', 'TE'], ['pump', 'Harvard'], ['flow', 'Bronkhorst']];
const CHANNEL_OF: Record<keyof Instruments, string> = { temperature: 'te_control_temp_c', pump: 'pump_rate_h2o_ul_min', flow: 'bronkhorst_water_mass_flow' };

/** Alarm text as the TE controller reports it ("open sensor 2"), or null. */
export function teAlarms(instruments: Instruments | null): string | null {
  const a = instruments?.temperature?.details?.Alarms;
  return a && a !== 'none' ? a : null;
}

export function attention(history: LabHistory | null, instruments: Instruments | null, offline: boolean, run: LabRun | null, saved: boolean): Attention[] {
  const items: Attention[] = [];
  if (offline) items.push({ id: 'offline', level: 'error', title: 'Dashboard server not responding', detail: 'Readings below are the last ones received.', to: '/status', label: 'System Status' });
  const alarms = saved ? null : teAlarms(instruments);
  const count = history?.latest.te_alarm_count?.quality === 'ok' ? history.latest.te_alarm_count.value ?? 0 : 0;
  const lastAlarm = run?.events.filter((e) => e.kind === 'alarm').map((e) => Date.parse(e.ts_utc) / 1000).sort((a, b) => b - a)[0] ?? null;
  if (alarms) {
    const s2 = /sensor 2/i.test(alarms), s1 = /sensor 1/i.test(alarms);
    items.push({ id: 'te-alarm', level: s1 ? 'error' : 'warning', title: `${alarms.charAt(0).toUpperCase()}${alarms.slice(1)}: TE controller alarm`,
      detail: s1 ? 'Cold-block (MP-2444) reading withheld' : s2 ? 'Sensor 2 flagged invalid' : 'Reported by the controller', to: '/thermal', label: 'Thermal & Pressure', at: lastAlarm });
  } else if (count > 0) {
    items.push({ id: 'te-alarm', level: 'warning', title: `TE controller reports ${count} alarm${count > 1 ? 's' : ''}`, detail: 'Alarm text not available', to: '/thermal', label: 'Thermal & Pressure', at: lastAlarm });
  }
  if (run?.recording.fault) items.push({ id: 'recording-fault', level: 'error', title: 'Recording failed', detail: run.recording.fault, to: '/protocols', label: 'Run Control' });
  if (!history?.latest.p_up_bar || history.latest.p_up_bar.quality !== 'ok') {
    items.push({ id: 'pressure', level: 'warning', title: 'Reactor pressure unavailable', detail: 'Pressure-dependent results are unavailable', to: '/status', label: 'System Status' });
  }
  if (!saved && !offline) {
    const when = (ch: string) => {
      const t = history?.last_valid[ch]?.collected_unix_s ?? history?.latest[ch]?.collected_unix_s ?? null;
      if (!t) return 'no valid reading yet';
      const now = history?.now ?? null;
      return now !== null && now - t >= 12 * 3600 ? new Date(t * 1000).toLocaleString() : clock(t);
    };
    // One item for every instrument the controller does not hold (its channels are stale by definition) ...
    const down = SOURCES.filter(([k]) => instruments && !instruments[k]?.connected);
    if (down.length) {
      items.push({ id: 'disconnected', level: 'warning', title: `${down.map(([, n]) => n).join(', ')} not connected`,
        detail: `Last reading ${when(CHANNEL_OF[down[0][0]])}`, to: '/status', label: 'System Status' });
    }
    // ... and a stale item only for a channel whose instrument is connected.
    const stale = [['temperature', 'te_control_temp_c', 'Cold-block temperature', '/thermal', 'Thermal & Pressure'],
      ['pump', 'pump_rate_h2o_ul_min', 'Harvard water rate', '/hydrodynamics', 'Hydrodynamics'],
      ['flow', 'bronkhorst_water_mass_flow', 'Bronkhorst mass flow', '/hydrodynamics', 'Hydrodynamics']] as const;
    for (const [k, ch, name, to, label] of stale) {
      if (down.some(([d]) => d === k)) continue;
      if (history?.latest[ch]?.quality === 'stale') {
        items.push({ id: `stale-${ch}`, level: 'warning', title: `${name} is stale`, detail: `Last valid ${when(ch)}`, to, label,
          at: history.last_valid[ch]?.collected_unix_s ?? null });
      }
    }
  }
  const order = { error: 0, warning: 1, info: 2 };
  return items.sort((a, b) => order[a.level] - order[b.level]);
}

/** "TE · Harvard · Bronkhorst" for the instruments the controller holds. */
export const sourceNames = (instruments: Instruments | null) => SOURCES.filter(([k]) => instruments?.[k]?.connected).map(([, n]) => n);

export const hms = (s: number | null | undefined) => {
  if (s === null || s === undefined || !Number.isFinite(s)) return '—';
  const t = Math.max(0, Math.floor(s));
  return [Math.floor(t / 3600), Math.floor(t / 60) % 60, t % 60].map((n) => String(n).padStart(2, '0')).join(':');
};

const KIND_TEXT: Record<string, string> = {
  created: 'Run created', checklist: 'Checklist confirmed', started: 'Recording started', paused: 'Run paused', resumed: 'Run resumed',
  finished: 'Run finished', interrupted: 'Run interrupted', step_confirmed: 'Protocol step confirmed', step_skipped: 'Protocol step skipped',
  step_changed: 'Protocol step changed', note: 'Note', alarm: 'TE alarm reported', alarm_cleared: 'TE alarm cleared',
};

/** A persisted run event as one line: time since the run started, what happened, and its detail. */
export function eventLine(e: RunEvent, run: LabRun): { t: string; text: string; detail: string } {
  const started = run.started_utc ? Date.parse(run.started_utc) : NaN;
  const at = Date.parse(e.ts_utc);
  const t = Number.isFinite(started) && at >= started ? hms((at - started) / 1000) : new Date(at).toLocaleTimeString();
  const d = e.detail ?? {};
  const step = e.step_index !== null && run.protocol ? run.protocol.steps[e.step_index]?.title : null;
  const detail = e.kind === 'alarm' ? String(d.alarms ?? `${d.count} alarm${d.count === 1 ? '' : 's'}`)
    : e.kind === 'started' ? `${run.source.label} source`
      : e.kind === 'note' ? String(d.text ?? d.note ?? '')
        : e.kind.startsWith('step') ? String(step ?? d.title ?? '')
          : e.kind === 'interrupted' ? String(d.reason ?? '') : '';
  return { t, text: KIND_TEXT[e.kind] ?? e.kind.replace(/_/g, ' '), detail };
}
