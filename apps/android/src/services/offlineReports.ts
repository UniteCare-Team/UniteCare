/**
 * Offline Field Report Drafts & Anti-Duplicate Submission Engine
 *
 * Guarantees:
 * - Persists drafts locally scoped strictly to the authenticated canonical userId.
 * - Explicit sync states: 'draft' | 'pending_sync' | 'submitted' | 'failed_retry'.
 * - Never marks a report 'submitted' until the backend confirms HTTP 201 and all
 *   queued private attachments have been confirmed by backend storage.
 * - Requires explicit human confirmation before transmitting any draft or attachment.
 * - Prevents duplicate submissions on retries using a single-flight lock, checkpointed
 *   backendRecordId, per-attachment upload tracking, and timeout uncertainty guards.
 * - Preserves 100% of user-entered fields and local attachment references on failure.
 */

import {
  ApiClient,
  NetworkError,
  TimeoutError,
  UnauthorizedError,
  type AttachmentKind,
  type FieldSubmissionCreateInput,
  type FieldSubmissionDetail,
  type NeedCategory,
  type NeedCreateInput,
  type NeedDetailResponse,
  type NeedDistributionMode,
  type NeedResourceRequirement,
  type NeedUrgency,
} from '@unitecare/api-client';

import type { KeyValueStorage } from '../storage/keyValueStorage';
import {
  ExpoAttachmentFileReader,
  validateAttachmentCandidate,
  type AttachmentFileReader,
} from './attachments';

export type ReportTrack = 'volunteer_field_submission' | 'independent_need_report';

export type LocalSyncState = 'draft' | 'pending_sync' | 'submitted' | 'failed_retry';

export type AttachmentUploadStatus = 'pending' | 'uploaded' | 'failed';

export interface LocalReportAttachment {
  localId: string;
  uri: string;
  fileName: string;
  mimeType: string;
  fileSizeBytes: number;
  attachmentKind: AttachmentKind;
  caption?: string;
  /** Optional user-typed locality note (never continuous background GPS) */
  geoLocationLabel?: string;
  uploadStatus: AttachmentUploadStatus;
  uploadedAttachmentId?: string;
  lastError?: string;
}

export interface LocalFieldReportRecord {
  localId: string;
  clientSubmissionKey: string;
  userId: string;
  track: ReportTrack;
  syncState: LocalSyncState;

  // Core shared report fields
  title: string;
  description: string;
  category: NeedCategory;
  additionalCategories?: NeedCategory[];
  urgency: NeedUrgency;
  locality: string;
  pinCode?: string;
  wardOrGp?: string;
  landmark?: string;
  city: string;
  district: string;
  stateProvince: string;
  countryCode: string;
  geoLatitude?: number | null;
  geoLongitude?: number | null;
  geoAccuracyMeters?: number | null;
  geoCapturedAt?: string | null;
  observedAt?: string | null;

  // Volunteer NGO-private field report fields
  branchId?: string | null;
  branchName?: string | null;
  addressLine?: string;
  affectedPeopleCount?: number | null;
  affectedFamiliesCount?: number | null;
  beneficiaryFamilyInfo?: string;
  beneficiaryContactName?: string;
  beneficiaryContactPhone?: string;
  beneficiaryContactEmail?: string;
  sourceOfInformation?: string;
  additionalNotes?: string;
  additionalFeedback?: string;
  intakeProvenance?: Record<string, unknown> | null;
  isFollowUp?: boolean;
  linkedNeedId?: string | null;
  attachments: LocalReportAttachment[];

  // Independent community need fields
  requiredResources: NeedResourceRequirement[];
  discloseSource: boolean;
  timeframeLabel?: string;
  distributionMode?: NeedDistributionMode;
  targetOrganizationId?: string | null;
  targetOrganizationName?: string | null;

  // Sync, deduplication & backend confirmation state
  backendRecordId?: string;
  backendOrganizationName?: string;
  submittedAt?: string;
  lastAttemptAt?: string;
  lastError?: string | null;
  /** True when a POST timed out after leaving the device and delivery status is unknown */
  deliveryUncertain?: boolean;
  attemptCount: number;

  // Cached authoritative backend details
  latestBackendSubmission?: FieldSubmissionDetail | null;
  latestBackendNeed?: NeedDetailResponse | null;
  liveRefreshUnavailableReason?: string | null;

  createdAt: string;
  updatedAt: string;
}

export interface SaveReportDraftInput {
  localId?: string;
  track: ReportTrack;
  title: string;
  description: string;
  category: NeedCategory;
  additionalCategories?: NeedCategory[];
  urgency: NeedUrgency;
  locality?: string;
  pinCode?: string;
  wardOrGp?: string;
  landmark?: string;
  city: string;
  district?: string;
  stateProvince: string;
  countryCode?: string;
  geoLatitude?: number | null;
  geoLongitude?: number | null;
  geoAccuracyMeters?: number | null;
  geoCapturedAt?: string | null;
  observedAt?: string | null;
  branchId?: string | null;
  branchName?: string | null;
  addressLine?: string;
  affectedPeopleCount?: number | null;
  affectedFamiliesCount?: number | null;
  beneficiaryFamilyInfo?: string;
  beneficiaryContactName?: string;
  beneficiaryContactPhone?: string;
  beneficiaryContactEmail?: string;
  sourceOfInformation?: string;
  additionalNotes?: string;
  additionalFeedback?: string;
  intakeProvenance?: Record<string, unknown> | null;
  isFollowUp?: boolean;
  linkedNeedId?: string | null;
  attachments?: LocalReportAttachment[];
  requiredResources?: NeedResourceRequirement[];
  discloseSource?: boolean;
  timeframeLabel?: string;
  distributionMode?: NeedDistributionMode;
  targetOrganizationId?: string | null;
  targetOrganizationName?: string | null;
}

