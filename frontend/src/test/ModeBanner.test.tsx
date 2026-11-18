import { describe, it, expect } from 'vitest';
import { screen } from '@testing-library/react';
import { ModeBanner } from '../components/ModeBanner';
import { renderWithMantine } from './helpers';

describe('ModeBanner', () => {
  it('shows SIMULATION mode badge and label', () => {
    renderWithMantine(<ModeBanner mode="SIMULATION" connected={true} />);
    // Badge + label text both contain SIMULATION
    expect(screen.getAllByText(/SIMULATION/).length).toBeGreaterThanOrEqual(1);
    expect(screen.getByText(/Generated signals/)).toBeInTheDocument();
  });

  it('shows REPLAY mode badge and label', () => {
    renderWithMantine(<ModeBanner mode="REPLAY" connected={true} />);
    expect(screen.getAllByText(/REPLAY/).length).toBeGreaterThanOrEqual(1);
    expect(screen.getByText(/Playing recorded/)).toBeInTheDocument();
  });

  it('shows LIVE mode badge and label', () => {
    renderWithMantine(<ModeBanner mode="LIVE" connected={true} />);
    expect(screen.getAllByText(/LIVE/).length).toBeGreaterThanOrEqual(1);
    expect(screen.getByText(/verify connections/)).toBeInTheDocument();
  });

  it('shows disconnected state', () => {
    renderWithMantine(<ModeBanner mode="SIMULATION" connected={false} />);
    expect(screen.getByText(/Disconnected/)).toBeInTheDocument();
  });

  it('shows connected state', () => {
    renderWithMantine(<ModeBanner mode="SIMULATION" connected={true} />);
    expect(screen.getByText(/WebSocket connected/)).toBeInTheDocument();
  });
});
