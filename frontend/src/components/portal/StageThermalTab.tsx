/** Stage thermal: what the recorded temperatures say about the cooling stage (thermal identification) and about the
 * capillary itself (heat-release onset from a probe on its wall). Both are computed from what the run recorded; nothing is
 * sent to any instrument. */
import { useEffect, useRef, useState } from 'react';
import { Alert, Badge, Card, Group, Loader, SimpleGrid, Stack, Switch, Table, Text, Title } from '@mantine/core';
import uPlot from 'uplot';
import 'uplot/dist/uPlot.min.css';
import { portalApi } from '../../utils/portalApi';
import type { HeatRelease, Nucleation, NucleationGroup, ThermalCombined, ThermalIdentification } from '../../types/portal';

const f = (v: number | null | undefined, d = 1, unit = '') => (v === null || v === undefined ? '—' : `${v.toFixed(d)}${unit}`);

function Stat({ label, value, hint }: { label: string; value: string; hint?: string }) {
  return (
    <div>
      <Text size="xs" c="dimmed">{label}</Text>
      <Text fw={600}>{value}</Text>
      {hint && <Text size="xs" c="dimmed">{hint}</Text>}
    </div>
  );
}

function ThermalIdCard({ recKey }: { recKey: string }) {
  const [d, setD] = useState<ThermalIdentification | null>(null);
  const [err, setErr] = useState<string | null>(null);
  useEffect(() => {
    let alive = true;
    void portalApi.thermalId(recKey).then((r) => { if (!alive) return; if (r.ok) setD(r.data); else setErr(r.error.error); });
    return () => { alive = false; };
  }, [recKey]);
  if (err) return <Alert color="red">{err}</Alert>;
  if (!d) return <Loader size="sm" />;
  const unit = d.channels?.drive_unit ?? '';
  const p = d.plant;
  return (
    <Card withBorder data-testid="thermal-id">
      <Group justify="space-between" mb="xs">
        <Title order={4}>Stage thermal identification</Title>
        {d.simulated && <Badge color="gray">simulated</Badge>}
      </Group>
      {!d.available ? <Text c="dimmed">{d.reason}</Text> : (
        <Stack gap="sm">
          <Text size="sm" c="dimmed">{d.sensor_note} Every setpoint change in the record is analysed as a step test; the plant model is fitted to all of the record where the controller drive varies.</Text>
          <Title order={5}>Plant model</Title>
          {p?.usable ? (
            <SimpleGrid cols={{ base: 2, sm: 5 }}>
              <Stat label="Time constant τ" value={f(p.tau_s, 0, ' s')} hint={p.tau_rel_se != null ? `±${(p.tau_rel_se * 100).toFixed(1)} % (lower bound)` : undefined} />
              <Stat label={`Gain per ${unit || 'unit'} of drive`} value={f(p.gain_k_per_unit, 3, ' K')} hint="negative: more drive cools" />
              <Stat label="Free-running temperature" value={f(p.t_free_c, 1, ' °C')} hint="with no drive" />
              <Stat label="Transport delay" value={f(p.delay_s, 1, ' s')} />
              <Stat label="Fit R²" value={f(p.r2, 3)} hint={`${p.n_points} points`} />
            </SimpleGrid>
          ) : <Text size="sm" c="dimmed" data-testid="plant-reason">{p?.reason ?? 'No fit.'}</Text>}
          <Title order={5}>Setpoint steps</Title>
          {d.steps && d.steps.length ? (
            <Table striped withTableBorder fz="sm">
              <Table.Thead><Table.Tr>
                <Table.Th>At</Table.Th><Table.Th>Setpoint</Table.Th><Table.Th>Step</Table.Th><Table.Th>Dead time</Table.Th><Table.Th>t63</Table.Th>
                <Table.Th>Rise 10–90 %</Table.Th><Table.Th>Overshoot</Table.Th><Table.Th>Settling</Table.Th><Table.Th>Steady error</Table.Th><Table.Th>Holding drive</Table.Th>
              </Table.Tr></Table.Thead>
              <Table.Tbody>
                {d.steps.map((s) => (
                  <Table.Tr key={s.at_s}>
                    <Table.Td>{f(s.at_s, 0, ' s')}</Table.Td><Table.Td>{f(s.setpoint_c, 2, ' °C')}</Table.Td><Table.Td>{f(s.step_k, 2, ' K')}</Table.Td>
                    <Table.Td>{f(s.dead_time_s, 1, ' s')}</Table.Td><Table.Td>{f(s.t63_s, 1, ' s')}</Table.Td><Table.Td>{f(s.rise_10_90_s, 1, ' s')}</Table.Td>
                    <Table.Td>{f(s.overshoot_pct, 1, ' %')}</Table.Td>
                    <Table.Td>{s.settled ? f(s.settling_s, 0, ' s') : 'not settled'} <Text span size="xs" c="dimmed">(±{f(s.settling_band_k, 2)} K)</Text></Table.Td>
                    <Table.Td>{f(s.steady_error_k, 3, ' K')}</Table.Td><Table.Td>{s.steady_drive === null ? '—' : `${s.steady_drive.toFixed(2)} ${unit}`}</Table.Td>
                  </Table.Tr>
                ))}
              </Table.Tbody>
            </Table>
          ) : <Text size="sm" c="dimmed">No setpoint step of at least 0.5 K in this run.</Text>}
          <Title order={5}>Heat leak</Title>
          {d.heat_leak?.usable ? (
            <Text size="sm" data-testid="heat-leak">
              Holding the stage costs {f(Math.abs(d.heat_leak.drive_per_k ?? 0), 3)} {unit} of drive per kelvin below {f(d.heat_leak.zero_drive_c, 1, ' °C')} (the free-running temperature),
              from {d.heat_leak.n_setpoints} settled setpoints. Converting to watts needs the module's characteristics, which are not recorded.
            </Text>
          ) : <Text size="sm" c="dimmed">{d.heat_leak?.reason}</Text>}
          <Text size="xs" c="dimmed">Reading noise {f(d.noise_k, 4, ' K')} · {d.n_samples} samples · {d.design_comparison?.note}</Text>
        </Stack>
      )}
    </Card>
  );
}

