/** The dashboard inside the Lab Controller window: the desktop sidebar replaces the web one. */
import { post } from './api';

const KEY = 'mh100.embedded';

function detect(): boolean {
  try {
    if (new URLSearchParams(window.location.search).get('embedded') === '1') sessionStorage.setItem(KEY, '1');
    return sessionStorage.getItem(KEY) === '1';
  } catch { return false; }
}

export const embedded = detect();

export type ControlPage = 'master' | 'temperature' | 'pump' | 'flow' | 'purge' | 'interlock';

/** Ask the desktop window to open one of its control pages. Navigation only. */
export const openControl = (page: ControlPage) => { void post('/api/lab/ui', { page }).catch(() => {}); };
export const reportRoute = (path: string) => { void post('/api/lab/ui', { page: 'route', path }).catch(() => {}); };

/** Pages that share one time selection: moving between them keeps the run and window in the address. */
export const MONITOR_ROUTES = ['/', '/pt-trajectory', '/thermal', '/hydrodynamics'];
