/** Live Imaging page — video stream + frame analysis. */
import { useState } from 'react';
import { Stack, Title, Grid, Card, Button, Text } from '@mantine/core';
import { VideoStream } from '../components/VideoStream';
import { post } from '../utils/api';
import { FrameEvidencePanel } from '../components/evidence/FrameEvidencePanel';

interface Props {
  mode: string;
  /** Shown inside Raman & Microscope: only the camera preview and frame analysis (the workspace shows the saved frames). */
  embeddedInWorkspace?: boolean;
}

interface AnalysisResult {
  ok: boolean;
  reason?: string;
  optical_detection_t_s?: number | null;
  front?: {
    velocity?: { v_um_s: number; sigma_total_um_s?: number };
    coverage_fraction?: number;
  } | null;
  inference?: { hydrate_present: string; kind: string };
}

export function LiveImaging({ mode, embeddedInWorkspace = false }: Props) {
  const [analysis, setAnalysis] = useState<AnalysisResult | null>(null);
  const [analyzing, setAnalyzing] = useState(false);

  const runAnalysis = async () => {
    setAnalyzing(true);
    try {
      const r = await post<{ analysis: AnalysisResult }>('/api/video/analyze');
      setAnalysis(r.analysis);
    } catch {
      setAnalysis(null);
    }
    setAnalyzing(false);
  };

  return (
    <Stack gap="md">
      {embeddedInWorkspace ? <Title order={5}>Camera preview</Title> : <Title order={3}>Live Imaging</Title>}

      <Grid>
        <Grid.Col span={{ base: 12, md: 8 }}>
          <Card withBorder p="sm">
            <VideoStream mode={mode} />
          </Card>
        </Grid.Col>

        <Grid.Col span={{ base: 12, md: 4 }}>
          <Card withBorder p="sm">
            <Title order={5} mb="sm">Frame Analysis</Title>
            <Button onClick={runAnalysis} loading={analyzing} fullWidth mb="sm">
              Analyze Current Frame
            </Button>
            {analysis && (
              <Stack gap="xs">
                {!analysis.ok ? (
                  <Text size="sm" c="orange">{analysis.reason ?? 'Analysis incomplete'}</Text>
                ) : (
                  <>
                    <Text size="sm">Optical detection time: {analysis.optical_detection_t_s != null ? `${analysis.optical_detection_t_s.toFixed(2)} s` : 'Not detected'}</Text>
                    {analysis.front?.velocity && (
                      <Text size="sm">Front velocity: {analysis.front.velocity.v_um_s.toFixed(2)} µm/s
                        {analysis.front.velocity.sigma_total_um_s != null
                          ? ` ± ${analysis.front.velocity.sigma_total_um_s.toFixed(2)} µm/s` : ''}
                      </Text>
                    )}
                    {analysis.front?.coverage_fraction != null &&
                      <Text size="sm">Optical coverage: {(analysis.front.coverage_fraction * 100).toFixed(1)}%</Text>}
                    {analysis.inference && <Text size="xs" c="dimmed">{analysis.inference.hydrate_present}</Text>}
                    <Text size="xs" c="orange">Optical detection is not chemical confirmation. Confirm hydrate structure by Raman.</Text>
                  </>
                )}
              </Stack>
            )}
            {!analysis && !analyzing && (
              <Text size="sm" c="dimmed">
                Click Analyze to run bubble detection on the current frame.
                Results are tagged with provenance (simulated/measured).
              </Text>
            )}
          </Card>

          <Card withBorder p="sm" mt="sm">
            <Title order={5} mb="xs">Notes</Title>
            <Text size="xs" c="dimmed">
              Video source depends on the current mode.
              In SIMULATION mode, frames are synthetically generated.
              In REPLAY mode, frames are played from a recorded dataset.
              In LIVE mode, frames come from the connected camera
              (model/interface not yet verified).
              Resolution calibration must be verified before making
              dimensional measurements.
            </Text>
          </Card>
        </Grid.Col>
      </Grid>

      {!embeddedInWorkspace && (
        <Card withBorder p="md" data-testid="run-evidence-view">
          <FrameEvidencePanel />
        </Card>
      )}
    </Stack>
  );
}
