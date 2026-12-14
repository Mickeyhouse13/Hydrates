/** Kinetics & Figure Studio. Opens on My Run Figures (the lab's own recorded runs, aligned by a named event; figure, data and
 * recipe export together). Reference figures: reproduces Chen, Pinho & Hartman (2017) Figs. 3-8 from the
 * repository's own equations/tables, plus residual diagnostics against MH-100 measurements
 * recorded on completed Protocol D runs, and a separate MH-100-specific power-law fit.
 * Nothing here commands any instrument; figures requiring measured data say so plainly
 * when no evidence has been recorded yet, rather than fabricating a number. */
import { useEffect, useMemo, useState } from 'react';
import { useSearchParams } from 'react-router-dom';
import {
  Stack, Title, Text, Card, Group, Tabs, NumberInput, Select, Badge, Loader, Alert,
  ActionIcon, Tooltip, Table, Button,
} from '@mantine/core';
import {
  IconAlertTriangle, IconDownload, IconFileTypeSvg, IconPhoto, IconFileTypePdf, IconCalculator,
} from '@tabler/icons-react';
import { FrontComparison } from '../components/growth/FrontComparison';
import { RunFigureBuilder } from '../components/RunFigureBuilder';
import { MultiSeriesChart } from '../components/MultiSeriesChart';
import { kineticsApi, type FigureData, type MH100FitResult } from '../utils/api';

const CHEN_PRESSURES = [30.0, 39.6, 49.5, 60.8, 71.5, 80.9];

const FIGURE_TABS: { id: string; label: string }[] = [
  { id: 'runs', label: 'My Run Figures' },
  { id: '3a', label: 'Fig 3(a) · Phase' },
  { id: '3b', label: 'Fig 3(b) · Thermal' },
  { id: '4', label: 'Fig 4 · Raman' },
  { id: '5a', label: 'Fig 5(a) · Front' },
  { id: '5b', label: 'Fig 5(b) · Interface' },
  { id: '6a', label: 'Fig 6(a) · Flow' },
  { id: '6b', label: 'Fig 6(b) · Subcooling' },
  { id: '6c', label: 'Fig 6(c) · Pressure' },
  { id: '8a', label: 'Fig 8(a) · Model' },
  { id: '8b', label: 'Fig 8(b) · Alt. model' },
  { id: '8c', label: 'Fig 8(c) · Residuals' },
  { id: 'front', label: 'Front rate vs subcooling' },
];

/** The page at its address: `?run=` names the run the figures start from, else the run in focus. */
export function KineticsStudioPage({ runKey = null }: { runKey?: string | null }) {
  const [sp] = useSearchParams();
  const named = sp.get('run');
  return <KineticsStudio key={named ?? ''} runKey={named ?? runKey} />;
}

