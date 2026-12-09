/** Raman spectroscopy page — spectrum display + classification. */
import { useEffect, useState, useRef } from 'react';
import { Stack, Title, Grid, Card, Button, Text, Badge, Group, Code } from '@mantine/core';
import uPlot from 'uplot';
import { get, post } from '../utils/api';
import type { RamanSpectrum, RamanClassification } from '../types';
import { SpectrumEvidencePanel } from '../components/evidence/SpectrumEvidencePanel';

/** embeddedInWorkspace: shown inside Raman & Microscope, so only the latest spectrum and classification (no page title,
 *  no saved-spectra panel; the workspace shows that). */
export function Raman({ embeddedInWorkspace = false }: { embeddedInWorkspace?: boolean } = {}) {
  const [spectrum, setSpectrum] = useState<RamanSpectrum | null>(null);
  const [result, setResult] = useState<RamanClassification | null>(null);
  const [classifying, setClassifying] = useState(false);
  const plotRef = useRef<HTMLDivElement>(null);
  const chartRef = useRef<uPlot | null>(null);

  const fetchSpectrum = async () => {
    try {
      const s = await get<{ spectrum: RamanSpectrum | null }>('/api/raman/latest');
      setSpectrum(s.spectrum);
    } catch { /* ignore */ }
  };

  const classify = async () => {
    setClassifying(true);
    try {
      const r = await post<{ classification: RamanClassification }>('/api/raman/classify');
      setResult(r.classification);
    } catch { /* ignore */ }
    setClassifying(false);
  };

  useEffect(() => {
    const first = setTimeout(() => void fetchSpectrum(), 0);
    const id = setInterval(fetchSpectrum, 5000);
    return () => { clearTimeout(first); clearInterval(id); };
  }, []);

  // Plot spectrum
  useEffect(() => {
    if (!plotRef.current || !spectrum) return;
    const el = plotRef.current;

    if (chartRef.current) {
      chartRef.current.destroy();
      chartRef.current = null;
    }

    const x = new Float64Array(spectrum.x_cm1);
    const y = new Float64Array(spectrum.y);

    const opts: uPlot.Options = {
      width: el.clientWidth || 500,
      height: 280,
      title: 'Raman Spectrum',
      scales: { x: { time: false } },
      axes: [
        { label: 'Wavenumber (cm⁻¹)', stroke: '#888' },
        { label: 'Intensity (a.u.)', stroke: '#888', size: 60 },
      ],
      series: [
        { label: 'Wavenumber' },
        { label: 'Intensity', stroke: '#40c057', width: 1.2 },
      ],
    };

    const u = new uPlot(opts, [x, y], el);
    chartRef.current = u;

    const ro = new ResizeObserver(() => {
      if (el.clientWidth > 0) u.setSize({ width: el.clientWidth, height: 280 });
    });
    ro.observe(el);

    return () => {
      ro.disconnect();
    };
  }, [spectrum]);

  return (
    <Stack gap="md">
      {embeddedInWorkspace ? <Title order={5}>Latest spectrum</Title> : <Title order={3}>Raman Spectroscopy</Title>}

      <Grid>
        <Grid.Col span={{ base: 12, md: 8 }}>
          <Card withBorder p="sm">
            <div ref={plotRef} style={{ width: '100%' }} />
            {!spectrum && (
              <Text ta="center" c="dimmed" py="xl">No spectrum data available</Text>
            )}
            {spectrum && (
              <Group mt="xs" gap="xs">
                <Badge size="xs" color="gray">Kind: {spectrum.kind}</Badge>
                <Text size="xs" c="dimmed">{spectrum.x_cm1.length} points</Text>
                {spectrum.timestamp_source && (
                  <Text size="xs" c="orange">Clock: {spectrum.timestamp_source}</Text>
                )}
              </Group>
            )}
          </Card>
        </Grid.Col>

        <Grid.Col span={{ base: 12, md: 4 }}>
          <Card withBorder p="sm">
            <Title order={5} mb="sm">Classification</Title>
            <Button onClick={classify} loading={classifying} fullWidth mb="sm">
              Classify Spectrum
            </Button>
            {result && (
              <Stack gap="xs">
                <Group>
                  <Text fw={600}>Label:</Text>
                  <Badge color={result.label === 'hydrate' ? 'cyan' : 'gray'} size="lg">
                    {result.label}
                  </Badge>
                </Group>
                <Text size="sm">Kind: {result.kind}</Text>
                {result.limitations && result.limitations.length > 0 && (
                  <>
                    <Text size="xs" fw={600}>Limitations:</Text>
                    <Code block>{result.limitations.join('\n')}</Code>
                  </>
                )}
              </Stack>
            )}
          </Card>

          <Card withBorder p="sm" mt="sm">
            <Title order={5} mb="xs">About</Title>
            <Text size="xs" c="dimmed">
              Raman spectra are classified by looking for characteristic
              methane hydrate bands around 2905 cm⁻¹ (C–H stretching
              in the hydrate lattice). In SIMULATION mode, spectra are
              synthetically generated. In LIVE mode, the LabSpec software
              exports spectra that are picked up by the file watcher.
              Classification provenance is always tagged.
            </Text>
          </Card>
        </Grid.Col>
      </Grid>

      {!embeddedInWorkspace && (
        <Card withBorder p="md" data-testid="run-evidence-view">
          <SpectrumEvidencePanel />
        </Card>
      )}
    </Stack>
  );
}
