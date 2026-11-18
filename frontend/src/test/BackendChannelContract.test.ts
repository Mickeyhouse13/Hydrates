import { describe, expect, it } from 'vitest';
import { readFileSync } from 'node:fs';
import { CHANNEL_UNITS } from '../constants/channels';

const backend = readFileSync(new URL('../../../backend/mh100_app/channels.py', import.meta.url), 'utf8');
const ids = new Set([...backend.matchAll(/ChannelDef\(id="([^"]+)"/g)].map(m => m[1]));

describe('Cross-language Python/TypeScript telemetry channel contract', () => {
  it('has exact units for all and only canonical backend channels', () => {
    expect([...Object.keys(CHANNEL_UNITS)].sort()).toEqual([...ids].sort());
  });

  it('rejects unknown chart and card IDs across core monitoring pages', () => {
    for (const filename of ['Overview.tsx', 'Hydrodynamics.tsx', 'ThermalPressure.tsx', 'HydrateGrowth.tsx']) {
      const page = readFileSync(new URL('../pages/' + filename, import.meta.url), 'utf8');
      const idsInCharts = [...page.matchAll(/channel:\s*'([^']+)'/g)].map(m => m[1]);
      const idsInCards = [...page.matchAll(/ch:\s*'([^']+)'/g)].map(m => m[1]);
      for (const id of [...idsInCharts, ...idsInCards]) {
        expect(ids.has(id), filename + ' contains unknown channel ' + id).toBe(true);
      }
    }
  });
});
