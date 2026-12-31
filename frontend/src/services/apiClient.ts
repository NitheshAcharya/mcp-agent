import type { ApiErrorPayload } from '../types';

const RAW_API_BASE =
  (import.meta.env.VITE_API_BASE_URL as string | undefined)?.trim() ||
  'http://127.0.0.1:8000/api/v1';

export const API_BASE_URL = RAW_API_BASE.replace(/\/+$/, '');

const DEFAULT_TIMEOUT_MS = 10000;

function createSessionId(): string {
  if (
    typeof globalThis !== 'undefined' &&
    globalThis.crypto &&
    typeof globalThis.crypto.randomUUID === 'function'
  ) {
    return globalThis.crypto.randomUUID();
  }
  return `sess-${Date.now()}-${Math.random().toString(36).slice(2, 10)}`;
}

// Ephemeral in-memory session identifier — cleared automatically on page reload.
let currentSessionId = createSessionId();

export function getSessionId(): string {
  return currentSessionId;
}

export function resetSessionId(): string {
  currentSessionId = createSessionId();
  return currentSessionId;
}

export class ApiError extends Error {
  readonly status: number;
  readonly code: string;
  readonly details: unknown;
  readonly isNetworkError: boolean;

  constructor(
    message: string,
    status: number,
    code = 'api_error',
    details: unknown = null,
    isNetworkError = false,
  ) {
    super(message);
    this.name = 'ApiError';
    this.status = status;
    this.code = code;
    this.details = details;
    this.isNetworkError = isNetworkError;
  }

  get isDatabaseUnavailable(): boolean {
    return (
      this.code === 'database_not_configured' ||
      this.code === 'database_unavailable' ||
      this.status === 503
    );
  }
}

export interface ApiRequestOptions {
  method?: 'GET' | 'POST' | 'PUT' | 'PATCH' | 'DELETE';
  body?: unknown;
  signal?: AbortSignal;
  timeoutMs?: number;
}

function isErrorPayload(value: unknown): value is ApiErrorPayload {
  return (
    typeof value === 'object' &&
    value !== null &&
    'error' in value &&
    typeof (value as Record<string, unknown>).error === 'object' &&
    (value as Record<string, unknown>).error !== null
  );
}

function buildUrl(path: string): string {
  const normalizedPath = path.startsWith('/') ? path : `/${path}`;
  return `${API_BASE_URL}${normalizedPath}`;
}

export async function apiRequest<T>(
  path: string,
  options: ApiRequestOptions = {},
): Promise<T> {
  const { method = 'GET', body, signal, timeoutMs = DEFAULT_TIMEOUT_MS } = options;

  const controller = new AbortController();
  let timedOut = false;
  const timeoutId = globalThis.setTimeout(() => {
    timedOut = true;
    controller.abort();
  }, timeoutMs);

  const onExternalAbort = () => controller.abort();
  if (signal) {
    if (signal.aborted) {
      globalThis.clearTimeout(timeoutId);
      throw new ApiError('Request was cancelled.', 0, 'aborted', null, true);
    }
    signal.addEventListener('abort', onExternalAbort, { once: true });
  }

  const headers: Record<string, string> = {
    Accept: 'application/json',
    'X-Session-Id': currentSessionId,
  };
  let serializedBody: string | undefined;
  if (body !== undefined) {
    headers['Content-Type'] = 'application/json';
    serializedBody = JSON.stringify(body);
  }

  try {
    const response = await fetch(buildUrl(path), {
      method,
      headers,
      body: serializedBody,
      signal: controller.signal,
    });

    if (response.status === 204) {
      return undefined as T;
    }

    const contentType = response.headers.get('content-type') || '';
    const isJson = contentType.includes('application/json');
    const payload: unknown = isJson
      ? await response.json().catch(() => null)
      : await response.text().catch(() => '');

    if (!response.ok) {
      if (isErrorPayload(payload)) {
        const errDetail = payload.error;
        throw new ApiError(
          typeof errDetail.message === 'string' && errDetail.message.trim()
            ? errDetail.message
            : `Request failed with status ${response.status}.`,
          response.status,
          typeof errDetail.code === 'string' && errDetail.code.trim()
            ? errDetail.code
            : 'api_error',
          errDetail.details ?? null,
        );
      }

      throw new ApiError(
        `Backend returned HTTP ${response.status}.`,
        response.status,
        'http_error',
      );
    }

    return payload as T;
  } catch (err) {
    if (err instanceof ApiError) {
      throw err;
    }

    if (timedOut) {
      throw new ApiError(
        `Backend request timed out after ${Math.round(timeoutMs / 1000)}s.`,
        0,
        'timeout',
        null,
        true,
      );
    }

    if (err instanceof DOMException && err.name === 'AbortError') {
      throw new ApiError('Request was cancelled.', 0, 'aborted', null, true);
    }

    throw new ApiError(
      `Unable to reach backend API at ${API_BASE_URL}. Ensure the FastAPI server is running.`,
      0,
      'network_error',
      null,
      true,
    );
  } finally {
    globalThis.clearTimeout(timeoutId);
    if (signal) {
      signal.removeEventListener('abort', onExternalAbort);
    }
  }
}

export function getErrorMessage(error: unknown, fallback = 'An unexpected error occurred.'): string {
  if (error instanceof ApiError) {
    if (error.code === 'validation_error' && Array.isArray(error.details) && error.details.length > 0) {
      const formatted = error.details
        .map((item) => {
          if (!item || typeof item !== 'object') return null;
          const record = item as { loc?: unknown; msg?: unknown };
          const locParts = Array.isArray(record.loc)
            ? record.loc.filter((part) => part !== 'body').map(String)
            : [];
          const msg = typeof record.msg === 'string' ? record.msg.trim() : '';
          if (!msg) return null;
          return locParts.length > 0 ? `${locParts.join('.')}: ${msg}` : msg;
        })
        .filter((entry): entry is string => Boolean(entry));
      if (formatted.length > 0) {
        return `${error.message} (${formatted.join('; ')})`;
      }
    }
    return error.message;
  }
  if (error instanceof Error && error.message.trim()) {
    return error.message;
  }
  return fallback;
}
