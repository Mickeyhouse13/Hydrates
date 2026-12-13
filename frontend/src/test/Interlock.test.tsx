import { describe, expect, it } from 'vitest';
import type { Instruments, LabHistory } from '../components/lab/data';
import { attention, interlockAttention } from '../components/overview/overviewModel';

const ok = (value: number) => ({ value, quality: 'ok', collected_unix_s: 1000 });
const history = (latest: Record<string, unknown>) => ({ now: 1001, run: null, points: [], latest, last_valid: latest }) as unknown as LabHistory;
const inst = (details = {}, connected = true) => ({ interlock: { connected, identity: 'Lab Controller software interlock', details } }) as unknown as Instruments;
const state = (armed: number, tripped: number, alarms: number) =>
  history({ interlock_armed: ok(armed), interlock_tripped: ok(tripped), interlock_alarm_count: ok(alarms) });

describe('Safety interlock on the Overview', () => {
  it('says nothing while it is watching and nothing is wrong, or when the controller has none', () => {
    expect(interlockAttention(state(1, 0, 0), inst(), false, false)).toEqual([]);
    expect(interlockAttention(history({}), null, false, false)).toEqual([]);
  });

  it('puts a trip first, with its cause', () => {
    const items = attention(state(1, 1, 1), inst({ 'First cause': 'Syringe pump stalled' }), false, null, false);
    expect(items[0]).toMatchObject({ id: 'interlock-trip', level: 'error', detail: 'Syringe pump stalled' });
  });

  it('says when a limit is exceeded but nothing will be stopped', () => {
    expect(interlockAttention(state(0, 0, 1), inst(), false, false)[0].title).toBe('1 safety limit exceeded (interlock not armed)');
  });

  it('is an error when the controller runs but the interlock does not', () => {
    expect(interlockAttention(history({}), inst(), false, false)[0].id).toBe('interlock-stale');
    expect(interlockAttention(history({}), inst({}, false), false, false)).toEqual([]);   // the whole controller is closed
  });
});
