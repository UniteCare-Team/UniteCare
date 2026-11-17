/**
 * UniteCare WP6-D Organization & Branch Lifecycle TypeScript Client Contracts
 *
 * Provides strongly-typed models, enums, request interfaces, and API client methods
 * for the Platform Admin lifecycle workspace and consumer applications.
 */

export type OrganizationLifecycleState =
  | 'pending_activation'
  | 'active'
  | 'standby'
  | 'inactive'
  | 'suspended'
  | 'closed';

export type BranchLifecycleState =
  | 'active'
  | 'standby'
  | 'inactive'
  | 'suspended'
  | 'closure_pending'
  | 'closed';

export type ActivityType =
  | 'need_review'
  | 'need_processing'
  | 'need_verification'
  | 'assistance_delivery'
  | 'volunteer_assignment_completed'
  | 'inventory_stock_transaction'
  | 'operational_action'
  | 'user_login'
  | 'user_logout'
  | 'dashboard_view'
  | 'app_open'
  | 'profile_view'
  | 'notification_view'
  | 'notification_received'
  | 'background_poll'
  | 'system_health_check'
  | 'empty_status_change';

export type ReminderMilestone = 'day_30' | 'day_14' | 'day_7' | 'day_1' | 'day_0';

export type StandbyStatus = 'active' | 'resumed' | 'extended' | 'expired';

export type ReactivationStatus = 'pending' | 'approved' | 'rejected';

export type ClosureCheckType = 'volunteers' | 'inventory' | 'assistance';

export type ClosureReadinessStatus = 'ready' | 'blocked' | 'error';

export interface InactivitySummary {
  effective_elapsed_days: number;
  remaining_days: number;
  due_milestone: ReminderMilestone | null;
  is_threshold_reached: boolean;
  eligible_for_inactive_transition: boolean;
}

export interface StandbyDetails {
  standby_id: string;
  entity_id: string;
  is_branch: boolean;
  status: StandbyStatus;
  approved_duration_days: number;
  started_at: string;
  expires_at: string;
  reason: string;
  resumed_at?: string | null;
  extension_requested_days?: number | null;
  extension_approved?: boolean | null;
}

export interface EntityLifecycleStanding {
  entity_id: string;
  is_branch: boolean;
  organization_id: string;
  current_state: OrganizationLifecycleState | BranchLifecycleState;
  last_meaningful_activity_at: string;
  updated_at: string;
  active_standby?: StandbyDetails | null;
  latest_reactivation?: ReactivationRequestRecord | null;
  inactivity_summary: InactivitySummary;
}

export interface ReactivationRequestRecord {
  request_id: string;
  entity_id: string;
  is_branch: boolean;
  status: ReactivationStatus;
  requested_at: string;
  reverification_completed: boolean;
  reverification_notes?: string | null;
  reviewed_at?: string | null;
  decision_reason?: string | null;
}

export interface ClosureCheckItem {
  check_type: ClosureCheckType;
  status: ClosureReadinessStatus;
  outstanding_count: number;
  details: string;
  error_message?: string | null;
}

export interface ClosureReadinessReport {
  entity_id: string;
  is_branch: boolean;
  evaluated_at: string;
  is_closure_ready: boolean;
  checks: ClosureCheckItem[];
  blocking_reasons: string[];
}

export interface LifecycleAuditEvent {
  event_name: string;
  organization_id: string;
  branch_id?: string | null;
  actor_id?: string | null;
  previous_state?: string | null;
  new_state: string;
  timestamp: string;
  reason?: string | null;
  approval_reference?: string | null;
}

export interface PlatformAdminOverview {
  total_active_organizations: number;
  total_standby_organizations: number;
  total_inactive_organizations: number;
  total_suspended_organizations: number;
  total_branches: number;
  total_standby_branches: number;
  total_closure_pending_branches: number;
  pending_reactivations_count: number;
  upcoming_warnings_count: number;
}

// Request interfaces
export interface PlaceStandbyParams {
  duration_days: number;
  reason: string;
}

export interface RequestStandbyExtensionParams {
  extension_days: number;
  reason: string;
}

export interface ReviewStandbyExtensionParams {
  approved: boolean;
  review_notes?: string;
}

export interface SubmitReactivationParams {
  entity_id: string;
  is_branch: boolean;
  updated_information: Record<string, unknown>;
  document_reference_ids?: string[];
}

export interface ReviewReactivationParams {
  approved: boolean;
  reason: string;
}

export interface RequestClosureParams {
  reason: string;
}
