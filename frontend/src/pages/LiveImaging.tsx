/** Live Imaging page — video stream + frame analysis. */
import { useState } from 'react';
import { Stack, Title, Grid, Card, Button, Text, Code } from '@mantine/core';
import { VideoStream } from '../components/VideoStream';
import { post } from '../utils/api';

interface Props {
  mode: string;
}

interface AnalysisResult {
  bubble_count?: number;
  slug_lengths_um?: number[];
  kind: string;
  limitations?: string[];
}

export function LiveImaging({ mode }: Props) {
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
      <Title order={3}>Live Imaging</Title>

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
                <Text size="sm">Bubbles detected: {analysis.bubble_count ?? '—'}</Text>
                {analysis.slug_lengths_um && (
                  <Text size="sm">
                    Slug lengths: {analysis.slug_lengths_um.map(v => v.toFixed(0)).join(', ')} µm
                  </Text>
                )}
                <Text size="xs" c="dimmed">Kind: {analysis.kind}</Text>
                {analysis.limitations && analysis.limitations.length > 0 && (
                  <Code block>{analysis.limitations.join('\n')}</Code>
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
              (PixeLink PL-D755MU or compatible).
              Resolution calibration must be verified before making
              dimensional measurements.
            </Text>
          </Card>
        </Grid.Col>
      </Grid>
    </Stack>
  );
}
