/** Operator-entered lab access key; only a server-issued HttpOnly cookie remains. */
import { useEffect, useState, type ReactNode } from 'react';
import { Alert, Button, Card, PasswordInput, Stack, Text, Title } from '@mantine/core';
import { get, post } from '../utils/api';

interface AuthStatus { required: boolean; authenticated: boolean }

// ONLY the explicitly built static cloud preview can display offline UI without
// a backend. Local LIVE/REPLAY/SIMULATION deployments preserve API authentication.
const STATIC_PREVIEW = import.meta.env.VITE_MH100_STATIC_PREVIEW === 'true';

export function AuthGate({ children }: { children: ReactNode }) {
  const [status, setStatus] = useState<AuthStatus | null>(null);
  const [accessKey, setAccessKey] = useState('');
  const [error, setError] = useState('');
  const [submitting, setSubmitting] = useState(false);
  const [offlinePreview, setOfflinePreview] = useState(false);

  useEffect(() => {
    get<AuthStatus>('/api/auth/status')
      .then(setStatus)
      .catch(() => {
        if (STATIC_PREVIEW) {
          setOfflinePreview(true);
          setStatus({ required: false, authenticated: false });
        } else {
          setError('Cannot reach monitoring API. Confirm the backend is running.');
        }
      });
  }, []);

  const signIn = async () => {
    setSubmitting(true);
    setError('');
    try {
      await post<AuthStatus>('/api/auth/login', { api_key: accessKey });
      setAccessKey('');
      window.location.reload();
    } catch {
      setError('Authentication failed. Verify the lab monitoring access key.');
    } finally {
      setSubmitting(false);
    }
  };

  if (!status || (status.required && !status.authenticated)) {
    return (
      <Stack maw={440} mx="auto" mt="xl" p="md">
        <Title order={3}>MH-100 lab monitoring</Title>
        <Card withBorder>
          <Stack gap="md">
            <Text size="sm">Local laboratory dashboard, read-only. Hardware safety controls remain independent.</Text>
            {status?.required && (
              <>
                <PasswordInput label="Monitoring access key" value={accessKey}
                  onChange={(event) => setAccessKey(event.currentTarget.value)}
                  autoComplete="off" />
                <Button onClick={signIn} loading={submitting} disabled={!accessKey}>Unlock dashboard</Button>
              </>
            )}
            {error && <Alert color="red">{error}</Alert>}
            {!status && !error && <Text size="sm" c="dimmed">Checking dashboard access…</Text>}
          </Stack>
        </Card>
      </Stack>
    );
  }
  return <>
    {offlinePreview && <Alert color="orange" role="status" title="Cloud preview — experimental backend offline">
      All original experimental pages are available to review, but laboratory measurements,
      run recording, instrument telemetry, and equipment commands are unavailable.
      The authorized local FastAPI service and institutional network integration are not connected.
    </Alert>}
    {children}
  </>;
}
