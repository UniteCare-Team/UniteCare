/**
 * UniteCare Mobile Shared UI Foundation
 */

import React, { useEffect, useState } from 'react';

export interface MobileButtonProps {
  label?: string;
  children?: React.ReactNode;
  onPress?: () => void;
  onClick?: () => void;
  type?: 'button' | 'submit' | 'reset';
  disabled?: boolean;
  loading?: boolean;
  variant?: 'primary' | 'secondary' | 'danger';
}

export function MobileButton({
  label,
  children,
  onPress,
  onClick,
  type = 'button',
  disabled = false,
  loading = false,
  variant = 'primary',
}: MobileButtonProps) {
  const baseStyle =
    'w-full py-3.5 px-4 rounded-xl font-semibold text-center text-sm shadow-sm transition-opacity flex items-center justify-center space-x-2';
  const variantStyles = {
    primary: 'bg-[#0d9488] text-white active:opacity-90',
    secondary: 'bg-[#1e293b] text-white active:opacity-90',
    danger: 'bg-rose-600 text-white active:opacity-90',
  };

  return (
    <button
      type={type}
      onClick={onClick || onPress}
      disabled={disabled || loading}
      className={`${baseStyle} ${variantStyles[variant]} ${
        disabled ? 'opacity-50 cursor-not-allowed' : ''
      }`}
    >
      {loading ? <span>Please wait...</span> : <span>{children ?? label}</span>}
    </button>
  );
}

export interface CountdownTimerProps {
  initialSeconds: number;
  onTimeout?: () => void;
  onComplete?: () => void;
  formatText?: (seconds: number) => string;
}

export function CountdownTimer({
  initialSeconds,
  onTimeout,
  onComplete,
  formatText,
}: CountdownTimerProps) {
  const [seconds, setSeconds] = useState(initialSeconds);
  const handleDone = onComplete || onTimeout;

  useEffect(() => {
    if (seconds <= 0) {
      if (handleDone) handleDone();
      return;
    }
    const timer = setInterval(() => {
      setSeconds((prev: number) => {
        if (prev <= 1) {
          clearInterval(timer);
          if (handleDone) handleDone();
          return 0;
        }
        return prev - 1;
      });
    }, 1000);

    return () => clearInterval(timer);
  }, [seconds, handleDone]);

  if (seconds <= 0) {
    return null;
  }

  return (
    <div className="text-xs font-semibold text-slate-500">
      {formatText ? formatText(seconds) : `Resend in ${seconds}s`}
    </div>
  );
}
