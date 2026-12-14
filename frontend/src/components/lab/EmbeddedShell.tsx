/** Page frame used inside the Lab Controller window: the shared run context on top, the page below. */
import { useEffect, useRef, useState } from 'react';
import { Anchor, Badge, Box, Card, Divider, Group, Text } from '@mantine/core';
import { Outlet, useLocation, useNavigate } from 'react-router-dom';
import type { LabRun } from '../../types/runControl';
import type { SourceData } from '../../hooks/useSourceData';
import { get } from '../../utils/api';
import { reminder } from '../run/gaugeModel';
import { MONITOR_ROUTES, reportRoute } from '../../utils/embedded';

const SOURCE_NAME: Record<string, string> = { LAB_CONTROLLER: 'Lab Controller', SIMULATION: 'Simulation', CSV_IMPORT: 'Imported data' };

/** Follow the desktop sidebar without reloading the app, so the run and time window stay as they are. */
function useDesktopRoute() {
  const nav = useNavigate();
  const loc = useLocation();
  const here = useRef(loc);
  const seen = useRef<number | null>(null);
  const kept = useRef('');

  useEffect(() => {
    here.current = loc;
    if (MONITOR_ROUTES.includes(loc.pathname)) kept.current = loc.search;
    reportRoute(loc.pathname);
  }, [loc]);

  useEffect(() => {
    const id = setInterval(() => {
      void get<{ seq?: number; path?: string }>('/api/lab/ui').then((r) => {
        if (!r.seq || !r.path || r.seq === seen.current) return;
        seen.current = r.seq;
        if (r.path !== here.current.pathname) nav(r.path + (MONITOR_ROUTES.includes(r.path) ? kept.current : ''));
      }).catch(() => {});
    }, 400);
    return () => clearInterval(id);
  }, [nav]);
}

export function EmbeddedShell({ run, source, home = false }: { run: LabRun | null; source: SourceData; home?: boolean }) {
  useDesktopRoute();
  const nav = useNavigate();
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => { const id = setInterval(() => setNow(Date.now()), 5000); return () => clearInterval(id); }, []);
  const note = reminder(run?.gauge, now);
  if (home) {                                  // the desktop header says this is the home workspace; there is no live run or source
    return <Box p="lg" bg="gray.0" mih="100vh" data-testid="home-shell"><Outlet /></Box>;
  }
  return (
    <Box p="lg" bg="gray.0" mih="100vh">
      <Card withBorder radius="md" py="xs" mb="md" data-testid="run-context-bar">
        <Group justify="space-between">
          <Group gap="md">
            <Text size="sm" c="dimmed">Run context</Text>
            <Text size="sm" fw={600}>{run ? `${run.name} · ${run.status.replace('_', ' ')}` : 'No run selected'}</Text>
            <Divider orientation="vertical" />
            <Text size="sm" c="dimmed">Source</Text>
            <Text size="sm" fw={600}>{source.mode ? SOURCE_NAME[source.mode] : 'None'}</Text>
          </Group>
          <Group gap="md">
            {note?.due && <Badge color="orange" variant="filled" tt="none" data-testid="gauge-due">{note.text}</Badge>}
            <Anchor size="sm" fw={600} component="button" onClick={() => nav('/protocols')}>Run controls →</Anchor>
          </Group>
        </Group>
      </Card>
      <Outlet />
    </Box>
  );
}
