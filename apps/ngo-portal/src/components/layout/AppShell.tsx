'use client';

import React from 'react';

interface AppShellProps {
  children: React.ReactNode;
  breadcrumbs?: Array<{ label: string; href?: string }>;
}

export function AppShell({ children }: AppShellProps) {
  return <div className="space-y-6 max-w-7xl mx-auto">{children}</div>;
}
