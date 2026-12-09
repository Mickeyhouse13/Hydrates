import { render, screen, waitFor } from '@testing-library/react';
import { MantineProvider } from '@mantine/core';
import { describe, expect, it, vi } from 'vitest';
import { TeLogPanel } from '../components/TeLogPanel';
import { portalApi } from '../utils/portalApi';
import type { TelemetryFrame } from '../types';

vi.mock('../components/TimeChart', () => ({ TimeChart: ({ series }: { series: { label: string }[] }) => <div data-testid="chart">{series.map((s) => s.label).join('|')}</div> }));

const s = (channel: string, value: number | null, quality = 'ok') => ({ t_s: 1, channel, value, kind: 'measured', quality, source: 'live-te-log:fixture.csv', received_unix_s: 1700000000 });
const frame = (q = 'ok') => ({ t_s: 1, mode: 'LIVE', values: { te_control_temp_c: s('te_control_temp_c', 24.73, q), te_setpoint_c: s('te_setpoint_c', 10, q) } }) as unknown as TelemetryFrame;
const view = (f: TelemetryFrame[], key: string | null = null) => render(<MantineProvider><TeLogPanel frames={f} runKey={key} /></MantineProvider>);

describe('TeLogPanel', () => {
  it('plots two labelled traces with source and last update, and never calls it rail temperature', () => {
    view([frame()]);
    expect(screen.getByTestId('chart').textContent).toBe('Copper cold-block temperature (TE MP-2444)|Temperature setpoint');
    expect(screen.getByTestId('te-log-info').textContent).toContain('live-te-log:fixture.csv');
    expect(screen.getByTestId('te-log-info').textContent).toContain('not the rail temperature');
    expect(screen.getByText('live')).toBeTruthy();
  });
  it('flags stale data', () => {
    view([frame('stale')]);
    expect(screen.getByText('stale')).toBeTruthy();
  });
  it('shows nothing when the run has no TE log channels', () => {
    view([]);
    expect(screen.queryByTestId('te-log-panel')).toBeNull();
  });
  it('reopens a recorded run from its saved rows', async () => {
    vi.spyOn(portalApi, 'temperatureLog').mockResolvedValue({ ok: true, data: { run_id: 'R1', experiment_id: 'e', n_rows: 2, note: '', rows: [
      { t_s: 1, frame_wall_unix_s: 1, receipt_unix_s: 1700000001, source_unix_s: 1700000000, control_temperature_c: 24.7, setpoint_c: 10, quality: 'ok', source: 'live-te-log:fixture.csv' },
      { t_s: 6, frame_wall_unix_s: 6, receipt_unix_s: 1700000006, source_unix_s: 1700000005, control_temperature_c: 24.8, setpoint_c: 10, quality: 'ok', source: 'live-te-log:fixture.csv' }] } });
    view([], 'R1');
    await waitFor(() => expect(screen.getByTestId('te-log-panel').getAttribute('data-source')).toBe('recorded'));
    expect(screen.getByTestId('te-log-panel').getAttribute('data-points')).toBe('2');
  });
  it('shows a recorded gap event after reopening a run', async () => {
    vi.spyOn(portalApi, 'temperatureLog').mockResolvedValue({ ok: true, data: { run_id: 'R2', experiment_id: 'e', n_rows: 0, note: '', rows: [],
      gaps: [{ t_s: 2, receipt_unix_s: 1700000002, note: 'continuity could not be established' }] } });
    view([frame()], 'R2');
    await waitFor(() => expect(screen.getByTestId('te-log-gaps').textContent).toContain('1 gap recorded'));
  });
});
