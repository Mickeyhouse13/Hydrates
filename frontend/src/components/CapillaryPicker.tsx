/** Choose a registered capillary for a new run, or register one. A run records the registry entry as it is at creation
 *  (coating, pore size, …), so later edits never rewrite old runs. Free text stays possible for an unregistered one. */
import { useEffect, useState } from 'react';
import { Alert, Button, Group, NumberInput, Select, Stack, Text, TextInput } from '@mantine/core';
import { get, postChecked } from '../utils/api';
import type { Capillary, CapillaryList } from '../types/onset';

const coatingText = (c: Capillary) =>
  c.coating === 'none' ? 'bare glass' : c.coating === 'other' ? (c.coating_name || 'other coating') : c.coating;

export function CapillaryPicker({ value, onChange, label, onLabel }:
  { value: string | null; onChange: (id: string | null) => void; label: string; onLabel: (s: string) => void }) {
  const [list, setList] = useState<Capillary[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [adding, setAdding] = useState(false);
  const [draft, setDraft] = useState<{ id: string; coating: string; coating_name: string; coating_batch: string; pore_size_nm: number | ''; inner_diameter_um: number | '' }>(
    { id: '', coating: 'none', coating_name: '', coating_batch: '', pore_size_nm: '', inner_diameter_um: '' });
  const [saving, setSaving] = useState(false);

  const load = () => get<CapillaryList>('/api/capillaries')
    .then((d) => { setList(Array.isArray(d?.capillaries) ? d.capillaries : []); setError(null); })
    .catch((e: Error) => setError(e.message));
  useEffect(() => { void load(); }, []);

  const save = async () => {
    setSaving(true); setError(null);
    try {
      const body: Record<string, unknown> = { id: draft.id.trim(), coating: draft.coating };
      if (draft.coating === 'other') body.coating_name = draft.coating_name.trim();
      if (draft.coating !== 'none' && draft.coating_batch.trim()) body.coating_batch = draft.coating_batch.trim();
      if (draft.pore_size_nm !== '') body.pore_size_nm = draft.pore_size_nm;
      if (draft.inner_diameter_um !== '') body.inner_diameter_um = draft.inner_diameter_um;
      const r = await postChecked<{ capillary: Capillary }>('/api/capillaries', body);
      await load();
      onChange(r.capillary.id);
      setAdding(false);
    } catch (e) { setError((e as Error).message); }
    setSaving(false);
  };

  const chosen = list?.find((c) => c.id === value) ?? null;
  return (
    <Stack gap={4} data-testid="capillary-picker">
      <Group grow align="flex-end">
        <Select label="Registered capillary" placeholder={list?.length ? 'choose, or type an ID below' : 'none registered yet'} clearable searchable
          data={(list ?? []).map((c) => ({ value: c.id, label: `${c.id} — ${coatingText(c)}${c.pore_size_nm ? `, ${c.pore_size_nm} nm pores` : ''}` }))}
          value={value} onChange={(v) => onChange(v)} data-testid="capillary-select" />
        {!value && <TextInput label="…or an unregistered capillary ID" value={label} onChange={(e) => onLabel(e.currentTarget.value)} placeholder="e.g. cap-100um-A" />}
      </Group>
      {chosen && (
        <Text size="xs" c="dimmed" data-testid="capillary-chosen">
          {coatingText(chosen)}{chosen.coating_batch ? ` (batch ${chosen.coating_batch})` : ''}{chosen.inner_diameter_um ? ` · ID ${chosen.inner_diameter_um} µm` : ''}{chosen.pore_size_nm ? ` · pores ${chosen.pore_size_nm} nm` : ''}
          {` · this will be use ${chosen.runs + 1} of this capillary`}{chosen.runs ? ' (earlier runs can leave a memory effect)' : ''}.
        </Text>
      )}
      {!value && !label && <Text size="xs" c="dimmed">An unregistered capillary is recorded with “coating not recorded”, so it cannot join the coated/uncoated comparison.</Text>}
      {!adding
        ? <Button size="compact-xs" variant="subtle" w="fit-content" onClick={() => setAdding(true)} data-testid="capillary-add">Register a capillary</Button>
        : (
          <Stack gap={4} p="xs" style={{ border: '1px solid var(--mantine-color-gray-3)', borderRadius: 4 }} data-testid="capillary-form">
            <Group grow align="flex-end">
              <TextInput size="xs" label="ID" required value={draft.id} onChange={(e) => setDraft({ ...draft, id: e.currentTarget.value })} placeholder="e.g. SBA15-01" />
              <Select size="xs" label="Coating" allowDeselect={false} value={draft.coating} onChange={(v) => v && setDraft({ ...draft, coating: v })}
                data={[{ value: 'none', label: 'none (bare glass)' }, { value: 'SBA-15', label: 'SBA-15' }, { value: 'SBA-16', label: 'SBA-16' }, { value: 'other', label: 'other' }]} />
              {draft.coating === 'other' && <TextInput size="xs" label="Coating name" value={draft.coating_name} onChange={(e) => setDraft({ ...draft, coating_name: e.currentTarget.value })} />}
              {draft.coating !== 'none' && <TextInput size="xs" label="Coating batch" value={draft.coating_batch} placeholder="e.g. B-2026-11" data-testid="capillary-batch"
                onChange={(e) => setDraft({ ...draft, coating_batch: e.currentTarget.value })} />}
            </Group>
            <Group grow>
              <NumberInput size="xs" label="Inner diameter (µm)" value={draft.inner_diameter_um} min={1} max={5000}
                onChange={(v) => setDraft({ ...draft, inner_diameter_um: v === '' ? '' : Number(v) })} />
              <NumberInput size="xs" label="Pore size (nm)" value={draft.pore_size_nm} min={0.5} max={100} decimalScale={2} disabled={draft.coating === 'none'}
                onChange={(v) => setDraft({ ...draft, pore_size_nm: v === '' ? '' : Number(v) })} />
            </Group>
            <Text size="xs" c="dimmed">More details (BET area, contact angle, coating thickness and method) can be added in the capillary registry later.</Text>
            <Group gap="xs">
              <Button size="compact-xs" onClick={save} loading={saving} disabled={!draft.id.trim()} data-testid="capillary-save">Save capillary</Button>
              <Button size="compact-xs" variant="default" onClick={() => setAdding(false)}>Cancel</Button>
            </Group>
          </Stack>
        )}
      {error && <Alert color="red" variant="light" p="xs"><Text size="xs">Capillary registry: {error}</Text></Alert>}
    </Stack>
  );
}
