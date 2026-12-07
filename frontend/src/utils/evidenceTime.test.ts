import { describe, expect, it } from 'vitest';
import { buildTimeBody, EMPTY_TIME } from './evidenceTime';

describe('buildTimeBody', () => {
  it('leaves everything empty when nothing was typed', () => {
    expect(buildTimeBody(EMPTY_TIME, 'elapsed')).toEqual({ ok: true, acquired_utc: undefined });
  });
  it('sends alignment only when asked, as the operator typed it', () => {
    expect(buildTimeBody({ ...EMPTY_TIME, align: true, offset: '12.5' }, 'elapsed')).toEqual({ ok: true, acquired_utc: undefined, alignment: { offset_s: 12.5 } });
  });
  it('needs an acquisition time to align an absolute-time run', () => {
    const r = buildTimeBody({ ...EMPTY_TIME, align: true, offset: '0' }, 'source_timestamp');
    expect(r.ok).toBe(false);
  });
  it('rejects a non-numeric offset', () => {
    expect(buildTimeBody({ ...EMPTY_TIME, align: true, offset: 'abc' }, 'elapsed').ok).toBe(false);
  });
});
