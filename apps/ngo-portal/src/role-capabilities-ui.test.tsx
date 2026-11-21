import test, { describe, beforeEach, afterEach } from 'node:test';
import assert from 'node:assert/strict';
import React, { Suspense } from 'react';
import { render, screen, fireEvent, waitFor, act } from '@testing-library/react';
import { AppRouterContext } from 'next/dist/shared/lib/app-router-context.shared-runtime.js';
import { PathnameContext, SearchParamsContext } from 'next/dist/shared/lib/hooks-client-context.shared-runtime.js';
import type { Organization, Branch, SessionMetadata } from '@unitecare/api-client';

import { AuthContext, AuthProvider, useAuth } from '@/lib/auth-context';
import { apiClient } from '@/lib/api';
import BranchDirectoryPage from '@/app/(workspace)/branches/page';
import OrganizationProfilePage from '@/app/(workspace)/profile/page';
import BranchDetailPage from './app/(workspace)/branches/[id]/page';

// Mock Router stub conforming to AppRouterContext
const mockRouter = {
  push: () => {},
  replace: () => {},
  refresh: () => {},
  back: () => {},
  forward: () => {},
  prefetch: () => {},
};

// Test wrapper providing Next.js routing and UniteCare Auth contexts
function TestContextWrapper({
  children,
  pathname = '/branches',
  searchParams = new URLSearchParams(),
  organization = null,
  session = null,
  isLoading = false,
}: {
  children: React.ReactNode;
  pathname?: string;
  searchParams?: URLSearchParams;
  organization?: Organization | null;
  session?: SessionMetadata | null;
  isLoading?: boolean;
}) {
  return (
    <AppRouterContext.Provider value={mockRouter}>
      <PathnameContext.Provider value={pathname}>
        <SearchParamsContext.Provider value={searchParams}>
          <AuthContext.Provider
            value={{
              session,
              organization,
              isLoading,
              error: null,
              refreshOrganization: async () => {},
              refreshSession: async () => {},
              logout: async () => {},
            }}
          >
            {children}
          </AuthContext.Provider>
        </SearchParamsContext.Provider>
      </PathnameContext.Provider>
    </AppRouterContext.Provider>
  );
}

// Factory helper for test organization fixtures
function createTestOrg(overrides: Partial<Organization> = {}): Organization {
  return {
    id: 'org-test-uuid',
    name: 'Unified Relief Foundation',
    display_name: null,
    slug: 'unified-relief-foundation',
    registration_number: 'REG-100234',
    tax_identifier: 'TAX-998877',
    registration_date: null,
    category: 'disaster_relief',
    status: 'active',
    verification_status: 'verified',
    verified_at: null,
    mission_statement: null,
    address_line1: '10 Hope Plaza',
    address_line2: 'Suite 400',
    city: 'Kolkata',
    state_province: 'West Bengal',
    postal_code: '700001',
    country_code: 'IN',
    contact_email: 'hq@unifiedrelief.org',
    contact_phone: '+91 98765 43210',
    operating_areas: null,
    website_url: 'https://unifiedrelief.org',
    description: 'Emergency response and field operations.',
    jurisdiction: 'IN',
    created_at: new Date().toISOString(),
    updated_at: new Date().toISOString(),
    capabilities: {
      can_view_branches: true,
      can_create_branches: true,
      can_update_profile: true,
      can_view_full_summary: true,
    },
    ...overrides,
  };
}

