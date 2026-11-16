/**
 * Typed API Error classes for UniteCare HTTP client.
 */

export class ApiError extends Error {
  public readonly status: number;
  public readonly detail: string;
  public readonly raw?: unknown;
  public readonly rawError?: unknown;

  constructor(status: number, messageOrDetail: string, detail?: string, raw?: unknown) {
    const actualDetail = detail !== undefined ? detail : messageOrDetail;
    const message = detail !== undefined ? messageOrDetail : `API Error ${status}: ${messageOrDetail}`;
    super(message);
    this.name = 'ApiError';
    this.status = status;
    this.detail = actualDetail;
    this.raw = raw;
    this.rawError = raw;
  }
}

export class UnauthorizedError extends ApiError {
  constructor(message = 'Authentication required', detail?: string, raw?: unknown) {
    super(401, message, detail ?? message, raw);
    this.name = 'UnauthorizedError';
  }
}

export const AuthenticationError = UnauthorizedError;
export type AuthenticationError = UnauthorizedError;

export class ForbiddenError extends ApiError {
  constructor(message = 'Access denied', detail?: string, raw?: unknown) {
    super(403, message, detail ?? message, raw);
    this.name = 'ForbiddenError';
  }
}

export class NotFoundError extends ApiError {
  constructor(message = 'Resource not found', detail?: string, raw?: unknown) {
    super(404, message, detail ?? message, raw);
    this.name = 'NotFoundError';
  }
}

export class ConflictError extends ApiError {
  constructor(message = 'Resource conflict', detail?: string, raw?: unknown) {
    super(409, message, detail ?? message, raw);
    this.name = 'ConflictError';
  }
}

export class ValidationError extends ApiError {
  public readonly errors?: unknown[];

  constructor(message = 'Validation failed', detail?: string, errors?: unknown[], raw?: unknown) {
    super(422, message, detail ?? message, raw);
    this.name = 'ValidationError';
    this.errors = errors;
  }
}
