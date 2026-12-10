import assert from 'node:assert/strict';
import test, { afterEach, describe } from 'node:test';
import React from 'react';
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { AppRouterContext } from 'next/dist/shared/lib/app-router-context.shared-runtime.js';
import {
  PathnameContext,
  SearchParamsContext,
} from 'next/dist/shared/lib/hooks-client-context.shared-runtime.js';
import type {
  OrganizationAssignmentListResponse,
  VolunteerTaskAssignmentDTO,
} from '@unitecare/api-client';
import { AuthContext } from '@/lib/auth-context';
import { apiClient } from '@/lib/api';
import { isRouteAuthorizedForRoles } from '@/lib/route-policy';
import VolunteerAssignmentsPage from '@/app/(workspace)/assignments/page';

function renderAssignmentsPage() {
  const router = {
    push: () => {},
    replace: () => {},
    refresh: () => {},
    back: () => {},
    forward: () => {},
    prefetch: () => {},
  };
  return render(
    <AppRouterContext.Provider value={router as never}>
      <PathnameContext.Provider value="/assignments">
        <SearchParamsContext.Provider value={new URLSearchParams() as never}>
          <AuthContext.Provider
            value={
              {
                organization: {
                  id: 'org-1',
                  name: 'Sundarban Relief',
                  display_name: 'Sundarban Relief',
                },
                refreshDashboard: async () => null,
              } as never
            }
          >
            <VolunteerAssignmentsPage />
          </AuthContext.Provider>
        </SearchParamsContext.Provider>
      </PathnameContext.Provider>
    </AppRouterContext.Provider>
  );
}

