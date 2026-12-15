/** Log the reactor pressure by eye from a gauge while a run records. The server keeps the time and works out the absolute pressure;
 *  a wrong reading is withdrawn with a reason, never edited. */
import { useEffect, useRef, useState } from 'react';
import { Alert, Anchor, Badge, Button, Card, Checkbox, Group, NumberInput, Select, SimpleGrid, Stack, Table, Text, TextInput, Title } from '@mantine/core';
import { useAuth } from '../../hooks/auth';
import type { RunContext } from '../../hooks/useRunContext';
import type { LabRun } from '../../types/runControl';
import type { Gauge, GaugeReading } from '../../types/gauge';
import { get, postChecked } from '../../utils/api';
import { runApi, type RunResult } from '../../utils/runControlApi';
import { reminder } from './gaugeModel';

const newId = () => globalThis.crypto?.randomUUID?.() ?? `${Date.now()}-${Math.random()}`;
const num = (v: string | number) => (v === '' ? '' : Number(v));

export function GaugeCard({ ctx, run }: { ctx: RunContext; run: LabRun }) {
  const { canWrite } = useAuth();
  const [gauges, setGauges] = useState<Gauge[] | null>(null);
  const [chosen, setChosen] = useState<string | null>(null);
  const [form, setForm] = useState<'new' | Gauge | null>(null);
  const [value, setValue] = useState<number | ''>('');
  const [baro, setBaro] = useState<number | ''>('');
  const [by, setBy] = useState(() => run.gauge?.readings.at(-1)?.read_by ?? run.meta.operator ?? '');
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [now, setNow] = useState(() => Date.now());
  const key = useRef(newId());
  useEffect(() => { const id = setInterval(() => setNow(Date.now()), 5000); return () => clearInterval(id); }, []);
  const load = () => get<{ gauges: Gauge[] }>('/api/gauges').then((d) => setGauges(d.gauges ?? [])).catch((e: Error) => setErr(e.message));
  useEffect(() => { void load(); }, []);
  if (!run.gauge) return null;

  const rows = run.gauge.readings;
  const last = rows.filter((r) => !r.withdrawn).at(-1);
  const g = gauges?.find((x) => x.id === (chosen ?? last?.gauge.id)) ?? (gauges?.length === 1 ? gauges[0] : null);
  const live = canWrite && (run.status === 'running' || run.status === 'paused');
  const note = reminder(run.gauge, now);
  const send = async (fn: () => Promise<RunResult>) => {
    setBusy(true); setErr(null);
    const r = await fn();
    setBusy(false);
    if (r.ok) ctx.adopt(r.run); else setErr(r.error.error);
    return r.ok;
  };
  const log = async () => {
    if (!g || value === '') return;
    const ok = await send(() => runApi.gaugeReading(run.run_id, { gauge_id: g.id, value, barometric_bar: baro === '' ? null : baro, read_by: by.trim(), request_id: key.current }));
    if (ok) { setValue(''); key.current = newId(); setNow(Date.now()); }
  };
  return (
    <Card withBorder aria-labelledby="h-gauge" data-testid="gauge-card">
      <Group justify="space-between" mb="xs">
        <Title order={4} id="h-gauge">Reactor pressure by eye</Title>
        {note && <Badge color={note.due ? 'orange' : 'gray'} variant={note.due ? 'filled' : 'light'} tt="none" data-testid="gauge-reminder">{note.text}</Badge>}
      </Group>
      <Stack gap="xs">
        {gauges && !gauges.length && form === null && <Text size="sm">No pressure sensor feeds this app. Register your gauge to log what it reads.</Text>}
        {!!gauges?.length && (
          <Select label="Gauge" size="xs" value={g?.id ?? null} onChange={setChosen} placeholder="choose" allowDeselect={false} data-testid="gauge-select"
            data={gauges.map((x) => ({ value: x.id, label: `${x.id}, ${x.location}` }))} />
        )}
        {g && form === null && (
          <>
            {g.reference_only.length > 0 && (
              <Alert color="yellow" variant="light" p="xs" data-testid="gauge-reference-only">
                <Text size="xs">For reference only, these readings will not count as measured pressure: {g.reference_only.join('; ')}.</Text>
              </Alert>
            )}
            <Group align="flex-end" gap="xs">
              <NumberInput label={`Reading (${g.unit})`} size="xs" w={130} value={value} min={0} max={g.range_max} clampBehavior="none" onChange={(v) => setValue(num(v))}
                disabled={!live} data-testid="gauge-value" onKeyDown={(e) => { if (e.key === 'Enter') void log(); }} />
              {(g.unit === 'psig' || g.unit === 'bar g') && (
                <NumberInput label="Barometer (bar)" size="xs" w={130} placeholder="1.013 assumed" value={baro} step={0.001} decimalScale={4} onChange={(v) => setBaro(num(v))} disabled={!live} data-testid="gauge-baro" />
              )}
              <TextInput label="Read by" size="xs" w={130} value={by} onChange={(e) => setBy(e.currentTarget.value)} disabled={!live} data-testid="gauge-by" />
              <Button size="xs" onClick={() => void log()} loading={busy} disabled={!live || value === ''} data-testid="gauge-log">Log gauge reading</Button>
            </Group>
            <Text size="xs" c="dimmed">{live ? 'Log it as you read it: the time saved is when you press the button.' : 'Readings can be logged while the run records.'}</Text>
          </>
        )}
        {form !== null && <GaugeForm gauge={form === 'new' ? null : form} onDone={(id) => { setForm(null); if (id) { setChosen(id); void load(); } }} />}
        {form === null && canWrite && (
          <Group gap="xs">
            <Button size="compact-xs" variant="subtle" onClick={() => setForm('new')} data-testid="gauge-add">Register a gauge</Button>
            {g && <Button size="compact-xs" variant="subtle" onClick={() => setForm(g)} data-testid="gauge-edit">Edit {g.id}</Button>}
          </Group>
        )}
        {err && <Alert color="red" variant="light" p="xs" data-testid="gauge-error"><Text size="xs">{err}</Text></Alert>}
        {rows.length > 0 && <Readings rows={rows} onWithdraw={canWrite ? (id, reason) => send(() => runApi.withdrawGaugeReading(run.run_id, id, reason)) : undefined} />}
      </Stack>
    </Card>
  );
}

