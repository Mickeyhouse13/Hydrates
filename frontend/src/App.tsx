import { useEffect, useState } from 'react';
import { MantineProvider, createTheme } from '@mantine/core';
import { Notifications } from '@mantine/notifications';
import { BrowserRouter, Routes, Route } from 'react-router-dom';
import '@mantine/core/styles.css';
import '@mantine/notifications/styles.css';

import { Layout } from './components/Layout';
import { AuthGate } from './components/AuthGate';
import { useTelemetry } from './hooks/useTelemetry';
import { useSourceData } from './hooks/useSourceData';
import { get } from './utils/api';
import type { Mode } from './types';

import { Overview } from './pages/Overview';
import { LiveImaging } from './pages/LiveImaging';
import { Raman } from './pages/Raman';
import { Hydrodynamics } from './pages/Hydrodynamics';
import { HydrateGrowth } from './pages/HydrateGrowth';
import { ThermalPressure } from './pages/ThermalPressure';
import { Experiments } from './pages/Experiments';
import { InstrumentSetup } from './pages/InstrumentSetup';
import { SystemStatus } from './pages/SystemStatus';
import { ProtocolExplorer } from './pages/ProtocolExplorer';
import { MethodComparison } from './pages/MethodComparison';
import { KineticsStudio } from './pages/KineticsStudio';
import { StageFiles } from './pages/StageFiles';
import { FormationKinetics } from './pages/FormationKinetics';
import { ReactorMap } from './pages/ReactorMap';
import { PTTrajectory } from './pages/PTTrajectory';

const theme = createTheme({
  primaryColor: 'blue',
  fontFamily: 'Inter, system-ui, -apple-system, sans-serif',
});

export default function App() {
  const { history: frames, connected, transport, mode: wsMode } = useTelemetry();
  const source = useSourceData(frames, transport);
  const [mode, setMode] = useState<Mode>('SIMULATION');

  useEffect(() => {
    if (wsMode !== mode) setMode(wsMode);
  }, [wsMode]);

  useEffect(() => {
    get<{ mode: Mode }>('/api/mode').then((r) => setMode(r.mode)).catch(() => {});
  }, []);

  return (
    <MantineProvider theme={theme} defaultColorScheme="light">
      <Notifications position="top-right" />
      <AuthGate>
      <BrowserRouter>
        <Routes>
          <Route element={<Layout mode={mode} connected={connected} transport={transport} source={source} />}>
            <Route index element={<Overview frames={frames} mode={mode} />} />
            <Route path="/imaging" element={<LiveImaging mode={mode} />} />
            <Route path="/raman" element={<Raman />} />
            <Route path="/hydrodynamics" element={<Hydrodynamics frames={frames} />} />
            <Route path="/hydrate" element={<HydrateGrowth frames={frames} />} />
            <Route path="/thermal" element={<ThermalPressure frames={frames} />} />
            <Route path="/experiments" element={<Experiments />} />
            <Route path="/protocols" element={<ProtocolExplorer frames={frames} mode={mode} />} />
            <Route path="/comparison" element={<MethodComparison />} />
            <Route path="/kinetics" element={<KineticsStudio />} />
            <Route path="/pt-trajectory" element={<PTTrajectory source={source} runId={frames.length ? frames[frames.length - 1].experiment_id : null} mode={mode} />} />
            <Route path="/formation" element={<FormationKinetics />} />
            <Route path="/reactor-map" element={<ReactorMap />} />
            <Route path="/stage" element={<StageFiles />} />
            <Route path="/setup" element={<InstrumentSetup mode={mode} source={source} transport={transport} />} />
            <Route path="/status" element={<SystemStatus />} />
          </Route>
        </Routes>
      </BrowserRouter>
      </AuthGate>
    </MantineProvider>
  );
}
