import { describe, it, expect, vi, afterEach, beforeEach } from 'vitest';
import type { PortalTelemetry } from '../types/portal';
import { screen, waitFor, fireEvent } from '@testing-library/react';
import { MemoryRouter, Route, Routes, useLocation } from 'react-router-dom';
import { Experiments } from '../pages/Experiments';
import { describe as describeItem, parseSpectrum, xOf } from '../components/portal/logic';
import { renderWithMantine } from './helpers';
import type { PortalRecord, PortalRow } from '../types/portal';

const row = (over: Partial<PortalRow> = {}): PortalRow => ({
  key: 'run12345', run_id: 'run12345', experiment_id: 'exp99999', title: 'Sim run', date_utc: '2026-01-01T00:00:00+00:00',
  protocol: { id: 'B', name: 'Continuous flow' }, source_mode: 'SIMULATION', source_revision: 3, source_label: 'Simulation', status: 'ended',
  legacy: false, evidence: { images: 1, raman: 0 }, needs_review: false, ...over,
});
const rec = (over: Partial<PortalRecord> = {}): PortalRecord => ({
  key: 'run12345', run_id: 'run12345', experiment_id: 'exp99999', title: 'Sim run', legacy: false,
  header: { source_mode: 'SIMULATION', source_label: 'Simulation', bound_revision: 3, run_status: 'ended', experiment_status: 'stopped', status: 'ended' },
  review: { needs_review: false, open_flags: 0, notes: 0 },
  summary: {
    protocol: { id: 'B', name: 'Continuous flow', version: '1.0', summary: '', historical_reference: false, params: { pressure_bar: 50 }, steps: [] },
    setup: { revision: 3, mode: 'SIMULATION', filename: null, pressure_basis: 'unknown', timestamp_basis: null, channel_mapping: null, n_samples: null,
      config_hash: 'abcdef0123456789', active_revision: 5, differs_from_current_setup: true },
    calibration: {}, meta: { gas: 'CH4', liquid: 'water', capillary: null, operator: null },
    timing: { created_utc: '2026-01-01T00:00:00+00:00', started_utc: '2026-01-01T00:01:00+00:00', ended_utc: null, paused_total_s: 0, elapsed_s: 30 },
    experiment: null, review_summary: null,
  },
  evidence_counts: { images: 0, raman: 0 }, annotations: [], missing: [], scope: { hardware_commands: false, note: '' }, ...over,
});

function Where() { const l = useLocation(); return <div data-testid="where">{l.pathname + l.search}</div>; }
const mount = (url: string) => renderWithMantine(
  <MemoryRouter initialEntries={[url]}>
    <Where />
    <Routes><Route path="/experiments" element={<Experiments />} /><Route path="/experiments/:key" element={<Experiments />} /></Routes>
  </MemoryRouter>);

function stubFetch(rows: PortalRow[], record: PortalRecord | null, calls: string[] = []) {
  vi.stubGlobal('fetch', vi.fn(async (url: string, init?: RequestInit) => {
    calls.push(`${init?.method ?? 'GET'} ${url}`);
    const u = String(url);
    const json = (body: unknown, status = 200) => ({ ok: status < 400, status, json: async () => body }) as Response;
    if (u.includes('/api/portal/runs?') || u.endsWith('/api/portal/runs')) return json({ runs: rows, total: rows.length });
    if (/\/api\/portal\/runs\/[^/?]+$/.test(u)) return record ? json({ record }) : json({ error: 'No run or experiment record', code: 'record_not_found' }, 404);
    if (u.includes('/timeline')) return json({ timeline: [] });
    return json({});
  }));
}

vi.mock('../components/portal/PortalChart', () => ({ PortalChart: ({ telemetry }: { telemetry: { samples: unknown[] } }) => <div data-testid="chart-points">{telemetry.samples.length}</div> }));

