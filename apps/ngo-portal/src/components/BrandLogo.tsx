'use client';

import React from 'react';

export const UNITECARE_SLOGAN = 'Connecting Needs. United Care.';

export interface BrandIconBadgeProps {
  size?: 'sm' | 'md' | 'lg';
  className?: string;
}

export function BrandIconBadge({ size = 'md', className = '' }: BrandIconBadgeProps) {
  const boxSize =
    size === 'sm' ? 'w-8 h-8 p-1 rounded-lg' : size === 'lg' ? 'w-12 h-12 p-1.5 rounded-2xl' : 'w-9 h-9 p-1 rounded-xl';
  const imgSize =
    size === 'sm' ? 'w-6 h-6' : size === 'lg' ? 'w-9 h-9' : 'w-7 h-7';

  return (
    <span
      className={`inline-flex items-center justify-center bg-white border border-slate-200/80 shadow-xs shrink-0 ${boxSize} ${className}`}
    >
      <img
        src="/images/unitecare-icon.png"
        alt="UniteCare logo"
        className={`${imgSize} object-contain`}
      />
    </span>
  );
}

export interface BrandLockupProps {
  onDark?: boolean;
  size?: 'sm' | 'md' | 'lg';
  className?: string;
}

export function BrandLockup({
  onDark = false,
  size = 'md',
  className = '',
}: BrandLockupProps) {
  const imgHeight =
    size === 'sm' ? 'h-8' : size === 'lg' ? 'h-12' : 'h-10';

  return (
    <span
      className={`inline-flex items-center shrink-0 ${
        onDark
          ? 'bg-white/95 rounded-xl px-2.5 py-1 shadow-sm border border-white/20'
          : ''
      } ${className}`}
    >
      <img
        src="/images/unitecare-logo-lockup.png"
        alt={`UniteCare — ${UNITECARE_SLOGAN}`}
        className={`${imgHeight} w-auto object-contain`}
      />
    </span>
  );
}
