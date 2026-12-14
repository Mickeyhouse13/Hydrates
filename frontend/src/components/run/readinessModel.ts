/** Channel-by-channel readiness before a Lab Controller run records: is the instrument connected, is the channel giving valid
 * readings now, and is it ready to record. Which channels matter depends on the protocol template. */
import { readout, type Instruments, type LabHistory } from '../lab/data';

export type Need = 'required' | 'used' | 'not_used';
export interface ChannelDef { channel: string | null; label: string; instrument: keyof Instruments | null; needs: Record<string, Need>; why: Record<string, string> }

/** From the template steps (src/mh100/protocols/definitions.py): every protocol sets cold-block temperature targets;
 * B is continuous flow (water pump and its measured flow), D correlates growth velocity with flow, A primes with the pump.
 * Every protocol has pressure targets, but no verified reactor-pressure channel exists yet (channel null). */
export const CHANNELS: ChannelDef[] = [
  { channel: 'te_control_temp_c', label: 'Cold-block temperature', instrument: 'temperature',
    needs: { A: 'required', B: 'required', C: 'required', D: 'required', E: 'required' }, why: { _: 'every step has a temperature target' } },
  { channel: 'te_setpoint_c', label: 'Controller setpoint', instrument: 'temperature',
    needs: { A: 'required', B: 'required', C: 'required', D: 'required', E: 'required' }, why: { _: 'shows the target the controller is holding' } },
  { channel: 'pump_rate_h2o_ul_min', label: 'Harvard water rate', instrument: 'pump',
    needs: { A: 'used', B: 'required', C: 'not_used', D: 'used', E: 'not_used' },
    why: { A: 'step 1 primes with DI water', B: 'continuous H₂O flow (step 2 onwards)', D: 'growth velocity is correlated with flow' } },
  { channel: 'bronkhorst_water_mass_flow', label: 'Bronkhorst mass flow', instrument: 'flow',
    needs: { A: 'not_used', B: 'required', C: 'not_used', D: 'used', E: 'not_used' },
    why: { B: 'measured flow checks the regime and plugging (steps 2 and 5)', D: 'growth velocity is correlated with flow' } },
  { channel: null, label: 'Reactor pressure', instrument: null,
    needs: { A: 'used', B: 'used', C: 'used', D: 'used', E: 'used' },
    why: { E: 'stabilization, cooling and hold cannot be confirmed without it; only an unpressurized bench test runs on temperature alone', _: 'pressure targets are set outside the microsystem; no verified DAQ channel is connected' } },
];

export type Row = {
  def: ChannelDef; need: Need; why: string;
  connected: boolean | null; simulated: boolean; valid: boolean; ready: boolean;
  /** missing and it matters for this protocol */
  blocking: boolean; note: string | null;
};

/** sourceMode: the active saved source a new run binds to. Only a Lab Controller source records these channels, so a valid
 * reading is ready to record only then. */
export function readiness(templateId: string, history: LabHistory | null, instruments: Instruments | null, sourceMode: string | null) {
  const records = sourceMode === 'LAB_CONTROLLER';
  const rows: Row[] = CHANNELS.map((def) => {
    const need = def.needs[templateId] ?? 'used';
    const why = def.why[templateId] ?? def.why._ ?? '';
    if (!def.channel || !def.instrument) {
      return { def, need, why, connected: null, simulated: false, valid: false, ready: false, blocking: false, note: 'No source for this channel' };
    }
    const inst = instruments?.[def.instrument];
    const connected = !!inst?.connected;
    const r = readout(history, def.channel);
    const valid = connected && r.state === 'ok';
    const note = !connected ? 'Instrument not connected' : r.state === 'stale' ? r.note ?? 'Reading is stale' : r.state !== 'ok' ? 'No valid reading'
      : !records ? 'Active saved source is not Lab Controller, so it would not be recorded' : null;
    const ready = valid && records;
    return { def, need, why, connected, simulated: !!inst?.simulated, valid, ready, blocking: need === 'required' && !ready, note };
  });
  const required = rows.filter((r) => r.need === 'required');
  return {
    rows,
    ready: required.every((r) => r.ready),
    missingRequired: required.filter((r) => !r.ready).map((r) => r.def.label),
    missingUsed: rows.filter((r) => r.need === 'used' && !r.ready).map((r) => r.def.label),
    simulated: rows.some((r) => r.ready && r.simulated && r.need !== 'not_used'),
  };
}
