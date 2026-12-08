import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import { screen, renderHook, waitFor, act } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { ModeBanner, type SourceStrip } from '../components/ModeBanner';
import { InstrumentSetup } from '../pages/InstrumentSetup';
import { useSourceData, type SourceData } from '../hooks/useSourceData';
import { renderWithMantine } from './helpers';
import type { TelemetryFrame } from '../types';
import type { ActiveConfig, NormalizedSample } from '../types/setup';

const strip = (o: Partial<SourceStrip> = {}): SourceStrip =>
  ({ status: 'no-source', mode: null, revision: null, filename: null, sampleCount: 0, ...o });

describe('status strip', () => {
  it('shows NO SOURCE and the transport independently', () => {
    renderWithMantine(<ModeBanner mode="SIMULATION" connected source={strip()} transport="connected" />);
    expect(screen.getByText('NO SOURCE')).toBeInTheDocument();
    expect(screen.getByTestId('transport-status')).toHaveTextContent('CONNECTED');
  });
  it('a connected socket without arriving samples is "no samples arriving", not receiving', () => {
    renderWithMantine(<ModeBanner mode="SIMULATION" connected transport="connected" source={strip({ status: 'waiting', mode: 'SIMULATION', revision: 2 })} />);
    expect(screen.getByTestId('source-status')).toHaveTextContent('no samples arriving');
  });
  it('a loaded CSV is shown while the stream is disconnected', () => {
    renderWithMantine(<ModeBanner mode="SIMULATION" connected={false} transport="disconnected"
      source={strip({ status: 'loaded', mode: 'CSV_IMPORT', revision: 4, filename: 'run.csv', sampleCount: 9 })} />);
    expect(screen.getByText('IMPORTED DATA')).toBeInTheDocument();
    expect(screen.getByText(/run\.csv/)).toBeInTheDocument();
    expect(screen.getByTestId('transport-status')).toHaveTextContent('DISCONNECTED');
    expect(screen.getByTestId('source-status')).toHaveTextContent('loaded');
  });
});

const cfg = (rev: number, mode: 'SIMULATION' | 'CSV_IMPORT' = 'SIMULATION'): ActiveConfig => ({
  revision: rev, created_utc: '2026-01-01T00:00:00Z', activated_utc: '2026-01-01T00:00:00Z', mode, n_samples: 0,
  config: { mode, source: { filename: null }, pressure_basis: 'absolute', equilibrium_gate: { usable: true, reason: '' },
    channel_mapping: { time: '', rail_temperature: '', upstream_pressure: '' }, source_units: { temperature: 'degC', pressure: 'bar', elapsed: 's' },
    normalized_units: { rail_temperature: 'degC', upstream_pressure: 'bar' }, timestamp_basis: { kind: 'elapsed' }, calibration: {} },
} as unknown as ActiveConfig);
const ns = (rev: number, e: number): NormalizedSample => ({ source_mode: 'SIMULATION', config_revision: rev, seq: e, elapsed_s: e,
  source_timestamp_utc: null, delivered_unix_s: e, rail_temperature_c: 10, upstream_pressure_bar: 50, pressure_basis: 'absolute', kind: 'simulated' }) as NormalizedSample;
const frame = (rev: number, e: number): TelemetryFrame =>
  ({ t_s: e, mode: 'SIMULATION', experiment_id: null, recording: false, values: {}, source_mode: 'SIMULATION', config_revision: rev, normalized: ns(rev, e) }) as unknown as TelemetryFrame;

function mockFetch(active: ActiveConfig | null, samples: NormalizedSample[] = []) {
  vi.stubGlobal('fetch', vi.fn(async (url: string) => {
    const body = String(url).includes('/api/setup/active') ? { active }
      : { samples, complete: active?.mode === 'CSV_IMPORT', revision: active?.revision ?? null };
    return { status: 200, json: async () => body } as Response;
  }));
}

describe('useSourceData', () => {
  beforeEach(() => { vi.useRealTimers(); });
  afterEach(() => { vi.unstubAllGlobals(); });

  it('is NO SOURCE until a configuration is active', async () => {
    mockFetch(null);
    const { result } = renderHook(() => useSourceData([], 'connected'));
    await waitFor(() => expect(result.current.status).toBe('no-source'));
  });
  it('discards samples from a revision that is not the active one and accepts the active one', async () => {
    mockFetch(cfg(3));
    const { result, rerender } = renderHook(({ f }) => useSourceData(f, 'connected'), { initialProps: { f: [] as TelemetryFrame[] } });
    await waitFor(() => expect(result.current.revision).toBe(3));
    rerender({ f: [frame(2, 1)] });        // late sample from the old revision
    expect(result.current.samples).toHaveLength(0);
    rerender({ f: [frame(3, 2)] });
    await waitFor(() => expect(result.current.samples).toHaveLength(1));
    expect(result.current.status).toBe('receiving');
    expect(result.current.latest?.config_revision).toBe(3);
  });
  it('shows a loaded CSV without any stream', async () => {
    mockFetch(cfg(5, 'CSV_IMPORT'), [{ ...ns(5, 0), source_mode: 'CSV_IMPORT' } as NormalizedSample]);
    const { result } = renderHook(() => useSourceData([], 'disconnected'));
    await waitFor(() => expect(result.current.status).toBe('loaded'));
    expect(result.current.complete).toBe(true);
    await act(async () => {});
  });
});