function CombinedCard() {
  const [sim, setSim] = useState(false);
  const [d, setD] = useState<ThermalCombined | null>(null);
  useEffect(() => {
    let alive = true;
    void portalApi.thermalCombined(sim).then((r) => { if (alive && r.ok) setD(r.data); });
    return () => { alive = false; };
  }, [sim]);
  const c = d?.combined;
  return (
    <Card withBorder data-testid="thermal-combined">
      <Group justify="space-between" mb="xs">
        <Title order={4}>All recorded runs</Title>
        <Switch size="xs" label="Include simulated runs" checked={sim} onChange={(e) => { setD(null); setSim(e.currentTarget.checked); }} />
      </Group>
      {!d ? <Loader size="sm" /> : d.n_with_data === 0 ? <Text size="sm" c="dimmed">No recorded run with stage temperature and setpoint yet.</Text> : (
        <Stack gap="xs">
          <SimpleGrid cols={{ base: 2, sm: 4 }}>
            <Stat label="Plant τ (median)" value={f(c?.plant_tau_s, 0, ' s')} hint={`${c?.n_plant_fits} fits`} />
            <Stat label="Delay (median)" value={f(c?.delay_s, 1, ' s')} />
            <Stat label="t63 (median)" value={f(c?.t63_s, 1, ' s')} hint={`${d.n_steps} steps`} />
            <Stat label="Settling (median)" value={f(c?.settling_s, 0, ' s')} />
          </SimpleGrid>
          <Text size="xs" c="dimmed">{d.n_with_data} of {d.n_runs} runs had usable records. Medians over runs and steps, so one unusual run does not dominate.</Text>
        </Stack>
      )}
    </Card>
  );
}

