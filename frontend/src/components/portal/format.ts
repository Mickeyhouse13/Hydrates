export const fmtTs = (iso: string | null | undefined): string => {
  if (!iso) return '—';
  return iso.replace('T', ' ').replace(/\.\d+/, '').replace(/(\+00:00|Z)$/, ' UTC');
};

export const fmtDuration = (s: number | null | undefined): string => {
  if (s === null || s === undefined || !Number.isFinite(s)) return '—';
  const h = Math.floor(s / 3600), m = Math.floor((s % 3600) / 60), sec = Math.floor(s % 60);
  return `${h ? `${h}:` : ''}${String(m).padStart(h ? 2 : 1, '0')}:${String(sec).padStart(2, '0')}`;
};

export const STATUS_COLOR: Record<string, string> = {
  not_started: 'gray', running: 'green', paused: 'orange', ended: 'blue', interrupted: 'red',
  created: 'blue', recording: 'green', stopped: 'gray', failed: 'red',
};

export const SOURCE_COLOR: Record<string, string> = { SIMULATION: 'grape', CSV_IMPORT: 'teal', LAB_CONTROLLER: 'green', LEGACY: 'gray' };
