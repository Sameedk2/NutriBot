import { isApiError, describeError } from "@/api";

/** Plain-language messages for the backend's error codes (see the API's error envelope). */
const BY_CODE: Record<string, string> = {
  INVALID_CREDENTIALS: "That email and password don't match. Check them and try again.",
  ACCOUNT_DISABLED: "This account has been disabled. Contact support if you think that's a mistake.",
  EMAIL_TAKEN: "There's already an account with that email. Try signing in instead.",
  INVALID_OR_EXPIRED_TOKEN: "This link has expired or was already used. Request a new one.",
  INVALID_CURRENT_PASSWORD: "Your current password isn't right.",
  PASSWORD_UNCHANGED: "Choose a password that's different from the current one.",
  PASSWORD_NOT_SET: "This account signs in with Google and has no password yet. Use “Forgot password” to create one.",
  OAUTH_STATE_INVALID:
    "That Google sign-in expired, or was started in a different browser. Start again from this page.",
  GOOGLE_AUTH_DENIED: "Google sign-in was cancelled. You can try again whenever you like.",
  GOOGLE_EMAIL_NOT_VERIFIED: "Google says that email address isn't verified, so we can't use it to sign you in.",
  GOOGLE_NOT_CONFIGURED: "Google sign-in isn't set up on this server yet. Use your email and password for now.",
  GOOGLE_UNAVAILABLE: "We couldn't reach Google just now. Try again in a minute.",
  GOOGLE_TOKEN_INVALID: "Google's response couldn't be verified. Please try again.",
  ACCOUNT_LINK_CONFLICT:
    "That email already belongs to an account linked to a different Google login, so we didn't merge them.",
  AUTH_UNAVAILABLE: "Sign-in is temporarily unavailable. Please try again shortly.",
};

export function authErrorMessage(error: unknown): string {
  if (isApiError(error) && BY_CODE[error.code]) return BY_CODE[error.code]!;
  return describeError(error);
}

export function messageForCode(code: string): string {
  return BY_CODE[code] ?? "Something went wrong. Please try again.";
}