export interface SubmitReportOptions {
  /** Must be explicitly true after user confirms in the UI confirmation dialog */
  humanConfirmed: boolean;
  /** Required only when retrying after an uncertain timeout where server state is unknown */
  acknowledgePossibleDuplicate?: boolean;
}

export interface ValidationIssue {
  field: string;
  message: string;
}

export interface PiiWarning {
  detected: boolean;
  reasons: string[];
}

export const NEED_CATEGORY_OPTIONS: Array<{ value: NeedCategory; label: string }> = [
  { value: 'food_and_nutrition', label: 'Food & Nutrition' },
  { value: 'healthcare', label: 'Healthcare & Medical' },
  { value: 'housing_and_shelter', label: 'Housing & Shelter' },
  { value: 'disaster_relief', label: 'Disaster Relief' },
  { value: 'education', label: 'Education' },
  { value: 'child_welfare', label: 'Child Welfare' },
  { value: 'community_development', label: 'Community Development' },
  { value: 'environment', label: 'Environment & Sanitation' },
  { value: 'other', label: 'Other' },
];

export const NEED_URGENCY_OPTIONS: Array<{ value: NeedUrgency; label: string }> = [
  { value: 'low', label: 'Low' },
  { value: 'medium', label: 'Medium' },
  { value: 'high', label: 'High' },
  { value: 'critical', label: 'Critical' },
];

function generateLocalUuid(): string {
  const cryptoObj = (globalThis as { crypto?: { randomUUID?: () => string } }).crypto;
  if (cryptoObj && typeof cryptoObj.randomUUID === 'function') {
    return cryptoObj.randomUUID();
  }
  const seg = () => Math.floor((1 + Math.random()) * 0x10000).toString(16).slice(1);
  return `${seg()}${seg()}-${seg()}-4${seg().slice(1)}-a${seg().slice(1)}-${seg()}${seg()}${seg()}`;
}

function storageKeyForUser(userId: string): string {
  return `unitecare.android.reports.v1.${userId}`;
}

/**
 * Lightweight client-side guardrail reminding field reporters not to include
 * beneficiary phone numbers, emails, or 12-digit national IDs in free-text fields.
 */
export function detectPotentialBeneficiaryPii(text: string): PiiWarning {
  const reasons: string[] = [];
  if (!text || !text.trim()) {
    return { detected: false, reasons };
  }
  if (/\b\d{4}[\s-]?\d{4}[\s-]?\d{4}\b/.test(text)) {
    reasons.push('Possible 12-digit ID number detected (remove beneficiary ID numbers).');
  }
  if (/(?:\+?\d{1,3}[\s-]?)?\b[6-9]\d{9}\b/.test(text)) {
    reasons.push('Possible phone number detected (avoid personal beneficiary contact numbers).');
  }
  if (/\b[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}\b/i.test(text)) {
    reasons.push('Email address detected in description (keep beneficiary details anonymized).');
  }
  return { detected: reasons.length > 0, reasons };
}

export function validateDraftForSubmission(
  record: Pick<
    LocalFieldReportRecord,
    | 'track'
    | 'title'
    | 'description'
    | 'city'
    | 'stateProvince'
    | 'countryCode'
    | 'attachments'
  > & {
    affectedPeopleCount?: number | null;
    affectedFamiliesCount?: number | null;
    distributionMode?: NeedDistributionMode;
    targetOrganizationId?: string | null;
    geoLatitude?: number | null;
    geoLongitude?: number | null;
  }
): ValidationIssue[] {
  const issues: ValidationIssue[] = [];
  const minTitleLen = record.track === 'independent_need_report' ? 4 : 3;

  if (record.title.trim().length < minTitleLen) {
    issues.push({
      field: 'title',
      message: `Title must be at least ${minTitleLen} characters.`,
    });
  }
  if (record.description.trim().length < 10) {
    issues.push({
      field: 'description',
      message: 'Description must be at least 10 characters with clear field details.',
    });
  }
  if (record.city.trim().length < 2) {
    issues.push({
      field: 'city',
      message: 'City / Town is required (at least 2 characters).',
    });
  }
  if (record.stateProvince.trim().length < 2) {
    issues.push({
      field: 'stateProvince',
      message: 'State / Province is required (at least 2 characters).',
    });
  }
  if ((record.countryCode || 'IN').trim().length !== 2) {
    issues.push({
      field: 'countryCode',
      message: 'Country code must be a 2-letter ISO code (e.g. IN).',
    });
  }
  if (
    record.affectedPeopleCount !== null &&
    record.affectedPeopleCount !== undefined &&
    (!Number.isInteger(record.affectedPeopleCount) || record.affectedPeopleCount < 0)
  ) {
    issues.push({
      field: 'affectedPeopleCount',
      message: 'Affected people must be a non-negative whole number or left blank.',
    });
  }
  if (
    record.affectedFamiliesCount !== null &&
    record.affectedFamiliesCount !== undefined &&
    (!Number.isInteger(record.affectedFamiliesCount) || record.affectedFamiliesCount < 0)
  ) {
    issues.push({
      field: 'affectedFamiliesCount',
      message: 'Affected families (optional) must be a non-negative whole number or left blank.',
    });
  }
  if (
    record.track === 'independent_need_report' &&
    record.distributionMode === 'specific_ngo' &&
    !record.targetOrganizationId
  ) {
    issues.push({
      field: 'targetOrganizationId',
      message:
        'Please select a verified NGO or switch distribution to All Eligible NGOs.',
    });
  }
  const hasLat = record.geoLatitude !== null && record.geoLatitude !== undefined;
  const hasLon = record.geoLongitude !== null && record.geoLongitude !== undefined;
  if (hasLat !== hasLon) {
    issues.push({
      field: 'gps',
      message: 'Both GPS latitude and longitude must be present together.',
    });
  } else if (hasLat && hasLon) {
    const lat = Number(record.geoLatitude);
    const lon = Number(record.geoLongitude);
    if (
      !Number.isFinite(lat) ||
      !Number.isFinite(lon) ||
      lat < -90 ||
      lat > 90 ||
      lon < -180 ||
      lon > 180 ||
      (Math.abs(lat) < 1e-6 && Math.abs(lon) < 1e-6)
    ) {
      issues.push({
        field: 'gps',
        message: 'Captured GPS coordinates are invalid. Retry GPS or clear the coordinate fix.',
      });
    }
  }

  for (const att of record.attachments ?? []) {
    const check = validateAttachmentCandidate({
      fileName: att.fileName,
      mimeType: att.mimeType,
      fileSizeBytes: att.fileSizeBytes,
    });
    if (!check.valid) {
      issues.push({
        field: 'attachments',
        message: `${att.fileName}: ${check.reason}`,
      });
    }
  }

  return issues;
}

