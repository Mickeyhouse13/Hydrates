import { createContext, useContext } from 'react';

export interface AuthInfo {
  required: boolean;
  authenticated: boolean;
  user: string | null;
  role: 'viewer' | 'operator' | null;
  individual_users: boolean;
}

export const OPEN_AUTH: AuthInfo = { required: false, authenticated: true, user: null, role: 'operator', individual_users: false };

/** Who is signed in and what they may do. The server enforces roles; this only keeps the buttons honest. */
export const AuthContext = createContext<AuthInfo>(OPEN_AUTH);

export function useAuth() {
  const a = useContext(AuthContext);
  return { ...a, canWrite: a.role !== 'viewer', readOnlyHint: 'Read-only access: sign in as an operator to change runs.' };
}
