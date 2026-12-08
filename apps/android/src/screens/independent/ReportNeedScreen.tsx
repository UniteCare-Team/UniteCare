/**
 * Independent Social Worker / Independent Field Reporter — Report a Need Screen
 *
 * Reuses the exact same `FieldReportForm` component, section structure, visual hierarchy,
 * AI-assisted filling (ON by default), reliable foreground GPS (`expo-location`), UrgencySlider,
 * dynamic categories, and Supporting Evidence uploader as the NGO Volunteer field survey,
 * configured in `independent` mode with verified NGO distribution selection.
 */

import React from 'react';
import { FieldReportForm } from '../../components/FieldReportForm';
import type { LocalFieldReportRecord } from '../../services/offlineReports';

export interface ReportNeedScreenProps {
  editingDraft?: LocalFieldReportRecord | null;
  onClearEditingDraft?: () => void;
  onSubmitted?: (record: LocalFieldReportRecord) => void;
}

export function ReportNeedScreen({
  editingDraft,
  onClearEditingDraft,
  onSubmitted,
}: ReportNeedScreenProps) {
  return (
    <FieldReportForm
      mode="independent"
      editingDraft={editingDraft}
      onClearEditingDraft={onClearEditingDraft}
      onSubmitted={onSubmitted}
    />
  );
}
