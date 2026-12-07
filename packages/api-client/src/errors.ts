/**
 * Typed, structured API Error classes and safe user-facing messaging helpers
 * for UniteCare HTTP clients.
 */

export type ApiErrorCode =
  | 'API_ERROR'
  | 'UNAUTHORIZED'
  | 'FORBIDDEN'
  | 'NOT_FOUND'
  | 'CONFLICT'
  | 'VALIDATION_ERROR'
  | 'RATE_LIMIT_EXCEEDED'
  | 'UPSTREAM_CHALLENGE'
  | 'INVALID_RESPONSE'
  | 'SERVICE_UNAVAILABLE'
  | 'DOCUMENT_STORAGE_UNAVAILABLE'
  | 'DOCUMENT_STORAGE_MISCONFIGURED'
  | 'DOCUMENT_STORAGE_AUTH_ERROR'
  | 'DOCUMENT_STORAGE_PERMISSION_DENIED'
  | 'DOCUMENT_STORAGE_BUCKET_NOT_FOUND'
  | 'DOCUMENT_STORAGE_VALIDATION_ERROR'
  | 'DOCUMENT_METADATA_PERSISTENCE_FAILED'
  | 'DOCUMENT_MISSING_FILE'
  | 'DOCUMENT_TOO_LARGE'
  | 'DOCUMENT_UNSUPPORTED_FORMAT'
  | 'DOCUMENT_EXTENSION_CONTENT_MISMATCH'
  | 'DOCUMENT_INVALID_SIGNATURE'
  | 'NETWORK_ERROR'
  | 'TIMEOUT';

export type StructuredStorageErrorCode =
  | 'DOCUMENT_STORAGE_UNAVAILABLE'
  | 'DOCUMENT_STORAGE_MISCONFIGURED'
  | 'DOCUMENT_STORAGE_AUTH_ERROR'
  | 'DOCUMENT_STORAGE_PERMISSION_DENIED'
  | 'DOCUMENT_STORAGE_BUCKET_NOT_FOUND'
  | 'DOCUMENT_METADATA_PERSISTENCE_FAILED';

export const STRUCTURED_STORAGE_ERROR_CODES = new Set<string>([
  'DOCUMENT_STORAGE_UNAVAILABLE',
  'DOCUMENT_STORAGE_MISCONFIGURED',
  'DOCUMENT_STORAGE_AUTH_ERROR',
  'DOCUMENT_STORAGE_PERMISSION_DENIED',
  'DOCUMENT_STORAGE_BUCKET_NOT_FOUND',
  'DOCUMENT_METADATA_PERSISTENCE_FAILED',
]);

export const SERVICE_UNAVAILABLE_MESSAGE =
  'The service is temporarily unavailable. Please try again shortly.';

export const NETWORK_FAILURE_MESSAGE =
  'Unable to reach the service. Check your connection and try again.';

export const RATE_LIMIT_MESSAGE =
  'Too many requests. Please wait a moment and try again.';

export interface ApiErrorOptions {
  code?: ApiErrorCode;
  isUpstreamChallenge?: boolean;
  retryable?: boolean;
}

export class ApiError extends Error {
  public readonly status: number;
  public readonly statusCode: number;
  public readonly code: ApiErrorCode;
  public readonly detail: string;
  public readonly raw?: unknown;
  public readonly rawError?: unknown;
  public readonly isUpstreamChallenge: boolean;
  public readonly retryable: boolean;

  constructor(
    status: number,
    messageOrDetail: string,
    detail?: string,
    raw?: unknown,
    options: ApiErrorOptions = {}
  ) {
    const actualDetail = detail !== undefined ? detail : messageOrDetail;
    const message =
      detail !== undefined ? messageOrDetail : `API Error ${status}: ${messageOrDetail}`;
    super(message);
    this.name = 'ApiError';
    this.status = status;
    this.statusCode = status;
    this.code = options.code ?? 'API_ERROR';
    this.detail = actualDetail;
    this.raw = raw;
    this.rawError = raw;
    this.isUpstreamChallenge = Boolean(options.isUpstreamChallenge);
    this.retryable = Boolean(options.retryable);
  }
}

