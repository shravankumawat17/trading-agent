import type { ErrorEnvelope } from "./types";

export interface ParsedApiError {
  status: number;
  code: string;
  message: string;
  requestId?: string;
  retryable: boolean;
}

export function parseApiError(error: unknown, status: number): ParsedApiError {
  if (error && typeof error === "object" && "code" in error && "message" in error) {
    const env = error as ErrorEnvelope;
    return {
      status,
      code: String(env.code),
      message: String(env.message),
      requestId: env.request_id,
      retryable: Boolean(env.retryable),
    };
  }
  return {
    status,
    code: status === 0 ? "NETWORK_ERROR" : `HTTP_${status}`,
    message:
      status === 0
        ? "Cannot reach the local research backend. Ensure uvicorn is running on 127.0.0.1:8000."
        : "The request could not be completed.",
    retryable: status === 0 || status >= 500,
  };
}

export function createIdempotencyKey(prefix: string): string {
  if (typeof crypto !== "undefined" && typeof crypto.randomUUID === "function") {
    return `${prefix}-${crypto.randomUUID()}`;
  }
  return `${prefix}-${Date.now()}-${Math.random().toString(36).slice(2, 10)}`;
}
