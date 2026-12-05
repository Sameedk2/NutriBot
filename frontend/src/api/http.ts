/**
 * The one place that talks to the network. Every endpoint module goes through `request`, which
 * adds the bearer token, turns the error envelope into `ApiError`, and quietly renews an expired
 * access token exactly once per failure (concurrent requests share a single refresh call, which
 * matters because refresh tokens rotate and a second use would look like theft).
 */
import { ApiError } from "./errors";
import { session, type TokenPair } from "./session";

export const API_BASE = "/api/v1";
const TIMEOUT_MS = 20_000;

type Query = Record<string, string | number | boolean | null | undefined>;

export interface RequestOptions {
  query?: Query;
  body?: unknown;
  /** false for endpoints that are public (login, register...). Default true. */
  auth?: boolean;
  signal?: AbortSignal;
}

let refreshInFlight: Promise<boolean> | null = null;

export function buildUrl(path: string, query?: Query): string {
  const url = `${API_BASE}${path}`;
  if (!query) return url;
  const params = new URLSearchParams();
  for (const [key, value] of Object.entries(query)) {
    if (value === undefined || value === null || value === "") continue;
    params.set(key, String(value));
  }
  const qs = params.toString();
  return qs ? `${url}?${qs}` : url;
}

async function parseError(response: Response): Promise<ApiError> {
  const retry = Number(response.headers.get("Retry-After"));
  let envelope: { error?: { code?: string; message?: string; details?: unknown; request_id?: string | null } } = {};
  try {
    envelope = await response.json();
  } catch {
    /* non-JSON body (proxy error page etc.) */
  }
  const body = envelope.error;
  return new ApiError({
    status: response.status,
    code: body?.code ?? (response.status >= 500 ? "SERVER_ERROR" : "REQUEST_FAILED"),
    message: body?.message ?? response.statusText ?? "Request failed",
    details: body?.details,
    requestId: body?.request_id ?? response.headers.get("X-Request-ID"),
    retryAfter: Number.isFinite(retry) && retry > 0 ? retry : null,
  });
}

async function send(method: string, path: string, options: RequestOptions): Promise<Response> {
  const headers: Record<string, string> = { Accept: "application/json" };
  if (options.body !== undefined) headers["Content-Type"] = "application/json";
  if (options.auth !== false) {
    const token = session.getAccessToken();
    if (token) headers.Authorization = `Bearer ${token}`;
  }

  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(new DOMException("timeout", "TimeoutError")), TIMEOUT_MS);
  const onAbort = () => controller.abort(options.signal?.reason);
  options.signal?.addEventListener("abort", onAbort, { once: true });
  try {
    return await fetch(buildUrl(path, options.query), {
      method,
      headers,
      body: options.body === undefined ? undefined : JSON.stringify(options.body),
      signal: controller.signal,
      credentials: "same-origin",
    });
  } catch (error) {
    if (options.signal?.aborted) throw error; // the caller cancelled: not an error to report
    const timedOut = controller.signal.aborted;
    throw new ApiError({
      status: 0,
      code: timedOut ? "TIMEOUT" : "NETWORK_ERROR",
      message: timedOut ? "The request took too long" : "Network error",
    });
  } finally {
    clearTimeout(timer);
    options.signal?.removeEventListener("abort", onAbort);
  }
}

/** Renew the access token. Resolves false (and ends the session) if that is not possible. */
export function refreshSession(): Promise<boolean> {
  refreshInFlight ??= (async () => {
    const refresh = session.getRefreshToken();
    if (!refresh) return false;
    try {
      const response = await send("POST", "/auth/refresh", { auth: false, body: { refresh_token: refresh } });
      if (!response.ok) {
        const error = await parseError(response);
        // A network hiccup or server error must not log the person out; only a real rejection does.
        if (error.status === 401 || error.status === 403) session.clear();
        return false;
      }
      session.setTokens((await response.json()) as TokenPair);
      return true;
    } catch {
      return false;
    }
  })().finally(() => {
    refreshInFlight = null;
  });
  return refreshInFlight;
}

export async function request<T>(method: string, path: string, options: RequestOptions = {}): Promise<T> {
  let response = await send(method, path, options);
  // Whether the 401 means "this session is dead" (as opposed to "we could not renew right now").
  let sessionIsDead = false;

  if (response.status === 401 && options.auth !== false) {
    if (!session.getRefreshToken()) {
      sessionIsDead = true;
    } else if (await refreshSession()) {
      response = await send(method, path, options);
      sessionIsDead = response.status === 401; // a fresh token was refused: the account is gone
    }
    // else: refresh failed. If the server rejected it, refreshSession already ended the session;
    // if it was only a network/server hiccup we keep the session and just surface the 401.
  }

  if (!response.ok) {
    const error = await parseError(response);
    if (sessionIsDead) session.clear();
    throw error;
  }
  if (response.status === 204) return undefined as T;
  return (await response.json()) as T;
}

export const http = {
  get: <T>(path: string, options?: RequestOptions) => request<T>("GET", path, options),
  post: <T>(path: string, body?: unknown, options?: RequestOptions) => request<T>("POST", path, { ...options, body }),
  put: <T>(path: string, body?: unknown, options?: RequestOptions) => request<T>("PUT", path, { ...options, body }),
  patch: <T>(path: string, body?: unknown, options?: RequestOptions) => request<T>("PATCH", path, { ...options, body }),
  delete: <T = void>(path: string, options?: RequestOptions) => request<T>("DELETE", path, options),
};
