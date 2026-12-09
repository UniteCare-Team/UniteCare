import type {
  AssessmentGroupStatus,
  ClinicalReviewStatus,
  ContactChannel,
  ContactOutcome,
  ContactTargetRole,
  DuplicateReviewState,
  FieldSubmissionStatus,
  GroupOrigin,
  MatchingStatus,
  NeedCategory,
  NeedUrgency,
  NeedWorkflowStatus,
  OfficerCollaborationRequestStatus,
  SimilarityConfidenceBand,
  SubmissionVerificationState,
  WorkflowStage,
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
  suggested: 'Suggested Cluster',
  open: 'Open',
  in_review: 'In Review',
  finalized: 'Finalized',
  draft_created: 'Draft Created',
  closed: 'Closed',
};

export const GROUP_STATUS_STYLES: Record<AssessmentGroupStatus, string> = {
  suggested: 'bg-amber-50 text-amber-900 border-amber-200',
  open: 'bg-sky-50 text-sky-800 border-sky-200',
  in_review: 'bg-indigo-50 text-indigo-800 border-indigo-200',
  finalized: 'bg-teal-50 text-teal-900 border-teal-300',
  draft_created: 'bg-emerald-50 text-emerald-800 border-emerald-200',
  closed: 'bg-slate-100 text-slate-700 border-slate-300',
};

export const GROUP_ORIGIN_LABELS: Record<GroupOrigin, string> = {
  system_suggested: 'Auto-Suggested Cluster',
  officer_reviewed: 'Officer Reviewed',
  officer_created: 'Officer Created',
};

export const MATCHING_STATUS_LABELS: Record<MatchingStatus, string> = {
  pending: 'Matching Queued',
  processing: 'Matching in Progress',
  completed: 'Matches Updated',
  failed: 'Matching Retry Needed',
  stale: 'Re-matching Pending',
};

export const MATCHING_STATUS_STYLES: Record<MatchingStatus, string> = {
  pending: 'bg-slate-100 text-slate-700 border-slate-300',
  processing: 'bg-sky-50 text-sky-800 border-sky-200',
  completed: 'bg-emerald-50 text-emerald-800 border-emerald-200',
  failed: 'bg-rose-50 text-rose-800 border-rose-200',
  stale: 'bg-amber-50 text-amber-800 border-amber-200',
};

export const CONFIDENCE_BAND_LABELS: Record<SimilarityConfidenceBand, string> = {
  high_similarity: 'High Similarity',
  possible_relationship: 'Possible Relationship',
  low_similarity: 'Low Similarity',
};

export const CONFIDENCE_BAND_STYLES: Record<SimilarityConfidenceBand, string> = {
  high_similarity: 'bg-amber-100 text-amber-950 border-amber-300',
  possible_relationship: 'bg-sky-50 text-sky-800 border-sky-200',
  low_similarity: 'bg-slate-100 text-slate-600 border-slate-200',
};

export const CLUSTER_ELIGIBILITY_LABELS: Record<string, string> = {
  candidate_cluster: 'Deterministic Candidate Cluster — Not AI Verified',
  verification_pending: 'Verification Pending — Unverified',
  verification_supported: 'AI-Supported Candidate Cluster — Human Review Required',
  verification_unsupported: 'Unsupported Cluster — Review Required',
  verification_insufficient: 'Insufficient Context — Unverified',
  verification_conflicting: 'Conflicting Context — Human Review Required',
  verification_unavailable: 'Verification Unavailable — Unverified',
  human_review_required: 'Human Review Required — Unverified',
  human_confirmed: 'Human-Confirmed Cluster',
  human_rejected: 'Human-Rejected Cluster',
  stale: 'Stale Verification — Re-Verification Needed',
};

export const CLUSTER_ELIGIBILITY_STYLES: Record<string, string> = {
  candidate_cluster: 'bg-slate-100 text-slate-700 border-slate-300',
  verification_pending: 'bg-sky-50 text-sky-800 border-sky-200',
  verification_supported: 'bg-teal-50 text-teal-900 border-teal-300',
  verification_unsupported: 'bg-rose-50 text-rose-800 border-rose-200',
  verification_insufficient: 'bg-amber-50 text-amber-900 border-amber-200',
  verification_conflicting: 'bg-orange-50 text-orange-900 border-orange-300',
  verification_unavailable: 'bg-slate-100 text-slate-600 border-slate-300',
  human_review_required: 'bg-amber-50 text-amber-900 border-amber-200',
  human_confirmed: 'bg-emerald-50 text-emerald-900 border-emerald-300',
  human_rejected: 'bg-rose-100 text-rose-900 border-rose-300',
  stale: 'bg-amber-100 text-amber-950 border-amber-300',
};

