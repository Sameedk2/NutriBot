import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { ApiError } from "./errors";
import { buildUrl, http, refreshSession } from "./http";
import { session } from "./session";

const json = (body: unknown, init: ResponseInit = {}) =>
  new Response(JSON.stringify(body), { headers: { "Content-Type": "application/json" }, ...init });

const envelope = (code: string, message: string, status: number, details: unknown = null) =>
  json({ error: { code, message, details, request_id: "req-123456" } }, { status });

const tokens = (n: number) => ({
  access_token: `access-${n}`,
  refresh_token: `refresh-token-value-${n}-xxxxxxxx`,
  token_type: "bearer",
  expires_in: 900,
});

describe("http client", () => {
  const fetchMock = vi.fn<typeof fetch>();

  beforeEach(() => {
    vi.stubGlobal("fetch", fetchMock);
    fetchMock.mockReset();
    localStorage.clear();
    session.clear();
  });
  afterEach(() => vi.unstubAllGlobals());

  it("builds query strings and skips empty values", () => {
    expect(buildUrl("/foods", { q: "dal", scope: "all", offset: 0, empty: "", gone: undefined, nil: null })).toBe(
      "/api/v1/foods?q=dal&scope=all&offset=0",
    );
    expect(buildUrl("/water")).toBe("/api/v1/water");
  });

  it("sends the bearer token and parses JSON", async () => {
    session.setTokens(tokens(1));
    fetchMock.mockResolvedValueOnce(json({ hello: "world" }));
    await expect(http.get("/users/me")).resolves.toEqual({ hello: "world" });
    const init = fetchMock.mock.calls[0]![1]!;
    expect((init.headers as Record<string, string>).Authorization).toBe("Bearer access-1");
  });

  it("does not attach a token to public endpoints", async () => {
    session.setTokens(tokens(1));
    fetchMock.mockResolvedValueOnce(json({}));
    await http.post("/auth/login", {}, { auth: false });
    expect((fetchMock.mock.calls[0]![1]!.headers as Record<string, string>).Authorization).toBeUndefined();
  });

  it("returns undefined for 204", async () => {
    fetchMock.mockResolvedValueOnce(new Response(null, { status: 204 }));
    await expect(http.delete("/meals/x")).resolves.toBeUndefined();
  });

  it("turns the error envelope into ApiError with field issues", async () => {
    fetchMock.mockResolvedValueOnce(
      envelope("VALIDATION_ERROR", "Request validation failed", 422, [
        { field: "body.email", message: "Value error, bad address" },
      ]),
    );
    const error = (await http.post("/auth/register", {}, { auth: false }).catch((e) => e)) as ApiError;
    expect(error).toBeInstanceOf(ApiError);
    expect(error.code).toBe("VALIDATION_ERROR");
    expect(error.requestId).toBe("req-123456");
    expect(error.fieldIssues).toEqual({ email: "bad address" });
  });

  it("reads Retry-After on 429", async () => {
    fetchMock.mockResolvedValueOnce(
      new Response(JSON.stringify({ error: { code: "RATE_LIMITED", message: "Slow down" } }), {
        status: 429,
        headers: { "Content-Type": "application/json", "Retry-After": "42" },
      }),
    );
    const error = (await http.post("/auth/login", {}, { auth: false }).catch((e) => e)) as ApiError;
    expect(error.retryAfter).toBe(42);
  });

  it("copes with a non-JSON error body", async () => {
    fetchMock.mockResolvedValueOnce(new Response("<html>bad gateway</html>", { status: 502 }));
    const error = (await http.get("/dashboard").catch((e) => e)) as ApiError;
    expect(error.status).toBe(502);
    expect(error.code).toBe("SERVER_ERROR");
  });

  it("reports network failures as NETWORK_ERROR", async () => {
    fetchMock.mockRejectedValueOnce(new TypeError("Failed to fetch"));
    const error = (await http.get("/dashboard").catch((e) => e)) as ApiError;
    expect(error.code).toBe("NETWORK_ERROR");
    expect(error.isNetwork).toBe(true);
  });

  it("refreshes once on 401 and retries the original request", async () => {
    session.setTokens(tokens(1));
    fetchMock
      .mockResolvedValueOnce(envelope("TOKEN_EXPIRED", "expired", 401))
      .mockResolvedValueOnce(json(tokens(2)))
      .mockResolvedValueOnce(json({ ok: true }));
    await expect(http.get("/users/me")).resolves.toEqual({ ok: true });
    expect(fetchMock).toHaveBeenCalledTimes(3);
    const refreshBody = JSON.parse(fetchMock.mock.calls[1]![1]!.body as string);
    expect(refreshBody.refresh_token).toBe("refresh-token-value-1-xxxxxxxx");
    expect((fetchMock.mock.calls[2]![1]!.headers as Record<string, string>).Authorization).toBe("Bearer access-2");
    expect(session.getRefreshToken()).toBe("refresh-token-value-2-xxxxxxxx");
  });

  it("shares ONE refresh between concurrent requests (tokens rotate, a second use looks like theft)", async () => {
    session.setTokens(tokens(1));
    let refreshCalls = 0;
    fetchMock.mockImplementation(async (input, init) => {
      const url = String(input);
      if (url.endsWith("/auth/refresh")) {
        refreshCalls += 1;
        return json(tokens(2));
      }
      const auth = (init!.headers as Record<string, string>).Authorization;
      return auth === "Bearer access-2" ? json({ ok: url }) : envelope("TOKEN_EXPIRED", "expired", 401);
    });
    const results = await Promise.all([http.get("/a"), http.get("/b"), http.get("/c")]);
    expect(refreshCalls).toBe(1);
    expect(results).toHaveLength(3);
  });

  it("ends the session when the refresh token is rejected", async () => {
    session.setTokens(tokens(1));
    const ended = vi.fn();
    const off = session.onEnded(ended);
    fetchMock
      .mockResolvedValueOnce(envelope("TOKEN_EXPIRED", "expired", 401))
      .mockResolvedValueOnce(envelope("INVALID_REFRESH_TOKEN", "bad", 401))
      .mockResolvedValue(envelope("TOKEN_EXPIRED", "expired", 401));
    const error = (await http.get("/users/me").catch((e) => e)) as ApiError;
    expect(error.status).toBe(401);
    expect(session.getRefreshToken()).toBeNull();
    expect(session.getAccessToken()).toBeNull();
    expect(ended).toHaveBeenCalled();
    off();
  });

  it("keeps the session when the refresh attempt fails for a transient reason", async () => {
    session.setTokens(tokens(1));
    fetchMock.mockResolvedValueOnce(envelope("TOKEN_EXPIRED", "expired", 401)).mockRejectedValueOnce(new TypeError("offline"));
    await http.get("/users/me").catch(() => undefined);
    expect(session.getRefreshToken()).toBe("refresh-token-value-1-xxxxxxxx");
  });

  it("refreshSession resolves false without a stored refresh token", async () => {
    await expect(refreshSession()).resolves.toBe(false);
    expect(fetchMock).not.toHaveBeenCalled();
  });

  it("does not try to refresh on a failed login", async () => {
    session.setTokens(tokens(1));
    fetchMock.mockResolvedValueOnce(envelope("INVALID_CREDENTIALS", "Incorrect email or password", 401));
    const error = (await http.post("/auth/login", {}, { auth: false }).catch((e) => e)) as ApiError;
    expect(error.code).toBe("INVALID_CREDENTIALS");
    expect(fetchMock).toHaveBeenCalledTimes(1);
    expect(session.getRefreshToken()).not.toBeNull();
  });
});
