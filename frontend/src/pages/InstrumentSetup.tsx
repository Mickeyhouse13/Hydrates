/** Instrument Setup — first page of the run workflow.
 *
 * Select a source (Simulation or Import CSV) -> map channels -> test the source -> review the normalized preview
 * -> save the configuration -> open P-T Trajectory on the same saved revision.
 *
 * MONITORING ONLY: this page never sends a command or setpoint to hardware. "Test source" never changes the
 * active configuration; only "Save configuration" does, and only after the server validates the draft. */
import { useAuth } from '../hooks/auth';
import { useEffect, useMemo, useRef, useState } from 'react';
import {
  Accordion, Alert, Badge, Button, Card, Code, FileInput, Grid, Group, Loader, SegmentedControl,
  Select, SimpleGrid, Stack, Table, Text, TextInput, Title,
} from '@mantine/core';
import { IconAlertTriangle, IconCheck, IconPlugConnectedX, IconRoute } from '@tabler/icons-react';
import { Link } from 'react-router-dom';
import { get } from '../utils/api';
import { setupApi } from '../utils/setupApi';
import type { InstrumentStatus, ChannelDef } from '../types';
import type { SourceData } from '../hooks/useSourceData';
import type {
  CalStatus, CsvDraft, InspectInfo, Issue, PressureBasis, SourceDraft, SourceMode, TestResult, Transport,
} from '../types/setup';

interface Props {
  mode: string;
  source: SourceData;
  transport: Transport;
}

const TEMP_UNITS = [{ value: 'degC', label: '°C' }, { value: 'K', label: 'K' }, { value: 'degF', label: '°F' }];
const PRESSURE_UNITS = ['bar', 'mbar', 'kPa', 'MPa', 'Pa', 'psi'].map((u) => ({ value: u, label: u }));
const ELAPSED_UNITS = [{ value: 's', label: 'seconds' }, { value: 'min', label: 'minutes' }, { value: 'h', label: 'hours' }];
const BASIS = [
  { value: 'absolute', label: 'Absolute' }, { value: 'gauge', label: 'Gauge' }, { value: 'unknown', label: 'Unknown / not stated' },
];
const CAL_STATUS = [
  { value: 'corrected', label: 'Already corrected' }, { value: 'not_corrected', label: 'Not corrected' }, { value: 'unknown', label: 'Unknown' },
];
const TIMEZONES = ['UTC', 'Africa/Kampala', 'Africa/Nairobi', 'Europe/London', 'Europe/Berlin', 'America/New_York', 'America/Chicago',
  'America/Los_Angeles', 'Asia/Singapore', 'Asia/Tokyo', 'Australia/Sydney', '+03:00', '+01:00', '-05:00']
  .map((z) => ({ value: z, label: z }));
const newId = () => (typeof crypto !== 'undefined' && 'randomUUID' in crypto ? crypto.randomUUID() : `${Date.now()}-${Math.random().toString(16).slice(2)}`);
const OFFSET_RE = /(Z|[+-]\d{2}:?\d{2})\s*$/i;

const EMPTY_CSV: CsvDraft = {
  filename: '', content: '', time_column: null, time_kind: 'elapsed', elapsed_unit: 's', timezone: null,
  temperature_column: null, temperature_unit: null, pressure_column: null, pressure_unit: null, pressure_basis: 'unknown',
};
const EMPTY_CAL = {
  rail_temperature: { reference: '', status: 'unknown' as CalStatus },
  upstream_pressure: { reference: '', status: 'unknown' as CalStatus },
};

const fmtNum = (v: number | null | undefined, d = 2) => (v === null || v === undefined || !Number.isFinite(v) ? '—' : v.toFixed(d));
const fmtTime = (s: { elapsed_s: number | null; source_timestamp_utc: string | null }) =>
  s.source_timestamp_utc ?? (s.elapsed_s === null ? '—' : `${s.elapsed_s.toFixed(1)} s`);