export class UnauthorizedError extends ApiError {
  constructor(message = 'Authentication required', detail?: string, raw?: unknown) {
    super(401, message, detail ?? message, raw, {
      code: 'UNAUTHORIZED',
      retryable: false,
    });
    this.name = 'UnauthorizedError';
  }
}

export const AuthenticationError = UnauthorizedError;
export type AuthenticationError = UnauthorizedError;

export class ForbiddenError extends ApiError {
  constructor(
    message = 'Access denied',
    detail?: string,
    raw?: unknown,
    code: 'FORBIDDEN' = 'FORBIDDEN'
  ) {
    super(403, message, detail ?? message, raw, {
      code,
      retryable: false,
    });
    this.name = 'ForbiddenError';
  }
}

export class NotFoundError extends ApiError {
  constructor(message = 'Resource not found', detail?: string, raw?: unknown) {
    super(404, message, detail ?? message, raw, {
      code: 'NOT_FOUND',
      retryable: false,
    });
    this.name = 'NotFoundError';
  }
}

export class ConflictError extends ApiError {
  constructor(message = 'Resource conflict', detail?: string, raw?: unknown) {
    super(409, message, detail ?? message, raw, {
      code: 'CONFLICT',
      retryable: false,
    });
    this.name = 'ConflictError';
  }
}

export class ValidationError extends ApiError {
  public readonly errors?: unknown[];

  constructor(
    message = 'Validation failed',
    detail?: string,
    errors?: unknown[],
    raw?: unknown,
    status = 422,
    code: ApiErrorCode = 'VALIDATION_ERROR'
  ) {
    super(status, message, detail ?? message, raw, {
      code,
      retryable: false,
    });
    this.name = 'ValidationError';
    this.errors = errors;
  }
}

export class RateLimitError extends ApiError {
  constructor(message = RATE_LIMIT_MESSAGE, detail?: string, raw?: unknown) {
    super(429, message, detail ?? message, raw, {
      code: 'RATE_LIMIT_EXCEEDED',
      retryable: true,
    });
    this.name = 'RateLimitError';
  }
}

export class ServiceUnavailableError extends ApiError {
  constructor(
    status = 503,
    message = SERVICE_UNAVAILABLE_MESSAGE,
    raw?: unknown,
    code:
      | 'SERVICE_UNAVAILABLE'
      | 'UPSTREAM_CHALLENGE'
      | 'INVALID_RESPONSE'
      | StructuredStorageErrorCode = 'SERVICE_UNAVAILABLE'
  ) {
    super(status, message, message, raw, {
      code,
      isUpstreamChallenge: code === 'UPSTREAM_CHALLENGE',
      retryable:
        code === 'SERVICE_UNAVAILABLE' ||
        code === 'DOCUMENT_STORAGE_UNAVAILABLE' ||
        code === 'DOCUMENT_METADATA_PERSISTENCE_FAILED',
    });
    this.name = 'ServiceUnavailableError';
  }
}

export class UpstreamChallengeError extends ServiceUnavailableError {
  constructor(status = 403, message = SERVICE_UNAVAILABLE_MESSAGE, raw?: unknown) {
    super(status, message, raw, 'UPSTREAM_CHALLENGE');
    this.name = 'UpstreamChallengeError';
  }
}

export class NetworkError extends ApiError {
  constructor(message = NETWORK_FAILURE_MESSAGE, raw?: unknown) {
    super(0, message, message, raw, {
      code: 'NETWORK_ERROR',
      retryable: true,
    });
    this.name = 'NetworkError';
  }
}

export class TimeoutError extends ApiError {
  constructor(message = SERVICE_UNAVAILABLE_MESSAGE, raw?: unknown) {
    super(0, message, message, raw, {
      code: 'TIMEOUT',
      retryable: true,
    });
    this.name = 'TimeoutError';
  }
}