export function getClusterEligibilityBadge(group: {
  cluster_eligibility_state?: string | null;
  cluster_presentation_label?: string | null;
  is_ai_supported_cluster?: boolean | null;
  ai_verification_stale?: boolean | null;
  is_finalized?: boolean | null;
  human_review_decision?: string | null;
}): { state: string; label: string; style: string; isAiSupported: boolean } {
  let state = group.cluster_eligibility_state || 'candidate_cluster';
  if (group.is_finalized || group.human_review_decision === 'confirmed') {
    state = 'human_confirmed';
  } else if (group.human_review_decision === 'rejected') {
    state = 'human_rejected';
  } else if (group.ai_verification_stale) {
    state = 'stale';
  }
  const isAiSupported =
    Boolean(group.is_ai_supported_cluster) &&
    state === 'verification_supported' &&
    !group.ai_verification_stale;
  const label =
    group.cluster_presentation_label ||
    CLUSTER_ELIGIBILITY_LABELS[state] ||
    CLUSTER_ELIGIBILITY_LABELS.candidate_cluster;
  const style =
    CLUSTER_ELIGIBILITY_STYLES[state] || CLUSTER_ELIGIBILITY_STYLES.candidate_cluster;
  return { state, label, style, isAiSupported };
}

export const DRAFT_READINESS_LABELS: Record<string, string> = {
  ready_for_human_review: 'Ready for Human Review (Not Verified or Approved)',
  needs_clarification: 'Needs Clarification — Missing or Unverified Details',
  conflicting_source_information: 'Conflicting Source Information — Officer Resolution Required',
  insufficient_evidence: 'Insufficient Evidence — Additional Details Needed',
  ai_unavailable: 'AI Assistance Unavailable — Deterministic Baseline Only',
  stale_draft: 'Stale Draft — Source Reports Changed',
  human_edited: 'Human Edited — Pending Explicit Submission Confirmation',
  human_submitted: 'Submitted by Human Officer',
};

export const DRAFT_READINESS_STYLES: Record<string, string> = {
  ready_for_human_review: 'bg-teal-50 text-teal-900 border-teal-300',
  needs_clarification: 'bg-amber-50 text-amber-900 border-amber-200',
  conflicting_source_information: 'bg-orange-50 text-orange-900 border-orange-300',
  insufficient_evidence: 'bg-rose-50 text-rose-800 border-rose-200',
  ai_unavailable: 'bg-slate-100 text-slate-700 border-slate-300',
  stale_draft: 'bg-amber-100 text-amber-950 border-amber-300',
  human_edited: 'bg-indigo-50 text-indigo-900 border-indigo-200',
  human_submitted: 'bg-emerald-50 text-emerald-900 border-emerald-300',
};

export const DRAFT_AI_AVAILABILITY_LABELS: Record<string, string> = {
  ai_disabled: 'External AI Disabled — Deterministic Synthesis Used',
  ai_unavailable: 'External AI Unavailable — Deterministic Synthesis Used',
  quota_exhausted: 'AI Daily Quota Reached — Deterministic Synthesis Used',
  cooldown_active: 'AI Cooldown Active — Deterministic Synthesis Used',
  user_preference_disabled: 'Account AI Assist OFF — Deterministic Synthesis Used',
  privacy_blocked: 'Privacy-Restricted Source — External AI Blocked',
  ai_generated: 'AI-Assisted Wording Generated (Human Review Required)',
};

export function getDraftReadinessBadge(input: {
  readinessState?: string | null;
  readinessLabel?: string | null;
  aiContextStale?: boolean | null;
  humanEdited?: boolean | null;
  workflowStatus?: string | null;
}): { state: string; label: string; style: string } {
  let state = input.readinessState || 'ai_unavailable';
  if (input.workflowStatus && input.workflowStatus !== 'draft') {
    state = 'human_submitted';
  } else if (input.aiContextStale) {
    state = 'stale_draft';
  } else if (input.humanEdited && state !== 'conflicting_source_information') {
    state = 'human_edited';
  }
  const label =
    (state === input.readinessState && input.readinessLabel) ||
    DRAFT_READINESS_LABELS[state] ||
    'Draft — Human Review Required';
  const style = DRAFT_READINESS_STYLES[state] || DRAFT_READINESS_STYLES.ai_unavailable;
  return { state, label, style };
}

