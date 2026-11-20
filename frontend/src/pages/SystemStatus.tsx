/** System Status page — architecture overview and diagnostics.
 *
 * Audit fix, 2026-11-17: this page used to declare its OWN local `StatusResponse` interface with fields
 * (`version`, `channels`, `bus_running`) that did not match what `/api/status` actually returns -- the
 * correct shape already existed as the shared `StatusResponse` type in `../types` (used elsewhere), this
 * page just never imported it. Backend/api.py now also returns `version`/`channels` (it did not before),
 * closing the other half of the gap. The "Integration Architecture" card's per-instrument text was also
 * a hand-written, point-in-time description (e.g. a flatly stale "TEC Controller ... RS-485 ... Model and
 * protocol unverified" line) that drifted out of sync with the backend as the adapters were implemented.
 * It is replaced below with a "Live Instrument Status" card generated from `status.instruments` -- each
 * adapter's own `detail` string, not a paraphrase of it -- so this page can't silently go stale again. */
import { useEffect, useState } from 'react';
import { Stack, Title, Grid, Card, Text, Badge, Group, Code, Table, Alert } from '@mantine/core';
import { IconServer, IconAlertTriangle } from '@tabler/icons-react';
import { get } from '../utils/api';
import type { StageInterfaceStatus, StatusResponse } from '../types';

