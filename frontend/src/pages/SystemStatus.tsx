/** System Status page — architecture overview and diagnostics. */
import { useEffect, useState } from 'react';
import { Stack, Title, Grid, Card, Text, Badge, Group, Code, Table, Alert } from '@mantine/core';
import { IconServer, IconAlertTriangle } from '@tabler/icons-react';
import { get } from '../utils/api';

interface StatusResponse {
  mode: string;
  version: string;
  uptime_s?: number;
  channels: number;
  bus_running: boolean;
}

export function SystemStatus() {
  const [status, setStatus] = useState<StatusResponse | null>(null);

  useEffect(() => {
    const fetch = async () => {
      try {
        const s = await get<StatusResponse>('/api/status');
        setStatus(s);
      } catch { /* ignore */ }
    };
    fetch();
    const id = setInterval(fetch, 5000);
    return () => clearInterval(id);
  }, []);

  return (
    <Stack gap="md">
      <Title order={3}>System Status</Title>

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
                      <Badge color={status.bus_running ? 'green' : 'red'}>
                        {status.bus_running ? 'Yes' : 'No'}
                      </Badge>
                    </Table.Td>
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
                <strong>LabVIEW / NI DAQ Bridge:</strong> Reads T/P/flow from the existing
                LabVIEW programme (cDAQ-9171) via shared file export. Read-only — does not
                send commands to the DAQ.
              </Text>
              <Text size="xs">
                <strong>Raman (LabSpec 6):</strong> File-based integration — watches the
                LabSpec export directory for new .txt/.spc spectra. No automation API.
              </Text>
              <Text size="xs">
                <strong>Pumps (ISCO 65DM):</strong> RS-232 serial read-only queries for
                pressure, flow, and volume. Setpoints remain on the pump front panel.
              </Text>
              <Text size="xs">
                <strong>TEC Controller:</strong> RS-485 read-only (COM9, addr 99) for
                temperature setpoint, sensor reading, output %. Model and protocol unverified.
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
            </Stack>
          </Card>
        </Grid.Col>
      </Grid>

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