export function buildVolunteerSubmissionPayload(
  record: LocalFieldReportRecord
): FieldSubmissionCreateInput {
  const categoryLabel =
    NEED_CATEGORY_OPTIONS.find((c) => c.value === record.category)?.label ?? record.category;

  const trimmedNotes = (record.additionalNotes ?? '').trim();
  const categoryPrefix = `[Need Category: ${categoryLabel}]`;
  const combinedNotes = trimmedNotes
    ? trimmedNotes.includes('[Need Category:')
      ? trimmedNotes
      : `${categoryPrefix}\n${trimmedNotes}`
    : categoryPrefix;

  return {
    title: record.title.trim(),
    description: record.description.trim(),
    branch_id: record.branchId ?? null,
    locality: record.locality.trim() || null,
    pin_code: (record.pinCode ?? '').trim() || null,
    ward_or_gp: (record.wardOrGp ?? '').trim() || null,
    landmark: (record.landmark ?? '').trim() || null,
    city: record.city.trim(),
    district: record.district.trim() || null,
    state_province: record.stateProvince.trim(),
    country_code: (record.countryCode || 'IN').trim().toUpperCase(),
    address_line: (record.addressLine ?? '').trim() || null,
    affected_people_count:
      typeof record.affectedPeopleCount === 'number' && record.affectedPeopleCount >= 0
        ? record.affectedPeopleCount
        : null,
    affected_families_count:
      typeof record.affectedFamiliesCount === 'number' && record.affectedFamiliesCount >= 0
        ? record.affectedFamiliesCount
        : null,
    beneficiary_family_info: (record.beneficiaryFamilyInfo ?? '').trim() || null,
    beneficiary_contact_name: (record.beneficiaryContactName ?? '').trim() || null,
    beneficiary_contact_phone: (record.beneficiaryContactPhone ?? '').trim() || null,
    beneficiary_contact_email: (record.beneficiaryContactEmail ?? '').trim() || null,
    urgency: record.urgency,
    category: record.category,
    additional_categories: (record.additionalCategories ?? []).filter(
      (cat) => cat !== record.category
    ),
    geo_latitude: record.geoLatitude ?? null,
    geo_longitude: record.geoLongitude ?? null,
    geo_accuracy_meters: record.geoAccuracyMeters ?? null,
    geo_captured_at: record.geoCapturedAt ?? null,
    observed_at: record.observedAt ?? null,
    source_of_information: (record.sourceOfInformation ?? '').trim() || null,
    additional_notes: combinedNotes,
    additional_feedback: (record.additionalFeedback ?? '').trim() || null,
    intake_provenance: record.intakeProvenance ?? null,
    is_follow_up: Boolean(record.isFollowUp),
    linked_need_id: record.linkedNeedId ?? null,
  };
}

