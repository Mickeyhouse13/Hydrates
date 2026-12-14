import { describe, it, expect, vi } from 'vitest';
import { fireEvent, screen, waitFor, within } from '@testing-library/react';
import { PtStagePath } from '../components/run/PtStagePath';
import { interpTeq } from '../hooks/useEquilibrium';
import { renderWithMantine } from './helpers';
import { ptRecord } from './ptStagesFixture';

describe('Cooling-and-hold path', () => {
  it('keeps the model region and the hydrate evidence apart, on a clock that starts with cooling', () => {
    renderWithMantine(<PtStagePath rec={ptRecord()} />);
    expect(screen.getByTestId('pt-region')).toHaveTextContent(/Entered the region where hydrate is thermodynamically favored.*At 5\.0 min.*not hydrate detection/);
    expect(screen.getByTestId('pt-hydrate')).toHaveTextContent(/Not reviewed.*automatic candidate at 10\.0 min waits for review/i);
    expect(screen.queryByText('Hydrate detected')).toBeNull();
    expect(screen.getByTestId('pt-stage-3')).toHaveTextContent('temperature: 1 (longest 120 s)');
    expect(screen.getByTestId('pt-no-baseline')).toHaveTextContent('No baseline frame');
  });
  it('breaks the measured line where readings are missing', () => {
    renderWithMantine(<PtStagePath rec={ptRecord()} />);
    const red = screen.getByRole('img', { name: 'Temperature over time' }).querySelectorAll('polyline[stroke="#e03131"]');
    expect(red).toHaveLength(2);
  });
  it('shows the reviewed interval and links evidence', () => {
    renderWithMantine(<PtStagePath rec={ptRecord({ hydrate: { state: 'detected', actor: 'noah', last_negative_s: 840, first_positive_s: 900 } })} evidenceHref={(e) => `/file/${e.path}`} />);
    expect(screen.getByTestId('pt-hydrate')).toHaveTextContent(/Hydrate detected.*first positive observation at 10\.0 min.*Last usable negative at 9\.0 min/);
    expect(within(screen.getByTestId('pt-stage-1')).getByText('spectrum at -4.7 min')).toHaveAttribute('href', '/file/raman/s1.csv');
  });
  it('without a verified pressure shows the temperature trace and no P-T path', () => {
    const r = ptRecord({ pressure: { label: 'Reactor pressure', missing: 'No verified absolute reactor pressure is recorded.' }, region: { state: 'unavailable', reason: 'No verified absolute reactor pressure is recorded.', t_s: null } });
    renderWithMantine(<PtStagePath rec={{ ...r, trace: { ...r.trace, p_bar: r.trace.p_bar.map(() => null) } }} />);
    expect(screen.getByTestId('pt-path-unavailable')).toHaveTextContent('No verified absolute reactor pressure');
    expect(screen.queryByRole('img', { name: 'Pressure–temperature path' })).toBeNull();
    expect(screen.getByRole('img', { name: 'Temperature over time' })).toBeInTheDocument();
  });
  it('marks a stage on imported data and shows a refusal', async () => {
    const onMark = vi.fn(async () => 'Stage 2 would be out of order');
    renderWithMantine(<PtStagePath rec={ptRecord({ can_mark: true, live: true, source_mode: 'CSV_IMPORT' })} onMark={onMark} />);
    fireEvent.change(screen.getByLabelText(/Minutes since the first sample/), { target: { value: '5' } });
    fireEvent.click(screen.getByRole('button', { name: 'Mark start' }));
    await waitFor(() => expect(onMark).toHaveBeenCalledWith(1, 300));
    expect(await screen.findByTestId('pt-mark-error')).toHaveTextContent('out of order');
  });
  it('never extrapolates an equilibrium curve', () => {
    const c = { t_c: [1.5, 6.2, 9.8], p_bar: [15, 26.5, 44.5] };
    expect(interpTeq(c, 26.5)).toBeCloseTo(6.2);
    expect(interpTeq(c, 80)).toBeNull();
    expect(interpTeq(c, 10)).toBeNull();
  });
});
