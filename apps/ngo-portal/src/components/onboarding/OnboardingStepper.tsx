'use client';

import React from 'react';
import { Check, Building2, MapPin, Target, UserCheck, FileText, SendHorizontal } from 'lucide-react';
import { useLanguage } from '@/context/LanguageContext';

interface OnboardingStepperProps {
  currentStep: number;
  onStepClick: (stepNumber: number) => void;
  maxCompletedStep: number;
}

export function OnboardingStepper({
  currentStep,
  onStepClick,
  maxCompletedStep,
}: OnboardingStepperProps) {
  const { t } = useLanguage();

  const steps = [
    {
      n: 1,
      title: t.step1_title || 'Organization Information',
      desc: t.step1_desc || 'Identity & Registration',
      icon: Building2,
    },
    {
      n: 2,
      title: t.step2_title || 'Address & Contact',
      desc: t.step2_desc || 'Office & Location',
      icon: MapPin,
    },
    {
      n: 3,
      title: t.step3_title || 'Operational Overview',
      desc: t.step3_desc || 'Mission & Scope',
      icon: Target,
    },
    {
      n: 4,
      title: t.step4_title || 'Primary Representative',
      desc: t.step4_desc || 'Authorized Officer',
      icon: UserCheck,
    },
    {
      n: 5,
      title: t.step5_title || 'Compliance Documents',
      desc: t.step5_desc || 'Required Proofs',
      icon: FileText,
    },
    {
      n: 6,
      title: t.step6_title || 'Review & Submit',
      desc: t.step6_desc || 'Final Verification',
      icon: SendHorizontal,
    },
  ];

  const currentStepData = steps.find((s) => s.n === currentStep) || steps[0];

  return (
    <div className="w-full mb-8">
      {/* Desktop Stepper (>= 1024px) */}
      <div className="hidden lg:block bg-white border border-slate-200/90 rounded-xl p-4 sm:p-5 shadow-sm">
        <div className="relative flex items-center justify-between">
          {/* Background Connecting Line */}
          <div
            className="absolute top-5 left-8 right-8 h-0.5 bg-slate-200 -z-0"
            aria-hidden="true"
          />

          {/* Active Progress Connecting Line */}
          <div
            className="absolute top-5 left-8 h-0.5 bg-teal-600 transition-all duration-300 -z-0"
            style={{
              width: `${((currentStep - 1) / (steps.length - 1)) * 100}%`,
              maxWidth: 'calc(100% - 4rem)',
            }}
            aria-hidden="true"
          />

          {steps.map((s) => {
            const isCompleted = s.n < currentStep;
            const isCurrent = s.n === currentStep;
            const isClickable = s.n <= maxCompletedStep + 1;
            const Icon = s.icon;

            return (
              <div
                key={s.n}
                onClick={() => isClickable && onStepClick(s.n)}
                className={`relative flex flex-col items-center group ${
                  isClickable ? 'cursor-pointer' : 'cursor-not-allowed opacity-75'
                }`}
              >
                {/* Step Circle Indicator */}
                <div
                  className={`w-10 h-10 rounded-full flex items-center justify-center font-bold text-sm transition-all duration-200 relative z-10 ${
                    isCompleted
                      ? 'bg-emerald-600 text-white shadow-sm ring-4 ring-emerald-50'
                      : isCurrent
                      ? 'bg-teal-600 text-white shadow-md shadow-teal-900/20 ring-4 ring-teal-100 scale-105'
                      : 'bg-white text-slate-500 border-2 border-slate-300 group-hover:border-slate-400'
                  }`}
                >
                  {isCompleted ? (
                    <Check className="w-5 h-5 stroke-[2.5]" />
                  ) : (
                    <span>{s.n}</span>
                  )}
                </div>

                {/* Step Text Label */}
                <div className="mt-2.5 text-center max-w-[130px]">
                  <p
                    className={`text-xs font-bold leading-tight transition-colors ${
                      isCurrent
                        ? 'text-teal-700'
                        : isCompleted
                        ? 'text-slate-800'
                        : 'text-slate-500'
                    }`}
                  >
                    {s.title}
                  </p>
                  <p className="text-[11px] text-slate-400 font-medium truncate mt-0.5">
                    {s.desc}
                  </p>
                </div>
              </div>
            );
          })}
        </div>
      </div>

      {/* Tablet Stepper (640px to 1023px) */}
      <div className="hidden sm:block lg:hidden bg-white border border-slate-200/90 rounded-xl p-4 shadow-sm">
        <div className="flex items-center justify-between mb-3">
          <div className="flex items-center gap-2">
            <span className="w-7 h-7 rounded-full bg-teal-600 text-white text-xs font-bold flex items-center justify-center">
              {currentStep}
            </span>
            <span className="font-bold text-sm text-slate-900">
              {currentStepData.title}
            </span>
          </div>
          <span className="text-xs font-semibold text-slate-500 bg-slate-100 px-2.5 py-1 rounded-full">
            Step {currentStep} of {steps.length}
          </span>
        </div>

        {/* Horizontal Mini Segment Bar */}
        <div className="grid grid-cols-6 gap-1.5">
          {steps.map((s) => (
            <button
              key={s.n}
              type="button"
              onClick={() => s.n <= maxCompletedStep + 1 && onStepClick(s.n)}
              className={`h-2 rounded-full transition-all ${
                s.n < currentStep
                  ? 'bg-emerald-600'
                  : s.n === currentStep
                  ? 'bg-teal-600'
                  : 'bg-slate-200'
              }`}
              title={s.title}
            />
          ))}
        </div>
      </div>

      {/* Mobile Stepper (< 640px) */}
      <div className="sm:hidden bg-white border border-slate-200 rounded-xl p-3.5 shadow-sm">
        <div className="flex items-center justify-between mb-2">
          <span className="text-xs font-bold uppercase tracking-wider text-teal-600">
            Step {currentStep} of {steps.length}
          </span>
          <span className="text-xs font-semibold text-slate-500 truncate max-w-[180px]">
            {currentStepData.title}
          </span>
        </div>

        {/* Progress Bar */}
        <div className="w-full bg-slate-100 rounded-full h-2 overflow-hidden">
          <div
            className="bg-teal-600 h-2 rounded-full transition-all duration-300"
            style={{ width: `${(currentStep / steps.length) * 100}%` }}
          />
        </div>
      </div>
    </div>
  );
}