export function buildIndependentNeedPayload(
  record: LocalFieldReportRecord
): NeedCreateInput {
  const cleanResources = (record.requiredResources ?? [])
    .filter((r) => r.name.trim() && Number(r.quantity) > 0 && r.unit.trim())
    .map((r) => ({
      name: r.name.trim(),
      quantity: Number(r.quantity),
      unit: r.unit.trim(),
    }));

  const resolvedDistMode: NeedDistributionMode =
    record.distributionMode === 'specific_ngo' && record.targetOrganizationId
      ? 'specific_ngo'
      : 'all_eligible_ngos';

  return {
    title: record.title.trim(),
    description: record.description.trim(),
    category: record.category,
    additional_categories: (record.additionalCategories ?? []).filter(
      (cat) => cat !== record.category
    ),
    urgency: record.urgency,
    locality: record.locality.trim() || null,
    pin_code: (record.pinCode ?? '').trim() || null,
    ward_or_gp: (record.wardOrGp ?? '').trim() || null,
    landmark: (record.landmark ?? '').trim() || null,
    city: record.city.trim(),
    district: record.district.trim() || null,
    state_province: record.stateProvince.trim(),
    country_code: (record.countryCode || 'IN').trim().toUpperCase(),
    affected_people_count:
      typeof record.affectedPeopleCount === 'number' && record.affectedPeopleCount >= 0
        ? record.affectedPeopleCount
        : null,
    affected_families_count:
      typeof record.affectedFamiliesCount === 'number' && record.affectedFamiliesCount >= 0
        ? record.affectedFamiliesCount
        : null,
    required_resources: cleanResources,
    disclose_source: Boolean(record.discloseSource),
    timeframe_label: (record.timeframeLabel ?? '').trim() || null,
    distribution_mode: resolvedDistMode,
    target_organization_id:
      resolvedDistMode === 'specific_ngo' ? record.targetOrganizationId ?? null : null,
    geo_latitude: record.geoLatitude ?? null,
    geo_longitude: record.geoLongitude ?? null,
    geo_accuracy_meters: record.geoAccuracyMeters ?? null,
    geo_captured_at: record.geoCapturedAt ?? null,
    observed_at: record.observedAt ?? null,
    ai_provenance: record.intakeProvenance ?? null,
  };
}

export const SUPPORTING_EVIDENCE_EXAMPLES: readonly string[] = [
  'Volunteer ID or authorization letter',
  'Survey consent forms',
  'Completed questionnaires or raw data logs',
  'Field diaries or timesheets',
  'Photographic evidence',
  'GPS / location proof, where appropriate',
  'Receipts or distribution proof, where appropriate',
  'Other supporting documents',
] as const;

export interface AiMergeableFormState {
  title: string;
  description: string;
  locality: string;
  pinCode: string;
  wardOrGp: string;
  landmark: string;
  addressLine: string;
  city: string;
  district: string;
  stateProvince: string;
  contactName: string;
  contactPhone: string;
  contactEmail: string;
  peopleCount: string;
  familiesCount: string;
  beneficiaryFamilyInfo: string;
  additionalFeedback: string;
  category: NeedCategory;
  urgency: NeedUrgency;
}

export interface AiMergeResult {
  nextState: AiMergeableFormState;
  prefilledFields: string[];
  skippedManualFields: string[];
}

/**
 * Merge AI-extracted field suggestions into the current form state.
 * By default (`allowOverwriteManual = false`), NEVER overwrites fields the volunteer
 * already entered manually, preserving full volunteer ownership of the report.
 */
export function mergeAiExtractedFields(
  current: AiMergeableFormState,
  suggested: Record<string, unknown>,
  allowOverwriteManual = false
): AiMergeResult {
  const next: AiMergeableFormState = { ...current };
  const prefilledFields: string[] = [];
  const skippedManualFields: string[] = [];

  const textMapping: Array<[keyof AiMergeableFormState, string]> = [
    ['title', 'title'],
    ['description', 'description'],
    ['locality', 'locality'],
    ['pinCode', 'pin_code'],
    ['wardOrGp', 'ward_or_gp'],
    ['landmark', 'landmark'],
    ['addressLine', 'address_line'],
    ['city', 'city'],
    ['district', 'district'],
    ['stateProvince', 'state_province'],
    ['contactName', 'beneficiary_contact_name'],
    ['contactPhone', 'beneficiary_contact_phone'],
    ['contactEmail', 'beneficiary_contact_email'],
    ['beneficiaryFamilyInfo', 'beneficiary_family_info'],
    ['additionalFeedback', 'additional_feedback'],
  ];

  for (const [stateKey, apiKey] of textMapping) {
    const rawVal = suggested[apiKey];
    if (typeof rawVal !== 'string' || !rawVal.trim()) continue;
    const existingVal = String(current[stateKey] ?? '').trim();
    if (!existingVal || allowOverwriteManual) {
      (next[stateKey] as string) = rawVal.trim();
      prefilledFields.push(apiKey);
    } else if (existingVal !== rawVal.trim()) {
      skippedManualFields.push(apiKey);
    }
  }

  const numberMapping: Array<['peopleCount' | 'familiesCount', string]> = [
    ['peopleCount', 'affected_people_count'],
    ['familiesCount', 'affected_families_count'],
  ];
  for (const [stateKey, apiKey] of numberMapping) {
    const rawVal = suggested[apiKey];
    if (typeof rawVal !== 'number' || !Number.isInteger(rawVal) || rawVal < 0) continue;
    const existingVal = current[stateKey].trim();
    if (!existingVal || allowOverwriteManual) {
      next[stateKey] = String(rawVal);
      prefilledFields.push(apiKey);
    } else if (existingVal !== String(rawVal)) {
      skippedManualFields.push(apiKey);
    }
  }

  if (typeof suggested.category === 'string' && suggested.category.trim()) {
    next.category = suggested.category as NeedCategory;
    prefilledFields.push('category');
  }
  if (typeof suggested.urgency === 'string' && suggested.urgency.trim()) {
    next.urgency = suggested.urgency as NeedUrgency;
    prefilledFields.push('urgency');
  }

  return { nextState: next, prefilledFields, skippedManualFields };
}

export class OfflineReportStore {
  private readonly storage: KeyValueStorage;
  private readonly fileReader: AttachmentFileReader;
  private readonly inFlightSubmissions = new Set<string>();

