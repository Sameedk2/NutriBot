/** The backend's error envelope: {"error": {"code", "message", "details", "request_id"}}. */
export interface FieldIssue {
  field: string;
  message: string;
}

export class ApiError extends Error {
  readonly status: number;
  readonly code: string;
  readonly details: unknown;
  readonly requestId: string | null;
  /** Seconds, from the Retry-After header on 429 responses. */
  readonly retryAfter: number | null;

  constructor(init: {
    status: number;
    code: string;
    message: string;
    details?: unknown;
    requestId?: string | null;
    retryAfter?: number | null;
  }) {
    super(init.message);
    this.name = "ApiError";
    this.status = init.status;
    this.code = init.code;
    this.details = init.details ?? null;
    this.requestId = init.requestId ?? null;
    this.retryAfter = init.retryAfter ?? null;
  }

  get isNetwork(): boolean {
    return this.code === "NETWORK_ERROR" || this.code === "TIMEOUT";
  }

  get isUnauthorized(): boolean {
    return this.status === 401;
  }

  /** Per-field problems from a 422, keyed by the last path segment ("body.email" -> "email"). */
  get fieldIssues(): Record<string, string> {
    const out: Record<string, string> = {};
    if (this.code !== "VALIDATION_ERROR" || !Array.isArray(this.details)) return out;
    for (const issue of this.details as FieldIssue[]) {
      if (!issue || typeof issue.field !== "string") continue;
      const key = issue.field.split(".").pop() ?? issue.field;
      if (!(key in out)) out[key] = cleanMessage(issue.message);
    }
    return out;
  }
}

/** Pydantic prefixes some messages with "Value error, "; people should not see that. */
export function cleanMessage(message: string): string {
  return message.replace(/^Value error, /, "");
}

export function isApiError(value: unknown): value is ApiError {
  return value instanceof ApiError;
}

/** Text safe to show a person for any thrown value. */
export function describeError(error: unknown, fallback = "Something went wrong. Please try again."): string {
  if (isApiError(error)) {
    if (error.isNetwork) return "Can't reach NutriBot right now. Check your connection and try again.";
    if (error.status >= 500) return "NutriBot hit a problem on its side. Please try again in a moment.";
    if (error.code === "RATE_LIMITED") {
      const wait = error.retryAfter;
      return wait && wait > 0
        ? `Too many attempts. Try again in ${formatWait(wait)}.`
        : "Too many attempts. Please wait a little and try again.";
    }
    return cleanMessage(error.message) || fallback;
  }
  return fallback;
}

function formatWait(seconds: number): string {
  if (seconds < 90) return `${Math.ceil(seconds)} seconds`;
  return `${Math.ceil(seconds / 60)} minutes`;
}
