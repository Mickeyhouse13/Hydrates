import { useEffect, useMemo, useState } from 'react';
import { MantineProvider, createTheme } from '@mantine/core';
import { Notifications } from '@mantine/notifications';
import { BrowserRouter, Routes, Route } from 'react-router-dom';
import '@mantine/core/styles.css';
import '@mantine/notifications/styles.css';

import { Layout } from './components/Layout';
import { AuthGate } from './components/AuthGate';
import { useTelemetry } from './hooks/useTelemetry';
import { useSourceData, type SourceData } from './hooks/useSourceData';
import type { Sample, TelemetryFrame } from './types';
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
import { RunControl } from './pages/RunControl';
import { useRunContext } from './hooks/useRunContext';
import { MethodComparison } from './pages/MethodComparison';
import { KineticsStudio } from './pages/KineticsStudio';
import { StageFiles } from './pages/StageFiles';
import { FormationKinetics } from './pages/FormationKinetics';
import { ReactorMap } from './pages/ReactorMap';
import { PTTrajectory } from './pages/PTTrajectory';

/** Pages that still read raw telemetry frames follow the ACTIVE source: an imported CSV is shown as frames made
 * from its normalized samples (only rail T and upstream P exist, so other channels stay empty); a simulation
 * source keeps only frames stamped with the active revision; with no source nothing from the old stream is shown. */
export function framesForActiveSource(frames: TelemetryFrame[], source: SourceData): TelemetryFrame[] {
  if (!source.active) return source.initialized ? [] : frames;
  if (source.mode === 'CSV_IMPORT') {
    return source.samples.slice(-600).map((x) => {
      const t = x.elapsed_s ?? 0;
      const mk = (channel: string, value: number) => ({ t_s: t, channel, value, kind: 'measured', quality: 'ok', source: `csv:${source.filename ?? 'import'}` }) as Sample;
      return { t_s: t, mode: 'SIMULATION', experiment_id: null, recording: false,
        source_mode: 'CSV_IMPORT', config_revision: x.config_revision,
        values: { t_rail_c: mk('t_rail_c', x.rail_temperature_c), p_up_bar: mk('p_up_bar', x.upstream_pressure_bar) } } as TelemetryFrame;
    });
  }
  return frames.filter((f) => f.config_revision === source.revision);
}

const theme = createTheme({
  primaryColor: 'blue',
  fontFamily: 'Inter, system-ui, -apple-system, sans-serif',
});

export default function App() {
  const { history: frames, connected, transport, mode: wsMode } = useTelemetry();
  const source = useSourceData(frames, transport);
  const runCtx = useRunContext();
  const [mode, setMode] = useState<Mode>('SIMULATION');
  const legacyFrames = useMemo(() => framesForActiveSource(frames, source), [frames, source]);

  useEffect(() => {
    if (wsMode !== mode) setMode(wsMode);
  }, [wsMode]);

  // The server owns the application mode. Re-read it periodically so a failed or early first request (or a
  // WebSocket that has not reported yet) can never leave the UI on the SIMULATION default.
  useEffect(() => {
    let alive = true;
    const read = () => get<{ mode: Mode }>('/api/mode').then((r) => { if (alive) setMode(r.mode); }).catch(() => {});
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
          <Route element={<Layout mode={mode} connected={connected} transport={transport} source={source} />}>
            <Route index element={<Overview frames={legacyFrames} mode={mode} run={runCtx.run} source={source} transport={transport} />} />
            <Route path="/imaging" element={<LiveImaging mode={mode} />} />
            <Route path="/raman" element={<Raman />} />
            <Route path="/hydrodynamics" element={<Hydrodynamics frames={legacyFrames} />} />
            <Route path="/hydrate" element={<HydrateGrowth frames={legacyFrames} />} />
            <Route path="/thermal" element={<ThermalPressure frames={legacyFrames} source={source} run={runCtx.run} />} />
            <Route path="/experiments" element={<Experiments />} />
            <Route path="/experiments/:key" element={<Experiments />} />
            <Route path="/protocols" element={<RunControl ctx={runCtx} source={source} frames={legacyFrames} mode={mode} />} />
            <Route path="/comparison" element={<MethodComparison />} />
            <Route path="/kinetics" element={<KineticsStudio />} />
            <Route path="/pt-trajectory" element={<PTTrajectory source={source} runId={runCtx.run?.run_id ?? null} run={runCtx.run} mode={mode} />} />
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