function Readings({ rows, onWithdraw }: { rows: GaugeReading[]; onWithdraw?: (id: number, reason: string) => Promise<boolean> }) {
  const [asking, setAsking] = useState<number | null>(null);
  const [reason, setReason] = useState('');
  const [all, setAll] = useState(false);
  const shown = [...rows].reverse().slice(0, all ? undefined : 6);
  return (
    <>
      <Table fz="xs" verticalSpacing={2} aria-label="Gauge readings">
        <Table.Thead><Table.Tr><Table.Th>Time</Table.Th><Table.Th>Read</Table.Th><Table.Th>bar abs</Table.Th><Table.Th>Read by</Table.Th><Table.Th /></Table.Tr></Table.Thead>
        <Table.Tbody>
          {shown.map((r) => (
            <Table.Tr key={r.id} data-testid="gauge-row" c={r.withdrawn ? 'dimmed' : undefined}>
              <Table.Td>{new Date(r.utc).toLocaleTimeString()}</Table.Td>
              <Table.Td td={r.withdrawn ? 'line-through' : undefined}>{r.value} {r.unit}</Table.Td>
              <Table.Td title={r.barometric_assumed ? 'Standard atmosphere (1.013 bar) assumed' : undefined}>{r.withdrawn ? '' : `${r.bar_abs.toFixed(2)} ± ${r.uncertainty_bar.toFixed(2)}`}</Table.Td>
              <Table.Td>{r.read_by ?? 'not given'}</Table.Td>
              <Table.Td>{r.withdrawn ? `withdrawn: ${r.withdrawn}` : onWithdraw && <Anchor size="xs" component="button" onClick={() => { setAsking(r.id); setReason(''); }}>Withdraw</Anchor>}</Table.Td>
            </Table.Tr>
          ))}
        </Table.Tbody>
      </Table>
      {rows.length > 6 && <Anchor size="xs" component="button" onClick={() => setAll(!all)}>{all ? 'Show the last 6' : `Show all ${rows.length}`}</Anchor>}
      {asking !== null && onWithdraw && (
        <Group align="flex-end" gap="xs">
          <TextInput size="xs" label="Why is it wrong?" value={reason} onChange={(e) => setReason(e.currentTarget.value)} data-testid="gauge-withdraw-reason" />
          <Button size="xs" color="orange" variant="light" disabled={!reason.trim()} data-testid="gauge-withdraw"
            onClick={() => void onWithdraw(asking, reason.trim()).then((ok) => { if (ok) setAsking(null); })}>Withdraw reading</Button>
          <Button size="xs" variant="default" onClick={() => setAsking(null)}>Cancel</Button>
        </Group>
      )}
    </>
  );
}

