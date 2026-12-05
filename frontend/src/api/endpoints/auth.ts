import { http } from "../http";
import type { AuthResponse, TokenPair } from "../types";

export const authApi = {
  register: (body: { email: string; password: string; full_name?: string | null }) =>
    http.post<AuthResponse>("/auth/register", body, { auth: false }),
  login: (body: { email: string; password: string }) => http.post<AuthResponse>("/auth/login", body, { auth: false }),
  logout: (refresh_token: string) => http.post<void>("/auth/logout", { refresh_token }, { auth: false }),
  logoutAll: () => http.post<void>("/auth/logout-all"),
  changePassword: (body: { current_password: string; new_password: string }) =>
    http.post<TokenPair>("/auth/change-password", body),
  forgotPassword: (email: string) =>
    http.post<{ message: string }>("/auth/forgot-password", { email }, { auth: false }),
  resetPassword: (body: { token: string; new_password: string }) =>
    http.post<{ message: string }>("/auth/reset-password", body, { auth: false }),
  verifyEmail: (token: string) => http.post<{ message: string }>("/auth/verify-email", { token }, { auth: false }),
  resendVerification: () => http.post<void>("/auth/resend-verification"),
  /** Finish the Google redirect flow. The state cookie set by /auth/google/login rides along. */
  googleCallback: (query: { code: string; state: string }) =>
    http.get<AuthResponse>("/auth/google/callback", { auth: false, query }),
};

export const GOOGLE_LOGIN_PATH = "/api/v1/auth/google/login";
