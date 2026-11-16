/** App shell layout with sidebar navigation and persistent mode banner. */
import {
  AppShell,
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
} from '@tabler/icons-react';
import { Outlet, useLocation, useNavigate } from 'react-router-dom';
import type { Mode } from '../types';
import { ModeBanner } from './ModeBanner';

const NAV = [
  { to: '/', label: 'Overview', icon: IconActivity },
  { to: '/imaging', label: 'Live Imaging', icon: IconCamera },
  { to: '/raman', label: 'Raman', icon: IconWaveSine },
  { to: '/hydrodynamics', label: 'Hydrodynamics', icon: IconDroplet },
  { to: '/hydrate', label: 'Hydrate Growth', icon: IconFlask },
  { to: '/thermal', label: 'Thermal & Pressure', icon: IconTemperature },
  { to: '/experiments', label: 'Experiments', icon: IconChartLine },
  { to: '/protocols', label: 'Protocol Explorer', icon: IconListCheck },
  { to: '/comparison', label: 'Method Comparison', icon: IconArrowsLeftRight },
  { to: '/kinetics', label: 'Kinetics & Figure Studio', icon: IconMathFunction },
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

  return (
    <AppShell
      header={{ height: 90 }}
      navbar={{ width: 220, breakpoint: 'sm' }}
      padding="md"
    >
      <AppShell.Header>
        <Stack gap={0}>
          <div style={{ padding: '8px 16px' }}>
            <Title order={4}>MH-100 Lab Monitor</Title>
            <Text size="xs" c="dimmed">Methane-hydrate capillary microreactor</Text>
          </div>
          <ModeBanner mode={mode} connected={connected} />
        </Stack>
      </AppShell.Header>

      <AppShell.Navbar p="xs">
        <ScrollArea>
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
