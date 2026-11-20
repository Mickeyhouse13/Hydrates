import { MantineProvider } from '@mantine/core';
import { render, screen } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { SystemStatus } from '../pages/SystemStatus';
import { get } from '../utils/api';

vi.mock('../utils/api', () => ({ get: vi.fn() }));

afterEach(() => {
  vi.clearAllMocks();
});

describe('SystemStatus custom-stage interface card', () => {
  it('shows open interfaces without implying fabrication or pressure approval', async () => {
    vi.mocked(get)
      .mockResolvedValueOnce({
        mode: 'SIMULATION',
        version: 'test',
        channels: 1,
        uptime_s: 1,
        running: true,
        experiment_id: null,
        recording: false,
        ring_size: 1,
        ws_clients: 0,
        instruments: [],
      })
      .mockResolvedValueOnce({
        mode: 'SIMULATION',
        release_state: 'PLANNING_ONLY',
        required_interface_count: 10,
        missing_required_interfaces: ['M-010_horiba_stage_envelope', 'O-010_selected_objective_envelope'],
        inadmissible_evidence_interfaces: [],
        final_interface_ready: false,
        fabrication_ready: false,
        pressure_or_methane_authorized: false,
        warning: 'Interface completeness is not fabrication readiness or institutional authorization.',
      });

    render(
      <MantineProvider>
        <SystemStatus />
      </MantineProvider>,
    );

    expect(await screen.findByText('PLANNING ONLY')).toBeInTheDocument();
    expect(screen.getByText('Verified final interfaces: 8 / 10')).toBeInTheDocument();
    expect(screen.getByText('M-010_horiba_stage_envelope')).toBeInTheDocument();
    expect(screen.getByText('Fabrication ready: no · Pressure or methane authorized: no')).toBeInTheDocument();
  });
});