  constructor(storage: KeyValueStorage, fileReader?: AttachmentFileReader) {
    this.storage = storage;
    this.fileReader = fileReader ?? new ExpoAttachmentFileReader();
  }

  async listReports(userId: string, track?: ReportTrack): Promise<LocalFieldReportRecord[]> {
    const raw = await this.storage.getItem(storageKeyForUser(userId));
    if (!raw) return [];
    try {
      const parsed = JSON.parse(raw) as LocalFieldReportRecord[];
      if (!Array.isArray(parsed)) return [];
      const filtered = track ? parsed.filter((r) => r.track === track) : parsed;
      return filtered.sort(
        (a, b) => new Date(b.updatedAt).getTime() - new Date(a.updatedAt).getTime()
      );
    } catch {
      return [];
    }
  }

  private async writeAll(userId: string, records: LocalFieldReportRecord[]): Promise<void> {
    await this.storage.setItem(storageKeyForUser(userId), JSON.stringify(records));
  }

  async getReport(userId: string, localId: string): Promise<LocalFieldReportRecord | null> {
    const all = await this.listReports(userId);
    return all.find((r) => r.localId === localId) ?? null;
  }

  /**
   * Create or update a local draft. Never transmits over the network.
   * Submitted reports cannot be mutated locally into drafts.
   */
  async saveDraft(
    userId: string,
    input: SaveReportDraftInput
  ): Promise<LocalFieldReportRecord> {
    const all = await this.listReports(userId);
    const now = new Date().toISOString();
    const existingIdx = input.localId
      ? all.findIndex((r) => r.localId === input.localId)
      : -1;

    if (existingIdx >= 0) {
      const existing = all[existingIdx];
      if (existing.syncState === 'submitted') {
        throw new Error('Submitted reports cannot be edited as local drafts.');
      }
      const updated: LocalFieldReportRecord = {
        ...existing,
        title: input.title,
        description: input.description,
        category: input.category,
        additionalCategories: input.additionalCategories ?? existing.additionalCategories ?? [],
        urgency: input.urgency,
        locality: input.locality ?? '',
        pinCode: input.pinCode ?? '',
        wardOrGp: input.wardOrGp ?? '',
        landmark: input.landmark ?? '',
        city: input.city,
        district: input.district ?? '',
        stateProvince: input.stateProvince,
        countryCode: (input.countryCode || 'IN').toUpperCase(),
        geoLatitude:
          input.geoLatitude !== undefined ? input.geoLatitude : existing.geoLatitude ?? null,
        geoLongitude:
          input.geoLongitude !== undefined ? input.geoLongitude : existing.geoLongitude ?? null,
        geoAccuracyMeters:
          input.geoAccuracyMeters !== undefined
            ? input.geoAccuracyMeters
            : existing.geoAccuracyMeters ?? null,
        geoCapturedAt:
          input.geoCapturedAt !== undefined
            ? input.geoCapturedAt
            : existing.geoCapturedAt ?? null,
        observedAt:
          input.observedAt !== undefined ? input.observedAt : existing.observedAt ?? null,
        branchId: input.branchId !== undefined ? input.branchId : existing.branchId,
        branchName: input.branchName !== undefined ? input.branchName : existing.branchName,
        addressLine: input.addressLine ?? '',
        affectedPeopleCount: input.affectedPeopleCount ?? null,
        affectedFamiliesCount: input.affectedFamiliesCount ?? null,
        beneficiaryFamilyInfo: input.beneficiaryFamilyInfo ?? '',
        beneficiaryContactName: input.beneficiaryContactName ?? '',
        beneficiaryContactPhone: input.beneficiaryContactPhone ?? '',
        beneficiaryContactEmail: input.beneficiaryContactEmail ?? '',
        sourceOfInformation: input.sourceOfInformation ?? '',
        additionalNotes: input.additionalNotes ?? '',
        additionalFeedback: input.additionalFeedback ?? '',
        intakeProvenance:
          input.intakeProvenance !== undefined
            ? input.intakeProvenance
            : existing.intakeProvenance,
        isFollowUp: Boolean(input.isFollowUp),
        linkedNeedId: input.linkedNeedId ?? null,
        attachments: input.attachments ?? existing.attachments,
        requiredResources: input.requiredResources ?? existing.requiredResources,
        discloseSource:
          input.discloseSource !== undefined ? input.discloseSource : existing.discloseSource,
        timeframeLabel: input.timeframeLabel ?? '',
        distributionMode:
          input.distributionMode !== undefined
            ? input.distributionMode
            : existing.distributionMode ?? 'all_eligible_ngos',
        targetOrganizationId:
          input.targetOrganizationId !== undefined
            ? input.targetOrganizationId
            : existing.targetOrganizationId ?? null,
        targetOrganizationName:
          input.targetOrganizationName !== undefined
            ? input.targetOrganizationName
            : existing.targetOrganizationName ?? null,
        // Reset back to draft only if parent record has NOT already been persisted on backend
        syncState: existing.backendRecordId ? existing.syncState : 'draft',
        lastError: existing.backendRecordId ? existing.lastError : null,
        updatedAt: now,
      };
      all[existingIdx] = updated;
      await this.writeAll(userId, all);
      return updated;
    }

    const created: LocalFieldReportRecord = {
      localId: generateLocalUuid(),
      clientSubmissionKey: generateLocalUuid(),
      userId,
      track: input.track,
      syncState: 'draft',
      title: input.title,
      description: input.description,
      category: input.category,
      additionalCategories: input.additionalCategories ?? [],
      urgency: input.urgency,
      locality: input.locality ?? '',
      pinCode: input.pinCode ?? '',
      wardOrGp: input.wardOrGp ?? '',
      landmark: input.landmark ?? '',
      city: input.city,
      district: input.district ?? '',
      stateProvince: input.stateProvince,
      countryCode: (input.countryCode || 'IN').toUpperCase(),
      geoLatitude: input.geoLatitude ?? null,
      geoLongitude: input.geoLongitude ?? null,
      geoAccuracyMeters: input.geoAccuracyMeters ?? null,
      geoCapturedAt: input.geoCapturedAt ?? null,
      observedAt: input.observedAt ?? now,
      branchId: input.branchId ?? null,
      branchName: input.branchName ?? null,
      addressLine: input.addressLine ?? '',
      affectedPeopleCount: input.affectedPeopleCount ?? null,
      affectedFamiliesCount: input.affectedFamiliesCount ?? null,
      beneficiaryFamilyInfo: input.beneficiaryFamilyInfo ?? '',
      beneficiaryContactName: input.beneficiaryContactName ?? '',
      beneficiaryContactPhone: input.beneficiaryContactPhone ?? '',
      beneficiaryContactEmail: input.beneficiaryContactEmail ?? '',
      sourceOfInformation: input.sourceOfInformation ?? '',
      additionalNotes: input.additionalNotes ?? '',
      additionalFeedback: input.additionalFeedback ?? '',
      intakeProvenance: input.intakeProvenance ?? null,
      isFollowUp: Boolean(input.isFollowUp),
      linkedNeedId: input.linkedNeedId ?? null,
      attachments: input.attachments ?? [],
      requiredResources: input.requiredResources ?? [],
      discloseSource: Boolean(input.discloseSource ?? false),
      timeframeLabel: input.timeframeLabel ?? '',
      distributionMode: input.distributionMode ?? 'all_eligible_ngos',
      targetOrganizationId: input.targetOrganizationId ?? null,
      targetOrganizationName: input.targetOrganizationName ?? null,
      attemptCount: 0,
      lastError: null,
      deliveryUncertain: false,
      latestBackendSubmission: null,
      latestBackendNeed: null,
      liveRefreshUnavailableReason: null,
      createdAt: now,
      updatedAt: now,
    };

    all.unshift(created);
    await this.writeAll(userId, all);
    return created;
  }

