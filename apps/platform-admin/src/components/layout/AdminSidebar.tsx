'use client';

import React from 'react';
import Link from 'next/link';
import { usePathname } from 'next/navigation';
import { clsx } from 'clsx';
import {
  LayoutDashboard,
  ShieldCheck,
  Building2,
  GitFork,
  Activity,
  ClipboardList,
  Database,
  Users,
  UserCheck,
  HeartHandshake,
  Package,
  DollarSign,
  MessageSquareWarning,
  Landmark,
  BarChart3,
  KeyRound,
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
  const { locale, t } = useLanguage();

  const coreSections = [
    {
      title: 'CORE OVERSIGHT',
      items: [
        {
          name: locale === 'en' ? 'Dashboard Overview' : t.nav_overview,
          href: '/admin/lifecycle/overview',
          icon: LayoutDashboard,
          active: pathname === '/admin/lifecycle/overview',
        },
        {
          name: locale === 'en' ? 'NGO Verification' : t.admin_nav_applications,
          href: '/applications',
          icon: ShieldCheck,
          active: pathname.startsWith('/applications'),
        },
      ],
    },
    {
      title: 'ORGANIZATION GOVERNANCE',
      items: [
        {
          name: locale === 'en' ? 'Registered NGOs' : t.admin_col_organization,
          href: '/admin/lifecycle/organizations',
          icon: Building2,
          active: pathname.startsWith('/admin/lifecycle/organizations'),
        },
        {
          name: locale === 'en' ? 'Branch Network' : t.nav_branches,
          href: '/admin/lifecycle/branches',
          icon: GitFork,
          active: pathname.startsWith('/admin/lifecycle/branches'),
        },
        {
          name: 'Lifecycle Scheduler',
          href: '/admin/lifecycle/scheduler',
          icon: Activity,
          active: pathname.startsWith('/admin/lifecycle/scheduler'),
        },
      ],
    },
    {
      title: 'SECURITY & DIAGNOSTICS',
      items: [
        {
          name: locale === 'en' ? 'Audit Logs' : t.admin_section_reviews_history,
          href: '/admin/lifecycle/audit',
          icon: ClipboardList,
          active: pathname.startsWith('/admin/lifecycle/audit'),
        },
        {
          name: 'System & Storage Health',
          href: '/admin/system/health',
          icon: Database,
          active: pathname.startsWith('/admin/system/health'),
        },
      ],
    },
    {
      title: 'PLATFORM DOMAINS (ROADMAP)',
      items: [
        {
          name: 'Volunteer Network',
          href: '/admin/modules/volunteers',
          icon: Users,
          active: pathname === '/admin/modules/volunteers',
        },
        {
          name: 'Social Workers & Reporters',
          href: '/admin/modules/field-reporters',
          icon: UserCheck,
          active: pathname === '/admin/modules/field-reporters',
        },
        {
          name: 'Community Needs',
          href: '/admin/modules/needs',
          icon: HeartHandshake,
          active: pathname === '/admin/modules/needs',
        },
        {
          name: 'Assistance Delivery',
          href: '/admin/modules/assistance',
          icon: HeartHandshake,
          active: pathname === '/admin/modules/assistance',
        },
        {
          name: 'Inventory Oversight',
          href: '/admin/modules/inventory',
          icon: Package,
          active: pathname === '/admin/modules/inventory',
        },
        {
          name: 'Financial Oversight',
          href: '/admin/modules/donations',
          icon: DollarSign,
          active: pathname === '/admin/modules/donations',
        },
        {
          name: 'Complaints & Disputes',
          href: '/admin/modules/complaints',
          icon: MessageSquareWarning,
          active: pathname === '/admin/modules/complaints',
        },
        {
          name: 'Government Coordination',
          href: '/admin/modules/government',
          icon: Landmark,
          active: pathname === '/admin/modules/government',
        },
        {
          name: 'Analytics & Reports',
          href: '/admin/modules/reports',
          icon: BarChart3,
          active: pathname === '/admin/modules/reports',
        },
        {
          name: 'Admin & Permissions',
          href: '/admin/modules/administrators',
          icon: KeyRound,
          active: pathname === '/admin/modules/administrators',
        },
      ],
    },
  ];

  return (
    <>
      {/* Mobile backdrop */}
      {isOpen && (
        <div
          className="fixed inset-0 bg-slate-950/70 backdrop-blur-sm z-40 lg:hidden"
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
        <div className="h-16 px-5 flex items-center justify-between border-b border-slate-800 bg-slate-900/90 flex-shrink-0">
          <Link href="/admin/lifecycle/overview" className="flex items-center gap-2.5">
            <div className="w-8 h-8 rounded-lg bg-violet-600/20 border border-violet-500/30 flex items-center justify-center">
              <ShieldCheck className="w-5 h-5 text-violet-400" />
            </div>
            <div>
              <span className="font-bold text-white text-sm tracking-tight">{t.platform_name}</span>
              <span className="block text-[9px] text-violet-400 font-semibold tracking-wider uppercase">
                {t.admin_portal_title}
              </span>
            </div>
          </Link>
          <button
            type="button"
            onClick={onClose}
            className="p-1 rounded-lg text-slate-400 hover:text-white hover:bg-slate-800 lg:hidden"
            aria-label="Close navigation"
          >
            <X className="w-5 h-5" />
          </button>
        </div>

        {/* Admin identity card */}
        <div className="p-3 mx-3 my-3 rounded-xl bg-slate-800/60 border border-slate-700/60 flex-shrink-0">
          <p className="text-[10px] font-semibold text-slate-400 uppercase tracking-wider">
            Signed in as
          </p>
          <p className="text-xs font-semibold text-white truncate mt-0.5">
            {session?.user_id ?? 'Platform Administrator'}
          </p>
          <div className="mt-1.5 flex items-center gap-1.5">
            <span className="w-1.5 h-1.5 rounded-full bg-emerald-400" />
            <span className="text-[10px] text-emerald-400 font-semibold tracking-wider">AAL2 SECURE</span>
          </div>
        </div>

        {/* Navigation list */}
        <nav aria-label="Sidebar" className="flex-1 px-3 py-1 space-y-4 overflow-y-auto custom-scrollbar">
          {coreSections.map((section) => (
            <div key={section.title} className="space-y-1">
              <p className="px-3 text-[9px] font-bold text-slate-400 uppercase tracking-widest">
                {section.title}
              </p>
              {section.items.map((item) => {
                const Icon = item.icon;
                return (
                  <Link
                    key={item.href}
                    href={item.href}
                    onClick={onClose}
                    className={clsx(
                      'flex items-center gap-2.5 px-3 py-1.5 rounded-lg text-xs font-medium transition-colors',
                      item.active
                        ? 'bg-violet-600 text-white shadow-sm'
                        : 'text-slate-300 hover:bg-slate-800 hover:text-white'
                    )}
                  >
                    <Icon
                      className={clsx('w-3.5 h-3.5 flex-shrink-0', item.active ? 'text-white' : 'text-slate-400')}
                    />
                    <span className="truncate">{item.name}</span>
                  </Link>
                );
              })}
            </div>
          ))}
        </nav>

        {/* Footer */}
        <div className="p-3 border-t border-slate-800 flex items-center justify-between bg-slate-900/90 flex-shrink-0">
          <span className="text-[10px] text-slate-400">UniteCare Platform v0.1.0</span>
          <button
            type="button"
            onClick={logout}
            title="Sign out of Platform Admin"
            className="flex items-center gap-1.5 px-2 py-1 rounded-lg text-xs font-medium text-slate-400 hover:text-rose-400 hover:bg-slate-800 transition-colors"
          >
            <LogOut className="w-3.5 h-3.5" />
            <span className="text-[11px]">{t.admin_nav_sign_out}</span>
          </button>
        </div>
      </aside>
    </>
  );
}