const smp = (i: number) => ({ t_s: i, t_run_s: i, source_timestamp_utc: null, rail_temperature_c: 5, upstream_pressure_bar: 50, kind: 'simulated' });
const tele = (offset: number, count: number, total: number): PortalTelemetry => ({
  run_id: 'run12345', experiment_id: 'exp99999', available: true, reason: null, source_mode: 'SIMULATION', label: 'Simulation', bound_revision: 3,
  pressure_basis: 'absolute', time_basis: { kind: 'elapsed', label: 'Elapsed' }, units: { rail_temperature: '°C', upstream_pressure: 'bar' },
  samples: Array.from({ length: count }, (_, i) => smp(offset + i)), n_samples: total, offset,
  chart: Array.from({ length: 40 }, (_, i) => smp(i)), downsampled: true, chart_points: 40,
});

describe('Experimental Portal', () => {
  afterEach(() => vi.unstubAllGlobals());
  beforeEach(() => vi.stubGlobal('fetch', vi.fn()));

  it('draws the reduced chart series, pages the table, and loads more rows on request', async () => {
    const calls: string[] = [];
    vi.stubGlobal('fetch', vi.fn(async (url: string, init?: RequestInit) => {
      calls.push(`${init?.method ?? 'GET'} ${url}`);
      const u = String(url);
      const json = (body: unknown) => ({ ok: true, status: 200, json: async () => body }) as Response;
      if (u.includes('/telemetry')) { const off = Number(/offset=(\d+)/.exec(u)?.[1] ?? 0); return json(off === 0 ? tele(0, 500, 1200) : tele(off, 500, 1200)); }
      if (u.includes('/api/portal/runs?') || u.endsWith('/api/portal/runs')) return json({ runs: [row()], total: 1 });
      if (/\/api\/portal\/runs\/[^/?]+$/.test(u)) return json({ record: rec() });
      return json({ timeline: [] });
    }));
    mount('/experiments/run12345?tab=telemetry');
    expect(await screen.findByTestId('chart-points')).toHaveTextContent('40');
    expect(screen.getByTestId('telemetry-count')).toHaveTextContent(/1200 samples.*reduced to 40 points.*every sample/);
    expect(screen.getByTestId('telemetry-rows-shown')).toHaveTextContent('Showing 500 of 1200');
    fireEvent.click(screen.getByTestId('telemetry-load-more'));
    await waitFor(() => expect(screen.getByTestId('telemetry-rows-shown')).toHaveTextContent('Showing 1000 of 1200'));
    expect(calls.some((c) => c.includes('offset=500'))).toBe(true);
    expect(calls.filter((c) => !c.startsWith('GET'))).toEqual([]);              // only reads: no instrument or write calls
  });

  it('lists runs with run id, source, revision, status and evidence; no hardware control in the row', async () => {
    stubFetch([row()], null);
    mount('/experiments');
    const r = await screen.findByTestId('experiment-row-exp99999');
    expect(r).toHaveTextContent(/Run run12345/);
    expect(r).toHaveTextContent(/Simulation · rev 3/);
    expect(r).toHaveTextContent(/Protocol B — Continuous flow/);
    expect(r).toHaveTextContent(/1 images/);
    expect(screen.queryByTitle('Start recording')).toBeNull();                       // an ended run offers no recording control
  });

  it('?highlight=<experiment id> opens that record\'s detail view at its canonical run address', async () => {
    stubFetch([row()], rec());
    mount('/experiments?highlight=exp99999');
    await waitFor(() => expect(screen.getByTestId('where')).toHaveTextContent('/experiments/run12345'));
    expect(await screen.findByTestId('portal-run-id')).toHaveTextContent(/run run12345/i);
    expect(screen.getByTestId('portal-revision')).toHaveTextContent(/setup revision 3/i);
  });

  it('an unknown highlight says so instead of silently showing the list', async () => {
    stubFetch([row()], null);
    mount('/experiments?highlight=nope');
    expect(await screen.findByTestId('highlight-missing')).toBeInTheDocument();
  });

  it('shows the bound revision, unknown pressure basis and the "differs from current setup" note on the summary', async () => {
    stubFetch([row()], rec());
    mount('/experiments/run12345');
    expect(await screen.findByTestId('summary-revision')).toHaveTextContent('Revision 3');
    expect(screen.getByTestId('summary-pressure-basis')).toHaveTextContent('unknown');
    expect(screen.getByTestId('differs-from-current')).toHaveTextContent(/revision 5 active.*revision 3/s);
    expect(screen.getByTestId('summary-calibration-empty')).toBeInTheDocument();    // empty state for missing historical metadata
    expect(screen.getByTestId('download-package')).toHaveAttribute('href', '/api/portal/runs/run12345/package');
  });

  it('a legacy record has no run id and explains what was never saved', async () => {
    const legacy = rec({ run_id: null, key: 'exp99999', legacy: true, title: 'Old', header: { source_mode: 'LIVE', source_label: 'Legacy record (LIVE)', bound_revision: null, run_status: null, experiment_status: 'stopped', status: 'stopped' },
      summary: { ...rec().summary, protocol: null, setup: null }, missing: [{ item: 'run_context', reason: 'Legacy record' }] });
    stubFetch([row({ key: 'exp99999', run_id: null, legacy: true, source_mode: 'LEGACY' })], legacy);
    mount('/experiments/exp99999');
    expect(await screen.findByTestId('portal-run-id')).toHaveTextContent(/no run id/i);
    expect(screen.getByTestId('legacy-note')).toBeInTheDocument();
    expect(screen.getByTestId('summary-protocol-empty')).toBeInTheDocument();
    expect(screen.getByTestId('summary-setup-empty')).toBeInTheDocument();
  });

  it('a missing record is a clear error, not a blank page', async () => {
    stubFetch([], null);
    mount('/experiments/ghost');
    expect(await screen.findByTestId('detail-error')).toHaveTextContent(/Record not found/);
  });

  it('flags show as "Needs review" and adding a note posts only to the portal annotations endpoint', async () => {
    const calls: string[] = [];
    const flagged = rec({ review: { needs_review: true, open_flags: 1, notes: 0 }, annotations: [{ id: 1, kind: 'flag', text: 'No Raman', flag_type: 'missing_evidence', created_utc: '2026-01-02T00:00:00+00:00', resolved_utc: null, open: true }] });
    stubFetch([row({ needs_review: true })], flagged, calls);
    mount('/experiments/run12345?tab=log');
    expect(await screen.findByTestId('portal-needs-review')).toBeInTheDocument();
    expect(screen.getByTestId('portal-status')).toHaveTextContent(/ended/i);       // the flag does not change the lifecycle status
    fireEvent.change(screen.getByTestId('portal-note-input'), { target: { value: 'checked' } });
    fireEvent.click(screen.getByTestId('portal-add-note'));
    await waitFor(() => expect(calls.some((c) => c.startsWith('POST') && c.includes('/api/portal/runs/run12345/notes'))).toBe(true));
    const posts = calls.filter((c) => c.startsWith('POST'));
    expect(posts.every((c) => c.includes('/api/portal/'))).toBe(true);
  });
});

