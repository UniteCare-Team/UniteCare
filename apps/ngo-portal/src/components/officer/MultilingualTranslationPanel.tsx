'use client';

import React, { useState } from 'react';
import {
  AlertTriangle,
  CheckCircle2,
  Languages,
  Loader2,
  ShieldAlert,
  Sparkles,
} from 'lucide-react';
import {
  getSafeUserErrorMessage,
  type MultilingualTranslateResponse,
} from '@unitecare/api-client';
import { apiClient } from '@/lib/api';

export interface MultilingualTranslationPanelProps {
  needId?: string | null;
  submissionId?: string | null;
  branchId?: string | null;
  sourceText: string;
  contentKind?:
    | 'operational_description'
    | 'field_report_excerpt'
    | 'need_draft_description'
    | 'additional_notes';
  aiAssistEnabled?: boolean;
  disabled?: boolean;
  persistedStale?: boolean;
  persistedStaleReason?: string | null;
  onCopyOrUseTranslation?: (translatedText: string) => void;
}

const LANGUAGE_OPTIONS = [
  { code: 'en', label: 'English (en)' },
  { code: 'hi', label: 'Hindi / हिन्दी (hi)' },
  { code: 'bn', label: 'Bengali / বাংলা (bn)' },
];

const STATE_BADGE_STYLES: Record<string, string> = {
  translated_for_human_review: 'bg-teal-50 border-teal-200 text-teal-900',
  unsupported_language: 'bg-amber-50 border-amber-200 text-amber-900',
  ambiguous_input: 'bg-amber-50 border-amber-200 text-amber-900',
  insufficient_context: 'bg-slate-100 border-slate-300 text-slate-800',
  privacy_blocked: 'bg-rose-50 border-rose-200 text-rose-900',
  ai_unavailable: 'bg-slate-100 border-slate-300 text-slate-700',
  stale_translation: 'bg-amber-50 border-amber-200 text-amber-900',
  human_reviewed: 'bg-emerald-50 border-emerald-200 text-emerald-900',
};

function getLanguageDisplayLabel(code: string): string {
  const found = LANGUAGE_OPTIONS.find((opt) => opt.code === code);
  return found ? found.label : code || 'unknown';
}

