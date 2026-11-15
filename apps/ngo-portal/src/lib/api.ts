'use client';

import { ApiClient } from '@unitecare/api-client';

/**
 * Singleton client instance for browser usage.
 * Uses relative URL '/api/v1' via Next.js proxy rewrite or direct base URL.
 */
export const apiClient = new ApiClient({
  baseUrl: typeof window !== 'undefined' ? '' : process.env.BACKEND_API_URL || 'http://localhost:8000',
});
