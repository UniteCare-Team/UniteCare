import type {
  CollaborationStatus,
  NeedCategory,
  NeedStatus,
  NeedUrgency,
} from '@unitecare/api-client';

export const NEED_CATEGORY_OPTIONS: Array<{ value: NeedCategory; label: string }> = [
  { value: 'disaster_relief', label: 'Disaster Relief' },
  { value: 'healthcare', label: 'Healthcare' },
  { value: 'food_and_nutrition', label: 'Food & Nutrition' },
  { value: 'housing_and_shelter', label: 'Housing & Shelter' },
  { value: 'education', label: 'Education' },
  { value: 'child_welfare', label: 'Child Welfare' },
  { value: 'community_development', label: 'Community Development' },
  { value: 'environment', label: 'Environment' },
  { value: 'other', label: 'Other' },
];

export const NEED_URGENCY_OPTIONS: Array<{ value: NeedUrgency; label: string }> = [
  { value: 'critical', label: 'Critical' },
  { value: 'high', label: 'High' },
  { value: 'medium', label: 'Medium' },
  { value: 'low', label: 'Low' },
];

export const POOL_STATUS_OPTIONS: Array<{ value: NeedStatus; label: string }> = [
  { value: 'open', label: 'Open' },
  { value: 'partially_committed', label: 'Partially Committed' },
  { value: 'in_progress', label: 'In Progress' },
];

export function formatCategoryLabel(category: string): string {
  const found = NEED_CATEGORY_OPTIONS.find((item) => item.value === category);
  if (found) return found.label;
  return category.replace(/_/g, ' ').replace(/\b\w/g, (ch) => ch.toUpperCase());
}

export function formatNeedStatusLabel(status: NeedStatus | string): string {
  switch (status) {
    case 'open':
      return 'Open';
    case 'partially_committed':
      return 'Partially Committed';
    case 'in_progress':
      return 'In Progress';
    case 'fulfilled':
      return 'Fulfilled';
    case 'closed':
      return 'Closed';
    case 'cancelled':
      return 'Cancelled';
    default:
      return String(status).replace(/_/g, ' ');
  }
}

export function getNeedStatusStyle(status: NeedStatus | string): string {
  switch (status) {
    case 'open':
      return 'bg-emerald-50 text-emerald-800 border-emerald-200';
    case 'partially_committed':
      return 'bg-teal-50 text-teal-800 border-teal-200';
    case 'in_progress':
      return 'bg-sky-50 text-sky-800 border-sky-200';
    case 'fulfilled':
      return 'bg-indigo-50 text-indigo-800 border-indigo-200';
    case 'cancelled':
      return 'bg-rose-50 text-rose-800 border-rose-200';
    default:
      return 'bg-slate-100 text-slate-700 border-slate-200';
  }
}

export function formatUrgencyLabel(urgency: NeedUrgency | string): string {
  switch (urgency) {
    case 'critical':
      return 'Critical';
    case 'high':
      return 'High';
    case 'medium':
      return 'Medium';
    case 'low':
      return 'Low';
    default:
      return String(urgency);
  }
}

export function getUrgencyStyle(urgency: NeedUrgency | string): string {
  switch (urgency) {
    case 'critical':
      return 'bg-rose-100 text-rose-800 border-rose-300';
    case 'high':
      return 'bg-amber-100 text-amber-900 border-amber-300';
    case 'medium':
      return 'bg-sky-50 text-sky-800 border-sky-200';
    default:
      return 'bg-slate-100 text-slate-700 border-slate-200';
  }
}

export function formatCollaborationStatusLabel(
  status: CollaborationStatus | string
): string {
  switch (status) {
    case 'requested':
      return 'Requested (Pending Approval)';
    case 'accepted':
      return 'Accepted';
    case 'in_progress':
      return 'In Progress';
    case 'completed':
      return 'Completed';
    case 'declined':
      return 'Declined';
    case 'withdrawn':
      return 'Withdrawn';
    case 'cancelled':
      return 'Cancelled';
    default:
      return String(status).replace(/_/g, ' ');
  }
}

export function getCollaborationStatusStyle(
  status: CollaborationStatus | string
): string {
  switch (status) {
    case 'requested':
      return 'bg-amber-50 text-amber-900 border-amber-200';
    case 'accepted':
      return 'bg-teal-50 text-teal-800 border-teal-200';
    case 'in_progress':
      return 'bg-sky-50 text-sky-800 border-sky-200';
    case 'completed':
      return 'bg-emerald-50 text-emerald-800 border-emerald-200';
    case 'declined':
    case 'cancelled':
      return 'bg-rose-50 text-rose-800 border-rose-200';
    default:
      return 'bg-slate-100 text-slate-600 border-slate-200';
  }
}

export function formatNeedLocation(need: {
  locality?: string | null;
  city: string;
  district?: string | null;
  state_province: string;
}): string {
  const parts = [need.locality, need.city, need.district, need.state_province]
    .map((part) => (part || '').trim())
    .filter(Boolean);
  const deduped: string[] = [];
  for (const part of parts) {
    if (!deduped.some((existing) => existing.toLowerCase() === part.toLowerCase())) {
      deduped.push(part);
    }
  }
  return deduped.join(', ');
}

export function formatNeedDate(iso?: string | null): string {
  if (!iso) return '—';
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  return d.toLocaleDateString('en-IN', {
    day: 'numeric',
    month: 'short',
    year: 'numeric',
  });
}
