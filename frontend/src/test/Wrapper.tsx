import { MantineProvider } from '@mantine/core';

export function Wrapper({ children }: { children: React.ReactNode }) {
  return <MantineProvider>{children}</MantineProvider>;
}
