/** Raman & Microscope: one workspace for the run's Raman spectra (LabSpec 6 exports) and microscope frames.
 *  It reuses the existing import and review tools. The old /raman and /imaging links route here, to the matching section.
 *  The Lab Controller workstation (embedded) has no standalone camera, so its view leaves out the camera preview and the
 *  live LabSpec spectrum; both stay in the browser dashboard, which can run against the simulator. */
import { Alert, Badge, Card, Group, SegmentedControl, Stack, Text, Title } from '@mantine/core';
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

export function LabSpecStatus() {
  return (
    <Card withBorder p="sm" data-testid="labspec-status">
      <Group justify="space-between" wrap="nowrap">
        <Text fw={600}>LabSpec 6 integration</Text>
        <Badge color="gray" variant="light" data-testid="labspec-state">Not connected</Badge>
      </Group>
      <Text size="xs" c="dimmed" mt={4}>
        Spectra come in as LabSpec text exports: export from LabSpec 6 (File › Save As, or Batch export, as TXT) and import the file
        into the selected run below. A direct connection to LabSpec 6 will be added once a real export has been checked here.
      </Text>
    </Card>
  );
}

export function RamanMicroscope({ mode }: { mode: string }) {
  const [params, setParams] = useSearchParams();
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
      <LabSpecStatus />
      <SegmentedControl value={section} onChange={choose} data-testid="rm-section" w="fit-content"
        data={[{ value: 'raman', label: 'Raman spectra' }, { value: 'microscope', label: 'Microscope images' }]} />
      {section === 'raman' ? (
        <>
          {!embedded && <Raman embeddedInWorkspace />}
          <Card withBorder p="md" data-testid="run-evidence-view"><SpectrumEvidencePanel /></Card>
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
