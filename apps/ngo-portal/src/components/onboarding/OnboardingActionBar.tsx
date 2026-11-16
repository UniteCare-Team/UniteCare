'use client';

import React from 'react';
import { ArrowLeft, ArrowRight, Save, SendHorizontal, Loader2, Check } from 'lucide-react';
import { useLanguage } from '@/context/LanguageContext';

interface OnboardingActionBarProps {
  currentStep: number;
  totalSteps: number;
  onBack: () => void;
  onNext: () => void;
  onSaveDraft: () => void;
  onSubmit: () => void;
  isSavingDraft: boolean;
  isSubmitting: boolean;
  canSubmit?: boolean;
}

export function OnboardingActionBar({
  currentStep,
  totalSteps,
  onBack,
  onNext,
  onSaveDraft,
  onSubmit,
  isSavingDraft,
  isSubmitting,
  canSubmit = true,
}: OnboardingActionBarProps) {
  const { t } = useLanguage();

  return (
    <div className="mt-8 pt-5 border-t border-slate-200 flex flex-col-reverse sm:flex-row items-center justify-between gap-4">
      {/* Left: Back button */}
      <div>
        {currentStep > 1 ? (
          <button
            type="button"
            onClick={onBack}
            disabled={isSavingDraft || isSubmitting}
            className="w-full sm:w-auto inline-flex items-center justify-center gap-2 px-4 py-2.5 rounded-lg border border-slate-300 bg-white text-xs font-semibold text-slate-700 hover:bg-slate-50 focus:outline-none focus:ring-2 focus:ring-teal-500 shadow-sm transition-colors disabled:opacity-50"
          >
            <ArrowLeft className="w-4 h-4 text-slate-500" />
            <span>{t.back || 'Back'}</span>
          </button>
        ) : (
          <div className="hidden sm:block" />
        )}
      </div>

      {/* Right / Center: Save Draft and Next / Submit */}
      <div className="w-full sm:w-auto flex items-center justify-end gap-3 flex-wrap">
        <button
          type="button"
          onClick={onSaveDraft}
          disabled={isSavingDraft || isSubmitting}
          className="flex-1 sm:flex-initial inline-flex items-center justify-center gap-2 px-4 py-2.5 rounded-lg border border-slate-300 bg-white text-xs font-semibold text-slate-700 hover:bg-slate-50 focus:outline-none focus:ring-2 focus:ring-teal-500 shadow-sm transition-colors disabled:opacity-50"
        >
          {isSavingDraft ? (
            <>
              <Loader2 className="w-4 h-4 animate-spin text-teal-600" />
              <span>{(t as any).saving || 'Saving...'}</span>
            </>
          ) : (
            <>
              <Save className="w-4 h-4 text-slate-500" />
              <span>{t.save_draft || 'Save Draft'}</span>
            </>
          )}
        </button>

        {currentStep < totalSteps ? (
          <button
            type="button"
            onClick={onNext}
            disabled={isSavingDraft || isSubmitting}
            className="flex-1 sm:flex-initial inline-flex items-center justify-center gap-2 px-5 py-2.5 rounded-lg bg-teal-600 hover:bg-teal-700 text-white text-xs font-semibold shadow-sm focus:outline-none focus:ring-2 focus:ring-teal-500 focus:ring-offset-2 transition-colors disabled:opacity-50"
          >
            <span>{t.next || 'Continue'}</span>
            <ArrowRight className="w-4 h-4" />
          </button>
        ) : (
          <button
            type="button"
            onClick={onSubmit}
            disabled={!canSubmit || isSubmitting || isSavingDraft}
            className="flex-1 sm:flex-initial inline-flex items-center justify-center gap-2 px-6 py-2.5 rounded-lg bg-teal-600 hover:bg-teal-700 text-white text-xs font-bold shadow-md shadow-teal-900/20 focus:outline-none focus:ring-2 focus:ring-teal-500 focus:ring-offset-2 transition-all disabled:opacity-50 disabled:cursor-not-allowed"
          >
            {isSubmitting ? (
              <>
                <Loader2 className="w-4 h-4 animate-spin text-white" />
                <span>{(t as any).submitting || 'Submitting Application...'}</span>
              </>
            ) : (
              <>
                <SendHorizontal className="w-4 h-4" />
                <span>{t.submit || 'Submit Application'}</span>
              </>
            )}
          </button>
        )}
      </div>
    </div>
  );
}