export function SystemStatus() {
  const [status, setStatus] = useState<StatusResponse | null>(null);
  const [stageInterface, setStageInterface] = useState<StageInterfaceStatus | null>(null);
  const [stageInterfaceUnavailable, setStageInterfaceUnavailable] = useState(false);

  useEffect(() => {
    let cancelled = false;
    const refresh = async () => {
      const [statusResult, stageResult] = await Promise.allSettled([
        get<StatusResponse>('/api/status'),
        get<StageInterfaceStatus>('/api/stage/interface-status'),
      ]);
      if (cancelled) return;

      if (statusResult.status === 'fulfilled') setStatus(statusResult.value);
      if (stageResult.status === 'fulfilled') {
        setStageInterface(stageResult.value);
        setStageInterfaceUnavailable(false);
      } else {
        setStageInterfaceUnavailable(true);
      }
    };
    refresh();
    const id = setInterval(refresh, 5000);
    return () => {
      cancelled = true;
      clearInterval(id);
    };
  }, []);

  return (
    <Stack gap="md">
      <Title order={3}>System Status</Title>

      {status?.recording_fault && (
        <Alert icon={<IconAlertTriangle size={16} />} color="red" variant="filled">
          <Text size="sm" fw={700}>Experiment recording failed and was stopped.</Text>
          <Text size="sm">{status.recording_fault}</Text>
        </Alert>
      )}

      <Alert icon={<IconAlertTriangle size={16} />} color="orange" variant="light">
        <Text size="sm" fw={600}>MONITORING ONLY</Text>
        <Text size="xs">
          This application provides monitoring and data visualization only.
          It does not control any hardware. Pump rates, BPR setpoints,
          pressure, and TEC temperature are set through their respective
          standalone controllers. Hardware interlocks operate independently
          of this web application.
        </Text>
      </Alert>

      <Grid>
        <Grid.Col span={{ base: 12, md: 6 }}>
          <Card withBorder p="sm">
            <Group mb="sm">
              <IconServer size={20} />
              <Title order={5}>Backend</Title>
            </Group>
            {status ? (
              <Table>
                <Table.Tbody>
                  <Table.Tr>
                    <Table.Td><Text size="sm" fw={500}>Version</Text></Table.Td>
                    <Table.Td><Code>{status.version}</Code></Table.Td>
                  </Table.Tr>
                  <Table.Tr>
                    <Table.Td><Text size="sm" fw={500}>Mode</Text></Table.Td>
                    <Table.Td><Badge>{status.mode}</Badge></Table.Td>
                  </Table.Tr>
                  <Table.Tr>
                    <Table.Td><Text size="sm" fw={500}>Channels</Text></Table.Td>
                    <Table.Td>{status.channels}</Table.Td>
                  </Table.Tr>
                  <Table.Tr>
                    <Table.Td><Text size="sm" fw={500}>Bus running</Text></Table.Td>
                    <Table.Td>
                      <Badge color={status.running ? 'green' : 'red'}>
                        {status.running ? 'Yes' : 'No'}
                      </Badge>
                    </Table.Td>
                  </Table.Tr>
                  <Table.Tr>
                    <Table.Td><Text size="sm" fw={500}>Ring buffer / WS clients</Text></Table.Td>
                    <Table.Td>{status.ring_size} / {status.ws_clients}</Table.Td>
                  </Table.Tr>
                </Table.Tbody>
              </Table>
            ) : (
              <Text c="dimmed">Connecting…</Text>
            )}
          </Card>
        </Grid.Col>

        <Grid.Col span={{ base: 12, md: 6 }}>
          <Card withBorder p="sm">
            <Title order={5} mb="sm">Integration Architecture</Title>
            <Stack gap="xs">
              <Text size="xs">
                <strong>Backend:</strong> FastAPI + uvicorn, async WebSocket broadcast,
                ring-buffer telemetry store, sqlite experiment metadata.
              </Text>
              <Text size="xs">
                <strong>LabVIEW / NI DAQ Bridge:</strong> Optional read-only CSV adapter is implemented;
                real cDAQ modules, LabVIEW export columns, timestamps and instrument calibration remain unverified.
              </Text>
              <Text size="xs">
                <strong>Raman (LabSpec 6):</strong> Parser handles .txt exports using a configured watch folder.
                Actual LabSpec export has not been verified; .spc and automation are unsupported.
              </Text>
              <Text size="xs">
                <strong>Pumps (ISCO 65DM):</strong> Read-only status via manufacturer protocol is planned,
                but pump serial adapter, COM ports and telemetry integration are not yet implemented.
              </Text>
              <Text size="xs">
                <strong>Frontend:</strong> React + TypeScript + Vite, Mantine UI,
                uPlot real-time charts, MJPEG video streaming.
              </Text>
              <Text size="xs">
                <strong>Physics Bridge:</strong> Connects to existing scientific code
                in src/mh100 for equilibrium calculations, Taylor flow analysis,
                and Raman classification.
              </Text>
              <Text size="xs" c="dimmed">
                Per-instrument status (TEC controller protocol family, DAQ, camera, Raman) is no longer
                described here as fixed prose — see the Live Instrument Status card, generated from each
                connected adapter's own status, so it can't drift out of sync with what's actually wired up.
              </Text>
            </Stack>
          </Card>
        </Grid.Col>
      </Grid>

      <Card withBorder p="sm">
        <Group justify="space-between" mb="xs">
          <Title order={5}>Custom Stage Interface Control</Title>
          <Badge color={stageInterface?.final_interface_ready ? 'green' : 'orange'}>
            {stageInterface?.release_state.replaceAll('_', ' ') ?? 'UNAVAILABLE'}
          </Badge>
        </Group>
        {stageInterface ? (
          <Stack gap="xs">
            <Text size="sm">
              Verified final interfaces: {stageInterface.required_interface_count - stageInterface.missing_required_interfaces.length}
              {' / '}{stageInterface.required_interface_count}
            </Text>
            {stageInterface.missing_required_interfaces.length > 0 ? (
              <Text size="xs">
                Open interfaces:{' '}
                {stageInterface.missing_required_interfaces.map((interfaceId) => (
                  <Code key={interfaceId} mr={4}>{interfaceId}</Code>
                ))}
              </Text>
            ) : null}
            {stageInterface.inadmissible_evidence_interfaces.length > 0 ? (
              <Text size="xs" c="red">
                Inadmissible evidence: {stageInterface.inadmissible_evidence_interfaces.join(', ')}
              </Text>
            ) : null}
            <Alert icon={<IconAlertTriangle size={16} />} color="orange" variant="light">
              <Text size="xs">{stageInterface.warning}</Text>
              <Text size="xs" fw={600}>
                Fabrication ready: no · Pressure or methane authorized: no
              </Text>
            </Alert>
          </Stack>
        ) : (
          <Text c={stageInterfaceUnavailable ? 'orange' : 'dimmed'} size="sm">
            {stageInterfaceUnavailable
              ? 'Interface registry unavailable from this backend; no readiness inference is permitted.'
              : 'Loading interface registry…'}
          </Text>
        )}
      </Card>

      <Card withBorder p="sm">
        <Title order={5} mb="xs">Live Instrument Status</Title>
        {status?.instruments.length ? (
          <Table>
            <Table.Thead>
              <Table.Tr>
                <Table.Th>Instrument</Table.Th>
                <Table.Th>Kind</Table.Th>
                <Table.Th>State</Table.Th>
                <Table.Th>Detail</Table.Th>
              </Table.Tr>
            </Table.Thead>
            <Table.Tbody>
              {status.instruments.map((inst) => (
                <Table.Tr key={inst.id}>
                  <Table.Td><Text size="sm" fw={500}>{inst.name}</Text></Table.Td>
                  <Table.Td><Badge size="sm" variant="light">{inst.kind}</Badge></Table.Td>
                  <Table.Td>
                    <Badge size="sm" color={inst.state === 'connected' ? 'green' : inst.state === 'simulated' || inst.state === 'replay' ? 'blue' : 'gray'}>
                      {inst.state}{inst.stale ? ' (stale)' : ''}
                    </Badge>
                  </Table.Td>
                  <Table.Td><Text size="xs" c="dimmed">{inst.detail || '—'}</Text></Table.Td>
                </Table.Tr>
              ))}
            </Table.Tbody>
          </Table>
        ) : (
          <Text c="dimmed" size="sm">Connecting…</Text>
        )}
      </Card>

      <Card withBorder p="sm">
        <Title order={5} mb="xs">Provenance System</Title>
        <Text size="sm" mb="xs">
          Every data value carries two tags:
        </Text>
        <Grid>
          <Grid.Col span={{ base: 12, md: 6 }}>
            <Text size="xs" fw={600}>Kind (data source)</Text>
            <Stack gap={2}>
              <Group gap="xs"><Badge size="xs" color="green">measured</Badge> <Text size="xs">From verified hardware</Text></Group>
              <Group gap="xs"><Badge size="xs" color="yellow">simulated</Badge> <Text size="xs">Synthetically generated</Text></Group>
              <Group gap="xs"><Badge size="xs" color="blue">estimated</Badge> <Text size="xs">Computed from other measurements</Text></Group>
              <Group gap="xs"><Badge size="xs" color="gray">inferred</Badge> <Text size="xs">Derived by model/algorithm</Text></Group>
            </Stack>
          </Grid.Col>
          <Grid.Col span={{ base: 12, md: 6 }}>
            <Text size="xs" fw={600}>Quality (data freshness)</Text>
            <Stack gap={2}>
              <Group gap="xs"><Badge size="xs" color="green">ok</Badge> <Text size="xs">Current and valid</Text></Group>
              <Group gap="xs"><Badge size="xs" color="yellow">stale</Badge> <Text size="xs">Older than 2× sample interval</Text></Group>
              <Group gap="xs"><Badge size="xs" color="red">missing</Badge> <Text size="xs">Channel not available</Text></Group>
              <Group gap="xs"><Badge size="xs" color="gray">unsupported</Badge> <Text size="xs">Hardware not connected</Text></Group>
            </Stack>
          </Grid.Col>
        </Grid>
      </Card>
    </Stack>
  );
}
