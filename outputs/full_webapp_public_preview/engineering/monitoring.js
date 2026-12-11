/* MH-100 cloud engineering monitor preview.
 * SIMULATION ONLY. The actual read-only React/FastAPI lab monitor lives in
 * frontend/ and backend/ and is not reachable from this static cloud preview.
 * Never connect instrument hardware here; no web control API exists.
 */
(() => {
  'use strict';
  const root = document.getElementById('monitor-demo');
  if (!root) return;
  const tabButtons = Array.from(root.querySelectorAll('[data-monitor-view]'));
  const panels = Array.from(root.querySelectorAll('[data-monitor-panel]'));
  const startButton = root.querySelector('#monitor-start');
  const exportButton = root.querySelector('#monitor-export');
  const resetButton = root.querySelector('#monitor-reset');
  const simStatus = root.querySelector('#monitor-running-label');
  const chart = root.querySelector('#monitor-trend');
  const raman = root.querySelector('#monitor-raman-spectrum');
  const samplesLabel = root.querySelector('#monitor-samples');
  const log = root.querySelector('#monitor-events');
  const maxSamples = 120;
  let sampleNo = 0;
  let running = false; // explicit click required to start simulation
  let history = [];
  let timer = null;
  let currentView = 'telemetry';

  const fmt = (n, digits = 2) => Number(n).toFixed(digits);
  const numbers = {
    temp: root.querySelector('#monitor-temp'),
    pressure: root.querySelector('#monitor-pressure'),
    flow: root.querySelector('#monitor-flow'),
    gas: root.querySelector('#monitor-gas'),
  };
  const escapeHTML = s => String(s).replace(/[&<>"']/g, c =>
    ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  function setView(view) {
    if (!panels.some(p => p.dataset.monitorPanel === view)) return;
    currentView = view;
    for (const b of tabButtons) b.setAttribute('aria-selected', String(b.dataset.monitorView === view));
    for (const p of panels) p.hidden = p.dataset.monitorPanel !== view;
  }
  tabButtons.forEach(b => b.addEventListener('click', () => setView(b.dataset.monitorView)));

  function svgLine(data, key, min, max, stroke) {
    if (!data.length) return '';
    const coords = data.map((d, i) => {
      const x = 45 + (data.length === 1 ? 0 : i * 570 / (data.length - 1));
      const y = 156 - (Math.max(min, Math.min(max, d[key])) - min) / (max - min) * 116;
      return x.toFixed(1) + ',' + y.toFixed(1);
    }).join(' ');
    return '<polyline fill="none" stroke="' + stroke + '" stroke-width="2.7" stroke-linejoin="round" points="' + coords + '"/>';
  }
  function render() {
    const last = history[history.length - 1];
    numbers.temp.textContent = last ? fmt(last.temp) + ' °C' : '—';
    numbers.pressure.textContent = last ? fmt(last.pressure) + ' bar' : '—';
    numbers.flow.textContent = last ? fmt(last.flow) + ' µL/min' : '—';
    numbers.gas.textContent = last ? fmt(last.gas, 3) + ' sccm' : '—';
    samplesLabel.textContent = String(history.length);
    simStatus.textContent = running ? 'Simulating · synthetic values' : 'Stopped · no live instruments';
    if (chart) {
      const minX = Math.max(0, sampleNo - history.length);
      chart.innerHTML = '<rect x="45" y="40" width="570" height="116" rx="6" fill="#0b1522" stroke="#2b4258"/>'
        + [0,1,2,3].map(n => '<line x1="45" y1="' + (40+n*38.7).toFixed(1) + '" x2="615" y2="' + (40+n*38.7).toFixed(1) + '" stroke="#26374b" stroke-dasharray="3 6"/>').join('')
        + svgLine(history, 'temp', 3, 7, '#67c9f4')
        + svgLine(history, 'pressure', 42, 48, '#ffc17d')
        + '<text x="45" y="24" fill="#8fa6bb" font-size="12">Illustrative temperature (blue) and pressure (orange), independently scaled · NOT REAL DATA</text>'
        + '<text x="45" y="179" fill="#8fa6bb" font-size="11">Sample ' + minX + '</text>'
        + '<text x="615" y="179" fill="#8fa6bb" font-size="11" text-anchor="end">Sample ' + sampleNo + '</text>';
    }
    if (log) {
      const message = history.length ? 'Synthetic sample #' + sampleNo + ' generated locally in this browser.' :
        'No sample records. Start Simulation to test the monitoring interface.';
      log.textContent = message + ' Real LabVIEW, HORIBA, ISCO and TEC adapters are not connected.';
    }
  }
  function step() {
    sampleNo++;
    const time = new Date().toISOString();
    const t = sampleNo;
    const s = {
      time, origin: 'SIMULATION', quality: 'synthetic', sample: t,
      temp: 5 + 0.4 * Math.sin(t / 11) + 0.09 * Math.sin(t / 2.9),
      pressure: 45 + 1.1 * Math.sin(t / 18) + 0.18 * Math.cos(t / 4),
      flow: 5 + 0.16 * Math.cos(t / 13),
      gas: 0.1 + 0.007 * Math.sin(t / 7),
    };
    history.push(s);
    if (history.length > maxSamples) history.shift();
    render();
  }
  function stop() {
    running = false;
    if (timer !== null) clearInterval(timer);
    timer = null;
    startButton.textContent = 'Start simulation';
    render();
  }
  startButton?.addEventListener('click', () => {
    if (running) { stop(); return; }
    running = true;
    startButton.textContent = 'Pause simulation';
    step();
    timer = setInterval(() => {
      // Avoid generating data while not on the monitor page or tab is backgrounded.
      if (document.hidden || document.querySelector('#monitor')?.hidden) return;
      step();
    }, 1000);
  });
  resetButton?.addEventListener('click', () => {
    stop();
    history = [];
    sampleNo = 0;
    render();
  });
  exportButton?.addEventListener('click', () => {
    if (history.length === 0) return;
    const cols = ['timestamp_utc','data_origin','quality','sample','rail_temp_c','upstream_pressure_bar','water_flow_ul_min','gas_flow_sccm'];
    const rows = history.map(s => [s.time,s.origin,s.quality,s.sample,s.temp,s.pressure,s.flow,s.gas].join(','));
    const csv = [cols.join(','), ...rows].join('\r\n') + '\r\n';
    const blob = new Blob([csv], {type:'text/csv;charset=utf-8'});
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = 'mh100_SIMULATED_browser_demo.csv';
    a.click();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  });
  if (raman) {
    // Synthetic spectrum drawing for UI illustration, not physical Raman information.
    const coords = [];
    for (let i = 0; i < 150; i++) {
      const x = 45 + i * 570 / 149;
      const peak = 0.65*Math.exp(-Math.pow((i-58)/7,2)) +
                   0.8*Math.exp(-Math.pow((i-106)/11,2));
      const val = 0.13 + peak + 0.015*Math.sin(i*1.7);
      coords.push(fmt(x,1) + ',' + fmt(156 - Math.min(1,val)*112,1));
    }
    raman.innerHTML = '<rect x="45" y="40" width="570" height="116" rx="6" fill="#0b1522" stroke="#2b4258"/>'
      + '<polyline fill="none" stroke="#9acbff" stroke-width="2.5" points="' + coords.join(' ') + '"/>'
      + '<text x="45" y="24" fill="#8fa6bb" font-size="12">SYNTHETIC spectrum · not a HORIBA acquisition</text>'
      + '<text x="45" y="179" fill="#8fa6bb" font-size="11">Illustrative Raman shift</text>'
      + '<text x="615" y="179" fill="#8fa6bb" font-size="11" text-anchor="end">relative scale</text>';
  }
  setView(currentView);
  render();
  window.addEventListener('pagehide', stop);
})();
