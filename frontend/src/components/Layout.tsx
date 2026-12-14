/** Responsive read-only lab monitor with authenticated sign-out and mode banner. */
import { useState } from 'react';
import {
  AppShell,
  Badge,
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
  IconScale,
  IconChartLine,
  IconDroplet,
  IconFlask,
  IconServer,
  IconSettings,
  IconWaveSine,
  IconSnowflake, IconTemperature,
  IconListCheck,
  IconFileZip,
  IconMathFunction,
  IconCube,
  IconFlame,
  IconChartHistogram,
  IconGridDots,
} from '@tabler/icons-react';

// The static cloud preview also serves the engineering CAD portal on the same host, at /engineering/.
// The local Lab Controller does not, so the link is shown in the preview build only.
const STATIC_PREVIEW = import.meta.env.VITE_MH100_STATIC_PREVIEW === 'true';
import { Outlet, useLocation, useNavigate } from 'react-router-dom';
import type { Mode } from '../types';
import { useAuth } from '../hooks/auth';
import { HomeBanner, ModeBanner } from './ModeBanner';
import type { SourceData } from '../hooks/useSourceData';
import type { Transport } from '../types/setup';
import { post } from '../utils/api';

/** Sidebar grouped by workflow: watch the run, run the experiment, analyse/model it, manage the system. */
const NAV_GROUPS = [
  {
    title: 'Live monitoring',
    items: [
      { to: '/', label: 'Overview', icon: IconActivity },
      { to: '/pt-trajectory', label: 'P-T Trajectory', icon: IconChartHistogram },
      { to: '/thermal', label: 'Thermal & Pressure', icon: IconTemperature },
      { to: '/thermal/humidity', label: 'Stage Humidity', icon: IconSnowflake },
      { to: '/raman-microscope', label: 'Raman & Microscope', icon: IconWaveSine },
      { to: '/hydrodynamics', label: 'Hydrodynamics', icon: IconDroplet },
    ],
  },
  {
    title: 'Experiment',
    items: [
      { to: '/protocols', label: 'Protocols & Run Control', icon: IconListCheck },
      { to: '/experiments', label: 'Experimental Portal', icon: IconChartLine },
      { to: '/packages', label: 'Open Run Package', icon: IconFileZip },
    ],
  },
  {
    title: 'Analysis & models',
    items: [
      { to: '/hydrate', label: 'Hydrate Growth', icon: IconFlask },
      { to: '/formation', label: 'Formation Kinetics', icon: IconFlame },
      { to: '/reactor-map', label: 'Reactor Map', icon: IconGridDots },
      { to: '/kinetics', label: 'Kinetics & Figure Studio', icon: IconMathFunction },
      { to: '/comparison', label: 'Method Comparison', icon: IconScale },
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

/** Home mode has no instruments: the pages that only show live readings or drive a run are left out. */
const NOT_AT_HOME = new Set(['/', '/thermal', '/thermal/humidity', '/protocols', '/setup', '/stage']);

interface Props {
  home?: boolean;
  mode: Mode;
  connected: boolean;
  transport: Transport;
  source: SourceData;
}

export function Layout({ home = false, mode, connected, transport, source }: Props) {
  const loc = useLocation();
  const nav = useNavigate();
  const [mobileOpen, setMobileOpen] = useState(false);
  const [logoutPending, setLogoutPending] = useState(false);
  const [logoutError, setLogoutError] = useState('');

  const { required, authenticated, user, role } = useAuth();
  const authRequired = required && authenticated;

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
                <Text size="xs" c="dimmed">Gas-hydrate capillary microreactor (CH₄, CO₂)</Text>
              </div>
            </Group>
            {authRequired && role && (
              <Badge variant="light" color={role === 'viewer' ? 'gray' : 'blue'} data-testid="auth-badge" data-role={role}
                title={role === 'viewer' ? 'Can review runs and export records; cannot change anything' : 'Can create, run and annotate runs'}>
                {user ? `${user} · ` : ''}{role === 'viewer' ? 'Viewer' : 'Operator'}
              </Badge>
            )}
            {authRequired && (
              <Button variant="subtle" color="gray" size="xs" onClick={signOut} loading={logoutPending}>
                Sign out
              </Button>
            )}
          </Group>
          {logoutError && <Text size="xs" c="red" px="md">{logoutError}</Text>}
          {home ? <HomeBanner /> : <ModeBanner
            mode={mode}
            connected={connected}
            transport={transport}
            source={{ status: source.status, mode: source.mode, revision: source.revision, filename: source.filename, sampleCount: source.samples.length }}
          />}
        </Stack>
      </AppShell.Header>

      <AppShell.Navbar p="xs">
        <ScrollArea>
          {NAV_GROUPS.map((g) => (home ? { title: g.title === 'Live monitoring' ? 'Saved run' : g.title, items: g.items.filter((n) => !NOT_AT_HOME.has(n.to)) } : g)).map((g) => (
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
          {STATIC_PREVIEW && (
            <NavLink component="a" href="/engineering/" label="Engineering 3D portal" leftSection={<IconCube size={18} />}
              data-testid="nav-engineering" />
          )}
        </ScrollArea>
      </AppShell.Navbar>

      <AppShell.Main>
        <Outlet />
      </AppShell.Main>
    </AppShell>
  );
}
