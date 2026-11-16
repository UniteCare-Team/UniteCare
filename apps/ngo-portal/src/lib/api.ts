'use client';

/**
 * Client-side API instance for UniteCare NGO Portal
 */

import { ApiClient, UniteCareApiClient } from '@unitecare/api-client';

const API_BASE_URL =
  process.env.NEXT_PUBLIC_API_URL ||
  process.env.BACKEND_API_URL ||
  (typeof window !== 'undefined' ? '' : 'http://localhost:8000');

export const apiClient = new ApiClient({
  baseUrl: API_BASE_URL,
});

export { UniteCareApiClient, ApiClient };

// Demo/Simulation context for the college project demonstration (WP6-C)
export const DEMO_CONTEXT = {
  currentOrgId: '11111111-1111-4111-8111-111111111111',
  currentOrgName: 'Hope Foundation International',
  currentBranchId: '22222222-2222-4222-8222-222222222222',
  currentBranchName: 'Kolkata Central Branch',
  currentUser: {
    id: '33333333-3333-4333-8333-333333333333',
    name: 'Akash Mondal',
    email: 'akash.mondal@unitecare.org',
    role: 'ngo_owner',
  },
  branches: [
    { id: '22222222-2222-4222-8222-222222222222', name: 'Kolkata Central Branch' },
    { id: '44444444-4444-4444-8444-444444444444', name: 'Delhi NCR Hub' },
    { id: '55555555-5555-4555-8555-555555555555', name: 'Mumbai Western Operations' },
  ],
};
