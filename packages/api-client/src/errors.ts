/**
 * Typed API Error classes for UniteCare HTTP client.
 */

export class ApiError extends Error {
  public readonly status: number;
  public readonly detail?: string;
  public readonly raw?: unknown;

  constructor(status: number, message: string, detail?: string, raw?: unknown) {
    super(message);
    this.name = 'ApiError';
    this.status = status;
    this.detail = detail;
    this.raw = raw;
  }
}

export class UnauthorizedError extends ApiError {
  constructor(message = 'Authentication required', detail?: string, raw?: unknown) {
    super(401, message, detail, raw);
    this.name = 'UnauthorizedError';
  }
}

export const AuthenticationError = UnauthorizedError;
export type AuthenticationError = UnauthorizedError;

export class ForbiddenError extends ApiError {
  constructor(message = 'Access denied', detail?: string, raw?: unknown) {
    super(403, message, detail, raw);
    this.name = 'ForbiddenError';
  }
}

export class NotFoundError extends ApiError {
  constructor(message = 'Resource not found', detail?: string, raw?: unknown) {
    super(404, message, detail, raw);
    this.name = 'NotFoundError';
  }
}

export class ConflictError extends ApiError {
  constructor(message = 'Resource conflict', detail?: string, raw?: unknown) {
    super(409, message, detail, raw);
    this.name = 'ConflictError';
  }
}

export class ValidationError extends ApiError {
  public readonly errors?: unknown[];

  constructor(message = 'Validation failed', detail?: string, errors?: unknown[], raw?: unknown) {
    super(422, message, detail, raw);
    this.name = 'ValidationError';
    this.errors = errors;
  }
}
