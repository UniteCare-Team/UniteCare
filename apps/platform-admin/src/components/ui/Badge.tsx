'use client';

import React from 'react';
import { clsx } from 'clsx';

export type BadgeVariant =
  | 'active'
  | 'standby'
  | 'inactive'
  | 'suspended'
  | 'closed'
  | 'closure_pending'
  | 'pending_activation'
  | 'pending'
  | 'approved'
  | 'rejected'
  | 'ready'
  | 'blocked'
  | 'error'
  | 'neutral'
  | 'primary';

export interface BadgeProps extends React.HTMLAttributes<HTMLSpanElement> {
  variant?: BadgeVariant;
}

const VARIANTS: Record<BadgeVariant, string> = {
  active: 'bg-emerald-50 text-emerald-700 border-emerald-200/80',
  ready: 'bg-emerald-50 text-emerald-700 border-emerald-200/80',
  approved: 'bg-emerald-50 text-emerald-700 border-emerald-200/80',
  standby: 'bg-amber-50 text-amber-700 border-amber-200/80',
  pending: 'bg-amber-50 text-amber-700 border-amber-200/80',
  pending_activation: 'bg-blue-50 text-blue-700 border-blue-200/80',
  closure_pending: 'bg-orange-50 text-orange-700 border-orange-200/80',
  blocked: 'bg-orange-50 text-orange-700 border-orange-200/80',
  inactive: 'bg-slate-100 text-slate-600 border-slate-200',
  suspended: 'bg-rose-50 text-rose-700 border-rose-200/80',
  closed: 'bg-slate-200 text-slate-500 border-slate-300',
  rejected: 'bg-rose-50 text-rose-700 border-rose-200/80',
  error: 'bg-red-50 text-red-700 border-red-200/80',
  neutral: 'bg-slate-100 text-slate-700 border-slate-200',
  primary: 'bg-violet-50 text-violet-700 border-violet-200/80',
};

export function Badge({ className, variant = 'neutral', children, ...props }: BadgeProps) {
  return (
    <span
      className={clsx(
        'inline-flex items-center px-2 py-0.5 rounded-full text-xs font-medium border capitalize',
        VARIANTS[variant] ?? VARIANTS.neutral,
        className
      )}
      {...props}
    >
      {children}
    </span>
  );
}

/**
 * Map a lifecycle state string to its Badge variant.
 */
export function lifecycleStateToBadgeVariant(state: string): BadgeVariant {
  const mapping: Record<string, BadgeVariant> = {
    active: 'active',
    standby: 'standby',
    inactive: 'inactive',
    suspended: 'suspended',
    closed: 'closed',
    closure_pending: 'closure_pending',
    pending_activation: 'pending_activation',
    pending: 'pending',
    approved: 'approved',
    rejected: 'rejected',
    ready: 'ready',
    blocked: 'blocked',
    error: 'error',
  };
  return mapping[state] ?? 'neutral';
}
