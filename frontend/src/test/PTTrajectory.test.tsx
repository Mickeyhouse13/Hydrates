import { describe, it, expect } from 'vitest';
import { screen, fireEvent } from '@testing-library/react';
import { PTTrajectory } from '../pages/PTTrajectory';
import { renderWithMantine } from './helpers';
import type { TelemetryFrame, Sample } from '../types';

const s = (channel: string, value: number): Sample =>
  ({ t_s: 1, channel, value, kind: 'simulated', quality: 'ok', source: 'test' });
const frame: TelemetryFrame = {
  t_s: 1, mode: 'SIMULATION', experiment_id: null, recording: false,
  values: { t_rail_c: s('t_rail_c', 5), p_up_bar: s('p_up_bar', 80), t_eq_c: s('t_eq_c', 9) },
};

describe('PTTrajectory', () => {
  it('shows the monitoring-only warning and live read-outs', () => {
    renderWithMantine(<PTTrajectory frames={[frame]} mode="SIMULATION" />);
    expect(screen.getByText(/does not control any hardware/i)).toBeInTheDocument();
    expect(screen.getByText('5.00')).toBeInTheDocument();
    expect(screen.getByText('80.00')).toBeInTheDocument();
    expect(screen.getByText('hydrate-stable')).toBeInTheDocument(); // 80 bar at 5 °C is above Peq
    expect(screen.getByRole('img', { name: 'P-T phase diagram' })).toBeInTheDocument();
  });
  it('loads the 7-step paper plan and switches to the capillary demo', () => {
    renderWithMantine(<PTTrajectory frames={[frame]} mode="SIMULATION" />);
    expect(screen.getByLabelText('Step 1 name')).toHaveValue('I1 · 1st water injection');
    fireEvent.click(screen.getByText('Capillary demo'));
    expect(screen.getByLabelText('Step 1 name')).toHaveValue('Pressurize');
  });
  it('does not crash without telemetry', () => {
    renderWithMantine(<PTTrajectory frames={[]} mode="SIMULATION" />);
    expect(screen.getAllByText('—').length).toBeGreaterThan(0);
  });
});
