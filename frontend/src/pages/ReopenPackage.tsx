/** Open Run Package: a run exported on another computer opens here READ-ONLY, with the same review, evidence, figures and
 *  analysis eligibility it was exported with. Everything shown comes from the package (checked against its SHA-256 manifest).
 *  On a lab computer nothing is added to the lab record. In home mode the run also joins the home workspace, where it opens in
 *  every analysis page and new work is saved beside it; the package itself stays as it was exported. */
import { useEffect, useMemo, useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import { Alert, Anchor, Badge, Button, Card, FileButton, Grid, Group, Stack, Table, Text, Title } from '@mantine/core';
import { IconFileZip } from '@tabler/icons-react';
import { packagesApi } from '../utils/packagesApi';
import type { PackageCheck, PackageFigure, ReopenedPackage, ReopenedSummary, WorkspaceResult } from '../types/packages';
import { EligibilityTable } from '../components/portal/EligibilityCard';
import { fmtTs } from '../components/portal/format';
import { PtStagePath } from '../components/run/PtStagePath';

const SERIES_COLORS = ['#2563eb', '#ea580c', '#0d9488', '#9333ea'];        // validated categorical order (light surface)
const VERDICT_COLOR: Record<string, string> = { onset_confirmed: 'green', no_onset: 'blue', inconclusive: 'yellow', invalid: 'red' };

/** `home`: this is the home workspace (the App knows; the lab record is never touched either way). */
export function ReopenPackage({ home = false, onRun }: {
  home?: boolean;
  /** home: the run just opened, so every other page starts from it */
  onRun?: (runId: string) => void;
}) {
  const [sp, setSp] = useSearchParams();
  const [list, setList] = useState<ReopenedSummary[] | null>(null);
  const chosen = sp.get('package') ?? (home ? (list?.find((p) => p.home?.added) ?? list?.[0])?.id ?? null : null);        // at home, start on the run added last
  const [pkg, setPkg] = useState<{ id: string; data: ReopenedPackage | null; error: string | null } | null>(null);
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState<{ color: string; text: string } | null>(null);
  const [tick, setTick] = useState(0);

  useEffect(() => {
    let alive = true;
    void packagesApi.list().then((r) => { if (alive) setList(r.ok && Array.isArray(r.data?.packages) ? r.data.packages : []); });
    return () => { alive = false; };
  }, [tick]);
  useEffect(() => {
    if (!chosen) return;
    let alive = true;
    void packagesApi.get(chosen).then((r) => { if (alive) setPkg({ id: chosen, data: r.ok ? r.data : null, error: r.ok ? null : r.error }); });
    return () => { alive = false; };
  }, [chosen]);
  const homeRun = pkg && pkg.id === chosen ? pkg.data?.home?.run_id ?? null : null;
  useEffect(() => { if (homeRun) onRun?.(homeRun); }, [homeRun, onRun]);
  const open = (id: string) => { const p = new URLSearchParams(sp); p.set('package', id); setSp(p, { replace: true }); };

  const upload = async (file: File | null) => {
    if (!file) return;
    setBusy(true); setMsg(null);
    const r = await packagesApi.reopen(file);
    setBusy(false);
    if (!r.ok) { setMsg({ color: 'red', text: home ? `${r.error} Nothing was added, and the runs already here were not changed.` : r.error }); return; }
    setMsg(r.data.workspace ? workspaceMessage(r.data.workspace) : { color: 'green', text: r.data.duplicate ? 'This package was already reopened; showing it.' : `Reopened ${file.name}: every evidence file matched the package manifest.` });
    setTick((t) => t + 1); open(r.data.package.id);
  };
  const cur = pkg && pkg.id === chosen ? pkg : null;

  return (
    <Stack gap="md" data-testid="reopen-package">
      <Title order={3}>Open Run Package</Title>
      <Text size="sm" c="dimmed">
        {home
          ? 'Open a run exported at the lab (Experimental Portal → run → Download run package). Every file is checked, then the run joins this home workspace: analyse it in any page and save new figures beside it. The package itself is never changed.'
          : "Open a run exported from another computer (Experimental Portal → run → Download run package). It opens read-only, exactly as exported: its review, evidence, figures and analysis eligibility. It is not added to this computer's lab record."}
      </Text>
      <Group>
        <FileButton onChange={(f) => void upload(f)} accept=".zip,application/zip">
          {(props) => <Button {...props} leftSection={<IconFileZip size={16} />} loading={busy} data-testid="reopen-choose">Choose a run package (.zip)</Button>}
        </FileButton>
      </Group>
      {msg && <Alert color={msg.color} variant="light" data-testid="reopen-message">{msg.text}</Alert>}
      <Grid>
        <Grid.Col span={{ base: 12, md: 3 }}>
          <Card withBorder p="sm">
            <Title order={6} mb={4}>{home ? 'Packages opened here' : 'Reopened on this computer'}</Title>
            {list && list.length === 0 && <Text size="xs" c="dimmed" data-testid="reopen-none">None yet.</Text>}
            <Stack gap={4}>
              {(list ?? []).map((p) => (
                <Anchor key={p.id} component="button" size="sm" ta="left" onClick={() => open(p.id)} fw={p.id === chosen ? 700 : 400} data-testid="reopen-item">
                  {p.run.serial ?? p.run.run_id ?? p.run.experiment_id}<Text span size="xs" c="dimmed"> · {p.run.title ?? ''} · {fmtTs(p.reopened_utc)}{p.home ? (p.home.added ? ' · in the workspace' : ' · read only') : ''}</Text>
                </Anchor>
              ))}
            </Stack>
          </Card>
        </Grid.Col>
        <Grid.Col span={{ base: 12, md: 9 }}>
          {cur?.error && <Alert color="red" variant="light">{cur.error}</Alert>}
          {cur?.data && <PackageView p={cur.data} />}
          {!chosen && <Text size="sm" c="dimmed">Choose a package to reopen, or one reopened before.</Text>}
        </Grid.Col>
      </Grid>
    </Stack>
  );
}

function workspaceMessage(w: WorkspaceResult): { color: string; text: string } {
  return { color: { added: 'green', already: 'blue', conflict: 'orange', not_portable: 'orange', damaged: 'red' }[w.status], text: [w.message, ...(w.notes ?? [])].join(' ') };
}

/** Where this package's run stands in the home workspace, and whether it still matches the package. */
function HomeCard({ p }: { p: ReopenedPackage }) {
  const h = p.home!;
  const [check, setCheck] = useState<PackageCheck | string | null>(null);
  const [busy, setBusy] = useState(false);
  const run = h.run_id ? encodeURIComponent(h.run_id) : '';
  const missing = h.dependencies.filter((d) => !d.in_workspace);
  const compare = async () => {
    setBusy(true);
    const r = await packagesApi.check(p.id);
    setBusy(false);
    setCheck(r.ok ? r.data : r.error);
  };
  return (
    <Card withBorder p="sm" data-testid="home-card">
      <Group justify="space-between" mb={4}>
        <Title order={6}>Home workspace</Title>
        <Badge color={h.added ? 'green' : 'orange'} variant="light">{h.added ? `Added ${fmtTs(h.added_utc!)}` : 'Not added'}</Badge>
      </Group>
      {!h.added && (
        <Text size="sm">{h.other_export_added
          ? 'Another export of this run is in the workspace, and this one holds a different record of it. It can be read below; the run in the workspace was not changed.'
          : 'This package can be read below, but its run is not in the workspace. Open the package again to see why.'}</Text>
      )}
      {h.added && (
        <Group gap="xs">
          <Button component={Link} size="compact-sm" to={`/experiments/${run}`} data-testid="home-open-run">Open the run</Button>
          <Button component={Link} size="compact-sm" variant="light" to={`/hydrate?run=${run}`}>Hydrate Growth</Button>
          <Button component={Link} size="compact-sm" variant="light" to={`/formation?run=${run}`}>Formation Kinetics</Button>
          <Button component={Link} size="compact-sm" variant="light" to={`/reactor-map?run=${run}`}>Reactor Map</Button>
          <Button component={Link} size="compact-sm" variant="light" to={`/kinetics?run=${run}`}>Figure Studio</Button>
          <Button size="compact-sm" variant="default" loading={busy} onClick={() => void compare()} data-testid="home-check">Check against the package</Button>
        </Group>
      )}
      {missing.length > 0 && (
        <Alert color="orange" variant="light" mt="xs" title="Runs that are not here" data-testid="home-missing">
          {missing.map((d) => (
            <Text size="xs" key={`${d.used_by}-${d.id}-${d.run_id}`}>
              {d.used_by === 'figure' ? `Figure “${d.title ?? d.id}”` : `Kinetics fit #${d.id}`} also uses {d.run_name ? `${d.run_name} (${d.run_id})` : d.run_id}. Open that run's package to draw it again; the data exported with it is below.
            </Text>
          ))}
        </Alert>
      )}
      {typeof check === 'string' && <Text size="xs" c="red" mt="xs">{check}</Text>}
      {check && typeof check !== 'string' && (
        <Alert mt="xs" variant="light" color={check.changed.length || check.eligibility_differs.length ? 'red' : 'green'} data-testid="home-check-result">
          <Text size="xs">{check.changed.length
            ? `${check.changed.length} of ${check.originals} original files differ from the package: ${check.changed.slice(0, 5).join(', ')}.`
            : `All ${check.originals} original files match the package${check.reviewed_here.length ? '; reviews made here were added after the exported ones' : ''}.`}</Text>
          <Text size="xs">{check.eligibility_differs.length
            ? check.eligibility_differs.map((d) => `${d.analysis.replace(/_/g, ' ')}: ${d.exported} when exported, ${d.here ?? 'not judged'} here`).join('; ')
            : 'Analysis eligibility is the same as when it was exported.'}</Text>
        </Alert>
      )}
    </Card>
  );
}

function PackageView({ p }: { p: ReopenedPackage }) {
  const final = p.onset?.final;
  return (
    <Stack gap="md" data-testid="reopen-view">
      <Card withBorder p="sm">
        <Group justify="space-between">
          <div>
            <Title order={4} data-testid="reopen-run">{p.run.serial ?? p.run.run_id}</Title>
            <Text size="sm">{p.run.title} · {p.run.status ?? 'status unknown'} · {p.run.source?.mode ?? 'source unknown'}{p.run.protocol ? ` · ${p.run.protocol.name}` : ''}</Text>
            <Text size="xs" c="dimmed">Exported {fmtTs(p.run.generated_utc)} · reopened {fmtTs(p.reopened_utc)} · package {p.package_sha256.slice(0, 12)}…</Text>
          </div>
          <Stack gap={4} align="flex-end">
            <Badge color="gray" variant="filled">{p.home ? 'Package as exported' : 'Read-only'}</Badge>
            <Badge color="green" variant="light" data-testid="reopen-integrity">Verified: {p.integrity.evidence_files_checked + (p.integrity.run_files_checked ?? 0)} files match the manifest</Badge>
          </Stack>
        </Group>
        {p.software && (
          <Text size="xs" c="dimmed" data-testid="reopen-software">Made with app {p.software.app}, {p.software.eligibility_rule}, {p.software.figure_recipe}; {Object.entries(p.software.libraries).filter(([, v]) => v).map(([k, v]) => `${k} ${v}`).join(', ')}</Text>
        )}
      </Card>
      {p.home && <HomeCard key={p.id} p={p} />}
      <Grid>
        <Grid.Col span={{ base: 12, lg: 6 }}>
          <Card withBorder p="sm" data-testid="reopen-review">
            <Title order={6} mb={4}>Review</Title>
            {p.review.verdicts.length === 0 && <Text size="xs" c="dimmed">No Run Review verdicts in this package.</Text>}
            {p.review.verdicts.map((v, i) => (
              <Group key={i} gap={6} wrap="nowrap" align="flex-start" data-testid="reopen-verdict">
                <Badge size="sm" color={VERDICT_COLOR[v.verdict] ?? 'gray'} variant="light">{v.verdict.replace('_', ' ')}</Badge>
                <Text size="xs">{v.outcome}: {v.reason} <Text span c="dimmed">({v.actor || 'reviewer'}, {fmtTs(v.utc)}){i < p.review.verdicts.length - 1 ? ' · superseded' : ''}</Text></Text>
              </Group>
            ))}
            {final && <Text size="xs" mt={6} data-testid="reopen-onset">{final.source === 'automatic' ? 'Automatic Raman check (not a review)' : 'Onset result'}: {final.outcome ?? (final.found ? 'onset' : 'none')}
              {final.utc ? ` at ${fmtTs(final.utc)}` : final.censored_at_utc ? `, censored at ${fmtTs(final.censored_at_utc)}` : ''}{final.inconclusive_reason ? ` (${final.inconclusive_reason})` : ''}.</Text>}
          </Card>
        </Grid.Col>
        <Grid.Col span={{ base: 12, lg: 6 }}>
          <Card withBorder p="sm" data-testid="reopen-eligibility">
            <Title order={6} mb={4}>Analysis eligibility (as exported)</Title>
            {p.eligibility && Array.isArray(p.eligibility.analyses) ? <EligibilityTable e={p.eligibility} />
              : <Text size="xs" c="dimmed">This package was exported before eligibility was recorded.</Text>}
          </Card>
        </Grid.Col>
      </Grid>
      {p.pt_stages?.available && (
        <PtStagePath rec={p.pt_stages} evidenceHref={(e) => { const hit = p.evidence.find((x) => x.evidence_id === e.id); return hit ? packagesApi.fileUrl(p.id, hit.path) : null; }} />
      )}
      {p.figures.map((f) => <FigureCard key={f.id} f={f} pid={p.id} />)}
      <Card withBorder p="sm" data-testid="reopen-evidence">
        <Title order={6} mb={4}>Evidence ({p.evidence.length})</Title>
        <Table fz="xs" striped>
          <Table.Thead><Table.Tr><Table.Th>file</Table.Th><Table.Th>kind</Table.Th><Table.Th>acquired</Table.Th><Table.Th>marks</Table.Th><Table.Th>SHA-256</Table.Th></Table.Tr></Table.Thead>
          <Table.Tbody>
            {p.evidence.map((e) => (
              <Table.Tr key={e.path} data-testid="reopen-evidence-row">
                <Table.Td><Anchor href={packagesApi.fileUrl(p.id, e.path)} target="_blank" size="xs">{e.path.replace(/^evidence\//, '')}</Anchor></Table.Td>
                <Table.Td>{e.kind}</Table.Td><Table.Td>{e.acquired_utc ? fmtTs(e.acquired_utc) : 'no acquisition time'}</Table.Td>
                <Table.Td>{e.observations.length || ''}</Table.Td><Table.Td><Text span ff="monospace" size="xs">{e.sha256?.slice(0, 12)}</Text></Table.Td>
              </Table.Tr>
            ))}
          </Table.Tbody>
        </Table>
        {p.missing_artifacts.length > 0 && (
          <Text size="xs" c="dimmed" mt={4}>Not in the package: {p.missing_artifacts.map((m) => `${m.artifact} (${m.reason})`).join('; ')}</Text>
        )}
      </Card>
    </Stack>
  );
}

const W = 720, H = 260, PL = 56, PR = 12, PT = 10, PB = 34;

/** The figure drawn from the data file that was exported with it (figure_<id>_data.csv), not recomputed here. */
function FigureCard({ f, pid }: { f: PackageFigure; pid: string }) {
  const [hover, setHover] = useState<{ x: number; y: number; text: string } | null>(null);
  const pts = useMemo(() => f.series.flatMap((s) => s.t_aligned_s.map((t, i) => ({ t, v: s.values[i] }))), [f]);
  if (pts.length === 0) {
    return <Card withBorder p="sm" data-testid="reopen-figure"><Title order={6}>{f.title ?? `Figure ${f.id}`}</Title><Text size="xs" c="dimmed">No data was exported with this figure.</Text></Card>;
  }
  const t0 = Math.min(...pts.map((p) => p.t)), t1 = Math.max(...pts.map((p) => p.t));
  const v0 = Math.min(...pts.map((p) => p.v)), v1 = Math.max(...pts.map((p) => p.v));
  const sx = (t: number) => PL + ((t - t0) / (t1 - t0 || 1)) * (W - PL - PR);
  const sy = (v: number) => H - PB - ((v - v0) / (v1 - v0 || 1)) * (H - PB - PT);
  const units = [...new Set(f.series.map((s) => s.unit).filter(Boolean))].join(', ');
  return (
    <Card withBorder p="sm" data-testid="reopen-figure">
      <Group justify="space-between" mb={4}>
        <Title order={6}>{f.title ?? `Figure ${f.id}`}</Title>
        {f.data_file && <Anchor size="xs" href={packagesApi.fileUrl(pid, f.data_file)} data-testid="reopen-figure-data">Data as exported (CSV)</Anchor>}
      </Group>
      {f.series.length > 1 && (
        <Group gap="md" mb={4}>{f.series.map((s, i) => (
          <Group key={s.label} gap={4}><span style={{ width: 12, height: 2, background: SERIES_COLORS[i % SERIES_COLORS.length], display: 'inline-block' }} /><Text size="xs">{s.label}</Text></Group>))}
        </Group>
      )}
      <div style={{ position: 'relative' }}>
        <svg viewBox={`0 0 ${W} ${H}`} width="100%" role="img" aria-label={`${f.title ?? 'Figure'}: ${f.series.map((s) => s.label).join(', ')}`} onMouseLeave={() => setHover(null)}
          onMouseMove={(e) => {
            const box = e.currentTarget.getBoundingClientRect();
            const t = t0 + (((e.clientX - box.left) / box.width) * W - PL) / (W - PL - PR) * (t1 - t0);
            const near = f.series.map((s) => { let k = 0; s.t_aligned_s.forEach((x, i) => { if (Math.abs(x - t) < Math.abs(s.t_aligned_s[k] - t)) k = i; }); return { s, k }; });
            const a = near[0];
            if (!a || a.s.t_aligned_s.length === 0) return;
            setHover({ x: (sx(a.s.t_aligned_s[a.k]) / W) * box.width, y: e.clientY - box.top,
              text: `t ${a.s.t_aligned_s[a.k].toFixed(1)} s · ` + near.map(({ s, k }) => `${s.label} ${s.values[k]?.toPrecision(4)} ${s.unit ?? ''}`).join(' · ') });
          }}>
          <line x1={PL} y1={H - PB} x2={W - PR} y2={H - PB} stroke="#cbd5e1" /><line x1={PL} y1={PT} x2={PL} y2={H - PB} stroke="#cbd5e1" />
          {[0, 1, 2, 3, 4].map((i) => { const t = t0 + ((t1 - t0) * i) / 4, v = v0 + ((v1 - v0) * i) / 4; return (
            <g key={i}><text x={sx(t)} y={H - PB + 14} fontSize="10" textAnchor="middle" fill="#64748b">{t.toFixed(0)}</text>
              <text x={PL - 6} y={sy(v) + 3} fontSize="10" textAnchor="end" fill="#64748b">{v.toPrecision(3)}</text></g>); })}
          {f.series.map((s, i) => (
            <polyline key={s.label} data-testid="reopen-figure-series" fill="none" stroke={SERIES_COLORS[i % SERIES_COLORS.length]} strokeWidth={2}
              points={s.t_aligned_s.map((t, k) => `${sx(t).toFixed(1)},${sy(s.values[k]).toFixed(1)}`).join(' ')} />
          ))}
          <text x={(PL + W) / 2} y={H - 4} fontSize="11" textAnchor="middle" fill="#64748b">Aligned time (s)</text>
          <text x={12} y={H / 2} fontSize="11" textAnchor="middle" fill="#64748b" transform={`rotate(-90 12 ${H / 2})`}>{units}</text>
        </svg>
        {hover && <div style={{ position: 'absolute', left: Math.min(hover.x + 8, 520), top: Math.max(hover.y - 28, 0), background: 'white', border: '1px solid #e2e8f0', padding: '2px 6px', fontSize: 11, pointerEvents: 'none' }}>{hover.text}</div>}
      </div>
      <Text size="xs" c="dimmed">Drawn from the data file exported with the figure (SHA-256 {f.data_sha256?.slice(0, 12)}…), not recomputed on this computer.</Text>
    </Card>
  );
}
