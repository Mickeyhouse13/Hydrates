import { useEffect, useRef, useState } from 'react';
import { useAuth } from '../../hooks/auth';
import { Alert, Anchor, Badge, Button, Card, Group, Loader, Stack, Text, Textarea } from '@mantine/core';
import { IconFlag, IconNote } from '@tabler/icons-react';
import { Link } from 'react-router-dom';
import { portalApi } from '../../utils/portalApi';
import type { PortalRecord, TimelineItem } from '../../types/portal';
import { fmtTs } from './format';
import { describe } from './logic';

const newId = () => (globalThis.crypto?.randomUUID?.() ?? `${Date.now()}-${Math.random().toString(16).slice(2)}`);

interface Props { recKey: string; rec: PortalRecord; version: number; onChanged: (rec: PortalRecord) => void }

export function LogNotesTab({ recKey, rec, version, onChanged }: Props) {
  const { canWrite } = useAuth();
  const [items, setItems] = useState<TimelineItem[] | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [note, setNote] = useState('');
  const [flagText, setFlagText] = useState('');
  const [flagOpen, setFlagOpen] = useState(false);
  const [busy, setBusy] = useState(false);
  const [formErr, setFormErr] = useState<string | null>(null);
  const noteId = useRef(newId());
  const flagId = useRef(newId());

  useEffect(() => {
    let alive = true;
    portalApi.timeline(recKey).then((r) => { if (!alive) return; if (r.ok) { setItems(r.data.timeline); setErr(null); } else setErr(r.error.error); });
    return () => { alive = false; };
  }, [recKey, version]);

  const submit = async (kind: 'note' | 'flag') => {
    setBusy(true); setFormErr(null);
    const r = kind === 'note' ? await portalApi.addNote(recKey, note, noteId.current) : await portalApi.addFlag(recKey, flagText, flagId.current);
    setBusy(false);
    if (!r.ok) { setFormErr(r.error.error); return; }          // the typed text and request id are kept for a retry
    onChanged(r.data.record);
    if (kind === 'note') { setNote(''); noteId.current = newId(); } else { setFlagText(''); setFlagOpen(false); flagId.current = newId(); }
  };
  const resolve = async (id: number) => {
    setBusy(true); setFormErr(null);
    const r = await portalApi.resolveFlag(recKey, id);
    setBusy(false);
    if (!r.ok) setFormErr(r.error.error); else onChanged(r.data.record);
  };

  const openFlags = rec.annotations.filter((a) => a.open);
  return (
    <Stack gap="md" data-testid="log-tab">
      <Card withBorder>
        <Stack gap="xs">
          <Textarea label="Add note" placeholder="Observation, deviation or review comment" autosize minRows={2} maxLength={4000}
            value={note} onChange={(e) => setNote(e.currentTarget.value)} data-testid="portal-note-input" />
          <Group gap="xs">
            <Button leftSection={<IconNote size={16} />} disabled={!note.trim() || busy || !canWrite} loading={busy} onClick={() => void submit('note')} data-testid="portal-add-note">Add note</Button>
            <Button variant="light" color="orange" leftSection={<IconFlag size={16} />} onClick={() => setFlagOpen((o) => !o)} disabled={!canWrite} data-testid="portal-flag-open">Flag missing evidence</Button>
          </Group>
          {flagOpen && (
            <Stack gap="xs">
              <Textarea label="What is missing?" placeholder="e.g. no Raman spectrum was saved at induction" autosize minRows={2} maxLength={4000}
                value={flagText} onChange={(e) => setFlagText(e.currentTarget.value)} data-testid="portal-flag-input" />
              <Group><Button color="orange" disabled={!flagText.trim() || busy} onClick={() => void submit('flag')} data-testid="portal-flag-submit">Save flag</Button></Group>
            </Stack>
          )}
          {formErr && <Alert color="red" variant="light" data-testid="portal-annotation-error">{formErr}</Alert>}
          <Text size="xs" c="dimmed">Notes and flags are saved with a server timestamp. They do not change the run's status.</Text>
        </Stack>
      </Card>

      {openFlags.length > 0 && (
        <Card withBorder data-testid="open-flags">
          <Stack gap="xs">
            {openFlags.map((f) => (
              <Group key={f.id} justify="space-between" wrap="nowrap">
                <Text size="sm"><Badge color="orange" size="sm" mr={6}>Needs review</Badge>{f.text} <Text span size="xs" c="dimmed">({fmtTs(f.created_utc)}{f.actor ? `, ${f.actor}` : ''})</Text></Text>
                <Button size="compact-xs" variant="light" disabled={busy || !canWrite} onClick={() => void resolve(f.id)}>Resolve</Button>
              </Group>
            ))}
          </Stack>
        </Card>
      )}

      {err ? <Alert color="red" variant="light">{err}</Alert> : !items ? <Group gap="xs"><Loader size="xs" /><Text size="sm" c="dimmed">Loading the log…</Text></Group> : items.length === 0 ? (
        <Alert color="gray" variant="light" data-testid="log-empty">No events are recorded for this record.</Alert>
      ) : (
        <Stack gap={6} data-testid="portal-log">
          {items.map((i, n) => {
            const d = describe(i);
            return (
              <Group key={n} gap="sm" wrap="nowrap" align="flex-start" data-testid={`log-${i.kind}`}>
                <Text size="xs" c="dimmed" w={150} style={{ flexShrink: 0 }}>{i.ts_utc ? fmtTs(i.ts_utc) : 'no wall-clock time'}</Text>
                <Badge size="sm" variant="light" color={d.color} style={{ flexShrink: 0 }}>{d.label}</Badge>
                <Text size="sm" style={{ minWidth: 0, wordBreak: 'break-word' }}>{d.text}{i.actor ? <Text span size="xs" c="dimmed" data-testid="log-actor"> — by {i.actor}</Text> : null}</Text>
                {d.itemLink && <Anchor component={Link} to={d.itemLink} size="xs" style={{ whiteSpace: 'nowrap', flexShrink: 0 }} data-testid="log-open-evidence">Open item</Anchor>}
                {d.link && <Anchor component={Link} to={d.link} size="xs" style={{ whiteSpace: 'nowrap', flexShrink: 0 }} data-testid="log-open-chart">Open chart interval</Anchor>}
              </Group>
            );
          })}
        </Stack>
      )}
    </Stack>
  );
}
