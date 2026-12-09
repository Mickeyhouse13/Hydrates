import { render, screen } from '@testing-library/react';
import { MantineProvider } from '@mantine/core';
import { describe, expect, it } from 'vitest';
import { BronkhorstCard, Co2PumpCard } from '../components/Co2AndFlowCards';
import type { TelemetryFrame } from '../types';

const s = (channel: string, value: number | null, quality = 'ok') => ({ t_s: 1, channel, value, kind: 'measured', quality, source: 'x' });
const live = (values: Record<string, unknown>, mode = 'LIVE') => ({ t_s: 1, mode, values }) as unknown as TelemetryFrame;
const view = (f: TelemetryFrame | null) => render(<MantineProvider><Co2PumpCard frame={f} /><BronkhorstCard frame={f} /></MantineProvider>);

describe('CO2 pump and Bronkhorst cards', () => {
  it('are Unavailable (with the reason) when no verified source publishes readings', () => {
    view(live({ isco_co2_pressure_bar: s('isco_co2_pressure_bar', null, 'missing') }));
    expect(screen.getByTestId('co2-pump-card').getAttribute('data-status')).toBe('unavailable');
    expect(screen.getByTestId('co2-pressure').textContent).toContain('—');
    expect(screen.getByTestId('co2-unavailable').textContent).toContain('no verified read-only ISCO interface');
    expect(screen.getByTestId('bronkhorst-card').getAttribute('data-status')).toBe('unavailable');
  });
  it('keep ISCO pump pressure labelled apart from reactor pressure and the Bronkhorst apart from the Harvard rate', () => {
    view(live({ isco_co2_pressure_bar: s('isco_co2_pressure_bar', 61.2), bronkhorst_water_mass_flow: s('bronkhorst_water_mass_flow', 0.5) }));
    expect(screen.getByText(/not reactor pressure/)).toBeTruthy();
    expect(screen.getByTestId('co2-pressure').textContent).toContain('61.2');
    expect(screen.getByText(/independent measurement/)).toBeTruthy();
    expect(screen.getByTestId('bronkhorst-flow').textContent).toContain('g/h');
    expect(screen.getByText(/separately from the Harvard pump-reported rate/)).toBeTruthy();
  });
  it('flag stale readings and render nothing outside LIVE mode', () => {
    view(live({ isco_co2_pressure_bar: s('isco_co2_pressure_bar', 61.2, 'stale') }));
    expect(screen.getByTestId('co2-pump-card').getAttribute('data-status')).toBe('stale');
  });
  it('render nothing outside LIVE mode', () => {
    view(live({}, 'SIMULATION'));
    expect(screen.queryByTestId('co2-pump-card')).toBeNull();
    expect(screen.queryByTestId('bronkhorst-card')).toBeNull();
  });
});
