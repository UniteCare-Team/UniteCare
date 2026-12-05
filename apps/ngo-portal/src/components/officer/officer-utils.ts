import type {
  AssessmentGroupStatus,
  FieldSubmissionStatus,
  NeedCategory,
  NeedUrgency,
  NeedWorkflowStatus,
  OfficerCollaborationRequestStatus,
} from '@unitecare/api-client';

export const SUBMISSION_STATUS_LABELS: Record<FieldSubmissionStatus, string> = {
  submitted: 'Submitted',
  under_review: 'Under Review',
  clarification_required: 'Clarification Required',
  processed: 'Processed',
  rejected: 'Rejected',
  duplicate_linked: 'Duplicate / Linked',
};

export const SUBMISSION_STATUS_STYLES: Record<FieldSubmissionStatus, string> = {
  submitted: 'bg-sky-50 text-sky-800 border-sky-200',
  under_review: 'bg-indigo-50 text-indigo-800 border-indigo-200',
  clarification_required: 'bg-amber-50 text-amber-900 border-amber-200',
  processed: 'bg-emerald-50 text-emerald-800 border-emerald-200',
  rejected: 'bg-rose-50 text-rose-800 border-rose-200',
  duplicate_linked: 'bg-slate-100 text-slate-700 border-slate-300',
};

export const GROUP_STATUS_LABELS: Record<AssessmentGroupStatus, string> = {
  open: 'Open',
  in_review: 'In Review',
  draft_created: 'Draft Created',
  closed: 'Closed',
};

export const GROUP_STATUS_STYLES: Record<AssessmentGroupStatus, string> = {
  open: 'bg-sky-50 text-sky-800 border-sky-200',
  in_review: 'bg-indigo-50 text-indigo-800 border-indigo-200',
  draft_created: 'bg-emerald-50 text-emerald-800 border-emerald-200',
  closed: 'bg-slate-100 text-slate-700 border-slate-300',
};

export const WORKFLOW_STATUS_LABELS: Record<NeedWorkflowStatus, string> = {
  draft: 'Draft',
  pending_approval: 'Pending Approval',
  awaiting_additional_approval: 'Awaiting Additional Approval',
  returned_for_correction: 'Returned for Correction',
  approved: 'Approved',
  rejected: 'Rejected',
};

export const WORKFLOW_STATUS_STYLES: Record<NeedWorkflowStatus, string> = {
  draft: 'bg-slate-100 text-slate-700 border-slate-300',
  pending_approval: 'bg-amber-50 text-amber-900 border-amber-200',
  awaiting_additional_approval: 'bg-orange-50 text-orange-900 border-orange-200',
  returned_for_correction: 'bg-rose-50 text-rose-800 border-rose-200',
  approved: 'bg-emerald-50 text-emerald-800 border-emerald-200',
  rejected: 'bg-rose-100 text-rose-900 border-rose-300',
};

export const COLLAB_REQ_STATUS_LABELS: Record<OfficerCollaborationRequestStatus, string> = {
  draft: 'Draft',
  published: 'Published to Need Pool',
  responded: 'Responses Received',
  accepted: 'Partner Accepted',
  in_progress: 'In Progress',
  completed: 'Completed',
  issue_raised: 'Issue Raised',
  cancelled: 'Cancelled',
};

export const COLLAB_REQ_STATUS_STYLES: Record<OfficerCollaborationRequestStatus, string> = {
  draft: 'bg-slate-100 text-slate-700 border-slate-300',
  published: 'bg-sky-50 text-sky-800 border-sky-200',
  responded: 'bg-amber-50 text-amber-900 border-amber-200',
  accepted: 'bg-teal-50 text-teal-800 border-teal-200',
  in_progress: 'bg-indigo-50 text-indigo-800 border-indigo-200',
  completed: 'bg-emerald-50 text-emerald-800 border-emerald-200',
  issue_raised: 'bg-rose-50 text-rose-800 border-rose-200',
  cancelled: 'bg-slate-100 text-slate-600 border-slate-300',
};

export const URGENCY_LABELS: Record<NeedUrgency, string> = {
  critical: 'Critical',
  high: 'High',
  medium: 'Medium',
  low: 'Low',
};

export const URGENCY_STYLES: Record<NeedUrgency, string> = {
  critical: 'bg-rose-100 text-rose-900 border-rose-300',
  high: 'bg-orange-100 text-orange-900 border-orange-300',
  medium: 'bg-amber-50 text-amber-800 border-amber-200',
  low: 'bg-slate-100 text-slate-700 border-slate-300',
};

export const CATEGORY_LABELS: Record<NeedCategory, string> = {
  disaster_relief: 'Disaster Relief',
  healthcare: 'Healthcare',
  education: 'Education',
  child_welfare: 'Child Welfare',
  community_development: 'Community Development',
  food_and_nutrition: 'Food & Nutrition',
  housing_and_shelter: 'Housing & Shelter',
  environment: 'Environment & WASH',
  other: 'Other',
};

export const MISSING_FIELD_LABELS: Record<string, string> = {
  title: 'Title',
  description: 'Description',
  address_line: 'Address / Location',
  city: 'City',
  state_province: 'State / Province',
  urgency: 'Urgency',
  category: 'Category',
  min_manpower_required: 'Minimum manpower required',
  contact_details: 'Contact details (name + phone/email)',
};

export function formatOfficerDateTime(iso?: string | null): string {
  if (!iso) return '—';
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return '—';
  return d.toLocaleString('en-IN', {
    day: 'numeric',
    month: 'short',
    year: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
  });
}

export function formatOfficerDate(iso?: string | null): string {
  if (!iso) return '—';
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return '—';
  return d.toLocaleDateString('en-IN', {
    day: 'numeric',
    month: 'short',
    year: 'numeric',
  });
}

export function formatFileSize(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
}

export function formatRoleLabel(role?: string | null): string {
  if (!role) return 'NGO Staff';
  return role
    .replace(/_/g, ' ')
    .replace(/\b\w/g, (ch) => ch.toUpperCase());
}

export function formatActionLabel(action: string): string {
  return action
    .replace(/\./g, ' — ')
    .replace(/_/g, ' ')
    .replace(/\b\w/g, (ch) => ch.toUpperCase());
}
