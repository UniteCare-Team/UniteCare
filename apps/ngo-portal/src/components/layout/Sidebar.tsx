'use client';

import React from 'react';
import Link from 'next/link';
import { usePathname } from 'next/navigation';
import { clsx } from 'clsx';
import {
  LayoutDashboard,
  GitFork,
  Building2,
  Users,
  Package,
  HeartHandshake,
  ShieldCheck,
  X,
} from 'lucide-react';
import { useAuth } from '@/lib/auth-context';
import { Badge } from '@/components/ui/Badge';

interface SidebarProps {
  isOpen: boolean;
  onClose: () => void;
}

export function Sidebar({ isOpen, onClose }: SidebarProps) {
  const pathname = usePathname();
  const { organization } = useAuth();

  const mainNavItems = [
    {
      name: 'HQ Dashboard',
      href: '/overview',
      icon: LayoutDashboard,
      active: pathname === '/overview',
    },
    {
      name: 'Branch Directory',
      href: '/branches',
      icon: GitFork,
      active: pathname.startsWith('/branches'),
    },
    {
      name: 'Organization Profile',
      href: '/profile',
      icon: Building2,
      active: pathname === '/profile',
    },
  ];

  const futureModules = [
    { name: 'Volunteer Dispatch', icon: Users, label: 'WP7' },
    { name: 'Resource Inventory', icon: Package, label: 'WP8' },
    { name: 'Community Needs', icon: HeartHandshake, label: 'WP9' },
  ];

  return (
    <>
      {/* Mobile Backdrop */}
      {isOpen && (
        <div
          className="fixed inset-0 bg-slate-950/60 backdrop-blur-sm z-40 lg:hidden"
          onClick={onClose}
          aria-hidden="true"
        />
      )}

      {/* Sidebar Container */}
      <aside
        className={clsx(
          'fixed top-0 bottom-0 left-0 z-50 w-64 bg-slate-900 border-r border-slate-800 flex flex-col transition-transform duration-200 ease-in-out lg:translate-x-0',
          isOpen ? 'translate-x-0' : '-translate-x-full'
        )}
      >
        {/* Brand Header */}
        <div className="h-16 px-6 flex items-center justify-between border-b border-slate-800">
          <Link href="/" className="flex items-center gap-2.5">
            <div className="w-8 h-8 rounded-lg bg-teal-500/10 border border-teal-500/30 flex items-center justify-center text-teal-400">
              <ShieldCheck className="w-5 h-5 text-teal-400" />
            </div>
            <div>
              <span className="font-bold text-white text-base tracking-tight">UniteCare</span>
              <span className="block text-[10px] text-teal-400/90 font-medium tracking-wide uppercase">
                NGO Portal
              </span>
            </div>
          </Link>
          <button
            onClick={onClose}
            className="p-1 rounded-lg text-slate-400 hover:text-white hover:bg-slate-800 lg:hidden"
            aria-label="Close navigation"
          >
            <X className="w-5 h-5" />
          </button>
        </div>

        {/* Current Organization Context Card */}
        <div className="p-4 mx-3 my-3 rounded-xl bg-slate-800/60 border border-slate-700/60">
          <div className="flex items-start justify-between gap-2">
            <div className="min-w-0 flex-1">
              <p className="text-[11px] font-semibold text-slate-400 uppercase tracking-wider">
                Organization Context
              </p>
              <h4 className="text-xs font-semibold text-white truncate mt-0.5">
                {organization?.display_name || organization?.name || 'Loading organization...'}
              </h4>
            </div>
            {organization && (
              <Badge
                variant={organization.verification_status as any}
                className="text-[10px] px-1.5 py-0"
              >
                {organization.verification_status}
              </Badge>
            )}
          </div>
          {organization?.city && (
            <p className="text-[11px] text-slate-400 mt-1 truncate">
              HQ: {organization.city}, {organization.country_code || ''}
            </p>
          )}
        </div>

        {/* Navigation Section */}
        <nav className="flex-1 px-3 py-2 space-y-1 overflow-y-auto">
          <p className="px-3 text-[10px] font-semibold text-slate-400 uppercase tracking-wider mb-2">
            Core Management
          </p>
          {mainNavItems.map((item) => {
            const Icon = item.icon;
            return (
              <Link
                key={item.name}
                href={item.href}
                onClick={onClose}
                className={clsx(
                  'flex items-center gap-3 px-3 py-2 rounded-lg text-xs font-medium transition-colors',
                  item.active
                    ? 'bg-teal-600 text-white shadow-sm'
                    : 'text-slate-300 hover:bg-slate-800 hover:text-white'
                )}
              >
                <Icon className={clsx('w-4 h-4', item.active ? 'text-white' : 'text-slate-400')} />
                <span>{item.name}</span>
              </Link>
            );
          })}

          <div className="pt-6">
            <p className="px-3 text-[10px] font-semibold text-slate-500 uppercase tracking-wider mb-2">
              Future Modules
            </p>
            {futureModules.map((item) => {
              const Icon = item.icon;
              return (
                <div
                  key={item.name}
                  className="flex items-center justify-between px-3 py-2 rounded-lg text-xs font-medium text-slate-500 cursor-not-allowed select-none"
                  title="Coming in future work packages"
                >
                  <div className="flex items-center gap-3">
                    <Icon className="w-4 h-4 text-slate-600" />
                    <span>{item.name}</span>
                  </div>
                  <span className="text-[10px] bg-slate-800 text-slate-400 px-1.5 py-0.5 rounded border border-slate-700/60 font-mono">
                    {item.label}
                  </span>
                </div>
              );
            })}
          </div>
        </nav>

        {/* Footer Info */}
        <div className="p-4 border-t border-slate-800 text-[11px] text-slate-500 flex items-center justify-between">
          <span>UniteCare v0.1.0 (WP6-A)</span>
          <span className="w-2 h-2 rounded-full bg-emerald-500" title="API Connected" />
        </div>
      </aside>
    </>
  );
}