// Factory helper for test branch fixtures
function createTestBranch(overrides: Partial<Branch> = {}): Branch {
  return {
    id: 'branch-test-uuid',
    organization_id: 'org-test-uuid',
    name: 'Kolkata Metropolitan HQ',
    branch_code: 'KOL-HQ-01',
    is_headquarters: true,
    operational_status: 'active',
    address_line1: '10 Hope Plaza',
    address_line2: 'Ground Floor',
    city: 'Kolkata',
    state_province: 'West Bengal',
    postal_code: '700001',
    country_code: 'IN',
    latitude: 22.5726,
    longitude: 88.3639,
    coverage_area: 'Greater Kolkata and adjoining districts',
    contact_email: 'kolkata.hq@unifiedrelief.org',
    contact_phone: '+91 33 2211 4455',
    created_at: new Date().toISOString(),
    updated_at: new Date().toISOString(),
    capabilities: {
      can_update: true,
      can_manage_structural_fields: true,
      allowed_status_transitions: ['standby', 'temporarily_closed'],
    },
    ...overrides,
  };
}

describe('Role-Based Frontend UI Capability Matrix', () => {
  let origGetBranches: typeof apiClient.organizations.getBranches;
  let origGetBranch: typeof apiClient.branches.get;
  let origGetMe: typeof apiClient.organizations.getMe;
  let origGetSession: typeof apiClient.auth.getSession;

  beforeEach(() => {
    origGetBranches = apiClient.organizations.getBranches;
    origGetBranch = apiClient.branches.get;
    origGetMe = apiClient.organizations.getMe;
    origGetSession = apiClient.auth.getSession;

    // Default safe API response stubs
    apiClient.organizations.getBranches = async () => ({
      items: [],
      total: 0,
      skip: 0,
      limit: 100,
    });
    apiClient.branches.get = async () => createTestBranch();
    apiClient.organizations.getMe = async () => createTestOrg();
    apiClient.auth.getSession = async () => {
      throw new Error('No active session in test default');
    };
  });

  afterEach(() => {
    apiClient.organizations.getBranches = origGetBranches;
    apiClient.branches.get = origGetBranch;
    apiClient.organizations.getMe = origGetMe;
    apiClient.auth.getSession = origGetSession;
  });

  // =========================================================================
  // SCENARIO 1: HQ Admin with registration number
  // =========================================================================
  test('Scenario 1: HQ Admin with registration number renders full management controls and permitted status actions', async () => {
    const org = createTestOrg({
      registration_number: 'REG-ALPHA-777',
      capabilities: {
        can_view_branches: true,
        can_create_branches: true,
        can_update_profile: true,
        can_view_full_summary: true,
      },
    });

    const branch = createTestBranch({
      organization_id: org.id,
      operational_status: 'active',
      capabilities: {
        can_update: true,
        can_manage_structural_fields: true,
        allowed_status_transitions: ['standby', 'temporarily_closed'],
      },
    });

    apiClient.organizations.getBranches = async () => ({
      items: [branch],
      total: 1,
      skip: 0,
      limit: 100,
    });
    apiClient.branches.get = async () => branch;

    // 1. Branch Directory Screen
    let dirUnmount: () => void = () => {};
    await act(async () => {
      const res = render(
        <TestContextWrapper organization={org} pathname="/branches">
          <BranchDirectoryPage />
        </TestContextWrapper>
      );
      dirUnmount = res.unmount;
    });

    await waitFor(() => {
      const addBranchBtn = screen.getByRole('button', { name: /Add New Branch/i });
      assert.ok(addBranchBtn, 'Add New Branch button must be rendered for HQ Admin');
      assert.equal((addBranchBtn as HTMLButtonElement).disabled, false);
    });
    dirUnmount();

    // 2. Organization Profile Screen
    let profUnmount: () => void = () => {};
    await act(async () => {
      const res = render(
        <TestContextWrapper organization={org} pathname="/profile">
          <OrganizationProfilePage />
        </TestContextWrapper>
      );
      profUnmount = res.unmount;
    });

    const editProfileBtn = screen.getByRole('button', { name: /Edit Permitted Fields/i });
    assert.ok(editProfileBtn, 'Edit Permitted Fields button must be rendered for HQ Admin');
    fireEvent.click(editProfileBtn);

    const saveChangesBtn = screen.getByRole('button', { name: /Save Changes/i });
    assert.ok(saveChangesBtn, 'Save Changes button must be present in edit mode');
    profUnmount();

    // 3. Branch Detail Screen
    const paramsPromise = Promise.resolve({ id: branch.id });
    await paramsPromise;

    let detailUnmount: () => void = () => {};
    await act(async () => {
      const res = render(
        <TestContextWrapper organization={org} pathname={`/branches/${branch.id}`}>
          <Suspense fallback={<div>Loading...</div>}>
            <BranchDetailPage params={paramsPromise} />
          </Suspense>
        </TestContextWrapper>
      );
      detailUnmount = res.unmount;
    });

    await waitFor(() => {
      const editInfoBtn = screen.getByRole('button', { name: /Edit Information/i });
      assert.ok(editInfoBtn, 'Edit Information button must be rendered');

      // Status transition button validations
      const activeBtn = screen.getByRole('button', { name: /^Active$/i }) as HTMLButtonElement;
      const standbyBtn = screen.getByRole('button', { name: /^Standby$/i }) as HTMLButtonElement;
      const tempClosedBtn = screen.getByRole('button', { name: /^Temp Closed$/i }) as HTMLButtonElement;
      const inactiveBtn = screen.getByRole('button', { name: /^Inactive$/i }) as HTMLButtonElement;

      assert.equal(activeBtn.disabled, true, 'Active button must be disabled because branch is already active');
      assert.equal(standbyBtn.disabled, false, 'Standby transition must be enabled for HQ Admin on active branch');
      assert.equal(tempClosedBtn.disabled, false, 'Temp Closed transition must be enabled for HQ Admin');
      assert.equal(inactiveBtn.disabled, true, 'Permanent inactive transition must remain disabled (WP6-D reserved)');

      // Open Edit Modal and verify structural fields are enabled for HQ Admin
      fireEvent.click(editInfoBtn);
      const branchCodeInput = screen.getByDisplayValue(branch.branch_code) as HTMLInputElement;
      const hqCheckbox = screen.getByRole('checkbox') as HTMLInputElement;

      assert.equal(branchCodeInput.disabled, false, 'Branch code must be editable when can_manage_structural_fields is true');
      assert.equal(hqCheckbox.disabled, false, 'HQ designation checkbox must be enabled for HQ Admin');
    });
    detailUnmount();
  });

  // =========================================================================
  // SCENARIO 2: HQ Admin without registration number
  // =========================================================================
  test('Scenario 2: HQ Admin without registration number retains identical permissions without role inference degradation', async () => {
    // Crucial check: registration_number is NULL, but server capabilities are intact
    const org = createTestOrg({
      registration_number: null,
      tax_identifier: null,
      capabilities: {
        can_view_branches: true,
        can_create_branches: true,
        can_update_profile: true,
        can_view_full_summary: true,
      },
    });

    const branch = createTestBranch({
      organization_id: org.id,
      operational_status: 'active',
      capabilities: {
        can_update: true,
        can_manage_structural_fields: true,
        allowed_status_transitions: ['standby', 'temporarily_closed'],
      },
    });

    apiClient.organizations.getBranches = async () => ({
      items: [],
      total: 0,
      skip: 0,
      limit: 100,
    });
    apiClient.branches.get = async () => branch;

    // 1. Branch Directory (empty state verification)
    let dirUnmount: () => void = () => {};
    await act(async () => {
      const res = render(
        <TestContextWrapper organization={org} pathname="/branches">
          <BranchDirectoryPage />
        </TestContextWrapper>
      );
      dirUnmount = res.unmount;
    });

    await waitFor(() => {
      // Header action
      const addBranchBtn = screen.getByRole('button', { name: /Add New Branch/i });
      assert.ok(addBranchBtn, 'Add New Branch must be rendered even when registration_number is null');

      // Empty state action
      const addFirstBranchBtn = screen.getByRole('button', { name: /Add First Branch/i });
      assert.ok(addFirstBranchBtn, 'Add First Branch empty state button must be rendered');
    });
    dirUnmount();

    // 2. Organization Profile
    let profUnmount: () => void = () => {};
    await act(async () => {
      const res = render(
        <TestContextWrapper organization={org} pathname="/profile">
          <OrganizationProfilePage />
        </TestContextWrapper>
      );
      profUnmount = res.unmount;
    });

    const editProfileBtn = screen.getByRole('button', { name: /Edit Permitted Fields/i });
    assert.ok(editProfileBtn, 'Profile edit button must be rendered when registration_number is null');
    profUnmount();

    // 3. Branch Detail
    const paramsPromise = Promise.resolve({ id: branch.id });
    await paramsPromise;

    let detailUnmount: () => void = () => {};
    await act(async () => {
      const res = render(
        <TestContextWrapper organization={org} pathname={`/branches/${branch.id}`}>
          <Suspense fallback={<div>Loading...</div>}>
            <BranchDetailPage params={paramsPromise} />
          </Suspense>
        </TestContextWrapper>
      );
      detailUnmount = res.unmount;
    });

    await waitFor(() => {
      const editInfoBtn = screen.getByRole('button', { name: /Edit Information/i });
      assert.ok(editInfoBtn);

      const standbyBtn = screen.getByRole('button', { name: /^Standby$/i }) as HTMLButtonElement;
      const tempClosedBtn = screen.getByRole('button', { name: /^Temp Closed$/i }) as HTMLButtonElement;
      assert.equal(standbyBtn.disabled, false);
      assert.equal(tempClosedBtn.disabled, false);

      fireEvent.click(editInfoBtn);
      const branchCodeInput = screen.getByDisplayValue(branch.branch_code) as HTMLInputElement;
      assert.equal(branchCodeInput.disabled, false, 'Structural fields must remain editable');
    });
    detailUnmount();
  });

  // =========================================================================
  // SCENARIO 3: Branch Admin with sanitized organization profile
  // =========================================================================
  test('Scenario 3: Branch Admin with sanitized organization profile cannot create branches or edit parent profile', async () => {
    const org = createTestOrg({
      registration_number: null,
      tax_identifier: null,
      capabilities: {
        can_view_branches: true,
        can_create_branches: false,
        can_update_profile: false,
        can_view_full_summary: false,
      },
    });

    apiClient.organizations.getBranches = async () => ({
      items: [],
      total: 0,
      skip: 0,
      limit: 100,
    });

    // 1. Branch Directory
    let dirUnmount: () => void = () => {};
    await act(async () => {
      const res = render(
        <TestContextWrapper organization={org} pathname="/branches">
          <BranchDirectoryPage />
        </TestContextWrapper>
      );
      dirUnmount = res.unmount;
    });

    await waitFor(() => {
      const addBranchBtn = screen.queryByRole('button', { name: /Add New Branch/i });
      assert.equal(addBranchBtn, null, 'Branch Admin must not see Add New Branch button');

      const addFirstBranchBtn = screen.queryByRole('button', { name: /Add First Branch/i });
      assert.equal(addFirstBranchBtn, null, 'Branch Admin must not see Add First Branch button');
    });
    dirUnmount();

    // 2. Organization Profile
    let profUnmount: () => void = () => {};
    await act(async () => {
      const res = render(
        <TestContextWrapper organization={org} pathname="/profile">
          <OrganizationProfilePage />
        </TestContextWrapper>
      );
      profUnmount = res.unmount;
    });

    const editProfileBtn = screen.queryByRole('button', { name: /Edit Permitted Fields/i });
    assert.equal(editProfileBtn, null, 'Branch Admin must not see Edit Permitted Fields button');
    profUnmount();
  });

  // =========================================================================
  // SCENARIO 4: Branch Admin assigned to one branch
  // =========================================================================
  test('Scenario 4: Branch Admin assigned to one branch can update operational details and transition active branch to standby only', async () => {
    const org = createTestOrg({
      capabilities: {
        can_view_branches: true,
        can_create_branches: false,
        can_update_profile: false,
        can_view_full_summary: false,
      },
    });

    const assignedBranch = createTestBranch({
      operational_status: 'active',
      capabilities: {
        can_update: true,
        can_manage_structural_fields: false, // Disallowed
        allowed_status_transitions: ['standby'], // Standby only
      },
    });

    apiClient.branches.get = async () => assignedBranch;

    const paramsPromise = Promise.resolve({ id: assignedBranch.id });
    await paramsPromise;

    let unmount: () => void = () => {};
    await act(async () => {
      const res = render(
        <TestContextWrapper organization={org} pathname={`/branches/${assignedBranch.id}`}>
          <Suspense fallback={<div>Loading...</div>}>
            <BranchDetailPage params={paramsPromise} />
          </Suspense>
        </TestContextWrapper>
      );
      unmount = res.unmount;
    });

    await waitFor(() => {
      // 1. Edit Information is visible because can_update is true
      const editInfoBtn = screen.getByRole('button', { name: /Edit Information/i });
      assert.ok(editInfoBtn, 'Branch Admin must see Edit Information for assigned branch');

      // 2. Status controls: Standby allowed; Reactivate and Temp Closed disabled
      const activeBtn = screen.getByRole('button', { name: /^Active$/i }) as HTMLButtonElement;
      const standbyBtn = screen.getByRole('button', { name: /^Standby$/i }) as HTMLButtonElement;
      const tempClosedBtn = screen.getByRole('button', { name: /^Temp Closed$/i }) as HTMLButtonElement;
      const inactiveBtn = screen.getByRole('button', { name: /^Inactive$/i }) as HTMLButtonElement;

      assert.equal(activeBtn.disabled, true);
      assert.equal(standbyBtn.disabled, false, 'Branch Admin must be able to transition active branch to standby');
      assert.equal(tempClosedBtn.disabled, true, 'Branch Admin must NOT be able to close branch');
      assert.equal(inactiveBtn.disabled, true, 'Branch Admin must NOT be able to deactivate branch');

      // 3. Open modal and verify structural fields are disabled
      fireEvent.click(editInfoBtn);
      const branchCodeInput = screen.getByDisplayValue(assignedBranch.branch_code) as HTMLInputElement;
      const hqCheckbox = screen.getByRole('checkbox') as HTMLInputElement;

      assert.equal(branchCodeInput.disabled, true, 'Branch code must be locked/disabled for Branch Admin');
      assert.equal(hqCheckbox.disabled, true, 'HQ designation checkbox must be disabled for Branch Admin');

      // 4. Verify operational fields are editable
      const emailInput = screen.getByDisplayValue(assignedBranch.contact_email!) as HTMLInputElement;
      assert.equal(emailInput.disabled, false, 'Operational contact email must be editable');
    });
    unmount();
  });

  // =========================================================================
  // SCENARIO 5: Branch Admin on unassigned sibling branch (backend denial authoritative)
  // =========================================================================
  test('Scenario 5: Branch Admin on unassigned sibling branch receives authoritative access rejection without action leakage', async () => {
    const org = createTestOrg({
      capabilities: {
        can_view_branches: true,
        can_create_branches: false,
        can_update_profile: false,
        can_view_full_summary: false,
      },
    });

    const unassignedSiblingBranchId = 'sibling-branch-forbidden-uuid';

    // Simulated 403 Forbidden rejection from backend endpoint
    apiClient.branches.get = async () => {
      throw new Error('Forbidden: Not authorized to access this branch');
    };

    const paramsPromise = Promise.resolve({ id: unassignedSiblingBranchId });
    await paramsPromise;

    let unmount: () => void = () => {};
    await act(async () => {
      const res = render(
        <TestContextWrapper organization={org} pathname={`/branches/${unassignedSiblingBranchId}`}>
          <Suspense fallback={<div>Loading...</div>}>
            <BranchDetailPage params={paramsPromise} />
          </Suspense>
        </TestContextWrapper>
      );
      unmount = res.unmount;
    });

    await waitFor(() => {
      // 1. Error alert is surfaced
      const errorAlert = screen.getByText(/Forbidden: Not authorized to access this branch/i);
      assert.ok(errorAlert, 'Access Error banner must be rendered upon backend rejection');

      // 2. Branch Not Found / Unauthorized fallback message
      const notFoundHeading = screen.getByText(/Branch Not Found/i);
      assert.ok(notFoundHeading, 'Branch Not Found card must be displayed');

      // 3. No administrative controls exist in the DOM
      const editBtn = screen.queryByRole('button', { name: /Edit Information/i });
      assert.equal(editBtn, null, 'No Edit button may leak on forbidden branch');

      const activeBtn = screen.queryByRole('button', { name: /^Active$/i });
      assert.equal(activeBtn, null, 'No status buttons may leak on forbidden branch');
    });
    unmount();
  });

  // =========================================================================
  // SCENARIO 6: Platform Admin
  // =========================================================================
  test('Scenario 6: Platform Admin possesses full operational and lifecycle status capabilities when viewing organization', async () => {
    const org = createTestOrg({
      capabilities: {
        can_view_branches: true,
        can_create_branches: true,
        can_update_profile: true,
        can_view_full_summary: true,
      },
    });

    const branch = createTestBranch({
      operational_status: 'active',
      capabilities: {
        can_update: true,
        can_manage_structural_fields: true,
        allowed_status_transitions: ['standby', 'temporarily_closed', 'inactive'],
      },
    });

    apiClient.branches.get = async () => branch;

    const paramsPromise = Promise.resolve({ id: branch.id });
    await paramsPromise;

    let detailUnmount: () => void = () => {};
    await act(async () => {
      const res = render(
        <TestContextWrapper organization={org} pathname={`/branches/${branch.id}`}>
          <Suspense fallback={<div>Loading...</div>}>
            <BranchDetailPage params={paramsPromise} />
          </Suspense>
        </TestContextWrapper>
      );
      detailUnmount = res.unmount;
    });

    await waitFor(() => {
      const editInfoBtn = screen.getByRole('button', { name: /Edit Information/i });
      assert.ok(editInfoBtn);

      const standbyBtn = screen.getByRole('button', { name: /^Standby$/i }) as HTMLButtonElement;
      const tempClosedBtn = screen.getByRole('button', { name: /^Temp Closed$/i }) as HTMLButtonElement;
      const inactiveBtn = screen.getByRole('button', { name: /^Inactive$/i }) as HTMLButtonElement;

      assert.equal(standbyBtn.disabled, false);
      assert.equal(tempClosedBtn.disabled, false);
      assert.equal(inactiveBtn.disabled, false, 'Platform Admin must have lifecycle deactivation enabled');
    });
    detailUnmount();

    // Verify unassigned organization context behavior: absent org does not crash and grants zero false actions
    let absentUnmount: () => void = () => {};
    await act(async () => {
      const res = render(
        <TestContextWrapper organization={null} pathname="/branches">
          <BranchDirectoryPage />
        </TestContextWrapper>
      );
      absentUnmount = res.unmount;
    });

    await waitFor(() => {
      const addBranchBtn = screen.queryByRole('button', { name: /Add New Branch/i });
      assert.equal(addBranchBtn, null, 'Absent organization context must not grant branch creation');
    });
    absentUnmount();
  });

  // =========================================================================
  // SCENARIO 7: Restricted account
  // =========================================================================
  test('Scenario 7: Restricted account renders zero mutation controls or status transitions', async () => {
    const restrictedOrg = createTestOrg({
      capabilities: {
        can_view_branches: true,
        can_create_branches: false,
        can_update_profile: false,
        can_view_full_summary: false,
      },
    });

    const restrictedBranch = createTestBranch({
      operational_status: 'active',
      capabilities: {
        can_update: false,
        can_manage_structural_fields: false,
        allowed_status_transitions: [], // All status mutations blocked
      },
    });

    apiClient.branches.get = async () => restrictedBranch;
    apiClient.organizations.getBranches = async () => ({
      items: [restrictedBranch],
      total: 1,
      skip: 0,
      limit: 100,
    });

    // 1. Directory
    let dirUnmount: () => void = () => {};
    await act(async () => {
      const res = render(
        <TestContextWrapper organization={restrictedOrg} pathname="/branches">
          <BranchDirectoryPage />
        </TestContextWrapper>
      );
      dirUnmount = res.unmount;
    });
    await waitFor(() => {
      assert.equal(screen.queryByRole('button', { name: /Add New Branch/i }), null);
    });
    dirUnmount();

    // 2. Profile
    let profUnmount: () => void = () => {};
    await act(async () => {
      const res = render(
        <TestContextWrapper organization={restrictedOrg} pathname="/profile">
          <OrganizationProfilePage />
        </TestContextWrapper>
      );
      profUnmount = res.unmount;
    });
    assert.equal(screen.queryByRole('button', { name: /Edit Permitted Fields/i }), null);
    profUnmount();

    // 3. Branch Detail
    const paramsPromise = Promise.resolve({ id: restrictedBranch.id });
    await paramsPromise;

    let detailUnmount: () => void = () => {};
    await act(async () => {
      const res = render(
        <TestContextWrapper organization={restrictedOrg} pathname={`/branches/${restrictedBranch.id}`}>
          <Suspense fallback={<div>Loading...</div>}>
            <BranchDetailPage params={paramsPromise} />
          </Suspense>
        </TestContextWrapper>
      );
      detailUnmount = res.unmount;
    });

    await waitFor(() => {
      assert.equal(screen.queryByRole('button', { name: /Edit Information/i }), null);
      const activeBtn = screen.getByRole('button', { name: /^Active$/i }) as HTMLButtonElement;
      const standbyBtn = screen.getByRole('button', { name: /^Standby$/i }) as HTMLButtonElement;
      const tempClosedBtn = screen.getByRole('button', { name: /^Temp Closed$/i }) as HTMLButtonElement;
      const inactiveBtn = screen.getByRole('button', { name: /^Inactive$/i }) as HTMLButtonElement;

      assert.equal(activeBtn.disabled, true);
      assert.equal(standbyBtn.disabled, true);
      assert.equal(tempClosedBtn.disabled, true);
      assert.equal(inactiveBtn.disabled, true);
    });
    detailUnmount();
  });

  // =========================================================================
  // SCENARIO 8: User without organizational privileges
  // =========================================================================
  test('Scenario 8: User without organizational privileges receives no organization management controls', async () => {
    const unprivilegedOrg = createTestOrg({
      capabilities: {
        can_view_branches: false,
        can_create_branches: false,
        can_update_profile: false,
        can_view_full_summary: false,
      },
    });

    // 1. Directory
    let dirUnmount: () => void = () => {};
    await act(async () => {
      const res = render(
        <TestContextWrapper organization={unprivilegedOrg} pathname="/branches">
          <BranchDirectoryPage />
        </TestContextWrapper>
      );
      dirUnmount = res.unmount;
    });
    assert.equal(screen.queryByRole('button', { name: /Add New Branch/i }), null);
    dirUnmount();

    // 2. Profile
    let profUnmount: () => void = () => {};
    await act(async () => {
      const res = render(
        <TestContextWrapper organization={unprivilegedOrg} pathname="/profile">
          <OrganizationProfilePage />
        </TestContextWrapper>
      );
      profUnmount = res.unmount;
    });
    assert.equal(screen.queryByRole('button', { name: /Edit Permitted Fields/i }), null);
    profUnmount();
  });

  // =========================================================================
  // SCENARIO 9: Shared Auth Context Capability Retention & Purity
  // =========================================================================
  test('Scenario 9: AuthProvider retains server-computed capabilities from GET /organizations/me and does not mutate them', async () => {
    const expectedCaps = {
      can_view_branches: true,
      can_create_branches: true,
      can_update_profile: true,
      can_view_full_summary: true,
    };

    const mockOrgResponse = createTestOrg({
      registration_number: null,
      tax_identifier: null,
      capabilities: expectedCaps,
    });

    const mockSession: SessionMetadata = {
      session_id: 'session-uuid-1',
      user_id: 'user-uuid-1',
      created_at: new Date().toISOString(),
      expires_at: new Date().toISOString(),
      client_type: 'web',
      original_auth_method: 'password',
      assurance_level: 'aal1',
      mfa_verified: false,
    };

    apiClient.auth.getSession = async () => mockSession;
    apiClient.organizations.getMe = async () => mockOrgResponse;

    let capturedOrg: Organization | null = null;

    function Consumer() {
      const { organization, isLoading } = useAuth();
      if (!isLoading) {
        capturedOrg = organization;
      }
      return <div>Loaded: {String(!isLoading)}</div>;
    }

    let unmount: () => void = () => {};
    await act(async () => {
      const res = render(
        <AuthProvider>
          <Consumer />
        </AuthProvider>
      );
      unmount = res.unmount;
    });

    await waitFor(() => {
      assert.ok(capturedOrg !== null, 'Organization must be populated in AuthContext');
      assert.deepEqual(
        (capturedOrg as unknown as Organization).capabilities,
        expectedCaps,
        'Server capabilities must be faithfully preserved by AuthContext'
      );
    });
    unmount();
  });

  // =========================================================================
  // SCENARIO 10: Independence from Business & Legal Profile Fields
  // =========================================================================
  test('Scenario 10: UI rendering is completely independent of legal/profile fields (registration_number, tax_identifier, verification_status)', async () => {
    // Org A: verified with full registration numbers, but capabilities false
    const orgA = createTestOrg({
      registration_number: 'LEGAL-REG-999',
      tax_identifier: 'LEGAL-TAX-999',
      verification_status: 'verified',
      capabilities: {
        can_view_branches: true,
        can_create_branches: false,
        can_update_profile: false,
        can_view_full_summary: false,
      },
    });

    // Org B: unverified without registration numbers, but capabilities true
    const orgB = createTestOrg({
      registration_number: null,
      tax_identifier: null,
      verification_status: 'unverified',
      capabilities: {
        can_view_branches: true,
        can_create_branches: true,
        can_update_profile: true,
        can_view_full_summary: true,
      },
    });

    apiClient.organizations.getBranches = async () => ({ items: [], total: 0, skip: 0, limit: 100 });

    // Org A with legal numbers must NOT show create or edit buttons
    let unmountA: () => void = () => {};
    await act(async () => {
      const res = render(
        <TestContextWrapper organization={orgA} pathname="/branches">
          <BranchDirectoryPage />
        </TestContextWrapper>
      );
      unmountA = res.unmount;
    });

    await waitFor(() => {
      assert.equal(
        screen.queryByRole('button', { name: /Add New Branch/i }),
        null,
        'Having registration_number must not grant creation rights'
      );
    });
    unmountA();

    // Org B with null legal numbers MUST show create button based on capabilities
    let unmountB: () => void = () => {};
    await act(async () => {
      const res = render(
        <TestContextWrapper organization={orgB} pathname="/branches">
          <BranchDirectoryPage />
        </TestContextWrapper>
      );
      unmountB = res.unmount;
    });

    await waitFor(() => {
      assert.ok(
        screen.getByRole('button', { name: /Add New Branch/i }),
        'Lacking registration_number must not prevent creation rights when capability is true'
      );
    });
    unmountB();
  });
});
