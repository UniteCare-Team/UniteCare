/**
 * Activity Feed Formatting & Grouping Utilities
 *
 * Translates raw backend audit/activity event keys into human-readable titles,
 * assigns restrained semantic tones and Ionicons icons, groups events by local
 * calendar day (Today / Yesterday / Date), and formats concise local times
 * without seconds.
 */

export type ActivityCategory = 'all' | 'membership' | 'reports';

export type ActivityTone = 'success' | 'info' | 'warning' | 'danger' | 'neutral';

export interface RawActivityEventInput {
  id: string;
  sourceCategory: 'membership' | 'reports' | 'other';
  rawAction?: string | null;
  title?: string | null;
  description?: string | null;
  actorName?: string | null;
  reason?: string | null;
  toStatus?: string | null;
  organizationName?: string | null;
  timestamp: string;
}

export interface FormattedActivityItem {
  id: string;
  category: 'membership' | 'reports' | 'other';
  title: string;
  subtitle: string | null;
  detail: string | null;
  tone: ActivityTone;
  iconName:
    | 'checkmark-circle-outline'
    | 'mail-outline'
    | 'document-text-outline'
    | 'help-circle-outline'
    | 'close-circle-outline'
    | 'person-outline'
    | 'shield-checkmark-outline'
    | 'time-outline';
  timeLabel: string;
  timestampMs: number;
  dateGroupKey: string;
  dateGroupLabel: string;
}

export interface ActivityDateGroup {
  key: string;
  label: string;
  items: FormattedActivityItem[];
}

const KNOWN_EVENT_LABELS: Record<
  string,
  {
    title: string;
    tone: ActivityTone;
    icon: FormattedActivityItem['iconName'];
    category: 'membership' | 'reports' | 'other';
  }
> = {
  'organization.membership_request.approved': {
    title: 'Membership Request Approved',
    tone: 'success',
    icon: 'checkmark-circle-outline',
    category: 'membership',
  },
  'organization.membership_request.submitted': {
    title: 'Membership Request Submitted',
    tone: 'info',
    icon: 'mail-outline',
    category: 'membership',
  },
  'organization.membership_request.rejected': {
    title: 'Membership Request Declined',
    tone: 'danger',
    icon: 'close-circle-outline',
    category: 'membership',
  },
  'organization.membership_request.revoked': {
    title: 'Membership Request Withdrawn',
    tone: 'neutral',
    icon: 'close-circle-outline',
    category: 'membership',
  },
  'organization.invitation.received': {
    title: 'Invitation Received',
    tone: 'info',
    icon: 'mail-outline',
    category: 'membership',
  },
  'organization.invitation.accepted': {
    title: 'Invitation Accepted',
    tone: 'success',
    icon: 'checkmark-circle-outline',
    category: 'membership',
  },
  'organization.member.resigned': {
    title: 'Left NGO Membership',
    tone: 'neutral',
    icon: 'person-outline',
    category: 'membership',
  },
  'submission.submitted': {
    title: 'Field Report Submitted',
    tone: 'info',
    icon: 'document-text-outline',
    category: 'reports',
  },
  'submission.created': {
    title: 'Field Report Submitted',
    tone: 'info',
    icon: 'document-text-outline',
    category: 'reports',
  },
  'submission.under_review': {
    title: 'Report Under Review',
    tone: 'info',
    icon: 'time-outline',
    category: 'reports',
  },
  'submission.review_started': {
    title: 'Report Review Started',
    tone: 'info',
    icon: 'time-outline',
    category: 'reports',
  },
  'submission.clarification_requested': {
    title: 'Clarification Requested',
    tone: 'warning',
    icon: 'help-circle-outline',
    category: 'reports',
  },
  'submission.clarification_responded': {
    title: 'Clarification Sent',
    tone: 'info',
    icon: 'document-text-outline',
    category: 'reports',
  },
  'submission.processed': {
    title: 'Field Report Processed',
    tone: 'success',
    icon: 'checkmark-circle-outline',
    category: 'reports',
  },
  'submission.approved': {
    title: 'Field Report Approved',
    tone: 'success',
    icon: 'checkmark-circle-outline',
    category: 'reports',
  },
  'submission.rejected': {
    title: 'Field Report Not Accepted',
    tone: 'danger',
    icon: 'close-circle-outline',
    category: 'reports',
  },
  'submission.duplicate_linked': {
    title: 'Linked to Existing Report',
    tone: 'neutral',
    icon: 'document-text-outline',
    category: 'reports',
  },
  'need.verified': {
    title: 'Need Verified',
    tone: 'success',
    icon: 'shield-checkmark-outline',
    category: 'reports',
  },
  'need.accepted_exclusive': {
    title: 'Need Accepted for Delivery',
    tone: 'success',
    icon: 'checkmark-circle-outline',
    category: 'reports',
  },
  'profile.updated': {
    title: 'Profile Updated',
    tone: 'neutral',
    icon: 'person-outline',
    category: 'other',
  },
};

