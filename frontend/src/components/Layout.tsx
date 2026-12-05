/** Responsive read-only lab monitor with authenticated sign-out and mode banner. */
import { useEffect, useState } from 'react';
import {
  AppShell,
  Burger,
  Button,
  Group,
  NavLink,
  ScrollArea,
  Stack,
  Text,
  Title,
} from '@mantine/core';
import {
  IconActivity,
  IconCamera,
  IconChartLine,
  IconDroplet,
  IconFlask,
  IconServer,
  IconSettings,
  IconWaveSine,
  IconTemperature,
  IconListCheck,
  IconMathFunction,
  IconCube,
  IconFlame,
  IconChartHistogram,
  IconGridDots,
} from '@tabler/icons-react';
import { Outlet, useLocation, useNavigate } from 'react-router-dom';
import type { Mode } from '../types';
import { ModeBanner } from './ModeBanner';
import type { SourceData } from '../hooks/useSourceData';
import type { Transport } from '../types/setup';
import { get, post } from '../utils/api';

/** Sidebar grouped by workflow: watch the run, run the experiment, analyse/model it, manage the system. */
const NAV_GROUPS = [
  {
    title: 'Live monitoring',
    items: [
      { to: '/', label: 'Overview', icon: IconActivity },
      { to: '/pt-trajectory', label: 'P-T Trajectory', icon: IconChartHistogram },
      { to: '/thermal', label: 'Thermal & Pressure', icon: IconTemperature },
      { to: '/imaging', label: 'Live Imaging', icon: IconCamera },
      { to: '/raman', label: 'Raman', icon: IconWaveSine },
      { to: '/hydrodynamics', label: 'Hydrodynamics', icon: IconDroplet },
    ],
  },
  {
    title: 'Experiment',
    items: [
      { to: '/protocols', label: 'Protocols & Run Control', icon: IconListCheck },
      { to: '/experiments', label: 'Experimental Portal', icon: IconChartLine },
    ],
  },
  {
    title: 'Analysis & models',
    items: [
      { to: '/hydrate', label: 'Hydrate Growth', icon: IconFlask },
      { to: '/formation', label: 'Formation Kinetics', icon: IconFlame },
      { to: '/reactor-map', label: 'Reactor Map', icon: IconGridDots },
      { to: '/kinetics', label: 'Kinetics & Figure Studio', icon: IconMathFunction },
    ],
  },
  {
    title: 'System',
    items: [
      { to: '/setup', label: 'Instrument Setup', icon: IconSettings },
      { to: '/stage', label: 'Rev B Stage Files', icon: IconCube },
      { to: '/status', label: 'System Status', icon: IconServer },
    ],
  },
];

interface Props {
  mode: Mode;
  connected: boolean;
  transport: Transport;
  source: SourceData;
}

export function Layout({ mode, connected, transport, source }: Props) {
  const loc = useLocation();
  const nav = useNavigate();
  const [mobileOpen, setMobileOpen] = useState(false);
  const [authRequired, setAuthRequired] = useState(false);
  const [logoutPending, setLogoutPending] = useState(false);
  const [logoutError, setLogoutError] = useState('');

  useEffect(() => {
    get<{ required: boolean; authenticated: boolean }>('/api/auth/status')
      .then((r) => setAuthRequired(r.required && r.authenticated))
      .catch(() => {});
  }, []);

  const signOut = async () => {
    setLogoutPending(true);
    setLogoutError('');
    try {
      await post('/api/auth/logout');
      window.location.assign('/');
    } catch {
      setLogoutPending(false);
      setLogoutError('Logout failed. Check network connectivity and retry.');
    }
  };

  return (
    <AppShell
      header={{ height: 90 }}
      navbar={{ width: 220, breakpoint: 'sm', collapsed: { mobile: !mobileOpen } }}
      padding="md"
    >
      <AppShell.Header>
        <Stack gap={0}>
          <Group justify="space-between" align="center" wrap="nowrap" style={{ padding: '8px 16px' }}>
            <Group gap="xs" wrap="nowrap">
              <Burger
                hiddenFrom="sm"
                size="sm"
                opened={mobileOpen}
                onClick={() => setMobileOpen(!mobileOpen)}
                aria-label={mobileOpen ? 'Close navigation' : 'Open navigation'}
              />
              <div>
                <Title order={4}>MH-100 Lab Monitor</Title>
                <Text size="xs" c="dimmed">Methane-hydrate capillary microreactor</Text>
              </div>
            </Group>
            {authRequired && (
              <Button variant="subtle" color="gray" size="xs" onClick={signOut} loading={logoutPending}>
                Sign out
              </Button>
            )}
          </Group>
          {logoutError && <Text size="xs" c="red" px="md">{logoutError}</Text>}
          <ModeBanner
            mode={mode}
            connected={connected}
            transport={transport}
            source={{ status: source.status, mode: source.mode, revision: source.revision, filename: source.filename, sampleCount: source.samples.length }}
          />
        </Stack>
      </AppShell.Header>

      <AppShell.Navbar p="xs">
        <ScrollArea>
          {NAV_GROUPS.map((g) => (
            <div key={g.title}>
              <Text size="xs" fw={700} c="dimmed" tt="uppercase" px="sm" pt="sm" pb={2}>{g.title}</Text>
              {g.items.map((n) => (
                <NavLink
                  key={n.to}
                  label={n.label}
                  leftSection={<n.icon size={18} />}
                  active={loc.pathname === n.to}
                  onClick={() => nav(n.to)}
                />
              ))}
            </div>
          ))}
        </ScrollArea>
      </AppShell.Navbar>

      <AppShell.Main>
        <Outlet />
      </AppShell.Main>
    </AppShell>
  );
}
