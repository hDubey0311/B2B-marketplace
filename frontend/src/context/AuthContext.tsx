import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from 'react';
import { api, setUnauthorizedHandler } from '../lib/api';
import type { AuthUser } from '../types/api';

export interface RegisterPayload {
  email: string;
  password: string;
  full_name: string;
  role: 'restaurant' | 'supplier';
  business_name: string;
  cuisine_type?: string;
  specialty?: string;
  phone?: string;
  address_line?: string;
  city?: string;
  state?: string;
  postal_code?: string;
}

interface AuthContextValue {
  user: AuthUser | null;
  loading: boolean;
  refreshUser: () => Promise<AuthUser | null>;
  login: (email: string, password: string) => Promise<AuthUser>;
  register: (payload: RegisterPayload) => Promise<AuthUser>;
  logout: () => Promise<void>;
  setUnreadNotifications: (count: number) => void;
  setUnreadMessages: (count: number) => void;
}

const AuthContext = createContext<AuthContextValue | null>(null);

function extractUser(res: unknown): AuthUser | null {
  if (!res || typeof res !== 'object') return null;
  const obj = res as Record<string, unknown>;
  const rawUser =
    'user' in obj && obj.user && typeof obj.user === 'object'
      ? (obj.user as Record<string, unknown>)
      : 'id' in obj && 'email' in obj && 'role' in obj
        ? obj
        : null;
  if (!rawUser) return null;

  const profile = (rawUser.profile && typeof rawUser.profile === 'object'
    ? (rawUser.profile as Record<string, unknown>)
    : null);

  const restaurant =
    (obj.restaurant as AuthUser['restaurant']) ??
    (rawUser.restaurant as AuthUser['restaurant']) ??
    (profile?.type === 'restaurant' ? (profile as unknown as AuthUser['restaurant']) : null);

  const supplier =
    (obj.supplier as AuthUser['supplier']) ??
    (rawUser.supplier as AuthUser['supplier']) ??
    (profile?.type === 'supplier' ? (profile as unknown as AuthUser['supplier']) : null);

  return {
    ...(rawUser as unknown as AuthUser),
    restaurant,
    supplier,
    unread_notifications:
      typeof obj.unread_notifications === 'number'
        ? obj.unread_notifications
        : typeof rawUser.unread_notifications === 'number'
          ? rawUser.unread_notifications
          : 0,
    unread_messages:
      typeof obj.unread_messages === 'number'
        ? obj.unread_messages
        : typeof rawUser.unread_messages === 'number'
          ? rawUser.unread_messages
          : 0,
  };
}

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<AuthUser | null>(null);
  const [loading, setLoading] = useState(true);

  const refreshUser = useCallback(async (): Promise<AuthUser | null> => {
    try {
      const data = await api.get<unknown>('/auth/me', { suppressUnauthorizedEvent: true });
      const parsed = extractUser(data);
      setUser(parsed);
      return parsed;
    } catch {
      setUser(null);
      return null;
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void refreshUser();
  }, [refreshUser]);

  useEffect(() => {
    setUnauthorizedHandler(() => {
      setUser(null);
    });
    return () => setUnauthorizedHandler(null);
  }, []);

  const login = useCallback(async (email: string, password: string): Promise<AuthUser> => {
    const data = await api.post<unknown>('/auth/login', { email, password }, { suppressUnauthorizedEvent: true });
    const parsed = extractUser(data);
    if (!parsed) {
      const refreshed = await refreshUser();
      if (!refreshed) throw new Error('Login succeeded but session could not be restored.');
      return refreshed;
    }
    setUser(parsed);
    // Fetch full profile counts if login response was compact
    void api
      .get<unknown>('/auth/me', { suppressUnauthorizedEvent: true })
      .then((me) => {
        const full = extractUser(me);
        if (full) setUser(full);
      })
      .catch((err) => {
        console.warn('Background /auth/me refresh failed:', err);
      });
    return parsed;
  }, [refreshUser]);

  const register = useCallback(async (payload: RegisterPayload): Promise<AuthUser> => {
    const data = await api.post<unknown>('/auth/register', payload, { suppressUnauthorizedEvent: true });
    const parsed = extractUser(data);
    if (!parsed) {
      const refreshed = await refreshUser();
      if (!refreshed) throw new Error('Registration succeeded but session could not be restored.');
      return refreshed;
    }
    setUser(parsed);
    return parsed;
  }, [refreshUser]);

  const logout = useCallback(async () => {
    try {
      await api.post('/auth/logout', {}, { suppressUnauthorizedEvent: true });
    } catch {
      // Clear local session regardless
    } finally {
      setUser(null);
    }
  }, []);

  const setUnreadNotifications = useCallback((count: number) => {
    setUser((prev) => (prev ? { ...prev, unread_notifications: Math.max(0, count) } : prev));
  }, []);

  const setUnreadMessages = useCallback((count: number) => {
    setUser((prev) => (prev ? { ...prev, unread_messages: Math.max(0, count) } : prev));
  }, []);

  const value = useMemo<AuthContextValue>(
    () => ({
      user,
      loading,
      refreshUser,
      login,
      register,
      logout,
      setUnreadNotifications,
      setUnreadMessages,
    }),
    [user, loading, refreshUser, login, register, logout, setUnreadNotifications, setUnreadMessages],
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error('useAuth must be used within AuthProvider');
  return ctx;
}