function ExcessChart({ data }: { data: HeatRelease }) {
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const el = ref.current;
    const pts = data.series ?? [];
    if (!el || !pts.length) return;
    const onset = data.first_event?.onset_s ?? null;
    const plot = new uPlot({
      width: el.clientWidth || 640, height: 220,
      scales: { x: { time: false } },
      axes: [{ label: 'Elapsed time since run start (s)', stroke: '#888', grid: { stroke: '#3333' } },
        { label: 'Capillary wall − cold block (K)', stroke: '#c92a2a', size: 60, grid: { stroke: '#3333' } }],
      series: [{ label: 'Elapsed' }, { label: 'Wall − block', stroke: '#c92a2a', width: 1.5 }],
      hooks: { draw: [(u) => {
        if (onset === null) return;
        const x = u.valToPos(onset, 'x', true);
        const ctx = u.ctx;
        ctx.save(); ctx.strokeStyle = '#2f9e44'; ctx.setLineDash([5, 4]); ctx.lineWidth = 2;
        ctx.beginPath(); ctx.moveTo(x, u.bbox.top); ctx.lineTo(x, u.bbox.top + u.bbox.height); ctx.stroke(); ctx.restore();
      }] },
    }, [pts.map((p) => p[0]), pts.map((p) => p[1])], el);
    return () => plot.destroy();
  }, [data]);
  return <div ref={ref} data-testid="heat-chart" />;
}

function HeatReleaseCard({ recKey }: { recKey: string }) {
  const [d, setD] = useState<HeatRelease | null>(null);
  const [err, setErr] = useState<string | null>(null);
  useEffect(() => {
    let alive = true;
    void portalApi.heatRelease(recKey).then((r) => { if (!alive) return; if (r.ok) setD(r.data); else setErr(r.error.error); });
    return () => { alive = false; };
  }, [recKey]);
  if (err) return <Alert color="red">{err}</Alert>;
  if (!d) return <Loader size="sm" />;
  const ev = d.first_event;
  return (
    <Card withBorder data-testid="heat-release">
      <Group justify="space-between" mb="xs">
        <Title order={4}>Heat-release onset (capillary probe)</Title>
        {d.simulated && <Badge color="gray">simulated</Badge>}
      </Group>
      {!d.available ? <Text size="sm" c="dimmed" data-testid="heat-reason">{d.reason}</Text> : (
        <Stack gap="sm">
          {ev ? (
            <SimpleGrid cols={{ base: 2, sm: 5 }} data-testid="heat-event">
              <Stat label="Onset" value={f(ev.onset_s, 1, ' s')} hint={`${f(ev.after_hold_start_s, 0, ' s')} into the hold`} />
              <Stat label="Peak warming" value={f(ev.peak_k, 3, ' K')} hint={`at ${f(ev.peak_s, 0, ' s')}`} />
              <Stat label="Signal / noise" value={f(ev.snr, 1)} />
              <Stat label="Warming integral" value={f(ev.area_k_s, 2, ' K·s')} hint={ev.ended ? `until ${f(ev.end_s, 0, ' s')}` : 'still warm at hold end'} />
              <Stat label="Events in run" value={String(d.n_events)} />
            </SimpleGrid>
          ) : (
            <Text size="sm" data-testid="heat-none">
              No heat release detected in {d.n_analysed} settled hold{d.n_analysed === 1 ? '' : 's'}.
              {d.detection_limit_k !== null && d.detection_limit_k !== undefined && ` A warming larger than ${d.detection_limit_k.toFixed(3)} K would have been detected.`}
              {d.reason ? ` ${d.reason}` : ''}
            </Text>
          )}
          <ExcessChart data={d} />
          <Text size="xs" c="dimmed">{d.method} Holds analysed: {d.n_analysed} of {d.n_holds}. {d.heat_note}</Text>
        </Stack>
      )}
    </Card>
  );
}