const UNSAFE_RESPONSE_PATTERNS = [
  /<!doctype\s+html/i,
  /<html[\s>]/i,
  /<head[\s>]/i,
  /<body[\s>]/i,
  /<script[\s>]/i,
  /just a moment/i,
  /challenge-platform/i,
  /_cf_chl_opt/i,
  /cf-error-details/i,
  /traceback \(most recent call last\)/i,
  /\bFile "[^"]+", line \d+/i,
  /\bat\s+[A-Za-z0-9_$.]+\s+\([^)]+:\d+:\d+\)/,
  /\b(?:psycopg2?|sqlalchemy\.exc|OperationalError|IntegrityError|ProgrammingError)\b/i,
  /\bSELECT\s+.+\s+FROM\s+/i,
];

/**
 * Checks whether a raw text message appears to contain upstream HTML,
 * Cloudflare challenge markup, or internal stack traces that must never
 * be rendered to end users.
 */
export function containsUnsafeUpstreamContent(value: string): boolean {
  if (!value) return false;
  return UNSAFE_RESPONSE_PATTERNS.some((pattern) => pattern.test(value));
}

/**
 * Returns a clean, user-safe message for any error thrown during API requests.
 * Never returns raw upstream HTML, challenge tokens, SQL errors, or stack traces.
 */
export function getSafeUserErrorMessage(
  err: unknown,
  fallback = SERVICE_UNAVAILABLE_MESSAGE
): string {
  if (err instanceof ApiError) {
    if (STRUCTURED_STORAGE_ERROR_CODES.has(err.code)) {
      const candidate = err.detail || err.message;
      if (candidate && !containsUnsafeUpstreamContent(candidate) && candidate.length <= 500) {
        return candidate;
      }
      return SERVICE_UNAVAILABLE_MESSAGE;
    }
    if (
      err.isUpstreamChallenge ||
      err.code === 'UPSTREAM_CHALLENGE' ||
      err.code === 'INVALID_RESPONSE' ||
      err.code === 'SERVICE_UNAVAILABLE' ||
      err.code === 'TIMEOUT'
    ) {
      return SERVICE_UNAVAILABLE_MESSAGE;
    }
    if (err.code === 'NETWORK_ERROR') {
      return NETWORK_FAILURE_MESSAGE;
    }
    const candidate = err.detail || err.message;
    if (candidate && !containsUnsafeUpstreamContent(candidate) && candidate.length <= 500) {
      return candidate;
    }
    return fallback;
  }

  if (err && typeof err === 'object') {
    const obj = err as {
      code?: string;
      isUpstreamChallenge?: boolean;
      name?: string;
      detail?: unknown;
      message?: unknown;
    };
    if (obj.code && STRUCTURED_STORAGE_ERROR_CODES.has(obj.code)) {
      const candidate =
        typeof obj.detail === 'string'
          ? obj.detail
          : typeof obj.message === 'string'
            ? obj.message
            : '';
      if (candidate && !containsUnsafeUpstreamContent(candidate) && candidate.length <= 500) {
        return candidate;
      }
      return SERVICE_UNAVAILABLE_MESSAGE;
    }
    if (
      obj.isUpstreamChallenge ||
      obj.code === 'UPSTREAM_CHALLENGE' ||
      obj.code === 'INVALID_RESPONSE' ||
      obj.code === 'SERVICE_UNAVAILABLE' ||
      obj.code === 'TIMEOUT'
    ) {
      return SERVICE_UNAVAILABLE_MESSAGE;
    }
    if (obj.code === 'NETWORK_ERROR' || obj.name === 'TypeError') {
      return NETWORK_FAILURE_MESSAGE;
    }
    const candidate =
      typeof obj.detail === 'string'
        ? obj.detail
        : typeof obj.message === 'string'
          ? obj.message
          : '';
    if (candidate && !containsUnsafeUpstreamContent(candidate) && candidate.length <= 500) {
      return candidate;
    }
  }

  return fallback;
}
