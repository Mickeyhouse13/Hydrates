/** Raman & Microscope: one workspace for the run's Raman spectra (LabSpec 6 exports) and microscope frames.
 *  It reuses the existing import and review tools. The old /raman and /imaging links route here, to the matching section.
 *  The Raman section also shows LabSpec 6 live: spectra LabSpec auto-saves to its watch folder appear here, and while a
 *  run records they are saved to it (backend/mh100_app/labspec_watch.py).
 *  The Lab Controller workstation (embedded) has no standalone camera, so its view leaves out the camera preview and the
 *  live LabSpec spectrum; both stay in the browser dashboard, which can run against the simulator. */
import { useCallback, useState } from 'react';
import { Alert, Card, SegmentedControl, Stack, Title } from '@mantine/core';
import { LabSpecLive } from '../components/evidence/LabSpecLive';
import { RamanPeakTracking } from '../components/evidence/RamanPeakTracking';
import { DepthScanHeatmap } from '../components/evidence/DepthScanHeatmap';
import { OnsetCard } from '../components/evidence/OnsetCard';
import { Navigate, useLocation, useSearchParams } from 'react-router-dom';
import { FrameEvidencePanel } from '../components/evidence/FrameEvidencePanel';
import { SpectrumEvidencePanel } from '../components/evidence/SpectrumEvidencePanel';
import { embedded } from '../utils/embedded';
import { LiveImaging } from './LiveImaging';
import { Raman } from './Raman';

export const RAMAN_MICROSCOPE_PATH = '/raman-microscope';
export type Section = 'raman' | 'microscope';

function sectionOf(value: string | null): Section {
  return value === 'microscope' ? 'microscope' : 'raman';
}

/** Old /raman and /imaging links: keep their run and item, open the matching section. */
export function LegacyRedirect({ section }: { section: Section }) {
  const { search } = useLocation();
  const params = new URLSearchParams(search);
  params.set('section', section);
  return <Navigate to={`${RAMAN_MICROSCOPE_PATH}?${params}`} replace />;
}

export function RamanMicroscope({ mode }: { mode: string }) {
  const [params, setParams] = useSearchParams();
  const [savedTick, setSavedTick] = useState(0);
  const [onsetId, setOnsetId] = useState<string | null>(null);
  const onOnset = useCallback((id: string | null) => setOnsetId(id), []);
  const section = sectionOf(params.get('section'));
  const choose = (next: string) => {
    const p = new URLSearchParams(params);
    p.set('section', next);
    p.delete('item');            // an item id belongs to one section's list
    setParams(p, { replace: true });
  };
  return (
    <Stack gap="md" data-testid="raman-microscope" data-section={section}>
      <Title order={3}>Raman &amp; Microscope</Title>
      <SegmentedControl value={section} onChange={choose} data-testid="rm-section" w="fit-content"
        data={[{ value: 'raman', label: 'Raman spectra' }, { value: 'microscope', label: 'Microscope images' }]} />
      {section === 'raman' ? (
        <>
          <LabSpecLive onNewSaved={() => setSavedTick((t) => t + 1)} />
          {!embedded && <Raman embeddedInWorkspace />}
          <Card withBorder p="md" data-testid="run-evidence-view"><SpectrumEvidencePanel refreshKey={savedTick} /></Card>
          <OnsetCard refreshKey={savedTick} onOnset={onOnset} />
          <DepthScanHeatmap refreshKey={savedTick} onsetEvidenceId={onsetId} />
          <RamanPeakTracking refreshKey={savedTick} />
        </>
      ) : (
        <>
          {!embedded && <LiveImaging mode={mode} embeddedInWorkspace />}
          {embedded && (
            <Alert color="gray" variant="light" data-testid="rm-no-camera">
              This workstation has no standalone microscope camera. Import frames saved by LabSpec 6 or another camera into the selected run.
            </Alert>
          )}
          <Card withBorder p="md" data-testid="run-evidence-view"><FrameEvidencePanel allowPreviewCapture={!embedded} /></Card>
        </>
      )}
    </Stack>
  );
}
