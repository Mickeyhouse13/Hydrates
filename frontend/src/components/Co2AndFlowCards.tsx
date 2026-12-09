/** Teledyne ISCO D-Series CO2 pump card and Bronkhorst independent-measurement card (Hydrodynamics, LIVE mode).
 * Both stay UNAVAILABLE until a verified read-only source publishes readings. ISCO PUMP pressure is its own reading and is never
 * reactor pressure; the Bronkhorst value is an independent measurement, never the Harvard pump-reported rate. Read-only: no controls. */
import { Badge, Card, Group, Stack, Text } from '@mantine/core';
import type { Sample, TelemetryFrame } from '../types';

const fmt = (s: Sample | undefined, d: number) => (!s || s.value === null || s.quality === 'missing' || s.quality === 'unsupported' ? '—' : s.value.toFixed(d));
const status = (s: Sample | undefined) => (!s || s.value === null || s.quality === 'missing' || s.quality === 'unsupported' ? 'unavailable' : s.quality === 'stale' ? 'stale' : 'live');
const BADGE: Record<string, string> = { unavailable: 'gray', stale: 'orange', live: 'green' };

function Field({ label, value, unit, id }: { label: string; value: string; unit: string; id: string }) {
  return (
    <Stack gap={0}>
      <Text size="xs" c="dimmed">{label}</Text>
      <Text size="lg" fw={700} data-testid={id}>{value} <Text span size="xs" c="dimmed">{unit}</Text></Text>
    </Stack>
  );
}

export function Co2PumpCard({ frame }: { frame: TelemetryFrame | null }) {
  if (!frame || frame.mode !== 'LIVE') return null;
  const p = frame.values['isco_co2_pressure_bar'], r = frame.values['isco_co2_rate_ul_min'], v = frame.values['isco_co2_volume_ul'];
  const st = status(p) === 'live' || status(r) === 'live' || status(v) === 'live' ? 'live' : [p, r, v].some((x) => status(x) === 'stale') ? 'stale' : 'unavailable';
  return (
    <Card withBorder p="sm" data-testid="co2-pump-card" data-status={st}>
      <Group justify="space-between" mb="xs">
        <Text fw={600} size="sm">Teledyne ISCO D-Series · CO₂ pump (read-only)</Text>
        <Badge color={BADGE[st]} variant={st === 'live' ? 'light' : 'filled'}>{st}</Badge>
      </Group>
      <Group gap="xl" align="flex-start">
        <Field id="co2-pressure" label="CO₂ pump pressure (pump read-back, not reactor pressure)" value={fmt(p, 1)} unit="bar" />
        <Field id="co2-rate" label="CO₂ pump rate" value={fmt(r, 3)} unit="µL/min" />
        <Field id="co2-volume" label="CO₂ pump volume" value={fmt(v, 3)} unit="µL" />
      </Group>
      {st === 'unavailable' && (
        <Text size="xs" c="dimmed" mt="xs" data-testid="co2-unavailable">
          Unavailable: no verified read-only ISCO interface yet (pump-head model, controller channel and PC connection are unconfirmed).
          Refill, run, hold and stop stay on the local controller. Units shown are placeholders until a real reply is verified.
        </Text>
      )}
    </Card>
  );
}

export function BronkhorstCard({ frame }: { frame: TelemetryFrame | null }) {
  if (!frame || frame.mode !== 'LIVE') return null;
  const s = frame.values['bronkhorst_water_mass_flow'];
  const st = status(s);
  return (
    <Card withBorder p="sm" data-testid="bronkhorst-card" data-status={st}>
      <Group justify="space-between" mb="xs">
        <Text fw={600} size="sm">Bronkhorst water mass flow · independent measurement</Text>
        <Badge color={BADGE[st]} variant={st === 'live' ? 'light' : 'filled'}>{st}</Badge>
      </Group>
      <Field id="bronkhorst-flow" label="Measured water mass flow" value={fmt(s, 3)} unit="g/h" />
      <Text size="xs" c="dimmed" mt="xs">
        Recorded separately from the Harvard pump-reported rate.
        {st === 'unavailable' && ' Unavailable until a Bronkhorst meter on the water line is connected and reporting g/h.'}
      </Text>
    </Card>
  );
}
