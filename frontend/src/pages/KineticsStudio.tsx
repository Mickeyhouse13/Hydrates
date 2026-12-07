/** Kinetics & Figure Studio — reproduces Chen, Pinho & Hartman (2017) Figs. 3-8 from the
 * repository's own equations/tables, plus residual diagnostics against MH-100 measurements
 * recorded on completed Protocol D runs, and a separate MH-100-specific power-law fit.
 * Nothing here commands any instrument; figures requiring measured data say so plainly
 * when no evidence has been recorded yet, rather than fabricating a number. */
import { useEffect, useMemo, useState } from 'react';
import {
  Stack, Title, Text, Card, Group, Tabs, NumberInput, Select, Badge, Loader, Alert,
  ActionIcon, Tooltip, Table, Button,
} from '@mantine/core';
import {
  IconAlertTriangle, IconDownload, IconFileTypeSvg, IconPhoto, IconFileTypePdf, IconCalculator,
} from '@tabler/icons-react';
import { FrontComparison } from '../components/growth/FrontComparison';
import { kineticsApi, type FigureData, type MH100FitResult } from '../utils/api';

const CHEN_PRESSURES = [30.0, 39.6, 49.5, 60.8, 71.5, 80.9];

const FIGURE_TABS: { id: string; label: string }[] = [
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

const COLORS = ['#4dabf7', '#51cf66', '#fcc419', '#ff8787', '#da77f2', '#20c997', '#845ef7'];

/** A dependency-free multi-series line/scatter chart. Each series may have its own x values
 * and length (needed for Fig 3a's model curve + sparse table points + single operating marker) --
 * a shared-x charting library would force fabricating alignment that was never measured. */
function MultiSeriesChart({ data, height = 320 }: { data: FigureData; height?: number }) {
  const series = data.series ?? [];
  const W = 640, H = height, M = { l: 56, r: 12, t: 12, b: 36 };
  const allX = series.flatMap((s) => s.x);
  const allY = series.flatMap((s) => s.y);
  if (allX.length === 0) {
    return <Text size="sm" c="dimmed" ta="center" py="xl">No plottable data for this figure yet.</Text>;
  }
  const [xMin, xMax] = [Math.min(...allX), Math.max(...allX)];
  const [yMin, yMax] = [Math.min(0, Math.min(...allY)), Math.max(...allY)];
  const sx = (x: number) => M.l + ((x - xMin) / (xMax - xMin || 1)) * (W - M.l - M.r);
  const sy = (y: number) => H - M.b - ((y - yMin) / (yMax - yMin || 1)) * (H - M.t - M.b);
  const nGrid = 5;

  return (
    <svg viewBox={`0 0 ${W} ${H}`} style={{ width: '100%', height }}>
      {Array.from({ length: nGrid + 1 }, (_, i) => {
        const y = yMin + (i / nGrid) * (yMax - yMin);
        return (
          <g key={i}>
            <line x1={M.l} x2={W - M.r} y1={sy(y)} y2={sy(y)} stroke="#333" strokeWidth={0.5} />
            <text x={M.l - 6} y={sy(y) + 3} fontSize={9} fill="#888" textAnchor="end">{y.toFixed(1)}</text>
          </g>
        );
      })}
      {Array.from({ length: nGrid + 1 }, (_, i) => {
        const x = xMin + (i / nGrid) * (xMax - xMin);
        return (
          <text key={i} x={sx(x)} y={H - M.b + 14} fontSize={9} fill="#888" textAnchor="middle">
            {Math.abs(x) >= 100 ? x.toFixed(0) : x.toFixed(2)}
          </text>
        );
      })}
      <text x={10} y={H / 2} fontSize={10} fill="#aaa" transform={`rotate(-90 10 ${H / 2})`}>{data.y_label}</text>
      <text x={W / 2} y={H - 4} fontSize={10} fill="#aaa" textAnchor="middle">{data.x_label}</text>
      {series.map((s, i) => {
        const color = COLORS[i % COLORS.length];
        const pts = s.x.map((x, j) => [sx(x), sy(s.y[j])] as const);
        if (s.style === 'marker') {
          return pts.map(([px, py], j) => (
            <path key={`${i}-${j}`} d={`M${px - 6},${py} L${px},${py - 6} L${px + 6},${py} L${px},${py + 6} Z`} fill={color} stroke="#fff" strokeWidth={0.5} />
          ));
        }
        if (s.style === 'points') {
          return pts.map(([px, py], j) => <circle key={`${i}-${j}`} cx={px} cy={py} r={3} fill={color} />);
        }
        return <polyline key={i} points={pts.map(([px, py]) => `${px},${py}`).join(' ')} fill="none" stroke={color} strokeWidth={1.6} />;
      })}
      <g>
        {series.map((s, i) => (
          <g key={i} transform={`translate(${M.l + (i % 3) * 190}, ${12 + Math.floor(i / 3) * 14})`}>
            <rect width={10} height={3} y={4} fill={COLORS[i % COLORS.length]} />
            <text x={14} y={9} fontSize={9} fill="#ccc">{s.name}</text>
          </g>
        ))}
      </g>
    </svg>
  );
}

export function KineticsStudio() {
  const [figId, setFigId] = useState('6b');
  const [pressureBar, setPressureBar] = useState(60.8);
  const [subcoolingK, setSubcoolingK] = useState(3.0);
  const [figure, setFigure] = useState<FigureData | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const params = useMemo(() => ({ pressure_bar: pressureBar, subcooling_k: subcoolingK }), [pressureBar, subcoolingK]);

  const refresh = async () => {
    if (figId === 'front') { setFigure(null); setError(null); return; }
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
        Reproduces Chen, Pinho &amp; Hartman (2017) Figs. 3-8 from the repository's own calculation
        modules (Eq. 10 growth kinetics, Klauda-Sandler equilibrium) and from evidence operators have
        recorded on Protocol Explorer runs. Figures needing measured data (Raman, front-tracking,
        residuals) say so plainly when none has been recorded yet.
      </Text>

      {figId !== 'front' && <Card withBorder p="md">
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

      {figId !== 'front' && <Card withBorder p="md">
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
