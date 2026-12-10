'use client';

import React, { useState } from 'react';
import {
  AlertCircle,
  AlertTriangle,
  CheckCircle2,
  Loader2,
  ShieldCheck,
  Sparkles,
} from 'lucide-react';
import {
  getSafeUserErrorMessage,
  type NeedIntakeAiExtractResponse,
} from '@unitecare/api-client';
import { apiClient } from '@/lib/api';

const PRESENTATION_SAMPLE_TEXT =
  'Our community centre in Kolkata needs 200 food packets for families affected by flooding. We need delivery within two days. Please arrange assistance.';

export interface NeedIntakeAiPanelProps {
  branchId?: string | null;
  aiAssistEnabled: boolean;
  aiPrefSaving: boolean;
  onToggleAiAssist: () => void;
  hasExistingEdits: boolean;
  onApplyExtraction: (result: NeedIntakeAiExtractResponse, onlyEmpty: boolean) => void;
  onClearAiIntake?: () => void;
  focusOnMount?: boolean;
}

export function NeedIntakeAiPanel({
  branchId = null,
  aiAssistEnabled,
  aiPrefSaving,
  onToggleAiAssist,
  hasExistingEdits,
  onApplyExtraction,
  onClearAiIntake,
  focusOnMount = false,
}: NeedIntakeAiPanelProps) {
  const [requirementText, setRequirementText] = useState('');
  const [loading, setLoading] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [lastResult, setLastResult] = useState<NeedIntakeAiExtractResponse | null>(null);
  const [pendingOverwriteConfirm, setPendingOverwriteConfirm] =
    useState<NeedIntakeAiExtractResponse | null>(null);

  const handleExtract = async () => {
    setErrorMsg(null);
    setPendingOverwriteConfirm(null);
    const trimmed = requirementText.trim();
    if (trimmed.length < 10) {
      setErrorMsg('Enter at least 10 characters describing the community requirement.');
      return;
    }

    setLoading(true);
    try {
      const res = await apiClient.needsOfficer.extractNeedIntakeWithAi({
        requirement_text: trimmed,
        branch_id: branchId || null,
        language_hint: 'auto',
      });
      setLastResult(res);

      if (!res.success) {
        setErrorMsg(
          res.error_message ||
            'External AI extraction could not complete. Continue filling fields manually below.'
        );
        return;
      }

      if (hasExistingEdits) {
        setPendingOverwriteConfirm(res);
      } else {
        onApplyExtraction(res, false);
      }
    } catch (err) {
      setErrorMsg(
        getSafeUserErrorMessage(
          err,
          'Unable to reach AI Need Intake service. You can continue entering fields manually below.'
        )
      );
    } finally {
      setLoading(false);
    }
  };

  const handleFillSampleInput = () => {
    setErrorMsg(null);
    setRequirementText(PRESENTATION_SAMPLE_TEXT);
  };

  return (
    <section
      data-testid="ai-need-intake-panel"
      className="bg-gradient-to-br from-teal-50/90 via-white to-slate-50 rounded-xl border border-teal-200 p-5 shadow-xs space-y-3.5 text-xs"
    >
      <div className="flex flex-col sm:flex-row sm:items-start justify-between gap-3">
        <div className="space-y-1">
          <div className="flex flex-wrap items-center gap-2">
            <span className="inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full bg-teal-700 text-white text-[11px] font-bold">
              <Sparkles className="w-3.5 h-3.5" />
              AI-Assisted Need Intake
            </span>
            <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full bg-amber-50 border border-amber-200 text-amber-900 text-[10px] font-semibold">
              <ShieldCheck className="w-3 h-3" />
              Draft Suggestion Only — Officer Review &amp; Submit Required
            </span>
          </div>
          <p className="text-slate-600 leading-relaxed">
            Paste an unstructured community request or field note. Generative AI structures known
            details into the draft below and explicitly flags missing facts without inventing values.
          </p>
        </div>

        <button
          type="button"
          role="switch"
          aria-checked={aiAssistEnabled}
          aria-label="Toggle AI-Assisted Need Intake"
          data-testid="intake-ai-assist-toggle"
          disabled={aiPrefSaving}
          onClick={onToggleAiAssist}
          className={`inline-flex items-center gap-1.5 px-2.5 py-1.5 rounded-lg border text-[11px] font-semibold shrink-0 transition-colors disabled:opacity-60 ${
            aiAssistEnabled
              ? 'bg-teal-100 border-teal-300 text-teal-900'
              : 'bg-white border-slate-300 text-slate-600'
          }`}
        >
          <span>{aiPrefSaving ? 'Saving...' : `AI Assist: ${aiAssistEnabled ? 'ON' : 'OFF'}`}</span>
        </button>
      </div>

      <div className="space-y-2">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <label
            htmlFor="ai-intake-requirement-input"
            className="font-semibold text-slate-800"
          >
            Unstructured Community Requirement
          </label>
          <button
            type="button"
            data-testid="load-sample-requirement-btn"
            onClick={handleFillSampleInput}
            className="text-[11px] font-semibold text-teal-700 hover:text-teal-900 underline"
          >
            Insert Sample Input Text (runs live AI on Extract)
          </button>
        </div>
        <textarea
          id="ai-intake-requirement-input"
          data-testid="ai-intake-textarea"
          autoFocus={focusOnMount}
          rows={3}
          maxLength={6000}
          value={requirementText}
          onChange={(e) => {
            setRequirementText(e.target.value);
            if (errorMsg) setErrorMsg(null);
          }}
          placeholder="Example: Our community centre in Kolkata needs 200 food packets for families affected by flooding. We need delivery within two days. Please arrange assistance."
          className="w-full px-3.5 py-2.5 rounded-lg border border-slate-300 bg-white text-slate-900 placeholder:text-slate-400 focus:outline-none focus:ring-2 focus:ring-teal-500/30 focus:border-teal-600"
        />
        <div className="flex flex-wrap items-center justify-between gap-2">
          <span className="text-[11px] text-slate-500">
            Confidential identity markers &amp; contact secrets are scrubbed before AI dispatch.
          </span>
          <button
            type="button"
            data-testid="extract-with-ai-btn"
            disabled={loading || !aiAssistEnabled}
            onClick={handleExtract}
            className="inline-flex items-center gap-1.5 px-4 py-2 rounded-lg bg-teal-700 hover:bg-teal-800 text-white font-semibold shadow-xs disabled:opacity-50"
          >
            {loading ? (
              <Loader2 className="w-3.5 h-3.5 animate-spin" />
            ) : (
              <Sparkles className="w-3.5 h-3.5" />
            )}
            <span>{loading ? 'Extracting with AI...' : 'Extract with AI'}</span>
          </button>
        </div>
      </div>

      {!aiAssistEnabled && (
        <div
          data-testid="intake-ai-off-notice"
          className="p-2.5 rounded-lg bg-slate-100 border border-slate-300 text-[11px] text-slate-700"
        >
          Your account <strong>AI Assist</strong> toggle is OFF. Turn it ON above to extract
          structured drafts, or continue filling out fields manually below.
        </div>
      )}

      {errorMsg && (
        <div
          role="alert"
          data-testid="intake-ai-error"
          className="p-3 rounded-lg bg-rose-50 border border-rose-200 text-rose-800 flex items-start gap-2"
        >
          <AlertCircle className="w-4 h-4 shrink-0 mt-0.5" />
          <div className="space-y-0.5">
            <p className="font-semibold">AI Intake Extraction Unavailable</p>
            <p className="text-[11px]">{errorMsg}</p>
          </div>
        </div>
      )}

      {pendingOverwriteConfirm && pendingOverwriteConfirm.success && (
        <div
          data-testid="intake-overwrite-confirm"
          className="p-3 rounded-lg bg-indigo-50 border border-indigo-200 space-y-2"
        >
          <p className="font-bold text-indigo-950">
            Existing draft edits detected — choose how to apply AI extraction:
          </p>
          <div className="flex flex-wrap gap-2">
            <button
              type="button"
              data-testid="intake-apply-all-btn"
              onClick={() => {
                onApplyExtraction(pendingOverwriteConfirm, false);
                setPendingOverwriteConfirm(null);
              }}
              className="px-3 py-1.5 rounded-md bg-teal-700 hover:bg-teal-800 text-white font-semibold text-[11px]"
            >
              Replace Form with AI Suggestions
            </button>
            <button
              type="button"
              data-testid="intake-apply-empty-btn"
              onClick={() => {
                onApplyExtraction(pendingOverwriteConfirm, true);
                setPendingOverwriteConfirm(null);
              }}
              className="px-3 py-1.5 rounded-md border border-teal-300 bg-white hover:bg-teal-50 text-teal-900 font-semibold text-[11px]"
            >
              Fill Empty Fields Only
            </button>
            <button
              type="button"
              onClick={() => setPendingOverwriteConfirm(null)}
              className="px-3 py-1.5 rounded-md border border-slate-300 bg-white text-slate-700 font-semibold text-[11px]"
            >
              Dismiss
            </button>
          </div>
        </div>
      )}

      {lastResult && lastResult.success && (
        <div
          data-testid="intake-ai-result-summary"
          className="p-3.5 rounded-lg bg-white border border-teal-200 space-y-2.5"
        >
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex flex-wrap items-center gap-1.5">
              <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full bg-emerald-50 border border-emerald-200 text-emerald-900 text-[10px] font-bold">
                <CheckCircle2 className="w-3 h-3" />
                {lastResult.external_ai_used
                  ? `Extracted via ${lastResult.provider_id || 'external AI'} (${lastResult.model_id || 'model'})`
                  : 'Extracted in Offline Test Mode (Mock)'}
              </span>
              {lastResult.subcategory && (
                <span
                  data-testid="intake-subcategory-pill"
                  className="px-2 py-0.5 rounded-full bg-slate-100 border border-slate-200 text-slate-700 text-[10px] font-semibold"
                >
                  Subcategory: {lastResult.subcategory}
                </span>
              )}
              {lastResult.requested_deadline_text && (
                <span
                  data-testid="intake-deadline-pill"
                  className="px-2 py-0.5 rounded-full bg-sky-50 border border-sky-200 text-sky-900 text-[10px] font-semibold"
                >
                  Deadline: {lastResult.requested_deadline_text}
                </span>
              )}
            </div>
            {onClearAiIntake && (
              <button
                type="button"
                data-testid="intake-clear-btn"
                onClick={() => {
                  setLastResult(null);
                  setPendingOverwriteConfirm(null);
                  onClearAiIntake();
                }}
                className="text-[11px] font-semibold text-rose-700 hover:underline"
              >
                Clear AI Suggestions
              </button>
            )}
          </div>

          {(lastResult.beneficiary_description || lastResult.supporting_information) && (
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-2 text-[11px]">
              {lastResult.beneficiary_description && (
                <div className="p-2 rounded bg-slate-50 border border-slate-200">
                  <span className="font-semibold text-slate-600 block">
                    Beneficiary / Community Context
                  </span>
                  <span className="text-slate-900">{lastResult.beneficiary_description}</span>
                </div>
              )}
              {lastResult.supporting_information && (
                <div className="p-2 rounded bg-slate-50 border border-slate-200">
                  <span className="font-semibold text-slate-600 block">
                    Supporting Information
                  </span>
                  <span className="text-slate-900">{lastResult.supporting_information}</span>
                </div>
              )}
            </div>
          )}

          {lastResult.missing_information.length > 0 && (
            <div
              data-testid="intake-missing-info-box"
              className="p-2.5 rounded-lg bg-amber-50 border border-amber-200 space-y-1 text-[11px] text-amber-950"
            >
              <p className="font-bold flex items-center gap-1">
                <AlertTriangle className="w-3.5 h-3.5 text-amber-700 shrink-0" />
                Missing Information — Complete Manually Before Submitting (Not Invented by AI)
              </p>
              <ul className="list-disc pl-4 space-y-0.5">
                {lastResult.missing_information.map((item) => (
                  <li key={item}>{item}</li>
                ))}
              </ul>
            </div>
          )}

          {(lastResult.ambiguities.length > 0 || lastResult.validation_warnings.length > 0) && (
            <div
              data-testid="intake-ambiguities-box"
              className="p-2.5 rounded-lg bg-orange-50/70 border border-orange-200 space-y-1 text-[11px] text-orange-950"
            >
              <p className="font-bold">Ambiguities &amp; Officer Verification Warnings</p>
              <ul className="list-disc pl-4 space-y-0.5">
                {[...lastResult.ambiguities, ...lastResult.validation_warnings].map((w, idx) => (
                  <li key={`${w}-${idx}`}>{w}</li>
                ))}
              </ul>
            </div>
          )}
        </div>
      )}
    </section>
  );
}
