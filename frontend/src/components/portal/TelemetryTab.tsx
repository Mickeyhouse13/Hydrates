import { useEffect, useState } from 'react';
import { Alert, Badge, Button, Card, Group, Loader, ScrollArea, Stack, Table, Text } from '@mantine/core';
import { portalApi } from '../../utils/portalApi';
import type { PortalTelemetry } from '../../types/portal';
import { PortalChart } from './PortalChart';
import { LabTelemetry } from './LabTelemetry';
import { fmtTs, SOURCE_COLOR } from './format';

const PAGE = 500;

/** Remounted by the parent (key) whenever the record or its data version changes, so state never needs resetting here. */
export function TelemetryTab({ recKey }: { recKey: string }) {
  const [t, setT] = useState<PortalTelemetry | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [rows, setRows] = useState<PortalTelemetry['samples']>([]);
  const [more, setMore] = useState(false);

  useEffect(() => {
    let alive = true;
    portalApi.telemetry(recKey).then((r) => {
      if (!alive) return;
      if (r.ok) { setT(r.data); setRows(r.data.samples); } else setErr(r.error.error);
    });
    return () => { alive = false; };
  }, [recKey]);

  const loadMore = async () => {
    setMore(true);
    const r = await portalApi.telemetry(recKey, rows.length, PAGE);
    setMore(false);
    if (r.ok) setRows((prev) => [...prev, ...r.data.samples]); else setErr(r.error.error);
  };

  if (err) return <Alert color="red" variant="light" data-testid="telemetry-error">{err}</Alert>;
  if (!t) return <Group gap="xs"><Loader size="xs" /><Text size="sm" c="dimmed">Loading this run's samples…</Text></Group>;

  const imported = t.source_mode === 'CSV_IMPORT';
  const lab = t.source_mode === 'LAB_CONTROLLER';
  const unknownBasis = t.pressure_basis === 'unknown' || !t.pressure_basis;
  const asTimestamp = t.time_basis.kind === 'source_timestamp';
  return (
    <Stack gap="sm" data-testid="telemetry-tab">
      <Group gap="xs">
        <Badge color={SOURCE_COLOR[t.source_mode] ?? 'gray'} variant="light" data-testid="telemetry-source">{t.label}</Badge>
        {t.bound_revision !== null && <Badge variant="outline" color="dark" data-testid="telemetry-revision">Setup revision {t.bound_revision}</Badge>}
        <Badge variant={unknownBasis ? 'filled' : 'light'} color={unknownBasis ? 'yellow' : 'gray'} data-testid="telemetry-pressure-basis">
          Pressure basis: {unknownBasis ? 'unknown' : t.pressure_basis}
        </Badge>
        <Badge variant="light" color="gray" data-testid="telemetry-time-basis">{asTimestamp ? 'Source timestamps' : 'Elapsed time'}</Badge>
      </Group>
      {lab ? <Text size="xs" c="dimmed" data-testid="telemetry-time-label">Time axis: {t.time_basis.label}. Units are shown per channel.</Text> : <Text size="xs" c="dimmed" data-testid="telemetry-time-label">
        Time axis: {t.time_basis.label}. Units: rail temperature in {t.units.rail_temperature}, upstream pressure in {t.units.upstream_pressure}
        {unknownBasis ? ' (the pressure basis — absolute or gauge — was not recorded, so it is shown as unknown)' : ''}.
      </Text>}
      {imported && <Alert color="indigo" variant="light">Review session of imported data: no new samples were recorded. These are the historical samples of the saved setup revision, with their original timestamps.</Alert>}
      {!imported && t.window && (
        <Text size="xs" c="dimmed">Recorded run window: {fmtTs(t.window.from_utc)} → {fmtTs(t.window.to_utc)}; samples of setup revision {t.bound_revision} only
          {t.excluded ? ` (${t.excluded.other_revision} of another revision and ${t.excluded.outside_window} outside the window were left out)` : ''}.</Text>
      )}
      {!t.available ? (
        <Alert color="yellow" variant="light" title="Telemetry unavailable" data-testid="telemetry-unavailable">{t.reason}</Alert>
      ) : t.n_samples === 0 ? (
        <Alert color="gray" variant="light" data-testid="telemetry-empty">This run has no samples inside its recorded window.</Alert>
      ) : lab ? (
        <>
          <Text size="xs" c="dimmed" data-testid="telemetry-count">{t.n_samples} samples</Text>
          <LabTelemetry t={t} rows={rows} />
          <Group gap="xs">
            <Text size="xs" c="dimmed">Showing {rows.length} of {t.n_samples}</Text>
            {rows.length < t.n_samples && <Button size="compact-xs" variant="light" loading={more} onClick={loadMore}>Load more</Button>}
          </Group>
        </>
      ) : (
        <>
          <Card withBorder p="sm"><PortalChart telemetry={t.chart ? { ...t, samples: t.chart } : t} /></Card>
          <Text size="xs" c="dimmed" data-testid="telemetry-count">{t.n_samples} samples{t.downsampled ? ` — the chart is reduced to ${t.chart_points} points (min/max kept per interval); the table and the package keep every sample` : ''}</Text>
          <Card withBorder p={0}>
            <ScrollArea h={240}>
              <Table striped stickyHeader fz="xs" data-testid="telemetry-table">
                <Table.Thead>
                  <Table.Tr>
                    <Table.Th>{asTimestamp ? 'Source timestamp (UTC)' : 'Elapsed since run start (s)'}</Table.Th>
                    <Table.Th>Rail T ({t.units.rail_temperature})</Table.Th>
                    <Table.Th>Upstream P ({t.units.upstream_pressure}, {unknownBasis ? 'unknown basis' : t.pressure_basis})</Table.Th>
                  </Table.Tr>
                </Table.Thead>
                <Table.Tbody>
                  {rows.map((s, i) => (
                    <Table.Tr key={i}>
                      <Table.Td>{asTimestamp ? (s.source_timestamp_utc ?? '—') : ((s.t_run_s ?? s.t_s) ?? NaN).toFixed(1)}</Table.Td>
                      <Table.Td>{s.rail_temperature_c?.toFixed(2) ?? '—'}</Table.Td>
                      <Table.Td>{s.upstream_pressure_bar?.toFixed(2) ?? '—'}</Table.Td>
                    </Table.Tr>
                  ))}
                </Table.Tbody>
              </Table>
            </ScrollArea>
          </Card>
          <Group gap="xs">
            <Text size="xs" c="dimmed" data-testid="telemetry-rows-shown">Showing {rows.length} of {t.n_samples}</Text>
            {rows.length < t.n_samples && <Button size="compact-xs" variant="light" loading={more} onClick={loadMore} data-testid="telemetry-load-more">Load more</Button>}
          </Group>
        </>
      )}
    </Stack>
  );
}
