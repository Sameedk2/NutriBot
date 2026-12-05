import { ApiError, GOOGLE_LOGIN_PATH } from "@/api";

/**
 * Starts the backend-driven Google redirect flow (authorization code + PKCE + state + nonce).
 *
 * /auth/google/login answers 302 to Google and sets a short-lived HttpOnly cookie that ties the
 * flow to this browser, so the browser itself must make the navigation. We first ask with
 * redirect:"manual" so that a misconfigured server (503 GOOGLE_NOT_CONFIGURED) shows a message
 * here instead of dumping JSON on a blank page.
 */
export async function startGoogleSignIn(): Promise<void> {
  let response: Response;
  try {
    response = await fetch(GOOGLE_LOGIN_PATH, { redirect: "manual", credentials: "same-origin" });
  } catch {
    throw new ApiError({ status: 0, code: "NETWORK_ERROR", message: "Network error" });
  }
  if (response.type === "opaqueredirect" || (response.status >= 300 && response.status < 400)) {
    window.location.assign(GOOGLE_LOGIN_PATH);
    return;
  }
  let code = "GOOGLE_UNAVAILABLE";
  let message = "Google sign-in is unavailable";
  try {
    const body = await response.json();
    code = body?.error?.code ?? code;
    message = body?.error?.message ?? message;
  } catch {
    /* not JSON */
  }
  throw new ApiError({ status: response.status, code, message, retryAfter: Number(response.headers.get("Retry-After")) || null });
}
