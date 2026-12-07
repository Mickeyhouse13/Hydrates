import { NativeSelect } from '@mantine/core';
import type { PortalRow } from '../../types/portal';

export function RunPicker({ rows, value, onChange }: { rows: PortalRow[] | null; value: string | null; onChange: (key: string | null) => void }) {
  return (
    <NativeSelect label="Run" data-testid="evidence-run-select" value={value ?? ''} onChange={(e) => onChange(e.currentTarget.value || null)}
      data={[{ value: '', label: rows ? 'Choose a saved run…' : 'Loading runs…' }, ...(rows ?? []).map((r) => ({ value: r.key, label: `${r.title || '(untitled)'} — ${r.run_id ?? 'legacy record'}` }))]} />
  );
}
