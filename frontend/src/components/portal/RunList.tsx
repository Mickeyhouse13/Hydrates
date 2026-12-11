import { useCallback, useEffect, useState } from 'react';
import { ActionIcon, Badge, Button, Card, Group, Select, Stack, Text, TextInput, Textarea, Modal } from '@mantine/core';
import { IconCamera, IconDownload, IconPlayerPlay, IconPlayerStop, IconSearch, IconTrash, IconWaveSine, IconPhoto } from '@tabler/icons-react';
import { Link } from 'react-router-dom';
import { get, post, del } from '../../utils/api';
import { portalApi } from '../../utils/portalApi';
import type { PortalRow } from '../../types/portal';
import { fmtTs, SOURCE_COLOR, STATUS_COLOR } from './format';

interface Props {
  selectedKey: string | null;
  highlight: string | null;
  onRows: (rows: PortalRow[] | null) => void;
  refreshToken: number;
}

export function RunList({ selectedKey, highlight, onRows, refreshToken }: Props) {
  const [rows, setRows] = useState<PortalRow[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [q, setQ] = useState('');
  const [source, setSource] = useState<string | null>(null);
  const [status, setStatus] = useState<string | null>(null);
  const [study, setStudy] = useState<string | null>(null);
  const [review, setReview] = useState<string | null>(null);
  const [studies, setStudies] = useState<{ id: string; title: string }[]>([]);
  useEffect(() => {
    get<{ studies?: { id: string; title: string }[] }>('/api/studies')
      .then((d) => setStudies(Array.isArray(d?.studies) ? d.studies : [])).catch(() => setStudies([]));
  }, []);
  const [showCreate, setShowCreate] = useState(false);
  const [name, setName] = useState('');
  const [operator, setOperator] = useState('');
  const [notes, setNotes] = useState('');
  const [creating, setCreating] = useState(false);
  const [captureMessage, setCaptureMessage] = useState('');
  const [captureError, setCaptureError] = useState(false);

  const load = useCallback(async () => {
    const r = await portalApi.list({ q: q.trim(), source: source ?? '', status: status ?? '', study: study ?? '', review: review ?? '' });
    if (r.ok) { setRows(r.data.runs); setError(null); onRows(r.data.runs); } else setError(r.error.error);
  }, [q, source, status, study, review, onRows]);

  useEffect(() => { const id = setTimeout(() => void load(), q ? 200 : 0); return () => clearTimeout(id); }, [load, q, refreshToken]);

  const create = async () => {
    setCreating(true);
    try {
      await post('/api/experiments', { title: name, operator: operator || undefined, notes: notes || undefined });
      setName(''); setOperator(''); setNotes(''); setShowCreate(false);
      void load();
    } catch { /* the list stays as it was */ }
    setCreating(false);
  };
  const start = async (id: string) => { await post(`/api/experiments/${id}/start`, {}); void load(); };
  const stop = async (id: string) => { await post(`/api/experiments/${id}/stop`, {}); void load(); };
  const remove = async (id: string) => {
    if (!confirm('Delete this experiment and its data?')) return;
    await del(`/api/experiments/${id}`);
    void load();
  };
  const capture = async (eid: string, type: 'raman' | 'image') => {
    setCaptureMessage('');
    try {
      const result = await post<{ evidence: { file: string } }>(`/api/experiments/${eid}/capture/${type}`);
      setCaptureError(false);
      setCaptureMessage(`Saved ${type} snapshot: ${result.evidence.file} (operator-requested, not hardware-synchronized)`);
      void load();
    } catch {
      setCaptureError(true);
      setCaptureMessage(`Could not save ${type} snapshot. Verify the source connection and recording status.`);
    }
  };

  const filtered = !!(q || source || status);
  return (
    <Stack gap="sm" data-testid="run-list">
      <Group justify="space-between">
        <Text fw={600}>Runs &amp; records</Text>
        <Button size="xs" onClick={() => setShowCreate(true)}>New Experiment</Button>
      </Group>
      <TextInput placeholder="Search by run ID, serial number or title" aria-label="Search runs" leftSection={<IconSearch size={14} />} value={q}
        onChange={(e) => setQ(e.currentTarget.value)} data-testid="run-search" />
      <Group grow>
        <Select aria-label="Filter by source" placeholder="Any source" clearable value={source} onChange={setSource} data-testid="filter-source"
          data={[{ value: 'SIMULATION', label: 'Simulation' }, { value: 'CSV_IMPORT', label: 'Imported data' }, { value: 'LAB_CONTROLLER', label: 'Lab Controller' }, { value: 'LEGACY', label: 'Legacy' }]} />
        <Select aria-label="Filter by status" placeholder="Any status" clearable value={status} onChange={setStatus} data-testid="filter-status"
          data={['not_started', 'running', 'paused', 'ended', 'interrupted', 'created', 'recording', 'stopped', 'failed'].map((v) => ({ value: v, label: v.replace('_', ' ') }))} />
      </Group>
      <Group grow>
        <Select aria-label="Filter by study" placeholder="Any study" clearable value={study} onChange={setStudy} data-testid="filter-study"
          data={[{ value: 'none', label: 'No study (exploratory)' }, ...studies.map((s) => ({ value: s.id, label: `${s.id}: ${s.title}` }))]} />
        <Select aria-label="Filter by review status" placeholder="Any review status" clearable value={review} onChange={setReview} data-testid="filter-review"
          data={[{ value: 'not_reviewed', label: 'Not reviewed' }, { value: 'partly_reviewed', label: 'Partly reviewed' }, { value: 'reviewed', label: 'Reviewed' }]} />
      </Group>
      {captureMessage && <Text size="sm" c={captureError ? 'red' : 'green'} role="status">{captureMessage}</Text>}
      {error && <Text size="sm" c="red" role="alert">{error}</Text>}

      <Modal opened={showCreate} onClose={() => setShowCreate(false)} title="Create Experiment">
        <Stack gap="sm">
          <TextInput label="Name" required value={name} onChange={(e) => setName(e.target.value)} />
          <TextInput label="Operator" value={operator} onChange={(e) => setOperator(e.target.value)} />
          <Textarea label="Notes" value={notes} onChange={(e) => setNotes(e.target.value)} />
          <Button onClick={create} loading={creating} disabled={!name}>Create</Button>
        </Stack>
      </Modal>

      {rows === null ? <Text size="sm" c="dimmed">Loading runs…</Text> : rows.length === 0 ? (
        <Card withBorder><Text ta="center" c="dimmed" py="md" data-testid="run-list-empty">{filtered ? 'No runs match this search.' : 'No experiments yet'}</Text></Card>
      ) : rows.map((row) => {
        const selected = selectedKey === row.key || selectedKey === row.experiment_id || highlight === row.experiment_id;
        const live = row.status === 'recording' || row.status === 'running';
        return (
          <Card key={row.experiment_id} withBorder p="sm" data-testid={`experiment-row-${row.experiment_id}`} aria-current={selected ? 'true' : undefined}
            style={selected ? { background: 'var(--mantine-color-blue-0)', outline: '2px solid var(--mantine-color-blue-5)' } : undefined}>
            <Stack gap={6}>
              <Group justify="space-between" wrap="nowrap" align="flex-start">
                <Text component={Link} to={`/experiments/${row.key}`} size="sm" fw={600} style={{ minWidth: 0, wordBreak: 'break-word', color: 'inherit' }} data-testid={`open-${row.key}`}>
                  {row.title}
                </Text>
                {row.needs_review && <Badge color="orange" size="xs" data-testid="row-needs-review">Needs review</Badge>}
                {row.study && <Badge color="indigo" size="xs" variant="light" data-testid="row-study">{row.study.id} · {row.study.group}</Badge>}
                {row.review_status && row.review_status !== 'not_reviewed' && (
                  <Badge color={row.review_status === 'reviewed' ? 'green' : 'yellow'} size="xs" variant="light" data-testid="row-review-status">
                    {row.review_status === 'reviewed' ? 'Reviewed' : 'Partly reviewed'}
                  </Badge>
                )}
              </Group>
              <Group gap={6}>
                {row.run_id ? <Badge size="xs" variant="outline" data-testid="linked-run-id">Run {row.run_id}</Badge> : <Badge size="xs" variant="outline" color="gray">No run ID</Badge>}
                {row.serial && <Badge size="xs" variant="outline" color="dark" ff="monospace" tt="none" data-testid="row-serial">{row.serial}</Badge>}
                <Badge size="xs" variant="light" color={SOURCE_COLOR[row.source_mode] ?? 'gray'}>{row.source_label}{row.source_revision !== null ? ` · rev ${row.source_revision}` : ''}</Badge>
                <Badge size="xs" color={STATUS_COLOR[row.status] ?? 'blue'}>{row.status.replace('_', ' ')}</Badge>
              </Group>
              <Text size="xs" c="dimmed">{fmtTs(row.date_utc)} · {row.protocol ? `Protocol ${row.protocol.id} — ${row.protocol.name}` : 'No protocol'}</Text>
              <Group gap="xs" justify="space-between">
                <Text size="xs" c="dimmed" data-testid="row-evidence"><IconPhoto size={12} style={{ verticalAlign: -2 }} /> {row.evidence.images} images · <IconWaveSine size={12} style={{ verticalAlign: -2 }} /> {row.evidence.raman} spectra</Text>
                <Group gap={4}>
                  {row.status === 'created' && <ActionIcon color="green" variant="light" onClick={() => void start(row.experiment_id)} title="Start recording"><IconPlayerPlay size={16} /></ActionIcon>}
                  {live && <>
                    <ActionIcon color="blue" variant="light" onClick={() => void capture(row.experiment_id, 'image')} title="Save microscope snapshot"><IconCamera size={16} /></ActionIcon>
                    <ActionIcon color="grape" variant="light" onClick={() => void capture(row.experiment_id, 'raman')} title="Save Raman snapshot"><IconWaveSine size={16} /></ActionIcon>
                    <ActionIcon color="orange" variant="light" onClick={() => void stop(row.experiment_id)} title="Stop recording"><IconPlayerStop size={16} /></ActionIcon>
                  </>}
                  {!live && <ActionIcon component="a" href={`/api/experiments/${row.experiment_id}/export/archive`} variant="light" color="indigo" title="Download complete evidence ZIP"><IconDownload size={16} /></ActionIcon>}
                  <ActionIcon component="a" href={`/api/experiments/${row.experiment_id}/export/json`} variant="light" title="Export JSON"><IconDownload size={16} /></ActionIcon>
                  <ActionIcon color="red" variant="light" onClick={() => void remove(row.experiment_id)} title="Delete"><IconTrash size={16} /></ActionIcon>
                </Group>
              </Group>
            </Stack>
          </Card>
        );
      })}
    </Stack>
  );
}

