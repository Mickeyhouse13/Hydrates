import { Alert, Badge, Card, Code, Grid, Group, List, Stack, Text, Title } from '@mantine/core';
import { useNavigate } from 'react-router-dom';
import type { PortalRecord } from '../../types/portal';
import type { EvidenceRef } from '../../types/eligibility';
import { EligibilityCard } from './EligibilityCard';
import { fmtDuration, fmtTs, STATUS_COLOR } from './format';

function Row({ label, value, testid }: { label: string; value: React.ReactNode; testid?: string }) {
  const empty = value === null || value === undefined || value === '';
  return (
    <Group gap="xs" wrap="nowrap" align="flex-start">
      <Text size="sm" c="dimmed" w={150} style={{ flexShrink: 0 }}>{label}</Text>
      <Text size="sm" data-testid={testid} c={empty ? 'dimmed' : undefined} style={{ minWidth: 0, wordBreak: 'break-word' }}>{empty ? 'Not recorded' : value}</Text>
    </Group>
  );
}

/** Keys already shown in their own rows (run, protocol, capillary card): not repeated under Conditions. */
const SHOWN_ELSEWHERE = new Set(['run_id', 'run_serial', 'protocol', 'protocol_version', 'capillary']);
const kv = (o: Record<string, unknown> | undefined | null) =>
  o && Object.keys(o).length
    ? Object.entries(o)
        .filter(([k, v]) => !SHOWN_ELSEWHERE.has(k) && v !== null && v !== undefined && v !== '')
        .map(([k, v]) => `${k.replace(/_/g, ' ')}: ${typeof v === 'object' ? JSON.stringify(v) : String(v)}`)
        .join('; ')
    : '';

