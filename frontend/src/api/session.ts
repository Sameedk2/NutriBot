/**
 * Where the session lives.
 *
 * The access token (15 minutes) is kept in memory only. The refresh token must survive a page
 * reload, so it is kept in localStorage; the API returns it in JSON and does not use cookies for
 * sessions. That trades some exposure to script injection for a usable app: mitigated by the
 * backend's rotation with reuse detection, the strict CSP on API responses and React's escaping.
 */
import type { components } from "./schema";

export type TokenPair = components["schemas"]["TokenPair"];

const REFRESH_KEY = "nutribot.refresh";

type Listener = () => void;

class SessionStore {
  private access: string | null = null;
  private listeners = new Set<Listener>();

  getAccessToken(): string | null {
    return this.access;
  }

  getRefreshToken(): string | null {
    try {
      return localStorage.getItem(REFRESH_KEY);
    } catch {
      return null;
    }
  }

  setTokens(tokens: Pick<TokenPair, "access_token" | "refresh_token">): void {
    this.access = tokens.access_token;
    try {
      localStorage.setItem(REFRESH_KEY, tokens.refresh_token);
    } catch {
      /* storage unavailable (private mode): the session lasts until reload */
    }
  }

  clear(): void {
    this.access = null;
    try {
      localStorage.removeItem(REFRESH_KEY);
    } catch {
      /* ignore */
    }
    this.emit();
  }

  /** Subscribe to "the session ended" (refresh failed, or another tab signed out). */
  onEnded(listener: Listener): () => void {
    this.listeners.add(listener);
    const onStorage = (event: StorageEvent) => {
      if (event.key === REFRESH_KEY && event.newValue === null) {
        this.access = null;
        listener();
      }
    };
    window.addEventListener("storage", onStorage);
    return () => {
      this.listeners.delete(listener);
      window.removeEventListener("storage", onStorage);
    };
  }

  private emit(): void {
    for (const listener of [...this.listeners]) listener();
  }
}

export const session = new SessionStore();
