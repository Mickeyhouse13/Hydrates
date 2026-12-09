import { describe, it, expect } from 'vitest';
import { screen } from '@testing-library/react';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import { renderWithMantine } from './helpers';
import { NotFound } from '../pages/NotFound';

describe('unknown address', () => {
  it('says the page does not exist and links to the Overview', () => {
    renderWithMantine(<MemoryRouter initialEntries={['/figure-studio']}><Routes><Route path="*" element={<NotFound />} /></Routes></MemoryRouter>);
    expect(screen.getByTestId('not-found')).toHaveTextContent('This app has no page at /figure-studio');
    expect(screen.getByRole('link', { name: 'open the Overview' })).toHaveAttribute('href', '/');
  });
});
