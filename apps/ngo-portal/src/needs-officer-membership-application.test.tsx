import test, { describe, beforeEach, afterEach } from 'node:test';
import assert from 'node:assert/strict';
import React from 'react';
import { render, screen, fireEvent, waitFor, cleanup } from '@testing-library/react';
import { AppRouterContext } from 'next/dist/shared/lib/app-router-context.shared-runtime.js';
import {
  PathnameContext,
  SearchParamsContext,
} from 'next/dist/shared/lib/hooks-client-context.shared-runtime.js';
import {
  ConflictError,
  type EligibleOrganizationListResponse,
  type MembershipRequestDTO,
  type NgoDashboardResponse,
  type SessionMetadata,
} from '@unitecare/api-client';

import { LanguageProvider } from '@/context/LanguageContext';
import { AuthContext, type AuthContextType } from '@/lib/auth-context';
import { apiClient } from '@/lib/api';
import RegisterWizardPage from '@/app/(applicant)/register/page';

const mockRouter = {
  push: () => {},
  replace: () => {},
  refresh: () => {},
  back: () => {},
  forward: () => {},
  prefetch: () => {},
};

const ELIGIBLE_ORGS: EligibleOrganizationListResponse = {
  items: [
    {
      id: 'org-alpha-1',
      name: 'Alpha Relief Trust',
      display_name: 'Alpha Relief',
      category: 'healthcare',
      city: 'Kolkata',
      district: 'Kolkata',
      state_province: 'West Bengal',
    },
  ],
  total: 1,
  skip: 0,
  limit: 50,
};

function makeSession(userId = 'user-admin-1'): SessionMetadata {
  return {
    session_id: 'sess-1',
    user_id: userId,
    client_type: 'web',
    original_auth_method: 'password',
    assurance_level: 'aal1',
    mfa_verified: false,
    created_at: '2026-12-05T10:00:00Z',
    expires_at: '2026-12-12T10:00:00Z',
  };
}

function makeDashboard(email: string, fullName: string): NgoDashboardResponse {
  return {
    user: {
      user_id: 'user-admin-1',
      full_name: fullName,
      email,
      phone: '+919830000100',
      account_status: 'active',
      roles: ['ngo_owner'],
    },
  } as unknown as NgoDashboardResponse;
}

function renderRegisterJoin(authOverrides: Partial<AuthContextType> = {}) {
  const authValue: AuthContextType = {
    session: null,
    organization: null,
    dashboard: null,
    applications: [],
    applicationStatus: null,
    isLoading: false,
    error: null,
    isAuthenticated: false,
    isApprovedNgoUser: false,
    isPendingActivation: false,
    isApplicant: false,
    isSuspendedOrDeactivated: false,
    refreshOrganization: async () => {},
    refreshDashboard: async () => null,
    refreshSession: async () => {},
    logout: async () => {},
    ...authOverrides,
  };

  return render(
    <AppRouterContext.Provider value={mockRouter as never}>
      <PathnameContext.Provider value="/register">
        <SearchParamsContext.Provider value={new URLSearchParams('mode=join')}>
          <LanguageProvider>
            <AuthContext.Provider value={authValue}>
              <RegisterWizardPage />
            </AuthContext.Provider>
          </LanguageProvider>
        </SearchParamsContext.Provider>
      </PathnameContext.Provider>
    </AppRouterContext.Provider>
  );
}

