/** TE Technology log traces: "Control-sensor temperature" and "Temperature setpoint" as two labelled traces, with the
 * source and last update. Read-only. The control-sensor location is unconfirmed, so this is never labelled rail temperature.
 * Live frames while a run is monitored; the run's recorded, de-duplicated log rows when a recorded run is reopened. */
import { useEffect, useMemo, useState } from 'react';
import { Alert, Badge, Card, Group, Text } from '@mantine/core';
import { TimeChart, type Series } from './TimeChart';
import type { TelemetryFrame } from '../types';
import { portalApi, type TeLogGap, type TeLogRow } from '../utils/portalApi';

const SERIES: Series[] = [
  { label: 'Control-sensor temperature', unit: '°C', color: '#e8590c', channel: 'te_control_temp_c' },
  { label: 'Temperature setpoint', unit: '°C', color: '#1c7ed6', channel: 'te_setpoint_c' },
];

const rowsToFrames = (rows: TeLogRow[]): TelemetryFrame[] => {
  // Several log rows can arrive within one poll (same t_s): place them by the log's own timestamp when every row has one.
  const bySource = rows.length > 0 && rows.every((r) => r.source_unix_s != null);
  const xOf = (r: TeLogRow) => (bySource ? (r.source_unix_s as number) : (r.t_s ?? 0));
  const t0 = rows.length ? xOf(rows[0]) : 0;
  const mk = (ch: string, v: number, r: TeLogRow) => ({ t_s: r.t_s ?? 0, channel: ch, value: v, kind: 'measured', quality: r.quality ?? 'ok', source: r.source ?? '' });
  return rows.map((r) => ({ t_s: xOf(r) - t0, mode: 'LIVE', values: { te_control_temp_c: mk('te_control_temp_c', r.control_temperature_c, r),
    te_setpoint_c: mk('te_setpoint_c', r.setpoint_c, r) } }) as unknown as TelemetryFrame);
};

export function TeLogPanel({ frames, runKey }: { frames: TelemetryFrame[]; runKey: string | null }) {
  const [fetched, setFetched] = useState<{ key: string; rows: TeLogRow[]; gaps: TeLogGap[] } | null>(null);
  useEffect(() => {
    let alive = true;
    if (runKey) void portalApi.temperatureLog(runKey).then((r) => { if (alive && r.ok) setFetched({ key: runKey, rows: r.data.rows, gaps: r.data.gaps ?? [] }); });
    return () => { alive = false; };
  }, [runKey]);
  const recorded = fetched && fetched.key === runKey ? fetched.rows : null;
  const gaps = fetched && fetched.key === runKey ? fetched.gaps : [];

  const live = useMemo(() => frames.filter((f) => f.values['te_control_temp_c']), [frames]);
  const shown = useMemo(() => (recorded && recorded.length ? rowsToFrames(recorded) : live), [recorded, live]);
  const latest = live.length ? live[live.length - 1] : null;
  const c = latest?.values['te_control_temp_c'];
  const lastRow = recorded && recorded.length ? recorded[recorded.length - 1] : null;
  if (!shown.length && !c) return null;
  const quality = c?.quality;
  const last = c?.received_unix_s ?? lastRow?.receipt_unix_s ?? null;
  return (
    <Card withBorder p="sm" data-testid="te-log-panel" data-source={recorded?.length ? 'recorded' : 'live'} data-points={shown.length}>
      <Group justify="space-between" mb="xs">
        <Text fw={600} size="sm">TE Technology controller log (read-only)</Text>
        {!recorded?.length && (quality === 'stale' ? <Badge color="orange">stale</Badge> : quality === 'missing' || (c && c.value === null) ? <Badge color="gray">unavailable</Badge> : <Badge color="green" variant="light">live</Badge>)}
        {recorded?.length ? <Badge color="blue" variant="light">recorded run</Badge> : null}
      </Group>
      {gaps.length > 0 && (
        <Alert color="orange" variant="light" mb="xs" data-testid="te-log-gaps">
          {gaps.length} gap{gaps.length > 1 ? 's' : ''} recorded in this log: rows between the previous and next reading may be missing. {gaps[0].note}
        </Alert>
      )}
      <TimeChart frames={shown} series={SERIES} height={220} window={recorded?.length ? 1e9 : 300} />
      <Text size="xs" c="dimmed" data-testid="te-log-info">
        Source: {c?.source ?? lastRow?.source ?? 'TE software log'} · last update: {last ? new Date(last * 1000).toLocaleTimeString() : '—'}
        {' · '}Control-sensor temperature is the controller's sensor; its location is unconfirmed, so it is not shown as rail temperature.
      </Text>
    </Card>
  );
}
