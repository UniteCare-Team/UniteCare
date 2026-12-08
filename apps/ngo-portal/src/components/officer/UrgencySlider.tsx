'use client';

import React from 'react';
import { Flame, Gauge } from 'lucide-react';
import type { NeedUrgency } from '@unitecare/api-client';
import {
  URGENCY_SCALE,
  getUrgencyByIndex,
  getUrgencyScaleLevel,
} from '@/components/officer/skill-catalog-config';

export interface UrgencySliderProps {
  value: NeedUrgency;
  onChange: (next: NeedUrgency) => void;
  disabled?: boolean;
  id?: string;
}

export function UrgencySlider({
  value,
  onChange,
  disabled = false,
  id = 'need-urgency-slider',
}: UrgencySliderProps) {
  const current = getUrgencyScaleLevel(value);
  const progressPercent = (current.index / (URGENCY_SCALE.length - 1)) * 100;

  const handleSliderChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    const nextLevel = getUrgencyByIndex(Number(e.target.value));
    if (nextLevel.value !== value) {
      onChange(nextLevel.value);
    }
  };

  return (
    <div
      data-testid="urgency-slider-container"
      className="rounded-xl border border-slate-200 bg-slate-50/70 p-4 space-y-4"
    >
      {/* Header & Live Current-Value Indicator */}
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="space-y-0.5">
          <label
            htmlFor={id}
            className="text-xs font-bold text-slate-800 flex items-center gap-1.5"
          >
            <Gauge className="w-4 h-4 text-slate-600" />
            <span>
              4. Urgency Level <span className="text-rose-600">*</span>
            </span>
          </label>
          <p
            id={`${id}-description`}
            data-testid="urgency-current-explanation"
            className="text-[11px] text-slate-600"
          >
            {current.description}
          </p>
        </div>

        <div
          data-testid="urgency-current-label"
          aria-live="polite"
          className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-full border text-xs font-bold shadow-2xs transition-colors ${current.badgeClass}`}
        >
          {current.value === 'critical' && <Flame className="w-3.5 h-3.5 shrink-0" />}
          <span
            aria-hidden="true"
            className={`w-2 h-2 rounded-full ${current.accentBgClass}`}
          />
          <span>{current.label} Urgency</span>
        </div>
      </div>

      {/* Visual Track + Native Accessible Range Input */}
      <div className="px-1 pt-2 pb-1">
        <div className="relative h-8 flex items-center">
          {/* Base multi-tone track */}
          <div
            aria-hidden="true"
            className="w-full h-2.5 rounded-full bg-slate-200 overflow-hidden relative"
          >
            <div
              className="h-full rounded-full transition-all duration-200 ease-out"
              style={{
                width: `${Math.max(progressPercent, 6)}%`,
                background:
                  current.index === 0
                    ? '#059669'
                    : current.index === 1
                      ? 'linear-gradient(90deg, #059669 0%, #d97706 100%)'
                      : current.index === 2
                        ? 'linear-gradient(90deg, #059669 0%, #d97706 50%, #ea580c 100%)'
                        : 'linear-gradient(90deg, #059669 0%, #d97706 35%, #ea580c 70%, #e11d48 100%)',
              }}
            />
          </div>

          {/* Visual stop dots along the track */}
          <div
            aria-hidden="true"
            className="absolute inset-x-0 flex items-center justify-between pointer-events-none px-0.5"
          >
            {URGENCY_SCALE.map((stop) => {
              const isReached = stop.index <= current.index;
              const isCurrent = stop.index === current.index;
              return (
                <span
                  key={stop.value}
                  className={`rounded-full border-2 transition-all duration-150 ${
                    isCurrent
                      ? `w-5 h-5 bg-white shadow-sm ring-4 ${stop.ringClass}`
                      : isReached
                        ? 'w-3 h-3 bg-white border-slate-500'
                        : 'w-2.5 h-2.5 bg-slate-100 border-slate-300'
                  }`}
                  style={isCurrent ? { borderColor: stop.trackColor } : undefined}
                />
              );
            })}
          </div>

          {/* Interactive accessible range slider overlaid across the full track */}
          <input
            id={id}
            data-testid="draft-urgency-slider"
            type="range"
            min={0}
            max={URGENCY_SCALE.length - 1}
            step={1}
            disabled={disabled}
            value={current.index}
            onChange={handleSliderChange}
            aria-label="Urgency Level"
            aria-valuemin={0}
            aria-valuemax={URGENCY_SCALE.length - 1}
            aria-valuenow={current.index}
            aria-valuetext={`${current.label} — ${current.description}`}
            aria-describedby={`${id}-description`}
            className="absolute inset-0 w-full h-full opacity-0 cursor-pointer disabled:cursor-not-allowed focus-visible:opacity-100 focus-visible:outline-2 focus-visible:outline-offset-4 focus-visible:outline-teal-600"
          />
        </div>

        {/* Clickable Scale Labels */}
        <div
          role="group"
          aria-label="Urgency scale quick select"
          className="grid grid-cols-4 gap-1.5 mt-2"
        >
          {URGENCY_SCALE.map((stop) => {
            const isSelected = stop.value === value;
            return (
              <button
                key={stop.value}
                type="button"
                disabled={disabled}
                data-testid={`urgency-stop-${stop.value}`}
                aria-pressed={isSelected}
                onClick={() => onChange(stop.value)}
                className={`px-2 py-1.5 rounded-lg border text-center text-[11px] font-semibold transition-all focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-teal-600 disabled:opacity-50 ${
                  isSelected
                    ? `${stop.badgeClass} shadow-2xs`
                    : 'bg-white border-slate-200 text-slate-600 hover:border-slate-300 hover:text-slate-900'
                }`}
              >
                {stop.label}
              </button>
            );
          })}
        </div>
      </div>
    </div>
  );
}