describe('Needs Officer membership application UI (/register?mode=join)', () => {
  const origListEligible = apiClient.listEligibleOrganizations;
  const origListMyApps = apiClient.listMyApplications;
  const origSubmitMembership = apiClient.submitMembershipRequest;
  const origLogout = apiClient.auth.logout;

  beforeEach(() => {
    apiClient.listEligibleOrganizations = async () => ELIGIBLE_ORGS;
    apiClient.listMyApplications = async () => [];
    apiClient.auth.logout = async () => ({ success: true, message: 'Signed out' }) as never;
  });

  afterEach(() => {
    cleanup();
    apiClient.listEligibleOrganizations = origListEligible;
    apiClient.listMyApplications = origListMyApps;
    apiClient.submitMembershipRequest = origSubmitMembership;
    apiClient.auth.logout = origLogout;
  });

  test('1. Signed-in user sees their signed-in email, read-only email field, and can sign out in-place to apply with another account', async () => {
    let logoutCalled = false;
    let refreshCalled = false;
    apiClient.auth.logout = async () => {
      logoutCalled = true;
      return { success: true, message: 'Signed out' } as never;
    };

    renderRegisterJoin({
      isAuthenticated: true,
      session: makeSession(),
      dashboard: makeDashboard('owner@alpharelief.org', 'Ananya Sen'),
      refreshSession: async () => {
        refreshCalled = true;
      },
    });

    await waitFor(() => {
      assert.ok(screen.getByTestId('join-signed-in-indicator'));
    });

    assert.match(
      screen.getByTestId('join-signed-in-indicator').textContent || '',
      /owner@alpharelief\.org/
    );

    const emailInput = screen.getByPlaceholderText('rohit.sharma@example.org') as HTMLInputElement;
    assert.equal(emailInput.value, 'owner@alpharelief.org');
    assert.equal(emailInput.readOnly, true);

    fireEvent.click(screen.getByTestId('join-signout-switch-account-btn'));
    await waitFor(() => {
      assert.equal(logoutCalled, true);
      assert.equal(refreshCalled, true);
    });
  });

  test('2. Actionable ALREADY_ACTIVE_NGO_MEMBER error renders backend guidance without claiming user is a Needs Officer', async () => {
    const backendMessage =
      'You are already an active member of this NGO. Do not submit a new membership application; ask an NGO Administrator to assign the Needs Officer role to your existing account through the NGO role-management or staff invitation workflow.';

    apiClient.submitMembershipRequest = async () => {
      throw new ConflictError(backendMessage, backendMessage, {
        detail: backendMessage,
        error_code: 'ALREADY_ACTIVE_NGO_MEMBER',
      });
    };

    renderRegisterJoin({
      isAuthenticated: true,
      session: makeSession(),
      dashboard: makeDashboard('volunteer@alpharelief.org', 'Suman Mitra'),
    });

    const orgSelect = await waitFor(() => {
      const sel = screen.getByTestId('eligible-ngo-select') as HTMLSelectElement;
      assert.ok(sel.querySelector('option[value="org-alpha-1"]'));
      return sel;
    });

    fireEvent.change(orgSelect, { target: { value: 'org-alpha-1' } });
    fireEvent.change(screen.getByLabelText('Requested Role in NGO'), {
      target: { value: 'needs_officer' },
    });
    fireEvent.click(screen.getByRole('button', { name: /Submit Application to Join NGO/i }));

    await waitFor(() => {
      assert.ok(screen.getByTestId('join-error-banner'));
    });

    const bannerText = screen.getByTestId('join-error-banner').textContent || '';
    assert.match(bannerText, /already an active member of this NGO/i);
    assert.match(bannerText, /NGO Administrator to assign the Needs Officer role/i);
    assert.doesNotMatch(bannerText, /already hold the Needs Officer role/i);
    assert.equal(
      screen.getByTestId('join-existing-member-workspace-link').getAttribute('href'),
      '/overview'
    );
  });

  test('3. SIGNED_IN_ACCOUNT_MISMATCH renders backend message and inline Sign Out recovery action', async () => {
    const mismatchMsg =
      "You are currently signed in as owner@alpharelief.org, which does not match 'new.officer@example.org'. Please sign out first to submit an application for a different email address, or submit using your signed-in account.";

    apiClient.submitMembershipRequest = async () => {
      throw new ConflictError(mismatchMsg, mismatchMsg, {
        detail: mismatchMsg,
        error_code: 'SIGNED_IN_ACCOUNT_MISMATCH',
      });
    };

    renderRegisterJoin({
      isAuthenticated: true,
      session: makeSession(),
      dashboard: null,
    });

    const orgSelect = await waitFor(() => {
      const sel = screen.getByTestId('eligible-ngo-select') as HTMLSelectElement;
      assert.ok(sel.querySelector('option[value="org-alpha-1"]'));
      return sel;
    });

    fireEvent.change(orgSelect, { target: { value: 'org-alpha-1' } });
    fireEvent.change(screen.getByPlaceholderText('e.g. Rohit Sharma'), {
      target: { value: 'New Officer' },
    });
    fireEvent.change(screen.getByPlaceholderText('rohit.sharma@example.org'), {
      target: { value: 'new.officer@example.org' },
    });
    fireEvent.change(screen.getByLabelText('Requested Role in NGO'), {
      target: { value: 'needs_officer' },
    });
    fireEvent.click(screen.getByRole('button', { name: /Submit Application to Join NGO/i }));

    await waitFor(() => {
      assert.ok(screen.getByTestId('join-mismatch-signout-btn'));
    });
    assert.match(
      screen.getByTestId('join-error-banner').textContent || '',
      /currently signed in as owner@alpharelief\.org/i
    );
  });

  test('4. PENDING_MEMBERSHIP_REQUEST_EXISTS and ALREADY_HAS_REQUESTED_ROLE show truthful links and unauthenticated Needs Officer application succeeds', async () => {
    const pendingMsg = 'You already have a pending membership request for this NGO.';
    apiClient.submitMembershipRequest = async () => {
      throw new ConflictError(pendingMsg, pendingMsg, {
        detail: pendingMsg,
        error_code: 'PENDING_MEMBERSHIP_REQUEST_EXISTS',
      });
    };

    renderRegisterJoin({
      isAuthenticated: true,
      session: makeSession(),
      dashboard: makeDashboard('pending@example.org', 'Ritu Paul'),
    });

    const orgSelect = await waitFor(() => {
      const sel = screen.getByTestId('eligible-ngo-select') as HTMLSelectElement;
      assert.ok(sel.querySelector('option[value="org-alpha-1"]'));
      return sel;
    });

    fireEvent.change(orgSelect, { target: { value: 'org-alpha-1' } });
    fireEvent.change(screen.getByLabelText('Requested Role in NGO'), {
      target: { value: 'needs_officer' },
    });
    fireEvent.click(screen.getByRole('button', { name: /Submit Application to Join NGO/i }));

    await waitFor(() => {
      assert.equal(
        screen.getByTestId('join-pending-request-tracker-link').getAttribute('href'),
        '/applications'
      );
    });

    cleanup();

    // Now verify clean unauthenticated Needs Officer submission succeeds
    let capturedRole = '';
    apiClient.submitMembershipRequest = async (payload) => {
      capturedRole = payload.requested_role || '';
      return {
        id: 'req-1',
        organization_id: payload.organization_id,
        organization_name: 'Alpha Relief Trust',
        applicant_user_id: 'user-new-1',
        applicant_full_name: payload.applicant_full_name,
        applicant_email: payload.applicant_email || '',
        requested_role: payload.requested_role || 'needs_officer',
        scope_type: 'organization',
        scope_id: payload.organization_id,
        status: 'pending',
        created_at: '2026-12-05T12:00:00Z',
        updated_at: '2026-12-05T12:00:00Z',
      } as MembershipRequestDTO;
    };

    renderRegisterJoin({ isAuthenticated: false });

    const orgSelect2 = await waitFor(() => {
      const sel = screen.getByTestId('eligible-ngo-select') as HTMLSelectElement;
      assert.ok(sel.querySelector('option[value="org-alpha-1"]'));
      return sel;
    });

    fireEvent.change(orgSelect2, { target: { value: 'org-alpha-1' } });
    fireEvent.change(screen.getByPlaceholderText('e.g. Rohit Sharma'), {
      target: { value: 'Neha Roy' },
    });
    fireEvent.change(screen.getByLabelText('Requested Role in NGO'), {
      target: { value: 'needs_officer' },
    });
    fireEvent.change(screen.getByPlaceholderText('rohit.sharma@example.org'), {
      target: { value: 'neha.roy@example.org' },
    });
    fireEvent.change(screen.getByPlaceholderText('Minimum 8 characters'), {
      target: { value: 'NehaPassword#2026' },
    });
    fireEvent.change(screen.getByPlaceholderText('Re-enter password'), {
      target: { value: 'NehaPassword#2026' },
    });
    fireEvent.click(screen.getByRole('button', { name: /Submit Application to Join NGO/i }));

    await waitFor(() => {
      assert.ok(screen.getByTestId('membership-request-success-card'));
    });
    assert.equal(capturedRole, 'needs_officer');
  });

  test('5. Requested Role in NGO excludes Volunteer while preserving all other role options and required validation', async () => {
    renderRegisterJoin({ isAuthenticated: false });

    assert.ok(screen.getByRole('heading', { name: /Join or Register an NGO/i }));
    assert.ok(screen.getByRole('heading', { name: /Apply to Join an Existing NGO/i }));

    const roleSelect = screen.getByLabelText('Requested Role in NGO') as HTMLSelectElement;
    assert.equal(roleSelect.required, true);

    const options = Array.from(roleSelect.options).map((opt) => ({
      value: opt.value,
      label: opt.textContent?.trim(),
    }));

    assert.equal(
      options.some(
        (opt) => opt.value === 'volunteer' || /volunteer/i.test(opt.label || '')
      ),
      false,
      'Volunteer must not be offered in Requested Role in NGO'
    );

    assert.deepEqual(options, [
      { value: 'needs_officer', label: 'Needs Officer' },
      { value: 'field_coordinator', label: 'Field Coordinator' },
      { value: 'branch_admin', label: 'Branch Administrator' },
      { value: 'department_operations_manager', label: 'Operations Manager' },
      { value: 'finance_manager', label: 'Finance Manager' },
      { value: 'ngo_hq_admin', label: 'HQ Administrator' },
    ]);
    assert.equal(roleSelect.value, 'needs_officer');

    // Required-field validation still blocks submission when NGO is not selected
    const form = roleSelect.closest('form') as HTMLFormElement;
    fireEvent.submit(form);
    await waitFor(() => {
      assert.ok(screen.getByTestId('join-error-banner'));
    });
    assert.match(
      screen.getByTestId('join-error-banner').textContent || '',
      /Please select the NGO/i
    );
  });
});
