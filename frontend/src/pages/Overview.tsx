/** Overview dashboard — key indicators at a glance. */
import { Grid, Card, Title, Text, Group, Stack, Badge } from '@mantine/core';
import { SampleDisplay } from '../components/SampleDisplay';
import { TimeChart } from '../components/TimeChart';
import type { Series } from '../components/TimeChart';
import type { TelemetryFrame, InstrumentStatus } from '../types';
import { useEffect, useMemo, useState } from 'react';
import { framesInRunWindow } from '../utils/runWindow';
import { get } from '../utils/api';
import { RunContextBadge } from '../components/RunContextBadge';
import type { LabRun } from '../types/runControl';

const TEMP_SERIES: Series[] = [
  { label: 'T rail', unit: '°C', color: '#e03131', channel: 't_rail_c' },
  { label: 'T eq', unit: '°C', color: '#1c7ed6', channel: 't_eq_c' },
];
const PRESSURE_SERIES: Series[] = [
  { label: 'P upstream', unit: 'bar', color: '#f08c00', channel: 'p_up_bar' },
  { label: 'dP', unit: 'mbar', color: '#ae3ec9', channel: 'dp_mbar' },
];

interface Props {
  frames: TelemetryFrame[];
  mode: string;
  /** shared run context (Protocols & Run Control) */
  run?: LabRun | null;
}

export function Overview({ frames: allFrames, run }: Props) {
  const [windowed, setWindowed] = useState(true);
  const frames = useMemo(() => (windowed ? framesInRunWindow(allFrames, run) : allFrames), [allFrames, run, windowed]);
  const [instruments, setInstruments] = useState<InstrumentStatus[]>([]);
  const latest = frames.length > 0 ? frames[frames.length - 1] : null;

  useEffect(() => {
    get<{ mode: string; instruments: InstrumentStatus[] }>('/api/instruments').then((r) => setInstruments(r.instruments)).catch(() => {});
  }, []);

  return (
    <Stack gap="md">
      <Title order={3}>Overview</Title>
      <RunContextBadge run={run ?? null} windowed={windowed} onWindowedChange={setWindowed} />
      <Text size="xs" c="dimmed" data-testid="run-window-info" data-count={frames.length}
        data-revisions={[...new Set(frames.map((f) => f.config_revision ?? 'none'))].sort().join(',')}
        data-first-ms={frames.length && frames[0].sampled_wall_unix_s != null ? Math.round(frames[0].sampled_wall_unix_s * 1000) : ''}
        data-last-ms={frames.length && frames[frames.length - 1].sampled_wall_unix_s != null ? Math.round(frames[frames.length - 1].sampled_wall_unix_s! * 1000) : ''}>
        {windowed && run?.started_utc
          ? (frames.length === 0 ? `No samples of run ${run.run_id}'s source revision in its window yet.` : `Showing ${frames.length} samples of run ${run.run_id}'s window`)
          : `Showing ${frames.length} samples (all data)`}
      </Text>

      {/* Key values */}
      <Grid>
        {['t_rail_c', 'p_up_bar', 'dp_mbar', 'q_ch4_sccm', 'q_h2o_ul_min'].map((ch) => {
          const sample = latest?.values[ch] ?? null;
          return (
            <Grid.Col key={ch} span={{ base: 6, sm: 4, md: 2 }}>
              <SampleDisplay
                sample={sample}
                label={ch.replace(/_/g, ' ')}
              />
            </Grid.Col>
          );
        })}
      </Grid>

      {/* Charts */}
      <Grid>
        <Grid.Col span={{ base: 12, md: 6 }}>
          <Card withBorder p="sm">
            <TimeChart frames={frames} series={TEMP_SERIES} title="Temperature" />
          </Card>
        </Grid.Col>
        <Grid.Col span={{ base: 12, md: 6 }}>
          <Card withBorder p="sm">
            <TimeChart frames={frames} series={PRESSURE_SERIES} title="Pressure" />
          </Card>
        </Grid.Col>
      </Grid>

      {/* Instrument status */}
      <Card withBorder p="sm">
        <Title order={5} mb="xs">Instruments</Title>
        <Group gap="sm" wrap="wrap">
          {instruments.map((st) => (
            <Badge
              key={st.id}
              color={st.state === 'connected' ? 'green' : ['simulated', 'replay'].includes(st.state) ? 'blue' : 'red'}
              variant="light"
              size="lg"
            >
              {st.name}: {st.state}
            </Badge>
          ))}
          {instruments.length === 0 && (
            <Text size="sm" c="dimmed">Loading instrument status…</Text>
          )}
        </Group>
      </Card>
    </Stack>
  );
}
