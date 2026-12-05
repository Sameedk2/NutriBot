import { useQueryClient } from "@tanstack/react-query";
import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { authApi, refreshSession, session, usersApi, type AuthResponse, type User } from "@/api";

type Status = "loading" | "authenticated" | "anonymous";

interface AuthContextValue {
  status: Status;
  user: User | null;
  /** True when the previous session ended on its own (expired / signed out elsewhere). */
  sessionEnded: boolean;
  /** Adopt the tokens + user returned by login, register, Google. */
  signIn: (result: AuthResponse) => void;
  signOut: () => Promise<void>;
  signOutEverywhere: () => Promise<void>;
  setUser: (user: User) => void;
  dismissSessionEnded: () => void;
}

const AuthContext = createContext<AuthContextValue | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const queryClient = useQueryClient();
  const [status, setStatus] = useState<Status>("loading");
  const [user, setUserState] = useState<User | null>(null);
  const [sessionEnded, setSessionEnded] = useState(false);
  const booted = useRef(false);

  // Restore a session on load: trade the stored refresh token for a fresh access token.
  useEffect(() => {
    if (booted.current) return;
    booted.current = true; // StrictMode runs effects twice in dev: boot once, and never discard its result
    void (async () => {
      if (!session.getRefreshToken()) {
        setStatus("anonymous");
        return;
      }
      try {
        if (!(await refreshSession())) throw new Error("no session");
        setUserState(await usersApi.me());
        setStatus("authenticated");
      } catch {
        setStatus("anonymous");
      }
    })();
  }, []);

  // The API client reports a dead session (refresh rejected, or another tab signed out).
  useEffect(
    () =>
      session.onEnded(() => {
        setUserState(null);
        setStatus("anonymous");
        setSessionEnded(true);
        queryClient.clear();
      }),
    [queryClient],
  );

  const signIn = useCallback(
    (result: AuthResponse) => {
      queryClient.clear(); // never show the previous person's cached data
      session.setTokens(result.tokens);
      setUserState(result.user);
      setSessionEnded(false);
      setStatus("authenticated");
    },
    [queryClient],
  );

  const end = useCallback(() => {
    session.clear();
    setUserState(null);
    setStatus("anonymous");
    setSessionEnded(false);
    queryClient.clear();
  }, [queryClient]);

  const signOut = useCallback(async () => {
    const refresh = session.getRefreshToken();
    try {
      if (refresh) await authApi.logout(refresh);
    } catch {
      /* best effort: the local session is dropped either way */
    }
    end();
  }, [end]);

  const signOutEverywhere = useCallback(async () => {
    await authApi.logoutAll(); // throws on failure so the UI can say so; nothing is cleared then
    end();
  }, [end]);

  const value = useMemo<AuthContextValue>(
    () => ({
      status,
      user,
      sessionEnded,
      signIn,
      signOut,
      signOutEverywhere,
      setUser: setUserState,
      dismissSessionEnded: () => setSessionEnded(false),
    }),
    [status, user, sessionEnded, signIn, signOut, signOutEverywhere],
  );
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthContextValue {
  const value = useContext(AuthContext);
  if (!value) throw new Error("useAuth must be used inside <AuthProvider>");
  return value;
}

export function useUser(): User {
  const { user } = useAuth();
  if (!user) throw new Error("useUser requires a signed-in user");
  return user;
}
