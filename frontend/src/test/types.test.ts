/** Type-level tests: verify our TS types match backend contract. */
import { describe, it, expect } from 'vitest';
import type { Mode, Kind, Quality, TelemetryFrame, Sample, InstrumentStatus } from '../types';

describe('Type contracts', () => {
  it('Mode has three values', () => {
    const modes: Mode[] = ['SIMULATION', 'REPLAY', 'LIVE'];
    expect(modes).toHaveLength(3);
  });

  it('Kind has four values', () => {
    const kinds: Kind[] = ['measured', 'simulated', 'estimated', 'inferred'];
    expect(kinds).toHaveLength(4);
  });

  it('Quality has four values', () => {
    const qualities: Quality[] = ['ok', 'stale', 'missing', 'unsupported'];
    expect(qualities).toHaveLength(4);
  });

  it('TelemetryFrame carries mode and values', () => {
    const frame: TelemetryFrame = {
      t_s: Date.now() / 1000,
      mode: 'SIMULATION',
      values: {
        T_rail_C: {
          t_s: Date.now() / 1000,
          channel: 'T_rail_C',
          value: 20.0,
          kind: 'simulated',
          quality: 'ok',
          source: 'sim',
        },
      },
      experiment_id: null,
      recording: false,
    };
    expect(frame.mode).toBe('SIMULATION');
    expect(frame.values['T_rail_C'].kind).toBe('simulated');
  });

  it('Sample with null value marks missing', () => {
    const s: Sample = {
      t_s: 0,
      channel: 'test',
      value: null,
      kind: 'measured',
      quality: 'missing',
      source: 'hw',
    };
    expect(s.value).toBeNull();
    expect(s.quality).toBe('missing');
  });

  it('InstrumentStatus reports state', () => {
    const inst: InstrumentStatus = {
      id: 'cam',
      name: 'Camera',
      kind: 'camera',
      state: 'unsupported',
      detail: 'Not connected',
      last_update_s: null,
      stale: false,
    };
    expect(inst.state).toBe('unsupported');
  });
});
