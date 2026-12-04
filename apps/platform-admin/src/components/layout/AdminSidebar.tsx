'use client';

import React from 'react';
import Link from 'next/link';
import { usePathname } from 'next/navigation';
import { clsx } from 'clsx';
import {
  LayoutDashboard,
  Activity,
  Building2,
  GitFork,
  ClipboardList,
  ShieldCheck,
  X,
  LogOut,
} from 'lucide-react';
import { useAdminAuth } from '@/lib/admin-auth-context';
import { useLanguage } from '@/context/LanguageContext';

interface AdminSidebarProps {
  isOpen: boolean;
  onClose: () => void;
}

export function AdminSidebar({ isOpen, onClose }: AdminSidebarProps) {
  const pathname = usePathname();
  const { session, logout } = useAdminAuth();
  const { t } = useLanguage();

  const navItems = [
    {
      name: t.nav_overview,
      href: '/admin/lifecycle/overview',
      icon: LayoutDashboard,
      active: pathname === '/admin/lifecycle/overview',
    },
    {
      name: t.admin_col_organization,
      href: '/admin/lifecycle/organizations',
      icon: Building2,
      active: pathname.startsWith('/admin/lifecycle/organizations'),
    },
    {
      name: t.nav_branches,
      href: '/admin/lifecycle/branches',
      icon: GitFork,
      active: pathname.startsWith('/admin/lifecycle/branches'),
    },
    {
      name: t.admin_section_reviews_history,
      href: '/admin/lifecycle/audit',
      icon: ClipboardList,
      active: pathname.startsWith('/admin/lifecycle/audit'),
    },
  ];

  return (
    <>
      {/* Mobile backdrop */}
      {isOpen && (
        <div
          className="fixed inset-0 bg-slate-950/60 backdrop-blur-sm z-40 lg:hidden"
          onClick={onClose}
          aria-hidden="true"
        />
      )}

      <aside
        className={clsx(
          'fixed top-0 bottom-0 left-0 z-50 w-64 bg-slate-900 border-r border-slate-800 flex flex-col transition-transform duration-200 ease-in-out lg:translate-x-0',
          isOpen ? 'translate-x-0' : '-translate-x-full'
        )}
      >
        {/* Brand */}
        <div className="h-16 px-6 flex items-center justify-between border-b border-slate-800">
          <Link href="/admin/lifecycle/overview" className="flex items-center gap-2.5">
            <div className="w-8 h-8 rounded-lg bg-violet-500/10 border border-violet-500/30 flex items-center justify-center">
              <ShieldCheck className="w-5 h-5 text-violet-400" />
            </div>
            <div>
              <span className="font-bold text-white text-base tracking-tight">UniteCare</span>
              <span className="block text-[10px] text-violet-400/90 font-medium tracking-wide uppercase">
                Platform Admin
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

        {/* Admin identity card */}
        <div className="p-4 mx-3 my-3 rounded-xl bg-slate-800/60 border border-slate-700/60">
          <p className="text-[11px] font-semibold text-slate-400 uppercase tracking-wider">
            Signed in as
          </p>
          <p className="text-xs font-semibold text-white truncate mt-0.5">
            {session?.user_id ?? 'Platform Administrator'}
          </p>
          <div className="mt-1.5 flex items-center gap-1.5">
            <span className="w-1.5 h-1.5 rounded-full bg-violet-400" />
            <span className="text-[10px] text-violet-400 font-medium">PLATFORM ADMIN</span>
          </div>
        </div>

        {/* Navigation */}
        <nav className="flex-1 px-3 py-2 space-y-1 overflow-y-auto">
          <p className="px-3 text-[10px] font-semibold text-slate-400 uppercase tracking-wider mb-2">
            NGO Onboarding
          </p>
          <Link
            href="/applications"
            onClick={onClose}
            className={clsx(
              'flex items-center gap-3 px-3 py-2 rounded-lg text-xs font-medium transition-colors mb-4',
              pathname.startsWith('/applications')
                ? 'bg-violet-600 text-white shadow-sm'
                : 'text-slate-300 hover:bg-slate-800 hover:text-white'
            )}
          >
            <ShieldCheck
              className={clsx(
                'w-4 h-4',
                pathname.startsWith('/applications') ? 'text-white' : 'text-slate-400'
              )}
            />
            <span>{t.admin_nav_applications}</span>
          </Link>

          <p className="px-3 text-[10px] font-semibold text-slate-400 uppercase tracking-wider mb-2">
            {t.admin_nav_lifecycle}
          </p>
          {navItems.map((item) => {
            const Icon = item.icon;
            return (
              <Link
                key={item.name}
                href={item.href}
                onClick={onClose}
                className={clsx(
                  'flex items-center gap-3 px-3 py-2 rounded-lg text-xs font-medium transition-colors',
                  item.active
                    ? 'bg-violet-600 text-white shadow-sm'
                    : 'text-slate-300 hover:bg-slate-800 hover:text-white'
                )}
              >
                <Icon
                  className={clsx('w-4 h-4', item.active ? 'text-white' : 'text-slate-400')}
                />
                <span>{item.name}</span>
              </Link>
            );
          })}

          <div className="pt-6">
            <p className="px-3 text-[10px] font-semibold text-slate-500 uppercase tracking-wider mb-2">
              Scheduler
            </p>
            <Link
              href="/admin/lifecycle/scheduler"
              onClick={onClose}
              className={clsx(
                'flex items-center gap-3 px-3 py-2 rounded-lg text-xs font-medium transition-colors',
                pathname.startsWith('/admin/lifecycle/scheduler')
                  ? 'bg-violet-600 text-white shadow-sm'
                  : 'text-slate-300 hover:bg-slate-800 hover:text-white'
              )}
            >
              <Activity
                className={clsx(
                  'w-4 h-4',
                  pathname.startsWith('/admin/lifecycle/scheduler') ? 'text-white' : 'text-slate-400'
                )}
              />
              <span>Scheduler Control</span>
            </Link>
          </div>
        </nav>

        {/* Footer */}
        <div className="p-4 border-t border-slate-800 flex items-center justify-between">
          <span className="text-[11px] text-slate-500">UniteCare v0.1.0 (WP6-D)</span>
          <button
            onClick={logout}
            title="Sign out"
            className="p-1.5 rounded-lg text-slate-400 hover:text-rose-400 hover:bg-slate-800 transition-colors"
            aria-label="Sign out"
          >
            <LogOut className="w-3.5 h-3.5" />
          </button>
        </div>
      </aside>
    </>
  );
}