const RAW_RECORDED_EVENT_PATTERN = /recorded\s+event\s+['"]?([a-z0-9_.]+)['"]?/i;

function titleCaseWords(raw: string): string {
  return raw
    .replace(/[._-]+/g, ' ')
    .replace(/\s+/g, ' ')
    .trim()
    .replace(/\b\w/g, (ch) => ch.toUpperCase());
}

/**
 * Resolve a raw event key or technical phrase into clean user-facing copy.
 */
export function humanizeActivityEvent(input: RawActivityEventInput): {
  title: string;
  subtitle: string | null;
  tone: ActivityTone;
  iconName: FormattedActivityItem['iconName'];
  category: 'membership' | 'reports' | 'other';
} {
  let eventKey = (input.rawAction || '').trim().toLowerCase();

  // Catch backend strings like "Recorded event 'organization.membership_request.approved'"
  const descMatch = (input.description || '').match(RAW_RECORDED_EVENT_PATTERN);
  const titleMatch = (input.title || '').match(RAW_RECORDED_EVENT_PATTERN);
  if (!eventKey && descMatch?.[1]) {
    eventKey = descMatch[1].toLowerCase();
  } else if (!eventKey && titleMatch?.[1]) {
    eventKey = titleMatch[1].toLowerCase();
  }

  const mapped = KNOWN_EVENT_LABELS[eventKey];
  if (mapped) {
    const subtitleParts: string[] = [];
    if (input.title && !RAW_RECORDED_EVENT_PATTERN.test(input.title)) {
      subtitleParts.push(input.title.trim());
    }
    if (input.organizationName && !subtitleParts.includes(input.organizationName)) {
      subtitleParts.push(input.organizationName);
    }
    if (input.actorName && input.actorName.trim()) {
      subtitleParts.push(`By ${input.actorName.trim()}`);
    }
    return {
      title: mapped.title,
      subtitle: subtitleParts.length > 0 ? subtitleParts.join(' · ') : null,
      tone: mapped.tone,
      iconName: mapped.icon,
      category: mapped.category,
    };
  }

  // Fallback: translate dotted key or status cleanly without exposing raw event keys
  let fallbackTitle = input.title?.trim() || '';
  if (!fallbackTitle || RAW_RECORDED_EVENT_PATTERN.test(fallbackTitle) || /^[a-z0-9_]+\.[a-z0-9_.]+$/.test(fallbackTitle)) {
    fallbackTitle = eventKey ? titleCaseWords(eventKey.replace(/^organization\./, '')) : 'Activity Update';
  }

  let fallbackDesc = input.description?.trim() || null;
  if (fallbackDesc && RAW_RECORDED_EVENT_PATTERN.test(fallbackDesc)) {
    fallbackDesc = input.organizationName
      ? `Updated for ${input.organizationName}`
      : null;
  }

  const lower = `${eventKey} ${input.toStatus || ''} ${fallbackTitle}`.toLowerCase();
  let tone: ActivityTone = 'neutral';
  let iconName: FormattedActivityItem['iconName'] = 'time-outline';
  if (lower.includes('approv') || lower.includes('verif') || lower.includes('process') || lower.includes('accept')) {
    tone = 'success';
    iconName = 'checkmark-circle-outline';
  } else if (lower.includes('clarif') || lower.includes('pending')) {
    tone = 'warning';
    iconName = 'help-circle-outline';
  } else if (lower.includes('reject') || lower.includes('declin') || lower.includes('revok')) {
    tone = 'danger';
    iconName = 'close-circle-outline';
  } else if (lower.includes('submit') || lower.includes('invit')) {
    tone = 'info';
    iconName = 'document-text-outline';
  }

  const inferredCategory: 'membership' | 'reports' | 'other' =
    eventKey.includes('membership') || eventKey.includes('invitation') || eventKey.includes('member')
      ? 'membership'
      : eventKey.includes('submission') || eventKey.includes('need') || input.sourceCategory === 'reports'
        ? 'reports'
        : input.sourceCategory;

  const subtitleParts: string[] = [];
  if (fallbackDesc) subtitleParts.push(fallbackDesc);
  if (input.organizationName && (!fallbackDesc || !fallbackDesc.includes(input.organizationName))) {
    subtitleParts.push(input.organizationName);
  }
  if (input.actorName?.trim()) {
    subtitleParts.push(`By ${input.actorName.trim()}`);
  }

  return {
    title: fallbackTitle,
    subtitle: subtitleParts.length > 0 ? subtitleParts.join(' · ') : null,
    tone,
    iconName,
    category: inferredCategory,
  };
}

function localDayKey(date: Date): string {
  const y = date.getFullYear();
  const m = String(date.getMonth() + 1).padStart(2, '0');
  const d = String(date.getDate()).padStart(2, '0');
  return `${y}-${m}-${d}`;
}

export function formatLocalTimeWithoutSeconds(date: Date, locale?: string): string {
  if (Number.isNaN(date.getTime())) return '';
  return date.toLocaleTimeString(locale || undefined, {
    hour: 'numeric',
    minute: '2-digit',
  });
}

export function getDateGroupLabel(
  target: Date,
  now: Date = new Date(),
  locale?: string
): { key: string; label: string } {
  if (Number.isNaN(target.getTime())) {
    return { key: 'unknown', label: 'Earlier' };
  }
  const todayKey = localDayKey(now);
  const yesterday = new Date(now);
  yesterday.setDate(now.getDate() - 1);
  const yesterdayKey = localDayKey(yesterday);
  const targetKey = localDayKey(target);

  if (targetKey === todayKey) return { key: targetKey, label: 'Today' };
  if (targetKey === yesterdayKey) return { key: targetKey, label: 'Yesterday' };

  return {
    key: targetKey,
    label: target.toLocaleDateString(locale || undefined, {
      month: 'short',
      day: 'numeric',
      year: target.getFullYear() === now.getFullYear() ? undefined : 'numeric',
    }),
  };
}

export function formatAndGroupActivityEvents(
  events: RawActivityEventInput[],
  options: {
    filter?: ActivityCategory;
    now?: Date;
    locale?: string;
  } = {}
): ActivityDateGroup[] {
  const { filter = 'all', now = new Date(), locale } = options;

  const formatted: FormattedActivityItem[] = events
    .map((ev) => {
      const parsed = new Date(ev.timestamp);
      const ts = Number.isNaN(parsed.getTime()) ? 0 : parsed.getTime();
      const humanized = humanizeActivityEvent(ev);
      const group = getDateGroupLabel(parsed, now, locale);
      return {
        id: ev.id,
        category: humanized.category,
        title: humanized.title,
        subtitle: humanized.subtitle,
        detail: ev.reason?.trim() || null,
        tone: humanized.tone,
        iconName: humanized.iconName,
        timeLabel: formatLocalTimeWithoutSeconds(parsed, locale),
        timestampMs: ts,
        dateGroupKey: group.key,
        dateGroupLabel: group.label,
      };
    })
    .filter((item) => {
      if (filter === 'all') return true;
      return item.category === filter;
    })
    .sort((a, b) => b.timestampMs - a.timestampMs);

  const groupMap = new Map<string, ActivityDateGroup>();
  for (const item of formatted) {
    const existing = groupMap.get(item.dateGroupKey);
    if (existing) {
      existing.items.push(item);
    } else {
      groupMap.set(item.dateGroupKey, {
        key: item.dateGroupKey,
        label: item.dateGroupLabel,
        items: [item],
      });
    }
  }
  return Array.from(groupMap.values());
}
