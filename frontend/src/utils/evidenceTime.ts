import { toIsoInstant } from './evidenceMarks';

export interface TimeFieldsValue { acquired: string; zone: 'utc' | 'local'; align: boolean; offset: string }
export const EMPTY_TIME: TimeFieldsValue = { acquired: '', zone: 'utc', align: false, offset: '' };

/** The acquisition time and the explicit alignment the operator typed. An empty field stays empty: nothing is assumed. */
export function buildTimeBody(v: TimeFieldsValue, basis: 'elapsed' | 'source_timestamp' | 'unknown' | null | undefined):
  { ok: true; acquired_utc?: string; alignment?: { offset_s: number } } | { ok: false; error: string } {
  const acquired_utc = toIsoInstant(v.acquired, v.zone);
  if (v.acquired && !acquired_utc) return { ok: false, error: 'The acquisition time is not a valid date and time.' };
  if (!v.align) return { ok: true, acquired_utc };
  const offset = Number(v.offset);
  if (v.offset.trim() === '' || !Number.isFinite(offset)) return { ok: false, error: 'Give the alignment as a number of seconds.' };
  if (basis === 'source_timestamp' && !acquired_utc) return { ok: false, error: "This run's chart axis is absolute time, so alignment needs the acquisition time." };
  return { ok: true, acquired_utc, alignment: { offset_s: offset } };
}
