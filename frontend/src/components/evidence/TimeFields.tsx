import { Checkbox, Group, NumberInput, SegmentedControl, Stack, Text, TextInput } from '@mantine/core';
import type { TimeFieldsValue } from '../../utils/evidenceTime';

interface Props { value: TimeFieldsValue; onChange: (v: TimeFieldsValue) => void; basis: 'elapsed' | 'source_timestamp' | 'unknown' | null | undefined; testid: string }

/** Acquisition time (when the evidence was taken) is separate from the upload time, which the server records itself. */
export function TimeFields({ value, onChange, basis, testid }: Props) {
  const set = (p: Partial<TimeFieldsValue>) => onChange({ ...value, ...p });
  const canAlign = basis === 'elapsed' || basis === 'source_timestamp';
  return (
    <Stack gap="xs">
      <Group align="flex-end" gap="xs" wrap="wrap">
        <TextInput type="datetime-local" label="Acquisition time (optional)" value={value.acquired} onChange={(e) => set({ acquired: e.currentTarget.value })} data-testid={`${testid}-acquired`} />
        <SegmentedControl size="xs" value={value.zone} onChange={(z) => set({ zone: z as 'utc' | 'local' })} data={[{ value: 'utc', label: 'UTC' }, { value: 'local', label: 'This browser' }]} />
      </Group>
      <Text size="xs" c="dimmed">Left empty it stays empty: the upload time is recorded separately and is never used as the acquisition time.</Text>
      <Checkbox label="Align to this run's chart" checked={value.align} onChange={(e) => set({ align: e.currentTarget.checked })} disabled={!canAlign} data-testid={`${testid}-align`}
        description={!canAlign ? 'This run has no recorded samples to align against.' : basis === 'elapsed' ? 'Aligned evidence links to the matching interval in Thermal & Pressure.' : 'The offset is added to the acquisition time.'} />
      {value.align && canAlign && (
        <NumberInput label={basis === 'elapsed' ? 'Seconds since run start' : 'Offset applied to the acquisition time (s)'} value={value.offset}
          onChange={(v) => set({ offset: v === '' ? '' : String(v) })} decimalScale={3} data-testid={`${testid}-offset`} />
      )}
    </Stack>
  );
}
