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
  IconArrowsLeftRight,
  IconMathFunction,
  IconCube,
  IconFlame,
  IconGridDots,
} from '@tabler/icons-react';
import { Outlet, useLocation, useNavigate } from 'react-router-dom';
import type { Mode } from '../types';
import { ModeBanner } from './ModeBanner';
import { get, post } from '../utils/api';

const NAV = [
  { to: '/', label: 'Overview', icon: IconActivity },
  { to: '/imaging', label: 'Live Imaging', icon: IconCamera },
  { to: '/raman', label: 'Raman', icon: IconWaveSine },
  { to: '/hydrodynamics', label: 'Hydrodynamics', icon: IconDroplet },
  { to: '/hydrate', label: 'Hydrate Growth', icon: IconFlask },
  { to: '/thermal', label: 'Thermal & Pressure', icon: IconTemperature },
  { to: '/experiments', label: 'Experimental Portal', icon: IconChartLine },
  { to: '/protocols', label: 'Protocols & Run Control', icon: IconListCheck },
  { to: '/comparison', label: 'Method Comparison', icon: IconArrowsLeftRight },
  { to: '/kinetics', label: 'Kinetics & Figure Studio', icon: IconMathFunction },
  { to: '/formation', label: 'Formation Kinetics', icon: IconFlame },
  { to: '/reactor-map', label: 'Reactor Map', icon: IconGridDots },
  { to: '/stage', label: 'Rev B Stage Files', icon: IconCube },
  { to: '/setup', label: 'Instrument Setup', icon: IconSettings },
  { to: '/status', label: 'System Status', icon: IconServer },
];

interface Props {
  mode: Mode;
  connected: boolean;
}

export function Layout({ mode, connected }: Props) {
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
          <ModeBanner mode={mode} connected={connected} />
        </Stack>
      </AppShell.Header>

      <AppShell.Navbar p="xs">
        <ScrollArea>
          <NavLink
            component="a"
            href="/engineering/"
            label="Engineering & 3D CAD"
            leftSection={<IconCube size={18} />}
          />
          {NAV.map((n) => (
            <NavLink
              key={n.to}
              label={n.label}
              leftSection={<n.icon size={18} />}
              active={loc.pathname === n.to}
              onClick={() => nav(n.to)}
            />
          ))}
        </ScrollArea>
      </AppShell.Navbar>

      <AppShell.Main>
        <Outlet />
      </AppShell.Main>
    </AppShell>
  );
}
