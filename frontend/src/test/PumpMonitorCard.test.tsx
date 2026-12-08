import { render, screen } from '@testing-library/react';
import { MantineProvider } from '@mantine/core';
import { describe, expect, it } from 'vitest';
import { PumpMonitorCard } from '../components/PumpMonitorCard';
import type { TelemetryFrame } from '../types';

const s = (channel: string, value: number | null, quality = 'ok') =>
  ({ t_s: 1, channel, value, kind: 'measured', quality, source: 'live-phd-ultra-4400', received_unix_s: 1700000000 }) as never;
const frame = (q = 'ok', rate: number | null = 1.5, code = 2) =>
  ({ t_s: 1, mode: 'LIVE', values: { pump_rate_h2o_ul_min: s('pump_rate_h2o_ul_min', rate, q), pump_volume_ul: s('pump_volume_ul', 4.25, q),
    pump_state_code: s('pump_state_code', code, q) } }) as unknown as TelemetryFrame;
const view = (f: TelemetryFrame | null) => render(<MantineProvider><PumpMonitorCard frame={f} /></MantineProvider>);

describe('PumpMonitorCard', () => {
  it('shows pump-reported rate, volume, state and last update, labelled as pump-reported', () => {
    view(frame());
    expect(screen.getByTestId('pump-rate').textContent).toContain('1.500');
    expect(screen.getByTestId('pump-volume').textContent).toContain('4.250');
    expect(screen.getByTestId('pump-state').textContent).toBe('withdrawing');
    expect(screen.getByText('Harvard pump-reported water rate')).toBeTruthy();
    expect(screen.getByTestId('pump-last-update').textContent).not.toBe('—');
  });
  it('flags stale readings and unavailable readings', () => {
    const { unmount } = view(frame('stale'));
    expect(screen.getByTestId('pump-card').getAttribute('data-stale')).toBe('true');
    unmount();
    view(frame('missing', null));
    expect(screen.getByTestId('pump-card').getAttribute('data-unavailable')).toBe('true');
    expect(screen.getByTestId('pump-rate').textContent).toContain('—');
  });
  it('renders nothing without pump channels', () => {
    view({ t_s: 1, mode: 'SIMULATION', values: {} } as unknown as TelemetryFrame);
    expect(screen.queryByTestId('pump-card')).toBeNull();
  });
});