  /**
   * Delete a local draft (only allowed for unsent local drafts).
   */
  async deleteDraft(userId: string, localId: string): Promise<void> {
    const all = await this.listReports(userId);
    const target = all.find((r) => r.localId === localId);
    if (!target) return;
    if (target.syncState === 'submitted' || target.backendRecordId) {
      throw new Error('Cannot delete a report that has already been confirmed by the backend.');
    }
    const remaining = all.filter((r) => r.localId !== localId);
    await this.writeAll(userId, remaining);
  }

  private async upsertRecord(
    userId: string,
    record: LocalFieldReportRecord
  ): Promise<LocalFieldReportRecord> {
    const all = await this.listReports(userId);
    const idx = all.findIndex((r) => r.localId === record.localId);
    const stamped: LocalFieldReportRecord = {
      ...record,
      updatedAt: new Date().toISOString(),
    };
    if (idx >= 0) {
      all[idx] = stamped;
    } else {
      all.unshift(stamped);
    }
    await this.writeAll(userId, all);
    return stamped;
  }

  /**
   * Explicitly submit a local draft (or retry a failed submission) after human confirmation.
   *
   * Anti-duplicate guarantees:
   * 1. Rejects immediately if humanConfirmed !== true.
   * 2. Rejects concurrent duplicate submit calls via inFlightSubmissions lock.
   * 3. Never re-POSTs a parent submission if backendRecordId is already checkpointed.
   * 4. Never re-uploads attachments that already have uploadStatus === 'uploaded'.
   * 5. Guards uncertain timeout retries behind explicit acknowledgePossibleDuplicate confirmation.
   */
  async submitReport(
    api: ApiClient,
    userId: string,
    localId: string,
    options: SubmitReportOptions
  ): Promise<LocalFieldReportRecord> {
    if (!options.humanConfirmed) {
      throw new Error('Explicit human confirmation is required before submitting any report.');
    }

    if (this.inFlightSubmissions.has(localId)) {
      throw new Error('Submission is already in progress for this report.');
    }

    const existing = await this.getReport(userId, localId);
    if (!existing) {
      throw new Error('Draft report was not found in local storage.');
    }

    if (existing.syncState === 'submitted') {
      return existing;
    }

    if (
      existing.deliveryUncertain &&
      !existing.backendRecordId &&
      !options.acknowledgePossibleDuplicate
    ) {
      throw new Error(
        'The previous submission timed out and delivery could not be verified. Confirm resend only if you have verified the report was not received.'
      );
    }

    const validationIssues = validateDraftForSubmission(existing);
    if (validationIssues.length > 0) {
      const msg = validationIssues.map((i) => i.message).join(' ');
      await this.upsertRecord(userId, {
        ...existing,
        syncState: 'failed_retry',
        lastError: msg,
      });
      throw new Error(msg);
    }

    this.inFlightSubmissions.add(localId);

    try {
      // Transition to pending_sync BEFORE any network call (never 'submitted' prematurely!)
      let working = await this.upsertRecord(userId, {
        ...existing,
        syncState: 'pending_sync',
        lastAttemptAt: new Date().toISOString(),
        attemptCount: existing.attemptCount + 1,
        lastError: null,
        deliveryUncertain: false,
      });

      if (working.track === 'volunteer_field_submission') {
        working = await this.executeVolunteerSubmission(api, userId, working);
      } else {
        working = await this.executeIndependentSubmission(api, userId, working);
      }

      return working;
    } finally {
      this.inFlightSubmissions.delete(localId);
    }
  }