export const UNDERSTANDING_STATE_LABELS: Record<string, string> = {
  understood_for_human_review: 'Extracted for Human Review (Not Verified or Approved)',
  needs_clarification: 'Needs Clarification — Missing or Uncertain Details',
  conflicting_information: 'Conflicting Statements Detected — Review Required',
  insufficient_or_unreadable: 'Insufficient or Unreadable Source — Manual Review',
  ocr_unavailable: 'OCR Unavailable — Original Document Preserved',
  privacy_blocked: 'Privacy-Restricted Source — External AI Blocked',
  ai_unavailable: 'AI Understanding Unavailable — Original Source Preserved',
  stale_extraction: 'Stale Extraction — Source or Attachment Changed',
  human_reviewed: 'Human Officer Reviewed Extracted Suggestions',
};

export const UNDERSTANDING_STATE_STYLES: Record<string, string> = {
  understood_for_human_review: 'bg-teal-50 text-teal-900 border-teal-300',
  needs_clarification: 'bg-amber-50 text-amber-900 border-amber-200',
  conflicting_information: 'bg-orange-50 text-orange-900 border-orange-300',
  insufficient_or_unreadable: 'bg-rose-50 text-rose-800 border-rose-200',
  ocr_unavailable: 'bg-slate-100 text-slate-700 border-slate-300',
  privacy_blocked: 'bg-rose-100 text-rose-900 border-rose-300',
  ai_unavailable: 'bg-slate-100 text-slate-700 border-slate-300',
  stale_extraction: 'bg-amber-100 text-amber-950 border-amber-300',
  human_reviewed: 'bg-emerald-50 text-emerald-900 border-emerald-300',
};

export function getUnderstandingStateBadge(input: {
  state?: string | null;
  stale?: boolean | null;
}): { state: string; label: string; style: string } {
  const resolved = input.stale ? 'stale_extraction' : input.state || 'ai_unavailable';
  const label =
    UNDERSTANDING_STATE_LABELS[resolved] || 'AI Suggested — Requires Human Review';
  const style =
    UNDERSTANDING_STATE_STYLES[resolved] || UNDERSTANDING_STATE_STYLES.ai_unavailable;
  return { state: resolved, label, style };
}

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
  skill_counts: 'Required skilled people count for selected skills',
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

export const VERIFICATION_STATE_LABELS: Record<SubmissionVerificationState, string> = {
  unverified: 'Unverified',
  in_progress: 'In Verification',
  clarification_requested: 'Clarification Needed',
  verified: 'Verified',
  rejected: 'Rejected',
};

export const VERIFICATION_STATE_STYLES: Record<SubmissionVerificationState, string> = {
  unverified: 'bg-slate-100 text-slate-700 border-slate-300',
  in_progress: 'bg-indigo-50 text-indigo-800 border-indigo-200',
  clarification_requested: 'bg-amber-50 text-amber-900 border-amber-200',
  verified: 'bg-emerald-50 text-emerald-800 border-emerald-200',
  rejected: 'bg-rose-50 text-rose-800 border-rose-200',
};

export const DUPLICATE_REVIEW_LABELS: Record<DuplicateReviewState, string> = {
  pending_review: 'Duplicate Check Pending',
  cleared: 'Confirmed Unique',
  merged: 'Merged / Linked',
  kept_separate: 'Kept Separate',
};

export const DUPLICATE_REVIEW_STYLES: Record<DuplicateReviewState, string> = {
  pending_review: 'bg-amber-50 text-amber-900 border-amber-200',
  cleared: 'bg-emerald-50 text-emerald-800 border-emerald-200',
  merged: 'bg-teal-50 text-teal-800 border-teal-200',
  kept_separate: 'bg-slate-100 text-slate-700 border-slate-300',
};

