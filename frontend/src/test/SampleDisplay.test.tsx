import { describe, it, expect } from 'vitest';
import { screen } from '@testing-library/react';
import { SampleDisplay } from '../components/SampleDisplay';
import { renderWithMantine } from './helpers';
import type { Sample } from '../types';

const makeSample = (overrides: Partial<Sample> = {}): Sample => ({
  t_s: 1000,
  channel: 'T_rail_C',
  value: 23.45,
  kind: 'simulated',
  quality: 'ok',
  source: 'sim',
  ...overrides,
});

describe('SampleDisplay', () => {
  it('shows value', () => {
    renderWithMantine(<SampleDisplay sample={makeSample()} label="T rail" />);
    expect(screen.getByText('23.45')).toBeInTheDocument();
  });

  it('shows kind badge', () => {
    renderWithMantine(<SampleDisplay sample={makeSample({ kind: 'simulated' })} />);
    expect(screen.getByText('simulated')).toBeInTheDocument();
  });

  it('shows missing for null sample', () => {
    renderWithMantine(<SampleDisplay sample={null} label="T rail" />);
    expect(screen.getByText('missing')).toBeInTheDocument();
  });

  it('shows missing when quality is missing', () => {
    renderWithMantine(<SampleDisplay sample={makeSample({ quality: 'missing', value: null })} />);
    expect(screen.getByText('missing')).toBeInTheDocument();
  });

  it('shows stale indicator', () => {
    renderWithMantine(<SampleDisplay sample={makeSample({ quality: 'stale' })} />);
    expect(screen.getByText('⏳')).toBeInTheDocument();
  });

  it('renders measured kind', () => {
    renderWithMantine(<SampleDisplay sample={makeSample({ kind: 'measured' })} />);
    expect(screen.getByText('measured')).toBeInTheDocument();
  });
});
