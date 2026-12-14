/** Hydrate Growth. Opens on the selected run's measured front analysis; the equilibrium and growth models are under Reference Models. */
import { SegmentedControl, Stack, Title } from '@mantine/core';
import { useSearchParams } from 'react-router-dom';
import { ReferenceModels } from '../components/growth/ReferenceModels';
import { RunAnalysis } from '../components/growth/RunAnalysis';
import type { TelemetryFrame } from '../types';

interface Props { frames: TelemetryFrame[]; /** the run in focus, opened when the address names none */ runKey?: string | null }

export function HydrateGrowth({ frames, runKey = null }: Props) {
  const [params, setParams] = useSearchParams();
  const v = params.get('view');
  const view = v === 'reference' || v === 'estimates' ? 'reference' : 'run-analysis';      // 'estimates' is the earlier address
  const switchView = (next: string) => { const p = new URLSearchParams(params); p.set('view', next); setParams(p, { replace: true }); };
  return (
    <Stack gap="md">
      <Title order={3}>Hydrate Growth</Title>
      <SegmentedControl value={view} onChange={switchView} data-testid="growth-view"
        data={[{ value: 'run-analysis', label: 'Run Analysis' }, { value: 'reference', label: 'Reference Models' }]} />
      {view === 'reference' ? <ReferenceModels frames={frames} /> : <RunAnalysis defaultRun={runKey} />}
    </Stack>
  );
}
