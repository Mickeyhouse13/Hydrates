/** Any address the app does not know: say so, instead of an empty page. */
import { Alert, Anchor, Stack, Title } from '@mantine/core';
import { Link, useLocation } from 'react-router-dom';

export function NotFound() {
  const { pathname } = useLocation();
  return (
    <Stack gap="md" data-testid="not-found">
      <Title order={3}>Page not found</Title>
      <Alert color="gray" variant="light">
        This app has no page at <b>{pathname}</b>. Choose a page from the menu, or <Anchor component={Link} to="/">open the Overview</Anchor>.
      </Alert>
    </Stack>
  );
}
