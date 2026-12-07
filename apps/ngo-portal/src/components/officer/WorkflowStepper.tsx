'use client';

import React from 'react';
import { Check, RotateCcw } from 'lucide-react';
import type { FieldSubmissionDetail, WorkflowStage } from '@unitecare/api-client';
import { WORKFLOW_STAGE_ORDER } from './officer-utils';

export type InvestigationTabKey =
  | 'overview'
  | 'evidence'
  | 'contact'
  | 'duplicates'
  | 'verification'
  | 'audit';

export interface WorkflowStepperProps {
  submission: FieldSubmissionDetail;
  onJumpToTab: (tab: InvestigationTabKey) => void;
  onRequestClarification?: () => void;
}

export function WorkflowStepper({
  submission,
  onJumpToTab,
  onRequestClarification,
}: WorkflowStepperProps) {
  const currentStage: WorkflowStage = submission.workflow_stage || 'incoming_triage';
  const currentIdx = WORKFLOW_STAGE_ORDER.findIndex((s) => s.key === currentStage);
  const dupDone =
    submission.duplicate_review_state &&
    submission.duplicate_review_state !== 'pending_review';
  const workOrderDone = Boolean(submission.work_order_readiness?.is_unlocked);

  const stageTabMap: Record<WorkflowStage, InvestigationTabKey> = {
    incoming_triage: 'overview',
    duplicate_review: 'duplicates',
    verification: 'verification',
    work_order: 'verification',
  };

  return (
    <div
      data-testid="officer-workflow-stepper"
      className="bg-slate-50 border border-slate-200 rounded-xl px-3.5 py-2.5 flex flex-col sm:flex-row sm:items-center sm:justify-between gap-2.5"
    >
      <ol className="flex flex-wrap items-center gap-1.5 sm:gap-2">
        {WORKFLOW_STAGE_ORDER.map((stage, idx) => {
          const isCompleted =
            idx < currentIdx ||
            (stage.key === 'duplicate_review' && dupDone) ||
            (stage.key === 'work_order' && submission.status === 'processed') ||
            (stage.key === 'verification' && workOrderDone);
          const isCurrent = stage.key === currentStage && !isCompleted;

          return (
            <li key={stage.key} className="flex items-center gap-1.5">
              <button
                type="button"
                onClick={() => onJumpToTab(stageTabMap[stage.key])}
                className={`inline-flex items-center gap-1.5 px-2 py-1 rounded-lg text-[11px] font-semibold transition-colors ${
                  isCompleted
                    ? 'bg-emerald-50 text-emerald-800 border border-emerald-200 hover:bg-emerald-100'
                    : isCurrent
                    ? 'bg-teal-600 text-white shadow-xs'
                    : 'bg-white text-slate-600 border border-slate-200 hover:bg-slate-100'
                }`}
              >
                <span
                  className={`w-4 h-4 rounded-full inline-flex items-center justify-center text-[10px] font-bold ${
                    isCompleted
                      ? 'bg-emerald-600 text-white'
                      : isCurrent
                      ? 'bg-white text-teal-700'
                      : 'bg-slate-200 text-slate-700'
                  }`}
                >
                  {isCompleted ? <Check className="w-2.5 h-2.5" /> : stage.step}
                </span>
                <span>{stage.label}</span>
              </button>
              {idx < WORKFLOW_STAGE_ORDER.length - 1 && (
                <span className="text-slate-300 text-xs select-none" aria-hidden="true">
                  /
                </span>
              )}
            </li>
          );
        })}
      </ol>

      {onRequestClarification &&
        submission.status !== 'processed' &&
        submission.status !== 'rejected' && (
          <button
            type="button"
            onClick={onRequestClarification}
            className="inline-flex items-center gap-1 text-[11px] font-semibold text-amber-800 hover:text-amber-900 hover:underline self-start sm:self-auto"
          >
            <RotateCcw className="w-3 h-3" />
            <span>Return for Clarification</span>
          </button>
        )}
    </div>
  );
}