const src = (over: Partial<SourceData> = {}): SourceData => ({
  initialized: true, status: 'no-source', mode: null, revision: null, filename: null, active: null,
  samples: [], latest: null, complete: false, error: null, lastArrivalMs: null, reload: async () => {}, ...over,
});
const page = (s: SourceData, transport: 'connected' | 'disconnected' = 'connected') =>
  renderWithMantine(<MemoryRouter><InstrumentSetup mode="SIMULATION" source={s} transport={transport} /></MemoryRouter>);

describe('Instrument Setup page states', () => {
  afterEach(() => vi.unstubAllGlobals());
  it('empty: no source chosen, nothing saved, trajectory link disabled', () => {
    page(src());
    expect(screen.getByRole('heading', { name: 'Instrument Setup' })).toBeInTheDocument();
    expect(screen.getByTestId('empty-source')).toBeInTheDocument();
    expect(screen.getByTestId('no-test')).toBeInTheDocument();
    expect(screen.getByTestId('no-active')).toBeInTheDocument();
    expect(screen.getByTestId('save-indicator')).toHaveTextContent('No configuration saved');
    expect(screen.getByRole('button', { name: 'Save configuration' })).toBeDisabled();
    expect(screen.getByRole('button', { name: /Open P-T Trajectory/ })).toBeDisabled();
  });
  it('saved: shows the active revision and enables the trajectory link', () => {
    page(src({ status: 'receiving', mode: 'SIMULATION', revision: 7, active: cfg(7) }));
    expect(screen.getByTestId('save-indicator')).toHaveTextContent('Saved · revision 7');
    expect(screen.getByTestId('active-revision')).toHaveTextContent('Revision 7');
    expect(screen.getByRole('link', { name: /Open P-T Trajectory/ })).toHaveAttribute('href', '/pt-trajectory');
  });
  it('disconnected: explains that simulated samples pause', () => {
    page(src({ status: 'stalled', mode: 'SIMULATION', revision: 7, active: cfg(7) }), 'disconnected');
    expect(screen.getByText('Live stream disconnected')).toBeInTheDocument();
  });
  it('error: reports that the active source could not be loaded', () => {
    page(src({ status: 'error', error: 'boom' }));
    expect(screen.getByText('Could not load the active source')).toBeInTheDocument();
  });
});

import { framesForActiveSource } from '../utils/activeFrames';
describe('legacy pages follow the active source', () => {
  const base = { initialized: true, status: 'loaded', filename: 'run.csv', complete: true, error: null, lastArrivalMs: null, reload: async () => {} } as unknown as SourceData;
  it('shows nothing from the old stream when there is no source', () => {
    expect(framesForActiveSource([frame(1, 1)], { ...base, active: null, mode: null, revision: null, samples: [], latest: null })).toEqual([]);
  });
  it('keeps LIVE instrument frames when there is no source to select', () => {
    const live = { ...frame(1, 1), mode: 'LIVE' } as ReturnType<typeof frame>;
    expect(framesForActiveSource([live, frame(2, 1)], { ...base, active: null, mode: null, revision: null, samples: [], latest: null })).toEqual([live]);
  });
  it('turns a loaded CSV into frames with only rail T and upstream P', () => {
    const csv = { ...ns(5, 3), source_mode: 'CSV_IMPORT' } as NormalizedSample;
    const out = framesForActiveSource([frame(2, 1)], { ...base, active: cfg(5, 'CSV_IMPORT'), mode: 'CSV_IMPORT', revision: 5, samples: [csv], latest: csv });
    expect(out).toHaveLength(1);
    expect(Object.keys(out[0].values).sort()).toEqual(['p_up_bar', 't_rail_c']);
    expect(out[0].values.t_rail_c.value).toBe(10);
  });
  it('drops simulated frames from other revisions', () => {
    const out = framesForActiveSource([frame(2, 1), frame(3, 2)], { ...base, active: cfg(3), mode: 'SIMULATION', revision: 3, samples: [], latest: null });
    expect(out.map((f) => f.config_revision)).toEqual([3]);
  });
});