function GaugeForm({ gauge, onDone }: { gauge: Gauge | null; onDone: (id: string | null) => void }) {
  const [d, setD] = useState({
    id: gauge?.id ?? '', location: gauge?.location ?? '', unit: gauge?.unit ?? 'psig', range_max: (gauge?.range_max ?? '') as number | '', division: (gauge?.division ?? '') as number | '',
    accuracy: (gauge?.accuracy ?? '') as number | '', calibration_reference: gauge?.calibration_reference ?? '', calibrated_on: gauge?.calibrated_on ?? '', reads_reactor: gauge?.reads_reactor ?? false,
  });
  const [err, setErr] = useState<string | null>(null);
  const set = (k: keyof typeof d, v: string | number | boolean) => setD((x) => ({ ...x, [k]: v }));
  const save = async () => {
    setErr(null);
    try {
      const r = await postChecked<{ gauge: Gauge }>(gauge ? `/api/gauges/${encodeURIComponent(gauge.id)}` : '/api/gauges', { notes: gauge?.notes, ...d }, gauge ? 'PUT' : 'POST');
      onDone(r.gauge.id);
    } catch (e) { setErr((e as Error).message); }
  };
  return (
    <Stack gap="xs" p="xs" style={{ border: '1px solid var(--mantine-color-gray-3)', borderRadius: 4 }} data-testid="gauge-form">
      <SimpleGrid cols={2} spacing="xs">
        <TextInput size="xs" label="Name or serial number" value={d.id} disabled={!!gauge} onChange={(e) => set('id', e.currentTarget.value)} />
        <TextInput size="xs" label="Where it is" placeholder="e.g. reactor outlet tee" value={d.location} onChange={(e) => set('location', e.currentTarget.value)} />
        <Select size="xs" label="Unit" allowDeselect={false} value={d.unit} onChange={(v) => v && set('unit', v)} data={['psig', 'bar g', 'psia', 'bar a']} />
        <NumberInput size="xs" label={`Full scale (${d.unit})`} value={d.range_max} min={0} onChange={(v) => set('range_max', num(v))} />
        <NumberInput size="xs" label={`Smallest division (${d.unit})`} value={d.division} min={0} onChange={(v) => set('division', num(v))} />
        <NumberInput size="xs" label={`Accuracy (± ${d.unit})`} description={d.range_max !== '' ? `1% of full scale = ${Number((d.range_max / 100).toPrecision(3))}` : undefined} inputWrapperOrder={['label', 'input', 'description']}
          value={d.accuracy} min={0} onChange={(v) => set('accuracy', num(v))} />
        <TextInput size="xs" label="Calibration (certificate or check)" value={d.calibration_reference} onChange={(e) => set('calibration_reference', e.currentTarget.value)} />
        <TextInput size="xs" type="date" label="Calibrated on" value={d.calibrated_on} onChange={(e) => set('calibrated_on', e.currentTarget.value)} />
      </SimpleGrid>
      <Checkbox size="xs" label="It reads the reactor itself: no closed valve or regulator in between, and not the pump or cylinder" checked={d.reads_reactor}
        onChange={(e) => set('reads_reactor', e.currentTarget.checked)} data-testid="gauge-reads-reactor" />
      <Text size="xs" c="dimmed">Without this, an accuracy and a calibration, readings are kept for reference only.</Text>
      {err && <Alert color="red" variant="light" p="xs"><Text size="xs">{err}</Text></Alert>}
      <Group gap="xs">
        <Button size="compact-xs" onClick={() => void save()} data-testid="gauge-save">Save gauge</Button>
        <Button size="compact-xs" variant="default" onClick={() => onDone(null)}>Cancel</Button>
      </Group>
    </Stack>
  );
}