describe('portal helpers', () => {
  it('describes timeline items for run, review and deviation entries', () => {
    expect(describeItem({ ts_utc: 't', source: 'run', kind: 'step_confirmed', step_index: 1, detail: { title: 'Pressurize', notes: 'ok' } }).label).toBe('Step 2 confirmed');
    expect(describeItem({ ts_utc: 't', source: 'review', kind: 'review_flag', step_index: null, detail: { text: 'gap' } }).text).toBe('gap');
    expect(describeItem({ ts_utc: 't', source: 'run', kind: 'deviation', step_index: 0, detail: { title: 'A', deviation: 'late' } }).text).toBe('A: late');
  });
  it('parses a spectrum csv and ignores bad rows', () => {
    expect(parseSpectrum('wavenumber_cm1,intensity\n1,2\nx,y\n3,4\n')).toEqual([{ x: 1, y: 2 }, { x: 3, y: 4 }]);
  });
  it('uses original source timestamps for imported data and run-relative seconds for simulation', () => {
    const s = { t_s: 5, t_run_s: 2, source_timestamp_utc: '2026-03-02T10:00:00Z', rail_temperature_c: 1, upstream_pressure_bar: 2, kind: null };
    expect(xOf(s, 'source_timestamp')).toBe(Date.parse('2026-03-02T10:00:00Z') / 1000);
    expect(xOf(s, 'elapsed')).toBe(2);
    expect(xOf({ ...s, t_run_s: null }, 'elapsed')).toBe(5);
    expect(xOf({ ...s, source_timestamp_utc: null }, 'source_timestamp')).toBeNull();
  });
});