/** Share of cycles with no hydrate yet against time watched: a step curve with its 95 % band. */
function SurvivalChart({ group }: { group: NucleationGroup }) {
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const el = ref.current, s = group.survival;
    if (!el || !s || !s.steps.length) return undefined;
    const end = Math.max(s.steps[s.steps.length - 1].t, ...s.censored_times);
    const last = s.steps[s.steps.length - 1];
    const x = [0, ...s.steps.map((p) => p.t), ...(end > last.t ? [end] : [])];
    const col = (k: 's' | 'lo' | 'hi') => [1, ...s.steps.map((p) => p[k]), ...(end > last.t ? [last[k]] : [])];
    const stepped = uPlot.paths?.stepped?.({ align: 1 });
    const opts: uPlot.Options = {
      width: el.clientWidth || 600, height: 220, scales: { x: { time: false }, y: { range: [0, 1] } },
      axes: [{ label: 'Time watched (s)' }, { label: 'Share with no hydrate yet' }],
      series: [{ label: 'Watched (s)' }, { label: 'No hydrate yet', stroke: '#1c7ed6', width: 2, paths: stepped, points: { show: false } },
        { label: '95 % low', stroke: '#a5c8ea', width: 1, paths: stepped, points: { show: false } },
        { label: '95 % high', stroke: '#a5c8ea', width: 1, paths: stepped, points: { show: false } }],
      bands: [{ series: [3, 2], fill: 'rgba(28,126,214,0.12)' }],
    };
    const u = new uPlot(opts, [x, col('s'), col('lo'), col('hi')], el);
    const resize = () => u.setSize({ width: el.clientWidth || 600, height: 220 });
    window.addEventListener('resize', resize);
    return () => { window.removeEventListener('resize', resize); u.destroy(); };
  }, [group]);
  return <div ref={ref} data-testid="survival-chart" />;
}

const ci = (v: (number | null)[] | undefined, d = 0) => (v && (v[0] !== null || v[1] !== null) ? `95 %: ${f(v[0], d)} to ${v[1] === null ? 'not reached' : f(v[1], d)}` : undefined);

/** Automated nucleation cycles in this run. Shown only when the run has any. */
function NucleationCard({ recKey }: { recKey: string }) {
  const [d, setD] = useState<Nucleation | null>(null);
  const [err, setErr] = useState<string | null>(null);
  useEffect(() => {
    let alive = true;
    void portalApi.nucleation(recKey).then((r) => { if (!alive) return; if (r.ok) setD(r.data); else setErr(r.error.error); });
    return () => { alive = false; };
  }, [recKey]);
  if (err) return <Alert color="red">{err}</Alert>;
  if (!d?.available) return null;
  return (
    <>
      {d.groups.map((g) => (
        <Card withBorder key={JSON.stringify(g.program)} data-testid="nucleation">
          <Group justify="space-between" mb="xs">
            <Title order={4}>Nucleation cycling at {f(g.program.target_c, 1, ' °C')}</Title>
            {g.simulated && <Badge color="gray">simulated</Badge>}
          </Group>
          <Stack gap="sm">
            <SimpleGrid cols={{ base: 2, sm: 5 }}>
              <Stat label="Formed" value={String(g.n.nucleated)} hint={`${g.n.censored} with nothing formed`} />
              <Stat label="Not counted" value={String(g.n.void)} hint="formed before watching began" />
              <Stat label="Mean waiting time" value={f(g.rate?.mean_s, 0, ' s')} hint={ci(g.rate?.mean_ci)} />
              <Stat label="Median waiting time" value={f(g.survival?.median, 0, ' s')} hint={ci(g.survival?.median_ci)} />
              <Stat label="Weibull shape" value={f(g.weibull?.k, 2)} hint={ci(g.weibull?.k_ci, 2) ?? 'needs 3 formations'} />
            </SimpleGrid>
            {g.warnings.map((w) => <Alert key={w} color="orange" p="xs">{w}</Alert>)}
            {!!g.survival?.steps.length && <SurvivalChart group={g} />}
            <Text size="xs" c="dimmed">Subcooling {f(g.subcooling_k, 1, ' K')}. {g.subcooling_note} A shape of 1 means a constant nucleation rate, which the mean assumes.</Text>
          </Stack>
        </Card>
      ))}
    </>
  );
}

export function StageThermalTab({ recKey }: { recKey: string }) {
  return (
    <Stack>
      <NucleationCard recKey={recKey} />
      <HeatReleaseCard recKey={recKey} />
      <ThermalIdCard recKey={recKey} />
      <CombinedCard />
    </Stack>
  );
}
