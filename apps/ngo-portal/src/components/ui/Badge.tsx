'use client';

import React from 'react';
import { clsx } from 'clsx';

export type BadgeVariant =
  | 'active'
  | 'standby'
  | 'temporarily_closed'
  | 'inactive'
  | 'verified'
  | 'pending'
  | 'unverified'
  | 'rejected'
  | 'neutral'
  | 'primary'
  | 'success'
  | 'warning';

export interface BadgeProps extends React.HTMLAttributes<HTMLSpanElement> {
  variant?: BadgeVariant;
  size?: 'sm' | 'md' | 'lg';
}

export function Badge({ className, variant = 'neutral', size = 'md', children, ...props }: BadgeProps) {
  const variants: Record<BadgeVariant, string> = {
    active: 'bg-emerald-50 text-emerald-700 border-emerald-200/80',
    verified: 'bg-emerald-50 text-emerald-700 border-emerald-200/80',
    success: 'bg-emerald-50 text-emerald-700 border-emerald-200/80',
    standby: 'bg-amber-50 text-amber-700 border-amber-200/80',
    pending: 'bg-amber-50 text-amber-700 border-amber-200/80',
    warning: 'bg-amber-50 text-amber-700 border-amber-200/80',
    temporarily_closed: 'bg-orange-50 text-orange-700 border-orange-200/80',
    inactive: 'bg-slate-100 text-slate-600 border-slate-200',
    unverified: 'bg-slate-100 text-slate-600 border-slate-200',
    rejected: 'bg-rose-50 text-rose-700 border-rose-200/80',
    neutral: 'bg-slate-100 text-slate-700 border-slate-200',
    primary: 'bg-teal-50 text-teal-700 border-teal-200/80',
  };

  return (
    <span
      className={clsx(
        'inline-flex items-center px-2 py-0.5 rounded-full text-xs font-medium border capitalize',
        variants[variant] || variants.neutral,
        className
      )}
      {...props}
    >
      {children}
    </span>
  );
}