function IssueList({ issues }: { issues: Issue[] }) {
  return (
    <Stack gap={4} role="list" aria-label="Validation issues">
      {issues.map((i, k) => (
        <Alert key={k} role="listitem" color={i.level === 'error' ? 'red' : 'yellow'} variant="light" p="xs"
          icon={<IconAlertTriangle size={14} />} data-testid={`issue-${i.level}`}>
          <Text size="xs">
            {i.row !== null && <b>Row {i.row}{i.line !== null ? ` (line ${i.line})` : ''}{i.column ? `, ${i.column}` : ''}: </b>}
            {i.message}{i.value !== null && <> Value: <Code>{i.value}</Code></>}
          </Text>
        </Alert>
      ))}
    </Stack>
  );
}

export function InstrumentSetup({ mode: appMode, source, transport }: Props) {
  const { canWrite, readOnlyHint } = useAuth();
  const [srcMode, setSrcMode] = useState<SourceMode | null>(null);
  const [csv, setCsv] = useState<CsvDraft>(EMPTY_CSV);
  const [info, setInfo] = useState<InspectInfo | null>(null);
  const [cal, setCal] = useState(EMPTY_CAL);
  const [test, setTest] = useState<{ key: string; result: TestResult } | null>(null);
  const [busy, setBusy] = useState<'inspect' | 'test' | 'save' | null>(null);
  const [savedKey, setSavedKey] = useState<string | null>(null);
  const [saveNote, setSaveNote] = useState<{ revision: number; created: boolean } | null>(null);
  const [saveIssues, setSaveIssues] = useState<Issue[]>([]);
  const [requestError, setRequestError] = useState<string | null>(null);
  const [instruments, setInstruments] = useState<InstrumentStatus[]>([]);
  const [channels, setChannels] = useState<Record<string, ChannelDef>>({});
  const idem = useRef<{ key: string; id: string } | null>(null);

  useEffect(() => {
    get<{ instruments: InstrumentStatus[] }>('/api/instruments').then((r) => setInstruments(r.instruments)).catch(() => {});
    get<Record<string, ChannelDef>>('/api/channels').then(setChannels).catch(() => {});
  }, []);

  const draftBody = (): SourceDraft | null => {
    if (!srcMode) return null;
    const calibration = { ...cal };
    return srcMode === 'SIMULATION' ? { mode: srcMode, calibration } : { mode: srcMode, csv, calibration };
  };
  const draftKey = useMemo(() => JSON.stringify(draftBody()), [srcMode, csv, cal]);   // eslint-disable-line react-hooks/exhaustive-deps
  const touched = srcMode !== null;
  const dirty = touched && draftKey !== savedKey;
  const testCurrent = test && test.key === draftKey ? test.result : null;

  // --- client-side readiness (the server re-validates everything on test and save) ---
  const needsTz = srcMode === 'CSV_IMPORT' && csv.time_kind === 'timestamp' && !csv.timezone &&
    !!info?.sample_rows && csv.time_column !== null && !!info.headers &&
    info.sample_rows.some((r) => {
      const idx = info.headers!.indexOf(csv.time_column as string);
      return idx >= 0 && r[idx] !== undefined && !OFFSET_RE.test(r[idx]);
    });
  const missing: string[] = [];
  if (!srcMode) missing.push('choose a data source');
  if (srcMode === 'CSV_IMPORT') {
    if (!csv.content) missing.push('choose a CSV file');
    if (!csv.time_column) missing.push('map the timestamp column');
    if (!csv.temperature_column) missing.push('map rail temperature');
    if (!csv.pressure_column) missing.push('map upstream pressure');
    if (!csv.temperature_unit) missing.push('select the temperature unit');
    if (!csv.pressure_unit) missing.push('select the pressure unit');
    if (needsTz) missing.push('select a timezone for timestamps without an offset');
  }
  const ready = missing.length === 0;

  const onFile = async (file: File | null) => {
    setInfo(null); setTest(null); setSaveNote(null); setSaveIssues([]);
    if (!file) { setCsv(EMPTY_CSV); return; }
    setBusy('inspect'); setRequestError(null);
    try {
      const content = await file.text();
      const i = await setupApi.inspect(file.name, content);
      setInfo(i);
      setCsv({
        ...EMPTY_CSV, filename: file.name, content,
        time_column: i.suggested?.time_column ?? null, temperature_column: i.suggested?.temperature_column ?? null,
        pressure_column: i.suggested?.pressure_column ?? null,
      });
    } catch {
      setRequestError('Could not read that file or reach the server. Your other settings are kept.');
    } finally { setBusy(null); }
  };

  const runTest = async () => {
    const body = draftBody();
    if (!body) return;
    setBusy('test'); setRequestError(null);
    try { setTest({ key: draftKey, result: await setupApi.test(body) }); }
    catch (e) { setRequestError(`${e instanceof Error ? e.message : 'Test failed'}. The draft is kept; try again.`); }
    finally { setBusy(null); }
  };

  const save = async () => {
    const body = draftBody();
    if (!body) return;
    if (!idem.current || idem.current.key !== draftKey) idem.current = { key: draftKey, id: newId() };
    setBusy('save'); setRequestError(null); setSaveIssues([]); setSaveNote(null);
    try {
      const r = await setupApi.save({ ...body, idempotency_key: idem.current.id });
      if (r.status === 200 && r.data?.saved) {
        setSavedKey(draftKey);
        setSaveNote({ revision: r.data.revision as number, created: !!r.data.created });
        await source.reload();
      } else {
        setSaveIssues(r.data?.issues ?? [{ level: 'error', code: 'save_failed', message: `Save failed (${r.status}). The previous configuration is still active.`, row: null, line: null, column: null, value: null }]);
      }
    } catch {
      setRequestError('Could not reach the server. Nothing was saved and the previous configuration is still active. Your draft is kept.');
    } finally { setBusy(null); }
  };

  const patchCsv = (p: Partial<CsvDraft>) => { setCsv((c) => ({ ...c, ...p })); setSaveNote(null); };
  const headers = info?.headers ?? [];
  const headerOptions = headers.map((h) => ({ value: h, label: h }));
  const active = source.active;
  const indicator = dirty
    ? <Badge color="yellow" variant="light" data-testid="save-indicator">Unsaved changes</Badge>
    : active
      ? <Badge color="green" variant="light" data-testid="save-indicator">Saved · revision {active.revision}</Badge>
      : <Badge color="gray" variant="light" data-testid="save-indicator">No configuration saved</Badge>;

  const res = testCurrent;
  const issues = [...(res?.issues ?? []), ...saveIssues.filter((s) => !(res?.issues ?? []).some((i) => i.message === s.message))];

  return (
    <Stack gap="md">
      <Group justify="space-between" align="center">
        <Group gap="sm">
          <Title order={2}>Instrument Setup</Title>
          {indicator}
        </Group>
        <Button onClick={save} loading={busy === 'save'} disabled={!ready || busy !== null || (!dirty && !!savedKey) || !canWrite}
          aria-describedby="save-help" title={canWrite ? undefined : readOnlyHint}>
          Save configuration
        </Button>
      </Group>
      <Text id="save-help" size="xs" c="dimmed">
        {ready ? 'Saving validates the draft on the server and activates it as a new revision.' : `To save: ${missing.join(', ')}.`}
        {' '}This page never sends commands to any instrument.
      </Text>

      {transport === 'disconnected' && (
        <Alert color="orange" variant="light" icon={<IconPlugConnectedX size={16} />} title="Live stream disconnected">
          Simulated samples pause until the stream reconnects. An imported CSV that is already loaded stays available.
        </Alert>
      )}
      {source.error && (
        <Alert color="red" variant="light" icon={<IconAlertTriangle size={16} />} title="Could not load the active source">{source.error}</Alert>
      )}
      {requestError && <Alert color="red" variant="light" icon={<IconAlertTriangle size={16} />}>{requestError}</Alert>}
      {saveNote && (
        <Alert color="green" variant="light" icon={<IconCheck size={16} />} data-testid="save-success">
          {saveNote.created ? `Saved as revision ${saveNote.revision} and activated.` : `Nothing changed: revision ${saveNote.revision} is already active.`}
        </Alert>
      )}

      <Grid gap="md">
        {/* ---------------- left column (62%) ---------------- */}
        <Grid.Col span={{ base: 12, lg: 7.4 }}>
          <Stack gap="md">
            <Card withBorder aria-labelledby="h-source">
              <Title order={4} id="h-source" mb="xs">Data source</Title>
              <SegmentedControl fullWidth aria-label="Data source"
                value={srcMode ?? 'NONE'}
                onChange={(v) => { setSrcMode(v === 'NONE' ? null : (v as SourceMode)); setTest(null); setSaveNote(null); setSaveIssues([]); }}
                data={[{ value: 'NONE', label: 'None' }, { value: 'SIMULATION', label: 'Simulation' }, { value: 'CSV_IMPORT', label: 'Import CSV' },
                  // offered only where a Lab Controller can exist
                  ...(appMode === 'LIVE' || source.active?.mode === 'LAB_CONTROLLER' ? [{ value: 'LAB_CONTROLLER', label: 'Lab Controller' }] : [])]} />
              {srcMode === null && (
                <Text size="sm" c="dimmed" mt="sm" data-testid="empty-source">
                  <Badge color="gray" size="sm" mr={6}>NO SOURCE</Badge>
                  Choose Simulation to stream generated signals, or Import CSV to load a recorded file.
                </Text>
              )}
              {srcMode === 'SIMULATION' && (
                <Stack gap={4} mt="sm">
                  <Text size="sm">Uses the app's built-in generator. Samples are streamed, labelled simulated, in °C and bar (absolute).</Text>
                  {appMode !== 'SIMULATION' && (
                    <Alert color="orange" variant="light" p="xs">The app is running in {appMode} mode, so the Simulation source is unavailable.</Alert>
                  )}
                </Stack>
              )}
              {srcMode === 'CSV_IMPORT' && (
                <Stack gap="xs" mt="sm">
                  <FileInput label="CSV file" placeholder="Choose a .csv file" accept=".csv,text/csv,text/plain"
                    onChange={onFile} clearable clearButtonProps={{ 'aria-label': 'Clear selected file' }} data-testid="csv-file" />
                  {busy === 'inspect' && <Group gap="xs"><Loader size="xs" /><Text size="xs">Reading file…</Text></Group>}
                  {info && !info.ok && <IssueList issues={info.issues} />}
                  {info?.ok && (
                    <Stack gap={4}>
                      <Text size="xs" c="dimmed">{info.filename} · {info.n_rows} data rows · delimiter “{info.delimiter === '\t' ? 'tab' : info.delimiter}”</Text>
                      <div style={{ overflowX: 'auto' }}>
                        <Table withTableBorder style={{ fontSize: 12 }} aria-label="First rows of the file">
                          <Table.Thead><Table.Tr>{info.headers!.map((h) => <Table.Th key={h}>{h}</Table.Th>)}</Table.Tr></Table.Thead>
                          <Table.Tbody>
                            {info.sample_rows!.map((r, i) => <Table.Tr key={i}>{r.map((c, j) => <Table.Td key={j}>{c}</Table.Td>)}</Table.Tr>)}
                          </Table.Tbody>
                        </Table>
                      </div>
                    </Stack>
                  )}
                </Stack>
              )}
            </Card>

            {srcMode === 'CSV_IMPORT' && info?.ok && (
              <Card withBorder aria-labelledby="h-map">
                <Title order={4} id="h-map" mb="xs">Channel mapping</Title>
                <Stack gap="sm">
                  <SimpleGrid cols={{ base: 1, sm: 2 }}>
                    <Select label="Time column" data={headerOptions} value={csv.time_column} onChange={(v) => patchCsv({ time_column: v })} searchable />
                    <SegmentedControl aria-label="Time format" value={csv.time_kind}
                      onChange={(v) => patchCsv({ time_kind: v as CsvDraft['time_kind'] })}
                      data={[{ value: 'elapsed', label: 'Elapsed time' }, { value: 'timestamp', label: 'Absolute timestamp' }]} style={{ alignSelf: 'end' }} />
                  </SimpleGrid>
                  {csv.time_kind === 'elapsed' ? (
                    <Select label="Elapsed time unit" data={ELAPSED_UNITS} value={csv.elapsed_unit} onChange={(v) => patchCsv({ elapsed_unit: (v ?? 's') as CsvDraft['elapsed_unit'] })} allowDeselect={false} />
                  ) : (
                    <Select label="Timezone of the timestamps" description={needsTz ? 'Required: these timestamps carry no UTC offset.' : 'Used only for timestamps without an offset (ISO 8601).'}
                      data={TIMEZONES} value={csv.timezone} onChange={(v) => patchCsv({ timezone: v })} searchable clearable clearButtonProps={{ 'aria-label': 'Clear timezone' }}
                      error={needsTz ? 'Select a timezone before saving' : undefined} />
                  )}
                  <SimpleGrid cols={{ base: 1, sm: 2 }}>
                    <Select label="Rail temperature column" data={headerOptions} value={csv.temperature_column} onChange={(v) => patchCsv({ temperature_column: v })} searchable />
                    <Select label="Rail temperature source unit" data={TEMP_UNITS} value={csv.temperature_unit}
                      onChange={(v) => patchCsv({ temperature_unit: v as CsvDraft['temperature_unit'] })} placeholder="Select unit" />
                    <Select label="Upstream pressure column" data={headerOptions} value={csv.pressure_column} onChange={(v) => patchCsv({ pressure_column: v })} searchable />
                    <Select label="Upstream pressure source unit" data={PRESSURE_UNITS} value={csv.pressure_unit}
                      onChange={(v) => patchCsv({ pressure_unit: v as CsvDraft['pressure_unit'] })} placeholder="Select unit" />
                  </SimpleGrid>
                  <Select label="Pressure basis" description="Kept separate from the unit. Equilibrium and subcooling stay off unless the basis is absolute."
                    data={BASIS} value={csv.pressure_basis} onChange={(v) => patchCsv({ pressure_basis: (v ?? 'unknown') as PressureBasis })} allowDeselect={false} />
                  <Text size="xs" c="dimmed">Normalized output: rail temperature in °C, upstream pressure in bar. Values are converted exactly as declared; nothing else is changed.</Text>
                </Stack>
              </Card>
            )}

            {srcMode !== null && (
              <Card withBorder aria-labelledby="h-cal">
                <Title order={4} id="h-cal" mb="xs">Calibration</Title>
                <Text size="xs" c="dimmed" mb="xs">Record the calibration reference for each channel and whether the readings are already corrected. This app applies no correction.</Text>
                <Stack gap="sm">
                  {([['rail_temperature', 'Rail temperature'], ['upstream_pressure', 'Upstream pressure']] as const).map(([key, label]) => (
                    <SimpleGrid key={key} cols={{ base: 1, sm: 2 }}>
                      <TextInput label={`${label} calibration reference`} placeholder="e.g. certificate or record number"
                        value={cal[key].reference} onChange={(e) => { const v = e.currentTarget.value; setCal((c) => ({ ...c, [key]: { ...c[key], reference: v } })); setSaveNote(null); }} />
                      <Select label={`${label} readings`} data={CAL_STATUS} value={cal[key].status} allowDeselect={false}
                        onChange={(v) => { setCal((c) => ({ ...c, [key]: { ...c[key], status: (v ?? 'unknown') as CalStatus } })); setSaveNote(null); }} />
                    </SimpleGrid>
                  ))}
                </Stack>
              </Card>
            )}
          </Stack>
        </Grid.Col>

        {/* ---------------- right column (38%) ---------------- */}
        <Grid.Col span={{ base: 12, lg: 4.6 }}>
          <Stack gap="md">
            <Card withBorder aria-labelledby="h-validate">
              <Group justify="space-between" mb="xs">
                <Title order={4} id="h-validate">Validation</Title>
                <Button variant="light" onClick={runTest} loading={busy === 'test'} disabled={!ready || busy !== null}>Test source</Button>
              </Group>
              <Text size="xs" c="dimmed" mb="xs">Previews this draft. It does not replace the active configuration.</Text>
              {busy === 'test' && <Group gap="xs"><Loader size="xs" /><Text size="sm">Testing…</Text></Group>}
              {!res && busy !== 'test' && <Text size="sm" c="dimmed" data-testid="no-test">{srcMode ? 'Not tested yet. Select Test source.' : 'Choose a source to test.'}</Text>}
              {res && (
                <Stack gap="xs" data-testid="validation-results">
                  <Badge color={res.ok ? 'green' : 'red'} variant="light" size="lg">{res.ok ? 'Valid' : 'Has errors'}</Badge>
                  <SimpleGrid cols={2} spacing="xs">
                    <div><Text size="xs" c="dimmed">{res.summary.streaming ? 'Preview samples' : 'Rows / valid'}</Text>
                      <Text fw={600} data-testid="count-rows">{res.summary.streaming ? res.summary.n_valid : `${res.summary.n_rows ?? '—'} / ${res.summary.n_valid}`}</Text></div>
                    <div><Text size="xs" c="dimmed">Invalid rows</Text><Text fw={600} c={res.summary.n_invalid_rows ? 'red' : undefined} data-testid="count-invalid">{res.summary.n_invalid_rows}</Text></div>
                    <div><Text size="xs" c="dimmed">Missing values</Text><Text fw={600} c={res.summary.n_missing_values ? 'red' : undefined}>{res.summary.n_missing_values}</Text></div>
                    <div><Text size="xs" c="dimmed">First source time</Text><Text size="xs" fw={600}>{res.summary.first_source_timestamp_utc ?? (res.summary.first_elapsed_s !== null ? `${fmtNum(res.summary.first_elapsed_s, 1)} s elapsed` : '—')}</Text></div>
                    <div><Text size="xs" c="dimmed">Last source time</Text><Text size="xs" fw={600}>{res.summary.last_source_timestamp_utc ?? (res.summary.last_elapsed_s !== null ? `${fmtNum(res.summary.last_elapsed_s, 1)} s elapsed` : '—')}</Text></div>
                  </SimpleGrid>
                </Stack>
              )}
              {issues.length > 0 && <div style={{ marginTop: 8 }}><IssueList issues={issues} /></div>}
            </Card>

            <Card withBorder aria-labelledby="h-preview">
              <Title order={4} id="h-preview" mb="xs">Data preview</Title>
              {!res?.preview.length && <Text size="sm" c="dimmed">No preview yet. Test a valid source to see normalized readings.</Text>}
              {!!res?.preview.length && (
                <Stack gap="xs">
                  {res.last_sample && (
                    <Alert color="blue" variant="light" p="xs" data-testid="latest-sample">
                      <Text size="xs" fw={600}>Most recent normalized sample</Text>
                      <Text size="sm">{fmtTime(res.last_sample)} · {fmtNum(res.last_sample.rail_temperature_c)} °C · {fmtNum(res.last_sample.upstream_pressure_bar)} bar ({res.last_sample.pressure_basis})</Text>
                    </Alert>
                  )}
                  <div style={{ overflowX: 'auto' }}>
                    <Table withTableBorder style={{ fontSize: 12 }} aria-label="Normalized data preview">
                      <Table.Thead><Table.Tr><Table.Th>Source time</Table.Th><Table.Th>T (°C)</Table.Th><Table.Th>P (bar)</Table.Th><Table.Th>Basis</Table.Th><Table.Th>Origin</Table.Th></Table.Tr></Table.Thead>
                      <Table.Tbody>
                        {res.preview.map((s, i) => (
                          <Table.Tr key={i}>
                            <Table.Td>{fmtTime(s)}</Table.Td>
                            <Table.Td>{fmtNum(s.rail_temperature_c)}</Table.Td>
                            <Table.Td>{fmtNum(s.upstream_pressure_bar)}</Table.Td>
                            <Table.Td>{s.pressure_basis}</Table.Td>
                            <Table.Td><Badge size="xs" color={s.kind === 'simulated' ? 'yellow' : 'blue'}>{s.kind === 'simulated' ? 'SIMULATED' : 'IMPORTED'}</Badge></Table.Td>
                          </Table.Tr>
                        ))}
                      </Table.Tbody>
                    </Table>
                  </div>
                  {res.preview_truncated && <Text size="xs" c="dimmed">First and last rows shown.</Text>}
                  {res.preview[0]?.raw && (
                    <Text size="xs" c="dimmed">Original first-row values: T {res.preview[0].raw.temperature} {csv.temperature_unit}, P {res.preview[0].raw.pressure} {csv.pressure_unit}.</Text>
                  )}
                </Stack>
              )}
            </Card>
          </Stack>
        </Grid.Col>
      </Grid>

      {/* ---------------- active configuration ---------------- */}
      <Card withBorder aria-labelledby="h-active" data-testid="active-config">
        <Group justify="space-between" mb="xs">
          <Title order={4} id="h-active">Active configuration</Title>
          {active ? (
            <Button component={Link} to="/pt-trajectory" leftSection={<IconRoute size={16} />}>Open P-T Trajectory</Button>
          ) : (
            <Button leftSection={<IconRoute size={16} />} disabled>Open P-T Trajectory</Button>
          )}
        </Group>
        {!source.initialized && <Group gap="xs"><Loader size="xs" /><Text size="sm">Loading the active configuration…</Text></Group>}
        {source.initialized && !active && <Text size="sm" c="dimmed" data-testid="no-active">No configuration is active. Save one to start a stream or load a file.</Text>}
        {active && (
          <SimpleGrid cols={{ base: 1, sm: 2, lg: 3 }}>
            <div><Text size="xs" c="dimmed">Saved revision</Text><Text fw={700} data-testid="active-revision">Revision {active.revision}</Text>
              <Text size="xs" c="dimmed">activated {active.activated_utc ?? active.created_utc}</Text></div>
            <div><Text size="xs" c="dimmed">Source</Text>
              <Text fw={600}>{active.mode === 'SIMULATION' ? 'Simulation (generated signals)' : active.mode === 'LAB_CONTROLLER' ? 'Lab Controller instrument readbacks' : `Imported CSV · ${active.config.source.filename}`}</Text>
              {active.mode === 'CSV_IMPORT' && <Text size="xs" c="dimmed">{active.n_samples} samples · sha256 {active.config.source.sha256?.slice(0, 12)}…</Text>}</div>
            <div><Text size="xs" c="dimmed">Channel mapping</Text>
              <Text size="sm">Time ← <Code>{active.config.channel_mapping.time}</Code></Text>
              <Text size="sm">Rail T ← <Code>{active.config.channel_mapping.rail_temperature}</Code> ({active.config.source_units.temperature} → °C)</Text>
              <Text size="sm">Upstream P ← <Code>{active.config.channel_mapping.upstream_pressure}</Code> ({active.config.source_units.pressure} → bar)</Text></div>
            <div><Text size="xs" c="dimmed">Timestamp basis</Text>
              <Text size="sm">{active.config.timestamp_basis.kind === 'elapsed'
                ? `Elapsed time (${active.config.timestamp_basis.unit})`
                : `Absolute timestamps, stored as UTC${active.config.timestamp_basis.timezone_for_naive ? ` (offset-less values read as ${active.config.timestamp_basis.timezone_for_naive})` : ''}`}</Text></div>
            <div><Text size="xs" c="dimmed">Pressure basis</Text>
              <Text size="sm" fw={600}>{active.config.pressure_basis}</Text>
              <Text size="xs" c={active.config.equilibrium_gate.usable ? 'green' : 'orange'}>{active.config.equilibrium_gate.reason}</Text></div>
            <div><Text size="xs" c="dimmed">Calibration references</Text>
              {Object.entries(active.config.calibration).map(([k, v]) => (
                <Text size="sm" key={k}>{k.replace('_', ' ')}: {v.reference || 'none recorded'} · {v.status.replace('_', ' ')}</Text>
              ))}
              <Text size="xs" c="dimmed">No correction is applied by this app.</Text></div>
          </SimpleGrid>
        )}
      </Card>

      <Accordion variant="contained">
        <Accordion.Item value="ref">
          <Accordion.Control>Reference: instruments and channel definitions</Accordion.Control>
          <Accordion.Panel>
            <Stack gap="sm">
              <Table striped>
                <Table.Thead><Table.Tr><Table.Th>Instrument</Table.Th><Table.Th>State</Table.Th><Table.Th>Details</Table.Th></Table.Tr></Table.Thead>
                <Table.Tbody>
                  {instruments.map((st) => (
                    <Table.Tr key={st.id}>
                      <Table.Td><Text fw={500} size="sm">{st.name}</Text></Table.Td>
                      <Table.Td><Badge color={st.state === 'connected' ? 'green' : ['simulated', 'replay'].includes(st.state) ? 'blue' : 'red'} variant="light">{st.state}</Badge></Table.Td>
                      <Table.Td><Text size="xs">{st.detail ?? '—'}</Text></Table.Td>
                    </Table.Tr>
                  ))}
                </Table.Tbody>
              </Table>
              <Table striped>
                <Table.Thead><Table.Tr><Table.Th>Channel</Table.Th><Table.Th>Unit</Table.Th><Table.Th>Description</Table.Th><Table.Th>Type / uncertainty</Table.Th></Table.Tr></Table.Thead>
                <Table.Tbody>
                  {Object.entries(channels).map(([key, ch]) => (
                    <Table.Tr key={key}>
                      <Table.Td><Code>{key}</Code></Table.Td>
                      <Table.Td>{ch.unit}{ch.pressure_reference ? ` (${ch.pressure_reference})` : ''}</Table.Td>
                      <Table.Td><Text size="sm">{ch.description}</Text></Table.Td>
                      <Table.Td>{ch.kind}{ch.uncertainty_note ? ` — ${ch.uncertainty_note}` : ''}</Table.Td>
                    </Table.Tr>
                  ))}
                </Table.Tbody>
              </Table>
              <Text size="xs" c="dimmed">
                Existing laboratory hardware (owner-confirmed, not individually verified): a Teledyne ISCO CO₂ feed pump (D-Series controller; head model unconfirmed), Equilibar ZF1SNN8 BPR,
                2× WIKA A-10 transducers, NI cDAQ-9171, HORIBA LabRAM HR Evolution (LabSpec 6), TE Technology controller. See config/equipment.yaml.
              </Text>
            </Stack>
          </Accordion.Panel>
        </Accordion.Item>
      </Accordion>
    </Stack>
  );
}
