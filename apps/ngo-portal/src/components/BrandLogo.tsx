'use client';

import React from 'react';

export const UNITECARE_SLOGAN = 'Connecting Needs. United Care.';

export interface BrandIconBadgeProps {
  size?: 'sm' | 'md' | 'lg';
  onDark?: boolean;
  className?: string;
}

export function BrandIconBadge({
  size = 'md',
  onDark = false,
  className = '',
}: BrandIconBadgeProps) {
  const boxSize =
    size === 'sm' ? 'w-8 h-8 rounded-lg' : size === 'lg' ? 'w-11 h-11 rounded-xl' : 'w-9 h-9 rounded-xl';
  const imgSize =
    size === 'sm' ? 'w-7 h-7' : size === 'lg' ? 'w-10 h-10' : 'w-8 h-8';

  if (onDark) {
    return (
      <span className={`inline-flex items-center justify-center shrink-0 ${boxSize} ${className}`}>
        <img
          src="/images/unitecare-icon-dark.png"
          alt="UniteCare logo"
          className={`${imgSize} object-contain`}
        />
      </span>
    );
  }

  return (
    <span
      className={`inline-flex items-center justify-center bg-white border border-slate-200/80 shadow-xs shrink-0 p-1 ${boxSize} ${className}`}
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
    size === 'sm' ? 'h-9' : size === 'lg' ? 'h-12' : 'h-10';

  return (
    <span className={`inline-flex items-center shrink-0 ${className}`}>
      <img
        src={onDark ? '/images/unitecare-logo-lockup-dark.png' : '/images/unitecare-logo-lockup.png'}
        alt={`UniteCare — ${UNITECARE_SLOGAN}`}
        className={`${imgHeight} w-auto object-contain`}
      />
    </span>
  );
}
