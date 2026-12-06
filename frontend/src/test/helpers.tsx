/** Test wrapper with MantineProvider. */
import { Wrapper } from './Wrapper';
import { render, type RenderOptions } from '@testing-library/react';
import type { ReactElement } from 'react';


export function renderWithMantine(ui: ReactElement, options?: Omit<RenderOptions, 'wrapper'>) {
  return render(ui, { wrapper: Wrapper, ...options });
}