  private async executeVolunteerSubmission(
    api: ApiClient,
    userId: string,
    working: LocalFieldReportRecord
  ): Promise<LocalFieldReportRecord> {
    // Phase 1: Create parent FieldSubmission only if not already confirmed by backend
    if (!working.backendRecordId) {
      try {
        const payload = buildVolunteerSubmissionPayload(working);
        const created = await api.needsOfficer.createSubmission(payload);
        working = await this.upsertRecord(userId, {
          ...working,
          backendRecordId: created.id,
          backendOrganizationName: created.organization_name,
          submittedAt: created.submitted_at,
          latestBackendSubmission: created,
          deliveryUncertain: false,
        });
      } catch (err) {
        if (err instanceof UnauthorizedError) {
          await this.upsertRecord(userId, {
            ...working,
            syncState: 'failed_retry',
            lastError: 'Session expired before submission completed. Sign in again and retry.',
          });
          throw err;
        }
        const isTimeout = err instanceof TimeoutError;
        const message =
          err instanceof NetworkError
            ? 'Network unavailable. Your draft is saved safely on this device — retry when connected.'
            : err instanceof Error
              ? err.message
              : 'Submission failed. Your draft has been preserved for retry.';
        await this.upsertRecord(userId, {
          ...working,
          syncState: 'failed_retry',
          deliveryUncertain: isTimeout,
          lastError: message,
        });
        throw err;
      }
    }

    // Phase 2: Sequentially upload any pending/failed private evidence attachments
    const submissionId = working.backendRecordId;
    const pendingAttachments = working.attachments.filter((a) => a.uploadStatus !== 'uploaded');
    if (pendingAttachments.length > 0 && submissionId) {
      const updatedAttachments = [...working.attachments];
      for (let i = 0; i < updatedAttachments.length; i += 1) {
        const att = updatedAttachments[i];
        if (att.uploadStatus === 'uploaded') continue;

        try {
          const base64Content = await this.fileReader.readBase64(att.uri);
          const uploaded = await api.needsOfficer.uploadAttachment(submissionId, {
            file_name: att.fileName,
            mime_type: att.mimeType,
            file_content_base64: base64Content,
            attachment_kind: att.attachmentKind,
            caption: att.caption?.trim() || null,
            geo_location_label: att.geoLocationLabel?.trim() || null,
          });
          updatedAttachments[i] = {
            ...att,
            uploadStatus: 'uploaded',
            uploadedAttachmentId: uploaded.id,
            lastError: undefined,
          };
          working = await this.upsertRecord(userId, {
            ...working,
            attachments: updatedAttachments,
          });
        } catch (err) {
          const errMsg =
            err instanceof Error ? err.message : 'Private attachment upload failed.';
          updatedAttachments[i] = {
            ...att,
            uploadStatus: 'failed',
            lastError: errMsg,
          };
          await this.upsertRecord(userId, {
            ...working,
            attachments: updatedAttachments,
            syncState: 'failed_retry',
            lastError: `Report text was received by your NGO (Ref ${submissionId.slice(0, 8)}), but attachment "${att.fileName}" failed to upload: ${errMsg}. Retry will upload only the pending attachment without duplicating the report.`,
          });
          throw err;
        }
      }

      // Refresh full backend detail so attachment metadata & audit log are up to date
      try {
        const refreshed = await api.needsOfficer.getSubmission(submissionId);
        working = { ...working, latestBackendSubmission: refreshed };
      } catch {
        // Non-fatal: report + attachments are already confirmed
      }
    }

    return this.upsertRecord(userId, {
      ...working,
      syncState: 'submitted',
      lastError: null,
      deliveryUncertain: false,
    });
  }

