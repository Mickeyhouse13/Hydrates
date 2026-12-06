/** Operator-entered lab access key; only a server-issued HttpOnly cookie remains. */
import { useEffect, useState, type ReactNode } from 'react';
import { Alert, Anchor, Button, Card, PasswordInput, Stack, Text, TextInput, Title } from '@mantine/core';
import { AuthContext, OPEN_AUTH, type AuthInfo } from '../hooks/auth';
import { get, post } from '../utils/api';

// ONLY the explicitly built static cloud preview can display offline UI without
// a backend. Local LIVE/REPLAY/SIMULATION deployments preserve API authentication.
const STATIC_PREVIEW = import.meta.env.VITE_MH100_STATIC_PREVIEW === 'true';

export function AuthGate({ children }: { children: ReactNode }) {
  const [status, setStatus] = useState<AuthInfo | null>(null);
  const [accessKey, setAccessKey] = useState('');
  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');
  const [useKey, setUseKey] = useState(false);
  const [error, setError] = useState('');
  const [submitting, setSubmitting] = useState(false);
  const [offlinePreview, setOfflinePreview] = useState(false);

  useEffect(() => {
    get<AuthInfo>('/api/auth/status')
      .then(setStatus)
      .catch(() => {
        if (STATIC_PREVIEW) {
          setOfflinePreview(true);
          setStatus({ ...OPEN_AUTH, authenticated: false });
        } else {
          setError('Cannot reach monitoring API. Confirm the backend is running.');
        }
      });
  }, []);

  const individual = !!status?.individual_users && !useKey;
  const signIn = async () => {
    setSubmitting(true);
    setError('');
    try {
      await post<AuthInfo>('/api/auth/login', individual ? { username, password } : { api_key: accessKey });
      setAccessKey(''); setPassword('');
      window.location.reload();
    } catch {
      setError(individual ? 'Sign-in failed. Check your user name and password.' : 'Authentication failed. Verify the lab monitoring access key.');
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
            {status?.required && individual && (
              <form onSubmit={(e) => { e.preventDefault(); void signIn(); }}>
                <Stack gap="sm">
                  <TextInput label="User name" value={username} onChange={(event) => setUsername(event.currentTarget.value)} autoComplete="username" data-testid="login-user" />
                  <PasswordInput label="Password" value={password} onChange={(event) => setPassword(event.currentTarget.value)} autoComplete="current-password" data-testid="login-password" />
                  <Button type="submit" loading={submitting} disabled={!username || !password} data-testid="login-submit">Sign in</Button>
                  <Anchor size="xs" component="button" type="button" onClick={() => setUseKey(true)}>Use the shared access key (read-only)</Anchor>
                </Stack>
              </form>
            )}
            {status?.required && !individual && (
              <>
                <PasswordInput label="Monitoring access key" value={accessKey}
                  onChange={(event) => setAccessKey(event.currentTarget.value)}
                  autoComplete="off" />
                <Button onClick={signIn} loading={submitting} disabled={!accessKey}>Unlock dashboard</Button>
                {status.individual_users && <Anchor size="xs" component="button" type="button" onClick={() => setUseKey(false)}>Sign in with a user name instead</Anchor>}
              </>
            )}
            {error && <Alert color="red">{error}</Alert>}
            {!status && !error && <Text size="sm" c="dimmed">Checking dashboard access…</Text>}
          </Stack>
        </Card>
      </Stack>
    );
  }
  return <AuthContext.Provider value={status}>
    {offlinePreview && <Alert color="orange" role="status" title="Cloud preview — experimental backend offline">
      All original experimental pages are available to review, but laboratory measurements,
      run recording, instrument telemetry, and equipment commands are unavailable.
      The authorized local FastAPI service and institutional network integration are not connected.
    </Alert>}
    {children}
  </AuthContext.Provider>;
}