export function KineticsStudio({ runKey = null, initialFigure = 'runs' }: { runKey?: string | null; initialFigure?: string }) {
  const [figId, setFigId] = useState(initialFigure);
  const [pressureBar, setPressureBar] = useState(60.8);
  const [subcoolingK, setSubcoolingK] = useState(3.0);
  const [figure, setFigure] = useState<FigureData | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const params = useMemo(() => ({ pressure_bar: pressureBar, subcooling_k: subcoolingK }), [pressureBar, subcoolingK]);

  const refresh = async () => {
    if (figId === 'front' || figId === 'runs') { setFigure(null); setError(null); return; }
    setLoading(true);
    setError(null);
    try {
      const r = await kineticsApi.getFigure(figId, params);
      setFigure(r.figure);
    } catch (e) {
      setFigure(null);
      setError(e instanceof Error ? e.message : String(e));
    }
    setLoading(false);
  };

  useEffect(() => { const id = setTimeout(() => void refresh(), 0); return () => clearTimeout(id); }, [figId, pressureBar, subcoolingK]); // eslint-disable-line react-hooks/exhaustive-deps

  const [fit, setFit] = useState<MH100FitResult | null>(null);
  const [fitError, setFitError] = useState<string | null>(null);
  const [fitBusy, setFitBusy] = useState(false);
  const runFit = async () => {
    setFitBusy(true);
    setFitError(null);
    try {
      const r = await kineticsApi.mh100Fit({ pressure_bar: pressureBar });
      setFit(r.fit);
    } catch (e) {
      setFit(null);
      setFitError(e instanceof Error ? e.message : String(e));
    }
    setFitBusy(false);
  };

  return (
    <Stack gap="md">
      <Title order={3}>Kinetics &amp; Figure Studio</Title>
      <Text size="sm" c="dimmed">
        My Run Figures plots your own recorded runs, lined up on a named event of each run. The other tabs are reference figures: they
        reproduce Chen, Pinho &amp; Hartman (2017) Figs. 3-8 from the repository's own calculation
        modules (Eq. 10 growth kinetics, Klauda-Sandler equilibrium) and from evidence operators have
        recorded on Protocol Explorer runs. Figures needing measured data (Raman, front-tracking,
        residuals) say so plainly when none has been recorded yet.
      </Text>

      {figId !== 'front' && figId !== 'runs' && <Card withBorder p="md">
        <Group gap="sm" wrap="wrap" align="flex-end">
          {figId === '3b' ? (
            <Select label="Reference pressure (published only)" data={CHEN_PRESSURES.map((p) => ({ value: String(p), label: `${p.toFixed(1)} bar` }))}
              value={String(pressureBar)} onChange={(v) => v && setPressureBar(Number(v))} w={220} />
          ) : (
            <NumberInput label="Reference pressure (bar abs)" value={pressureBar} onChange={(v) => setPressureBar(Number(v) || 0)} min={1} max={150} step={0.5} w={200} />
          )}
          <NumberInput label="Subcooling (K)" value={subcoolingK} onChange={(v) => setSubcoolingK(Number(v) || 0)} min={0.1} max={10} step={0.1} w={160} />
          {loading && <Loader size="xs" />}
          <Group gap={4} ml="auto">
            <Tooltip label="Export CSV"><ActionIcon variant="light" component="a" href={figure ? kineticsApi.exportUrl(figId, 'csv', params) : undefined} download><IconDownload size={16} /></ActionIcon></Tooltip>
            <Tooltip label="Export SVG"><ActionIcon variant="light" component="a" href={figure ? kineticsApi.exportUrl(figId, 'svg', params) : undefined} download><IconFileTypeSvg size={16} /></ActionIcon></Tooltip>
            <Tooltip label="Export PNG"><ActionIcon variant="light" component="a" href={figure ? kineticsApi.exportUrl(figId, 'png', params) : undefined} download><IconPhoto size={16} /></ActionIcon></Tooltip>
            <Tooltip label="Export PDF"><ActionIcon variant="light" component="a" href={figure ? kineticsApi.exportUrl(figId, 'pdf', params) : undefined} download><IconFileTypePdf size={16} /></ActionIcon></Tooltip>
          </Group>
        </Group>
      </Card>}

      <Tabs value={figId} onChange={(v) => v && setFigId(v)}>
        <Tabs.List style={{ flexWrap: 'wrap' }}>
          {FIGURE_TABS.map((t) => <Tabs.Tab key={t.id} value={t.id}>{t.label}</Tabs.Tab>)}
        </Tabs.List>
      </Tabs>

      {figId === 'front' && <FrontComparison />}
      {figId === 'runs' && <RunFigureBuilder runKey={runKey} />}

      {error && (
        <Alert color="red" variant="light" icon={<IconAlertTriangle size={16} />}>{error}</Alert>
      )}

      {figure && (
        <Card withBorder p="md">
          <Group justify="space-between" mb="xs">
            <Text fw={600}>{figure.title}</Text>
            {figId.startsWith('6') || figId.startsWith('8') ? (
              <Badge color="yellow" variant="light">model — no hardware link</Badge>
            ) : (figId === '4' || figId === '5a' || figId === '5b' || figId === '8c') ? (
              <Badge color="blue" variant="light">from recorded evidence</Badge>
            ) : null}
          </Group>
          {figure.series && figure.series.length > 0 && <MultiSeriesChart data={figure} />}
          {figure.rows && figure.rows.length > 0 && (
            <Table mt="sm" striped withTableBorder fz="xs">
              <Table.Thead>
                <Table.Tr>{Object.keys(figure.rows[0]).map((k) => <Table.Th key={k}>{k}</Table.Th>)}</Table.Tr>
              </Table.Thead>
              <Table.Tbody>
                {figure.rows.map((row, i) => (
                  <Table.Tr key={i}>
                    {Object.keys(figure.rows![0]).map((k) => (
                      <Table.Td key={k}>{typeof row[k] === 'number' ? (row[k] as number).toFixed(3) : String(row[k] ?? '')}</Table.Td>
                    ))}
                  </Table.Tr>
                ))}
              </Table.Tbody>
            </Table>
          )}
          {figure.notes?.length > 0 && (
            <Stack gap={2} mt="sm">
              {figure.notes.map((n, i) => <Text key={i} size="xs" c="dimmed">{n}</Text>)}
            </Stack>
          )}
        </Card>
      )}

      {figId !== 'front' && figId !== 'runs' && <Card withBorder p="md">
        <Group justify="space-between" mb="xs">
          <Text fw={600}>Separate MH-100 model fit</Text>
          <Button size="xs" leftSection={<IconCalculator size={14} />} onClick={runFit} loading={fitBusy}>
            Fit v = K·ΔT^n to MH-100 measurements
          </Button>
        </Group>
        <Text size="xs" c="dimmed" mb="xs">
          Fit only to MH-100 growth measurements (Protocol D video_analysis evidence) at the chosen
          pressure — never to Chen's fitted Table 2 constants. Needs ≥3 completed runs at ≥2 distinct
          subcoolings.
        </Text>
        {fitError && <Alert color="red" variant="light">{fitError}</Alert>}
        {fit && (
          <Stack gap={4}>
            <Group gap="lg">
              <Text size="sm">K = {fit.K.toFixed(3)} ± {fit.sigma_K.toFixed(3)}</Text>
              <Text size="sm">n = {fit.n.toFixed(3)} ± {fit.sigma_n.toFixed(3)}</Text>
              <Text size="sm">R² = {fit.r_squared.toFixed(4)}</Text>
              <Text size="sm">n points = {fit.n_points}</Text>
            </Group>
            <Text size="xs" c="dimmed">{fit.source}</Text>
            {fit.skipped_runs && fit.skipped_runs.length > 0 && (
              <Text size="xs" c="dimmed">Skipped: {fit.skipped_runs.join('; ')}</Text>
            )}
          </Stack>
        )}
      </Card>}
    </Stack>
  );
}
