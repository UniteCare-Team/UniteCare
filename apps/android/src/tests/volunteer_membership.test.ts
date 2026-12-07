import assert from 'node:assert/strict';
import test from 'node:test';
import { resolveUserCapabilities } from '../services/capabilities';

const baseSession = {
  session_id: 'sess-vol-1',
  user_id: 'user-vol-1',
  auth_method: 'otp',
  original_auth_method: 'otp',
  assurance_level: 'aal1',
  mfa_verified: false,
  is_restricted: false,
  client_type: 'android',
  created_at: '2026-12-07T09:00:00Z',
  last_activity_at: '2026-12-07T09:00:00Z',
  absolute_expires_at: '2026-12-08T09:00:00Z',
  idle_expires_at: '2026-12-07T15:00:00Z',
  revoked_at: null,
};

const emptyOfficerContext = {
  user_id: 'user-vol-1',
  user_full_name: 'Ananya Sen',
  user_email: 'ananya@example.org',
  user_phone: '+919830011223',
  roles: [],
  primary_actor_role: 'volunteer',
  organization_id: null,
  organization_name: null,
  organization_city: null,
  organization_state: null,
  is_org_wide_scope: false,
  accessible_branches: [],
  can_access_workspace: false,
  can_review_submissions: false,
  can_submit_field_report: false,
  can_create_need_draft: false,
  can_approve_need: false,
  can_manage_collaboration: false,
};

test('Android capability resolution hydrates real NGO Member ID and preserves independent roles', () => {
  const resolved = resolveUserCapabilities({
    session: baseSession as any,
    officerContext: emptyOfficerContext as any,
    dashboard: null,
    membershipRequests: [],
    userProfile: {
      user_id: 'user-vol-1',
      full_name: 'Ananya Sen',
      phone: '+919830011223',
      account_status: 'active',
      member_code: 'UC-USR-11112222',
      account_category: 'volunteer',
      roles: ['volunteer', 'independent_social_worker'],
      skills: ['First aid', 'Logistics'],
      languages: ['en', 'bn'],
      availability: 'Saturday, Sunday',
      memberships: [
        {
          id: 'mem-1',
          member_code: 'UC-MEM-AABBCCDD',
          user_id: 'user-vol-1',
          organization_id: 'org-1',
          organization_name: 'Bengal Relief Network',
          branch_id: 'br-1',
          branch_name: 'Kolkata HQ Hub',
          full_name: 'Ananya Sen',
          phone: '+919830011223',
          role_code: 'volunteer',
          status: 'active',
          is_primary_ngo: true,
          created_at: '2026-12-07T09:00:00Z',
        },
      ],
    },
    pendingInvitations: [],
  });

  assert.equal(resolved.standing, 'active');
  assert.equal(resolved.membership.backendMemberId, 'UC-MEM-AABBCCDD');
  assert.equal(resolved.membership.organizationName, 'Bengal Relief Network');
  assert.equal(resolved.membership.homeBranch?.name, 'Kolkata HQ Hub');
  assert.equal(resolved.membership.membershipStatus, 'active');
  assert.deepEqual(resolved.availableCapabilities, ['volunteer', 'independent']);
  assert.equal(resolved.canSwitchCapabilities, true);
  assert.deepEqual(resolved.membership.volunteerSkills, ['First aid', 'Logistics']);
});

test('Android capability resolution distinguishes pending invitation and ended membership states', () => {
  const pendingInviteResolved = resolveUserCapabilities({
    session: baseSession as any,
    officerContext: emptyOfficerContext as any,
    dashboard: null,
    membershipRequests: [],
    userProfile: {
      user_id: 'user-vol-1',
      full_name: 'Priya Roy',
      phone: '+919832000222',
      account_status: 'active',
      roles: [],
      skills: [],
      languages: [],
      memberships: [],
    },
    pendingInvitations: [
      {
        id: 'inv-1',
        organization_id: 'org-1',
        organization_name: 'Bengal Relief Network',
        invitee_phone: '+919832000222',
        is_existing_user: true,
        intended_role: 'volunteer',
        invite_code: 'UC-INV-12345678',
        delivery_channel: 'sms',
        delivery_status: 'sent',
        status: 'pending',
        invited_by_user_id: 'admin-1',
        expires_at: '2026-12-14T00:00:00Z',
        created_at: '2026-12-07T00:00:00Z',
      },
    ],
  });
  assert.equal(pendingInviteResolved.standing, 'pending_ngo_approval');
  assert.equal(pendingInviteResolved.availableCapabilities.length, 0);

  const endedResolved = resolveUserCapabilities({
    session: baseSession as any,
    officerContext: emptyOfficerContext as any,
    dashboard: null,
    membershipRequests: [],
    userProfile: {
      user_id: 'user-vol-1',
      full_name: 'Former Volunteer',
      phone: '+919833000333',
      account_status: 'active',
      roles: [],
      skills: [],
      languages: [],
      memberships: [
        {
          id: 'mem-old',
          member_code: 'UC-MEM-OLD12345',
          user_id: 'user-vol-1',
          organization_id: 'org-1',
          organization_name: 'Bengal Relief Network',
          role_code: 'volunteer',
          status: 'deactivated',
          is_primary_ngo: true,
          created_at: '2026-11-01T00:00:00Z',
        },
      ],
    },
    pendingInvitations: [],
  });
  assert.equal(endedResolved.standing, 'no_mobile_capability');
  assert.equal(endedResolved.membership.membershipStatus, 'deactivated');
  assert.equal(endedResolved.membership.organizationId, null);
});
