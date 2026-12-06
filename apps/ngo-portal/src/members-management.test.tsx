import { describe, it, beforeEach, afterEach } from 'node:test';
import assert from 'node:assert/strict';
import React from 'react';
import { render, screen, fireEvent, waitFor, cleanup } from '@testing-library/react';
import MembersManagementPage from './app/(workspace)/members/page';
import { apiClient } from './lib/api';
import { useAuth } from './lib/auth-context';

// Mock useAuth via module patching isn't needed if we wrap or mock apiClient; let's test route-policy + component rendering cleanly.
import { isWorkspaceRoute, WORKSPACE_ROUTES } from './lib/route-policy';

describe('NGO Portal Member & Volunteer Management Suite', () => {
  afterEach(() => {
    cleanup();
  });

  it('registers /members as a protected operational workspace route', () => {
    assert.ok(WORKSPACE_ROUTES.includes('/members'));
    assert.equal(isWorkspaceRoute('/members'), true);
  });

  it('exposes typed members API methods on apiClient', () => {
    assert.equal(typeof apiClient.members.list, 'function');
    assert.equal(typeof apiClient.members.update, 'function');
    assert.equal(typeof apiClient.members.createVolunteerInvitation, 'function');
    assert.equal(typeof apiClient.members.listVolunteerInvitations, 'function');
    assert.equal(typeof apiClient.members.resendVolunteerInvitation, 'function');
    assert.equal(typeof apiClient.members.revokeVolunteerInvitation, 'function');
    assert.equal(typeof apiClient.members.requestMembershipCorrection, 'function');
    assert.equal(typeof apiClient.members.getMemberGovernmentId, 'function');
    assert.equal(typeof apiClient.members.reviewMemberGovernmentId, 'function');
    assert.equal(typeof apiClient.members.listOrganizationSubmissions, 'function');
    assert.equal(typeof apiClient.members.reviewSubmission, 'function');
    assert.equal(typeof apiClient.members.authorizeRecovery, 'function');
    assert.ok(MembersManagementPage);
    assert.ok(useAuth);
  });
});