  private async executeIndependentSubmission(
    api: ApiClient,
    userId: string,
    working: LocalFieldReportRecord
  ): Promise<LocalFieldReportRecord> {
    if (!working.backendRecordId) {
      try {
        const payload = buildIndependentNeedPayload(working);
        const created = await api.needs.create(payload);
        working = await this.upsertRecord(userId, {
          ...working,
          backendRecordId: created.id,
          submittedAt: created.created_at,
          latestBackendNeed: created,
          deliveryUncertain: false,
        });
      } catch (err) {
        if (err instanceof UnauthorizedError) {
          await this.upsertRecord(userId, {
            ...working,
            syncState: 'failed_retry',
            lastError: 'Session expired before submission completed. Sign in again and retry.',
          });
          throw err;
        }
        const isTimeout = err instanceof TimeoutError;
        const message =
          err instanceof NetworkError
            ? 'Network unavailable. Your draft is saved safely on this device — retry when connected.'
            : err instanceof Error
              ? err.message
              : 'Submission failed. Your draft has been preserved for retry.';
        await this.upsertRecord(userId, {
          ...working,
          syncState: 'failed_retry',
          deliveryUncertain: isTimeout,
          lastError: message,
        });
        throw err;
      }
    }

    // Upload any queued private supporting evidence attachments without duplicating parent need
    const needId = working.backendRecordId;
    const pendingAttachments = (working.attachments ?? []).filter(
      (a) => a.uploadStatus !== 'uploaded'
    );
    if (pendingAttachments.length > 0 && needId) {
      const updatedAttachments = [...working.attachments];
      for (let i = 0; i < updatedAttachments.length; i += 1) {
        const att = updatedAttachments[i];
        if (att.uploadStatus === 'uploaded') continue;
        try {
          const base64Content = await this.fileReader.readBase64(att.uri);
          const uploaded = await api.needs.uploadEvidence(needId, {
            file_name: att.fileName,
            mime_type: att.mimeType,
            content_base64: base64Content,
            attachment_kind: att.attachmentKind,
            caption: att.caption?.trim() || null,
          });
          updatedAttachments[i] = {
            ...att,
            uploadStatus: 'uploaded',
            uploadedAttachmentId: uploaded.id,
            lastError: undefined,
          };
          working = await this.upsertRecord(userId, {
            ...working,
            attachments: updatedAttachments,
          });
        } catch (err) {
          const errMsg =
            err instanceof Error ? err.message : 'Supporting evidence upload failed.';
          updatedAttachments[i] = {
            ...att,
            uploadStatus: 'failed',
            lastError: errMsg,
          };
          await this.upsertRecord(userId, {
            ...working,
            attachments: updatedAttachments,
            syncState: 'failed_retry',
            lastError: `Need report was submitted (Ref ${needId.slice(0, 8)}), but attachment "${att.fileName}" failed to upload: ${errMsg}. Retry will upload only the pending attachment.`,
          });
          throw err;
        }
      }

      try {
        const refreshed = await api.needs.get(needId);
        working = { ...working, latestBackendNeed: refreshed };
      } catch {
        // Non-fatal: need + attachments are already saved
      }
    }

    return this.upsertRecord(userId, {
      ...working,
      syncState: 'submitted',
      lastError: null,
      deliveryUncertain: false,
    });
  }

  /**
   * Refresh live review status, review notes, clarification requests, and audit history
   * for a submitted volunteer field report from GET /api/v1/needs-officer/submissions/{id}.
   */
  async refreshSubmittedVolunteerReport(
    api: ApiClient,
    userId: string,
    localId: string
  ): Promise<LocalFieldReportRecord | null> {
    const existing = await this.getReport(userId, localId);
    if (!existing || !existing.backendRecordId) return existing;

    const detail = await api.needsOfficer.getSubmission(existing.backendRecordId);
    return this.upsertRecord(userId, {
      ...existing,
      latestBackendSubmission: detail,
      liveRefreshUnavailableReason: null,
    });
  }

  /**
   * Submit a volunteer clarification response to a Needs Officer clarification request
   * via POST /api/v1/needs-officer/submissions/{id}/actions/respond-clarification.
   */
  async respondToClarification(
    api: ApiClient,
    userId: string,
    localId: string,
    payload: {
      response_notes: string;
      additional_notes?: string | null;
      affected_people_count?: number | null;
      affected_families_count?: number | null;
    }
  ): Promise<LocalFieldReportRecord> {
    const existing = await this.getReport(userId, localId);
    if (!existing || !existing.backendRecordId) {
      throw new Error('Cannot respond to clarification for an unsubmitted report.');
    }

    const updatedDetail = await api.needsOfficer.respondClarification(
      existing.backendRecordId,
      payload
    );

    return this.upsertRecord(userId, {
      ...existing,
      latestBackendSubmission: updatedDetail,
      liveRefreshUnavailableReason: null,
    });
  }

  /**
   * Submit a Field Reporter response to a Need Officer inquiry on an independent community need
   * via POST /api/v1/needs/{id}/inquiry-response.
   */
  async respondToNeedInquiry(
    api: ApiClient,
    userId: string,
    localId: string,
    payload: {
      response_message: string;
      additional_context?: string | null;
    }
  ): Promise<LocalFieldReportRecord> {
    const existing = await this.getReport(userId, localId);
    if (!existing || !existing.backendRecordId) {
      throw new Error('Cannot respond to inquiry for an unsubmitted report.');
    }

    const updatedNeed = await api.needs.respondToInquiry(existing.backendRecordId, payload);

    return this.upsertRecord(userId, {
      ...existing,
      latestBackendNeed: updatedNeed,
      liveRefreshUnavailableReason: null,
    });
  }

  /**
   * Attempt live refresh of a submitted independent community need via GET /api/v1/needs/{id}.
   * Gracefully records backend authorization gap when non-NGO independent users receive 403.
   */
  async refreshSubmittedIndependentNeed(
    api: ApiClient,
    userId: string,
    localId: string
  ): Promise<LocalFieldReportRecord | null> {
    const existing = await this.getReport(userId, localId);
    if (!existing || !existing.backendRecordId) return existing;

    try {
      const detail = await api.needs.get(existing.backendRecordId);
      return this.upsertRecord(userId, {
        ...existing,
        latestBackendNeed: detail,
        liveRefreshUnavailableReason: null,
      });
    } catch (err) {
      if (err instanceof UnauthorizedError) {
        throw err;
      }
      const msg =
        err instanceof Error
          ? err.message
          : 'Live status refresh for independent reports is not yet enabled on this endpoint.';
      return this.upsertRecord(userId, {
        ...existing,
        liveRefreshUnavailableReason: msg,
      });
    }
  }
}
