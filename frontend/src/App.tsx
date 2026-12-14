import { useEffect, useMemo, useState } from 'react';
import { MantineProvider, createTheme } from '@mantine/core';
import { Notifications } from '@mantine/notifications';
import { BrowserRouter, Navigate, Routes, Route } from 'react-router-dom';
import '@mantine/core/styles.css';
import '@mantine/notifications/styles.css';

import { Layout } from './components/Layout';
import { AuthGate } from './components/AuthGate';
import { useTelemetry } from './hooks/useTelemetry';
import { useSourceData } from './hooks/useSourceData';
import { framesForActiveSource } from './utils/activeFrames';
import { get } from './utils/api';
import type { Mode } from './types';

import { Overview } from './pages/Overview';
import { LegacyRedirect, RamanMicroscope, RAMAN_MICROSCOPE_PATH } from './pages/RamanMicroscope';
import { Hydrodynamics } from './pages/Hydrodynamics';
import { HydrateGrowth } from './pages/HydrateGrowth';
import { ThermalPressure } from './pages/ThermalPressure';
import { Experiments } from './pages/Experiments';
import { InstrumentSetup } from './pages/InstrumentSetup';
import { SystemStatus } from './pages/SystemStatus';
import { RunControl } from './pages/RunControl';
import { useRunContext } from './hooks/useRunContext';
import { MethodComparison } from './pages/MethodComparison';
import { KineticsStudioPage } from './pages/KineticsStudio';
import { StageFiles } from './pages/StageFiles';
import { FormationKinetics } from './pages/FormationKinetics';
import { ReactorMap } from './pages/ReactorMap';
import { ReopenPackage } from './pages/ReopenPackage';
import { PTTrajectory } from './pages/PTTrajectory';
import { NotFound } from './pages/NotFound';
import { EmbeddedShell } from './components/lab/EmbeddedShell';
import { LabHydrodynamics } from './components/lab/LabHydrodynamics';
import { LabThermal } from './components/lab/LabThermal';
import { LabStageHumidity } from './components/lab/LabStageHumidity';
import { embedded } from './utils/embedded';

const theme = createTheme({
  primaryColor: 'blue',
  fontFamily: 'Inter, system-ui, -apple-system, sans-serif',
});

export default function App() {
  const { history: frames, connected, transport, mode: wsMode } = useTelemetry();
  const source = useSourceData(frames, transport);
  const runCtx = useRunContext();
  const [mode, setMode] = useState<Mode>('SIMULATION');
  const [home, setHome] = useState(false);                 // home mode: saved runs only, no instruments
  const legacyFrames = useMemo(() => framesForActiveSource(frames, source), [frames, source]);

  // follow the mode the stream reports whenever it changes (adjusting state while rendering, not in an effect)
  const [seenWsMode, setSeenWsMode] = useState<Mode>(wsMode);
  if (seenWsMode !== wsMode) { setSeenWsMode(wsMode); setMode(wsMode); }

  // The server owns the application mode. Re-read it periodically so a failed or early first request (or a
  // WebSocket that has not reported yet) can never leave the UI on the SIMULATION default.
  useEffect(() => {
    let alive = true;
    const read = () => get<{ mode: Mode; home?: boolean }>('/api/mode').then((r) => { if (alive) { setMode(r.mode); setHome(r.home === true); } }).catch(() => {});
    read();
    const id = setInterval(read, 5000);
    return () => { alive = false; clearInterval(id); };
  }, []);

  return (
    <MantineProvider theme={theme} defaultColorScheme="light">
      <Notifications position="top-right" />
      <AuthGate>
      <BrowserRouter>
        <Routes>
          <Route element={embedded ? <EmbeddedShell run={runCtx.run} source={source} home={home} />
            : <Layout home={home} mode={mode} connected={connected} transport={transport} source={source} />}>
            <Route index element={home ? <Navigate to="/packages" replace /> : <Overview frames={legacyFrames} mode={mode} run={runCtx.run} source={source} transport={transport} />} />
            <Route path={RAMAN_MICROSCOPE_PATH} element={<RamanMicroscope mode={mode} />} />
            {/* old links (saved bookmarks, portal and analysis links) open the matching section */}
            <Route path="/imaging" element={<LegacyRedirect section="microscope" />} />
            <Route path="/raman" element={<LegacyRedirect section="raman" />} />
            <Route path="/hydrodynamics" element={<Hydrodynamics frames={legacyFrames} runKey={runCtx.run?.run_id ?? null}
              lab={source.mode === 'LAB_CONTROLLER' ? <LabHydrodynamics run={runCtx.run} /> : null} />} />
            <Route path="/hydrate" element={<HydrateGrowth frames={legacyFrames} runKey={runCtx.run?.run_id ?? null} />} />
            <Route path="/thermal" element={source.mode === 'LAB_CONTROLLER' ? <LabThermal run={runCtx.run} />
              : <ThermalPressure frames={legacyFrames} source={source} run={runCtx.run} />} />
            <Route path="/thermal/humidity" element={<LabStageHumidity run={runCtx.run} />} />
            <Route path="/experiments" element={<Experiments />} />
            <Route path="/experiments/:key" element={<Experiments />} />
            <Route path="/packages" element={<ReopenPackage home={home} onRun={runCtx.focus} />} />
            <Route path="/protocols" element={<RunControl ctx={runCtx} source={source} frames={legacyFrames} mode={mode} />} />
            <Route path="/comparison" element={<MethodComparison />} />
            <Route path="/kinetics" element={<KineticsStudioPage runKey={runCtx.run?.run_id ?? null} />} />
            <Route path="/pt-trajectory" element={<PTTrajectory source={source} runId={runCtx.run?.run_id ?? null} run={runCtx.run} mode={mode} />} />
            <Route path="/formation" element={<FormationKinetics runKey={runCtx.run?.run_id ?? null} />} />
            <Route path="/reactor-map" element={<ReactorMap runKey={runCtx.run?.run_id ?? null} />} />
            <Route path="/stage" element={<StageFiles />} />
            <Route path="/setup" element={<InstrumentSetup mode={mode} source={source} transport={transport} />} />
            <Route path="/status" element={<SystemStatus />} />
            <Route path="*" element={<NotFound />} />
          </Route>
        </Routes>
      </BrowserRouter>
      </AuthGate>
    </MantineProvider>
  );
}