export function MultilingualTranslationPanel({
  needId,
  submissionId,
  branchId,
  sourceText,
  contentKind = 'operational_description',
  aiAssistEnabled = true,
  disabled = false,
  persistedStale = false,
  persistedStaleReason = null,
  onCopyOrUseTranslation,
}: MultilingualTranslationPanelProps) {
  const [sourceLanguage, setSourceLanguage] = useState<string>('auto');
  const [targetLanguage, setTargetLanguage] = useState<string>('en');
  const [loading, setLoading] = useState<boolean>(false);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<MultilingualTranslateResponse | null>(null);
  const [appliedFingerprint, setAppliedFingerprint] = useState<string | null>(null);

  const trimmedSource = sourceText.trim();
  const isClientStale = Boolean(
    result &&
      result.original_text.trim() !== trimmedSource
  );
  const effectiveStale = Boolean(result ? result.stale || isClientStale : persistedStale);
  const effectiveState =
    effectiveStale && result
      ? 'stale_translation'
      : result?.translation_state || 'ai_unavailable';

  const handleTranslate = async () => {
    if (!aiAssistEnabled || disabled || !trimmedSource) return;
    setLoading(true);
    setError(null);
    setAppliedFingerprint(null);
    try {
      const response = await apiClient.needsOfficer.translateOperationalText({
        need_id: needId || undefined,
        submission_id: submissionId || undefined,
        branch_id: branchId || undefined,
        source_text: trimmedSource,
        source_language: sourceLanguage,
        target_language: targetLanguage,
        content_kind: contentKind,
      });
      setResult(response);
    } catch (err) {
      setError(
        getSafeUserErrorMessage(
          err,
          'Unable to run AI operational translation right now. Original text remains preserved.'
        )
      );
    } finally {
      setLoading(false);
    }
  };

  return (
    <div
      data-testid="multilingual-translation-panel"
      className="rounded-lg border border-slate-200 bg-slate-50/70 p-3 space-y-2.5 text-xs"
    >
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-1.5">
          <Languages className="w-3.5 h-3.5 text-teal-700" />
          <span className="font-semibold text-slate-800">
            Operational Text Translation (AI-Assisted • Human Review Required)
          </span>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <label className="sr-only" htmlFor={`src-lang-${needId || submissionId || 'ctx'}`}>
            Source Language
          </label>
          <select
            id={`src-lang-${needId || submissionId || 'ctx'}`}
            aria-label="Source language"
            data-testid="translation-source-language-select"
            value={sourceLanguage}
            onChange={(e) => setSourceLanguage(e.target.value)}
            disabled={loading || disabled}
            className="px-2 py-1 rounded border border-slate-300 bg-white text-[11px] text-slate-800"
          >
            <option value="auto">From: Auto-detect</option>
            {LANGUAGE_OPTIONS.map((opt) => (
              <option key={opt.code} value={opt.code}>
                From: {opt.label}
              </option>
            ))}
          </select>

          <label className="sr-only" htmlFor={`tgt-lang-${needId || submissionId || 'ctx'}`}>
            Target Language
          </label>
          <select
            id={`tgt-lang-${needId || submissionId || 'ctx'}`}
            aria-label="Target language"
            data-testid="translation-target-language-select"
            value={targetLanguage}
            onChange={(e) => setTargetLanguage(e.target.value)}
            disabled={loading || disabled}
            className="px-2 py-1 rounded border border-slate-300 bg-white text-[11px] text-slate-800"
          >
            {LANGUAGE_OPTIONS.map((opt) => (
              <option key={opt.code} value={opt.code}>
                To: {opt.label}
              </option>
            ))}
          </select>

          <button
            type="button"
            data-testid="translate-operational-text-btn"
            disabled={!aiAssistEnabled || disabled || loading || !trimmedSource}
            onClick={handleTranslate}
            className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-md border border-teal-300 bg-teal-600 hover:bg-teal-700 text-white text-[11px] font-semibold disabled:opacity-50"
          >
            {loading ? (
              <Loader2 className="w-3 h-3 animate-spin" />
            ) : (
              <Sparkles className="w-3 h-3" />
            )}
            <span>{loading ? 'Translating...' : 'Translate Operational Text'}</span>
          </button>
        </div>
      </div>

      {!aiAssistEnabled && (
        <p className="text-[11px] text-slate-600">
          AI translation assistance is disabled for your account or environment. Original text stays preserved.
        </p>
      )}

      {persistedStale && !result && (
        <div
          data-testid="translation-persisted-stale-banner"
          className="px-2.5 py-1.5 rounded border border-amber-200 bg-amber-50 text-amber-900 flex items-center gap-1.5 text-[11px]"
        >
          <AlertTriangle className="w-3.5 h-3.5 shrink-0" />
          <span>
            Previously generated translation is stale (
            {persistedStaleReason || 'source text changed'}). Run translation again if needed.
          </span>
        </div>
      )}

      {error && (
        <div
          role="alert"
          data-testid="translation-error-banner"
          className="px-2.5 py-1.5 rounded border border-rose-200 bg-rose-50 text-rose-900 flex items-center gap-1.5 text-[11px]"
        >
          <ShieldAlert className="w-3.5 h-3.5 shrink-0" />
          <span>{error}</span>
        </div>
      )}

      {result && (
        <div className="space-y-2 pt-1 border-t border-slate-200">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <span
              data-testid="translation-state-badge"
              className={`px-2 py-0.5 rounded-full border text-[10px] font-semibold ${
                STATE_BADGE_STYLES[effectiveState] ||
                'bg-slate-100 border-slate-300 text-slate-800'
              }`}
            >
              {effectiveStale
                ? 'Stale Translation — Source Text Changed Since Generation'
                : result.state_label}
            </span>

            <span className="text-[10px] text-slate-500">
              Detected: {getLanguageDisplayLabel(result.detected_source_language)} → Target:{' '}
              {getLanguageDisplayLabel(result.target_language)} • Review Required
            </span>
          </div>

          {effectiveStale && (
            <div
              data-testid="translation-stale-warning"
              className="px-2.5 py-1.5 rounded border border-amber-200 bg-amber-50 text-amber-900 text-[11px]"
            >
              Source text has changed since this translation was generated. Re-translate before relying on this text.
            </div>
          )}

          <div className="grid grid-cols-1 md:grid-cols-2 gap-2.5">
            <div className="rounded border border-slate-200 bg-white p-2.5 space-y-1">
              <p className="text-[10px] font-bold uppercase tracking-wide text-slate-500">
                Original Text (Preserved)
              </p>
              <p
                data-testid="translation-original-text"
                className="text-slate-800 whitespace-pre-wrap leading-relaxed"
              >
                {result.original_text}
              </p>
            </div>

            <div className="rounded border border-teal-200 bg-white p-2.5 space-y-1">
              <p className="text-[10px] font-bold uppercase tracking-wide text-teal-800">
                AI-Assisted Translation (Human Review Required)
              </p>
              {result.translated_text ? (
                <p
                  data-testid="translation-translated-text"
                  className="text-slate-900 whitespace-pre-wrap leading-relaxed"
                >
                  {result.translated_text}
                </p>
              ) : (
                <p
                  data-testid="translation-unavailable-text"
                  className="text-slate-600 italic"
                >
                  No translation produced ({result.ai_availability_state}). Review the preserved original text manually.
                </p>
              )}
            </div>
          </div>

          {result.preserved_tokens.length > 0 && (
            <div className="flex flex-wrap items-center gap-1.5 text-[10px] text-slate-600">
              <span className="font-semibold">Key numbers/dates to verify:</span>
              {result.preserved_tokens.map((tok) => (
                <span
                  key={tok}
                  className="px-1.5 py-0.5 rounded bg-white border border-slate-200 font-mono"
                >
                  {tok}
                </span>
              ))}
            </div>
          )}

          {result.warnings.length > 0 && (
            <ul
              data-testid="translation-warnings-list"
              className="list-disc pl-4 space-y-0.5 text-[11px] text-amber-900 bg-amber-50/70 border border-amber-200 rounded p-2"
            >
              {result.warnings.map((w, idx) => (
                <li key={idx}>{w}</li>
              ))}
            </ul>
          )}

          {onCopyOrUseTranslation &&
            result.translated_text &&
            !effectiveStale &&
            result.translation_state === 'translated_for_human_review' && (
              <div className="flex flex-wrap items-center justify-between gap-2 pt-1">
                <span className="text-[10px] text-slate-500">
                  Original text is never replaced automatically. Confirm only if you have verified the translation.
                </span>
                <button
                  type="button"
                  data-testid="use-translation-btn"
                  onClick={() => {
                    onCopyOrUseTranslation(result.translated_text || '');
                    setAppliedFingerprint(result.source_context_fingerprint || 'applied');
                  }}
                  className="inline-flex items-center gap-1 px-2.5 py-1 rounded border border-slate-300 bg-white hover:bg-slate-100 text-slate-800 text-[11px] font-semibold"
                >
                  <CheckCircle2 className="w-3 h-3 text-emerald-600" />
                  <span>
                    {appliedFingerprint ? 'Copied to Draft (Review Required)' : 'Use Translation in Draft'}
                  </span>
                </button>
              </div>
            )}
        </div>
      )}
    </div>
  );
}