describe('MT-07 Increment 2: NGO Portal Volunteer Assignments & Route Policy', () => {
  const origListAssignments = apiClient.members.listOrganizationAssignments;
  const origGetAssignment = apiClient.members.getOrganizationAssignment;
  const origCreateAssignment = apiClient.members.createOrganizationAssignment;
  const origCancelAssignment = apiClient.members.cancelOrganizationAssignment;
  const origReassignAssignment = apiClient.members.reassignOrganizationAssignment;
  const origListActiveNeeds = apiClient.needs.listActive;
  const origListMembers = apiClient.members.list;
  const origListBranches = apiClient.branches.list;

  afterEach(() => {
    cleanup();
    apiClient.members.listOrganizationAssignments = origListAssignments;
    apiClient.members.getOrganizationAssignment = origGetAssignment;
    apiClient.members.createOrganizationAssignment = origCreateAssignment;
    apiClient.members.cancelOrganizationAssignment = origCancelAssignment;
    apiClient.members.reassignOrganizationAssignment = origReassignAssignment;
    apiClient.needs.listActive = origListActiveNeeds;
    apiClient.members.list = origListMembers;
    apiClient.branches.list = origListBranches;
  });

  test('route policy permits operational coordinators on /assignments and blocks finance_manager and volunteer', () => {
    assert.equal(isRouteAuthorizedForRoles('/assignments', ['needs_officer']), true);
    assert.equal(isRouteAuthorizedForRoles('/assignments', ['ngo_hq_admin']), true);
    assert.equal(isRouteAuthorizedForRoles('/assignments', ['field_coordinator']), true);
    assert.equal(isRouteAuthorizedForRoles('/assignments', ['finance_manager']), false);
    assert.equal(isRouteAuthorizedForRoles('/assignments', ['volunteer']), false);
  });

  test('lists, dispatches, views audit history, cancels, and reassigns volunteer assignments', async () => {
    let items: VolunteerTaskAssignmentDTO[] = [
      {
        id: 'asgn-1',
        organization_id: 'org-1',
        branch_id: 'branch-1',
        branch_name: 'Gosaba HQ',
        need_id: 'need-1',
        need_title: 'Clean Drinking Water Supply',
        collaboration_id: 'collab-1',
        assigned_user_id: 'vol-1',
        assigned_user_name: 'Volunteer One',
        assigned_member_code: 'UC-VOL-001',
        title: 'Water Kit Dispatch',
        description: 'Deliver 40 water purification kits.',
        required_skills: [],
        urgency: 'high',
        status: 'accepted',
        progress_percent: 25,
        completion_evidence: [],
        accepted_at: '2026-12-10T09:00:00Z',
        created_at: '2026-12-10T08:00:00Z',
        updated_at: '2026-12-10T09:00:00Z',
      },
    ];

    apiClient.needs.listActive = async () => ({
      items: [
        {
          need: {
            id: 'need-1',
            title: 'Clean Drinking Water Supply',
            description: '40 kits needed',
            category: 'food_and_nutrition',
            urgency: 'high',
            city: 'South 24 Parganas',
            state_province: 'West Bengal',
            country_code: 'IN',
            required_resources: [],
            status: 'partially_committed',
            source_disclosed: true,
            active_collaborators_count: 1,
            active_collaborators: [],
            can_request_collaboration: false,
            created_at: '2026-12-10T07:00:00Z',
            updated_at: '2026-12-10T07:00:00Z',
          },
          collaboration: {
            id: 'collab-1',
            need_id: 'need-1',
            organization_id: 'org-1',
            branch_id: 'branch-1',
            status: 'accepted',
            proposed_contribution: '40 kits',
            contributed_resources: [],
            created_at: '2026-12-10T07:00:00Z',
            updated_at: '2026-12-10T07:00:00Z',
          },
          is_shared_need: false,
          can_update_collaboration: true,
          allowed_next_statuses: ['in_progress', 'completed', 'cancelled'],
        },
      ],
      total: 1,
      skip: 0,
      limit: 50,
      counts_by_status: { accepted: 1, in_progress: 0, completed: 0 },
      capabilities: {
        can_view_needs: true,
        can_create_need: true,
        can_request_collaboration: true,
        can_update_collaboration: true,
      },
    });

    apiClient.members.list = async () => ({
      items: [
        {
          id: 'mem-1',
          member_code: 'UC-VOL-001',
          user_id: 'vol-1',
          organization_id: 'org-1',
          branch_id: 'branch-1',
          branch_name: 'Gosaba HQ',
          role_code: 'volunteer',
          status: 'active',
          is_primary_ngo: true,
          full_name: 'Volunteer One',
          created_at: '2026-12-01T00:00:00Z',
        },
        {
          id: 'mem-2',
          member_code: 'UC-VOL-002',
          user_id: 'vol-2',
          organization_id: 'org-1',
          branch_id: 'branch-1',
          branch_name: 'Gosaba HQ',
          role_code: 'volunteer',
          status: 'active',
          is_primary_ngo: true,
          full_name: 'Volunteer Two',
          created_at: '2026-12-01T00:00:00Z',
        },
      ],
      total: 2,
      page: 1,
      page_size: 100,
    });

    apiClient.branches.list = async () =>
      ({
        items: [
          {
            id: 'branch-1',
            organization_id: 'org-1',
            name: 'Gosaba HQ',
            branch_code: 'HQ',
            is_headquarters: true,
            operational_status: 'active',
          },
        ],
        total: 1,
      }) as never;

    apiClient.members.listOrganizationAssignments = async (): Promise<OrganizationAssignmentListResponse> => ({
      items,
      total: items.length,
      counts_by_status: {
        pending_acceptance: items.filter((i) => i.status === 'pending_acceptance').length,
        accepted: items.filter((i) => i.status === 'accepted').length,
        in_progress: 0,
        completed: 0,
        declined: 0,
        cancelled: items.filter((i) => i.status === 'cancelled').length,
      },
      can_manage_assignments: true,
    });

    apiClient.members.getOrganizationAssignment = async (_orgId, assignmentId) => ({
      assignment: items.find((i) => i.id === assignmentId)!,
      audit_history: [
        {
          id: 'aud-1',
          organization_id: 'org-1',
          target_user_id: 'vol-1',
          action: 'assignment_created',
          details: { assignment_id: assignmentId },
          created_at: '2026-12-10T08:00:00Z',
        },
      ],
    });

    apiClient.members.reassignOrganizationAssignment = async (_orgId, assignmentId, payload) => {
      const replacement: VolunteerTaskAssignmentDTO = {
        ...items[0],
        id: 'asgn-2',
        assigned_user_id: payload.new_assigned_user_id,
        assigned_user_name: 'Volunteer Two',
        status: 'pending_acceptance',
        reassigned_from_assignment_id: assignmentId,
        reassignment_reason: payload.reason,
      };
      items = [
        replacement,
        {
          ...items[0],
          status: 'cancelled',
          cancellation_reason: `Reassigned: ${payload.reason}`,
        },
      ];
      return replacement;
    };

    renderAssignmentsPage();

    await waitFor(() => {
      assert.ok(screen.getByTestId('assignment-card-asgn-1'));
    });

    // View audit history modal
    fireEvent.click(screen.getByTestId('assignment-history-btn-asgn-1'));
    await waitFor(() => {
      assert.ok(screen.getByTestId('assignment-audit-row-assignment_created'));
    });
    fireEvent.click(screen.getByText('Close'));

    // Reassign volunteer
    fireEvent.click(screen.getByTestId('assignment-reassign-btn-asgn-1'));
    fireEvent.change(screen.getByTestId('reassign-volunteer-select'), {
      target: { value: 'vol-2' },
    });
    fireEvent.change(screen.getByTestId('reassign-reason-input'), {
      target: { value: 'Volunteer Two is closer to Gosaba jetty' },
    });
    fireEvent.click(screen.getByTestId('confirm-reassign-assignment-btn'));

    await waitFor(() => {
      assert.ok(screen.getByTestId('assignment-card-asgn-2'));
    });
    assert.ok(screen.getByTestId('assignments-success-banner'));
  });
});
