/** Save an operator note on the selected chart point or interval. The write goes to the application's own annotation
 * store only (the same one the Experimental Portal reads); it never reaches an instrument. */
import { useAuth } from '../../hooks/auth';
import { useRef, useState } from 'react';
import { Alert, Anchor, Button, Group, SegmentedControl, Stack, Text, Textarea } from '@mantine/core';
import { Link } from 'react-router-dom';
import { portalApi } from '../../utils/portalApi';
import { formatX, type Basis } from '../../utils/monitor';
import type { LabRun } from '../../types/runControl';
import type { Annotation, MonitorSelection } from '../../types/portal';

const newId = () => (globalThis.crypto?.randomUUID?.() ?? `${Date.now()}-${Math.random().toString(16).slice(2)}`);

interface Props {
  runKey: string | null;
  run: LabRun | null;
  chart: MonitorSelection['chart'];
  basis: Basis;
  selection: { from: number; to: number } | null;
  annotations: Annotation[];
  onSaved: () => void;
  onOpen: (a: Annotation) => void;
}

export function SelectionNote({ runKey, run, chart, basis, selection, annotations, onSaved, onOpen }: Props) {
  const { canWrite } = useAuth();
  const [text, setText] = useState('');
  const [channel, setChannel] = useState<MonitorSelection['channel']>('both');
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState<{ ok: boolean; text: string } | null>(null);
  const reqId = useRef(newId());                                            // kept across retries, renewed after a success

  const point = selection && selection.to - selection.from < 1e-6;
  const can = canWrite && !!runKey && !!selection && text.trim().length > 0 && !busy;
  const save = async () => {
    if (!runKey || !selection) return;
    setBusy(true); setMsg(null);
    const r = await portalApi.addMonitoringNote(runKey, { text: text.trim(), request_id: reqId.current, chart, channel, time_basis: basis,
      x_from: selection.from, x_to: selection.to, source_revision: run?.source.bound_revision ?? null });
    setBusy(false);
    if (r.ok) { setText(''); reqId.current = newId(); setMsg({ ok: true, text: r.data.duplicate ? 'Already saved.' : 'Saved to the run record.' }); onSaved(); }
    else setMsg({ ok: false, text: r.error.error });
  };
  const mine = annotations.filter((a) => a.monitor);
  return (
    <Stack gap="xs" data-testid="selection-note">
      <Text fw={600} size="sm">Operator note</Text>
      <Text size="xs" c="dimmed" data-testid="selection-summary">
        {!selection ? 'Click a chart to select a point, or drag across it to select an interval.'
          : point ? `Point at ${formatX(selection.from, basis)}` : `Interval ${formatX(selection.from, basis)} → ${formatX(selection.to, basis)} (${(selection.to - selection.from).toFixed(1)} s)`}
      </Text>
      <Group gap="xs" align="flex-end">
        <SegmentedControl size="xs" value={channel} onChange={(v) => setChannel(v as MonitorSelection['channel'])} aria-label="Channel the note is about"
          data={[{ label: 'Both channels', value: 'both' }, { label: 'Temperature', value: 'temperature' }, { label: 'Pressure', value: 'pressure' }]} />
      </Group>
      <Textarea size="xs" minRows={2} autosize placeholder={runKey ? 'What happened here?' : 'Notes attach to a run — none is selected.'} value={text}
        onChange={(e) => setText(e.currentTarget.value)} disabled={!runKey} aria-label="Note text" data-testid="selection-note-text" maxLength={4000} />
      <Group gap="xs">
        <Button size="xs" onClick={() => void save()} disabled={!can} loading={busy} data-testid="selection-note-save">Save note</Button>
        {runKey && <Anchor component={Link} to={`/experiments/${runKey}?tab=log`} size="xs">Open in the Experimental Portal</Anchor>}
      </Group>
      {msg && <Alert color={msg.ok ? 'green' : 'red'} variant="light" p="xs" data-testid="selection-note-msg">{msg.text}</Alert>}
      {mine.length > 0 && (
        <Stack gap={2} data-testid="saved-notes">
          <Text size="xs" fw={600}>Saved on this run</Text>
          {mine.map((a) => (
            <Group key={a.id} gap="xs" wrap="nowrap">
              <Anchor component="button" type="button" size="xs" onClick={() => onOpen(a)} data-testid={`saved-note-${a.id}`}>
                {a.monitor!.selection === 'point' ? formatX(a.monitor!.x_from, a.monitor!.time_basis === 'source_timestamp' ? 'timestamp' : 'elapsed')
                  : `${formatX(a.monitor!.x_from, a.monitor!.time_basis === 'source_timestamp' ? 'timestamp' : 'elapsed')} → ${formatX(a.monitor!.x_to, a.monitor!.time_basis === 'source_timestamp' ? 'timestamp' : 'elapsed')}`}
              </Anchor>
              <Text size="xs" truncate>{a.text}</Text>
            </Group>
          ))}
        </Stack>
      )}
    </Stack>
  );
}