export function SummaryTab({ rec }: { rec: PortalRecord }) {
  const s = rec.summary;
  const cal = Object.entries(s.calibration ?? {});
  const rs = s.review_summary;
  const nav = useNavigate();
  const key = rec.key;
  const toEvidence = (r: EvidenceRef) => nav(r.kind === 'moment' ? `/experiments/${key}?tab=review&at=${r.t}` : `/experiments/${key}?tab=review&focus=${encodeURIComponent(r.id ?? "")}`);
  return (
    <Stack gap="md" data-testid="summary-tab">
      {key && <EligibilityCard recKey={key} onEvidence={toEvidence} />}
      {rec.review.needs_review && (
        <Alert color="orange" variant="light" title="Needs review" data-testid="needs-review">
          {rec.review.open_flags} open flag{rec.review.open_flags === 1 ? '' : 's'}: {rec.annotations.filter((a) => a.open).map((a) => a.text).join(' · ')}
        </Alert>
      )}
      {rec.legacy && (
        <Alert color="gray" variant="light" title="Legacy record" data-testid="legacy-note">
          This record predates Run Control, so no protocol snapshot, bound setup revision or run timing were saved. What was recorded is shown below.
        </Alert>
      )}
      {rec.missing.filter((m) => m.item !== 'run_context').length > 0 && (
        <Alert color="yellow" variant="light" title="Unavailable for this record" data-testid="missing-items">
          <List size="sm" spacing={2}>{rec.missing.filter((m) => m.item !== 'run_context').map((m) => <List.Item key={m.item}>{m.reason}</List.Item>)}</List>
        </Alert>
      )}
      <Grid>
        <Grid.Col span={{ base: 12, md: 6 }}>
          <Card withBorder h="100%">
            <Title order={5} mb="xs">Protocol</Title>
            {s.protocol ? (
              <Stack gap={6}>
                <Row label="Template" value={`${s.protocol.id} — ${s.protocol.name}`} testid="summary-protocol" />
                <Row label="Protocol revision" value={s.protocol.version ? `v${s.protocol.version} (snapshot saved with the run)` : null} testid="summary-protocol-version" />
                <Row label="Parameters" value={kv(s.protocol.params)} />
                {s.protocol.historical_reference && <Text size="xs" c="orange">Historical reference only — not an approved MH-100 operating procedure.</Text>}
                <Text size="sm" c="dimmed" mt={4}>Steps</Text>
                <List size="sm" spacing={2} type="ordered" data-testid="summary-steps">
                  {s.protocol.steps.map((st) => (
                    <List.Item key={st.index}>
                      {st.title} <Badge size="xs" variant="light" color={st.status === 'completed' ? 'green' : st.status === 'skipped' ? 'orange' : 'gray'}>{st.status}</Badge>
                      {st.operator_confirmed ? <Text span size="xs" c="dimmed"> · confirmed</Text> : null}
                      {st.deviations ? <Text span size="xs" c="orange"> · deviation: {st.deviations}</Text> : null}
                    </List.Item>
                  ))}
                </List>
              </Stack>
            ) : <Text size="sm" c="dimmed" data-testid="summary-protocol-empty">No protocol snapshot is saved with this record.</Text>}
          </Card>
        </Grid.Col>
        <Grid.Col span={{ base: 12, md: 6 }}>
          <Card withBorder h="100%">
            <Title order={5} mb="xs">Setup and source</Title>
            {s.setup ? (
              <Stack gap={6}>
                <Row label="Source" value={rec.header.source_label} testid="summary-source" />
                <Row label="Stage revision" value={rec.stage_revision ? `${rec.stage_revision.id} — ${rec.stage_revision.label}, ${rec.stage_revision.n_files} files (planning only)` : null} testid="summary-stage-revision" />
                <Row label="Bound revision" value={`Revision ${s.setup.revision}`} testid="summary-revision" />
                <Row label="File" value={s.setup.filename} />
                <Row label="Pressure basis" value={s.setup.pressure_basis === 'unknown' ? 'unknown' : s.setup.pressure_basis} testid="summary-pressure-basis" />
                <Row label="Timestamp basis" value={s.setup.timestamp_basis ? kv(s.setup.timestamp_basis as Record<string, unknown>) : rec.header.source_mode === 'SIMULATION' ? 'Simulated: no source timestamps' : null} />
                <Row label="Config fingerprint" value={s.setup.config_hash ? <Code>{s.setup.config_hash.slice(0, 12)}</Code> : null} />
                {s.setup.differs_from_current_setup && (
                  <Alert color="blue" variant="light" data-testid="differs-from-current">
                    Instrument Setup now has {s.setup.active_revision === null ? 'no source' : `revision ${s.setup.active_revision}`} active. This record keeps using its own saved revision {s.setup.revision}.
                  </Alert>
                )}
              </Stack>
            ) : <Text size="sm" c="dimmed" data-testid="summary-setup-empty">No bound setup revision is saved with this record.</Text>}
            <Title order={6} mt="sm" mb={4}>Calibration references</Title>
            {cal.length ? (
              <Stack gap={2} data-testid="summary-calibration">
                {cal.map(([k, v]) => <Text size="sm" key={k}>{k.replace(/_/g, ' ')}: {v.reference || 'no reference'} <Badge size="xs" variant="light">{v.status ?? 'unknown'}</Badge></Text>)}
              </Stack>
            ) : <Text size="sm" c="dimmed" data-testid="summary-calibration-empty">No calibration references were recorded.</Text>}
          </Card>
        </Grid.Col>
        <Grid.Col span={{ base: 12, md: 6 }}>
          <Card withBorder h="100%">
            <Title order={5} mb="xs">Run timing</Title>
            <Stack gap={6}>
              <Row label="Status" value={rec.header.status ? <Badge color={STATUS_COLOR[rec.header.status] ?? 'gray'}>{rec.header.status.replace('_', ' ')}</Badge> : null} />
              <Row label="Created" value={s.timing.created_utc ? fmtTs(s.timing.created_utc) : null} />
              <Row label="Started" value={s.timing.started_utc ? fmtTs(s.timing.started_utc) : null} testid="summary-started" />
              <Row label="Ended" value={s.timing.ended_utc ? fmtTs(s.timing.ended_utc) : null} testid="summary-ended" />
              <Row label="Run elapsed" value={s.timing.elapsed_s !== null ? fmtDuration(s.timing.elapsed_s) : null} />
            </Stack>
          </Card>
        </Grid.Col>
        <Grid.Col span={{ base: 12, md: 6 }}>
          <Card withBorder h="100%">
            <Title order={5} mb="xs">Recorded metadata</Title>
            <Stack gap={6}>
              <Row label="Gas" value={s.meta.gas} testid="summary-gas" />
              <Row label="Liquid" value={s.meta.liquid} testid="summary-liquid" />
              <Row label="Capillary / stage" value={s.meta.capillary ? (s.meta.capillary.label || s.meta.capillary.id || kv(s.meta.capillary as Record<string, unknown>)) : null} testid="summary-capillary" />
              <Row label="Operator" value={s.meta.operator} />
              <Row label="Sample" value={kv(s.experiment?.sample)} />
              <Row label="Conditions" value={kv(s.experiment?.conditions)} />
              <Row label="Experiment notes" value={s.experiment?.notes} />
            </Stack>
          </Card>
        </Grid.Col>
      </Grid>
      {rs && (
        <Card withBorder data-testid="summary-review">
          <Title order={5} mb="xs">Imported-data review</Title>
          {rs.available ? (
            <Text size="sm" data-testid="review-summary-text">
              {rs.n_samples === 0 ? 'The saved revision contains zero samples.' : `Saved revision ${rs.source_revision}: ${rs.n_samples} imported samples`}
              {rs.first_source_timestamp_utc ? `, ${fmtTs(rs.first_source_timestamp_utc)} → ${fmtTs(rs.last_source_timestamp_utc)}` : ''}
              {rs.rail_temperature_c ? `; rail ${rs.rail_temperature_c.min.toFixed(2)}–${rs.rail_temperature_c.max.toFixed(2)} °C` : ''}
              {rs.upstream_pressure_bar ? `; upstream ${rs.upstream_pressure_bar.min.toFixed(2)}–${rs.upstream_pressure_bar.max.toFixed(2)} bar` : ''}.
              {' '}{rs.stored ? 'Summary stored when the review finished.' : 'Summary recomputed from the saved revision (none was stored with this run).'}
            </Text>
          ) : (
            <Alert color="yellow" variant="light" data-testid="review-summary-unavailable">Review summary unavailable: {rs.reason}</Alert>
          )}
        </Card>
      )}
    </Stack>
  );
}