export const CLINICAL_REVIEW_LABELS: Record<ClinicalReviewStatus, string> = {
  not_required: 'Standard Medical Triage',
  requested: 'Clinical Review Requested',
  in_review: 'In Clinical Review',
  completed: 'Clinical Review Completed',
};

export const CLINICAL_REVIEW_STYLES: Record<ClinicalReviewStatus, string> = {
  not_required: 'bg-slate-100 text-slate-700 border-slate-300',
  requested: 'bg-rose-50 text-rose-800 border-rose-200',
  in_review: 'bg-amber-50 text-amber-900 border-amber-200',
  completed: 'bg-emerald-50 text-emerald-800 border-emerald-200',
};

export const WORKFLOW_STAGE_ORDER: {
  key: WorkflowStage;
  step: number;
  label: string;
}[] = [
  { key: 'incoming_triage', step: 1, label: 'Incoming & Triage' },
  { key: 'duplicate_review', step: 2, label: 'Duplicate Review' },
  { key: 'verification', step: 3, label: 'Verification' },
  { key: 'work_order', step: 4, label: 'Work Order' },
];

export const TRIAGE_PRIORITY_STYLES: Record<string, string> = {
  Immediate: 'bg-rose-100 text-rose-900 border-rose-300',
  'High Priority': 'bg-orange-100 text-orange-900 border-orange-300',
  Standard: 'bg-sky-50 text-sky-800 border-sky-200',
  Routine: 'bg-slate-100 text-slate-700 border-slate-300',
};

export const CONTACT_ROLE_LABELS: Record<ContactTargetRole, string> = {
  beneficiary_representative: 'Beneficiary / Household Rep',
  reporter_volunteer: 'Field Reporter / Volunteer',
  local_clinic_hospital: 'Local Clinic / Hospital',
  community_leader: 'Community Coordinator',
  other: 'Other Contact',
};

export const CONTACT_CHANNEL_LABELS: Record<ContactChannel, string> = {
  phone_call: 'Phone Call',
  in_person: 'In-Person Visit',
  whatsapp_or_sms: 'SMS / Messaging',
  email: 'Email',
  other: 'Other',
};

export const CONTACT_OUTCOME_LABELS: Record<ContactOutcome, string> = {
  verified: 'Verified',
  unanswered: 'Unanswered',
  callback_scheduled: 'Callback Scheduled',
  discrepancy_found: 'Discrepancy Found',
  unreachable: 'Unreachable',
};

const SAFE_IMAGE_MIME_TYPES = new Set([
  'image/png',
  'image/jpeg',
  'image/jpg',
  'image/webp',
  'image/gif',
]);

export function isSafeImagePreview(mimeType?: string | null): boolean {
  if (!mimeType) return false;
  return SAFE_IMAGE_MIME_TYPES.has(mimeType.toLowerCase().split(';')[0].trim());
}

export function isSafePdfPreview(mimeType?: string | null): boolean {
  if (!mimeType) return false;
  return mimeType.toLowerCase().split(';')[0].trim() === 'application/pdf';
}

export const URGENCY_RANK: Record<NeedUrgency, number> = {
  critical: 4,
  high: 3,
  medium: 2,
  low: 1,
};

export interface GroupDomainTab {
  value: string;
  label: string;
}

export const BASE_GROUP_DOMAIN_TABS: GroupDomainTab[] = [
  { value: '', label: 'All Groups' },
  { value: 'food_and_nutrition', label: 'Food' },
  { value: 'healthcare', label: 'Medical' },
];

/**
 * Build extensible category tabs starting with All Groups, Food, and Medical,
 * automatically appending any additional domains present in active groups or catalog.
 */
export function buildGroupDomainTabs(
  presentCategories: NeedCategory[] = [],
  catalogCategories: { category: NeedCategory; label: string }[] = []
): GroupDomainTab[] {
  const tabs: GroupDomainTab[] = [...BASE_GROUP_DOMAIN_TABS];
  const seen = new Set(tabs.map((t) => t.value));
  const labelByCat = new Map(catalogCategories.map((c) => [c.category, c.label]));

  for (const cat of presentCategories) {
    if (!cat || seen.has(cat)) continue;
    seen.add(cat);
    tabs.push({
      value: cat,
      label: labelByCat.get(cat) || CATEGORY_LABELS[cat] || cat.replace(/_/g, ' '),
    });
  }
  return tabs;
}
