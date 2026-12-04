'use client';

import React from 'react';
import Link from 'next/link';
import { usePathname } from 'next/navigation';
import {
  Users,
  MailCheck,
  ShieldAlert,
  Sliders,
  LayoutDashboard,
  Building2,
  GitFork,
  UserPlus,
  Award,
  HeartHandshake,
  ClipboardCheck,
  X,
} from 'lucide-react';
import { useAuth } from '@/lib/auth-context';
import { useLanguage } from '@/context/LanguageContext';

interface NavItemConfig {
  id: string;
  labelKey: string;
  fallbackLabel: string;
  href: string;
  icon: React.ComponentType<{ className?: string }>;
  requiredCapability?: 'can_view_branches';
  moduleKey?: string;
  badgeType?: 'pending_membership' | 'active_needs';
}

interface NavGroupConfig {
  id: string;
  titleKey: string;
  fallbackTitle: string;
  items: NavItemConfig[];
}

const NAVIGATION_GROUPS: NavGroupConfig[] = [
  {
    id: 'workspace',
    titleKey: 'nav_group_workspace',
    fallbackTitle: 'Organization',
    items: [
      {
        id: 'overview',
        labelKey: 'nav_overview',
        fallbackLabel: 'Overview',
        href: '/overview',
        icon: LayoutDashboard,
      },
      {
        id: 'profile',
        labelKey: 'nav_profile',
        fallbackLabel: 'Organization Profile',
        href: '/profile',
        icon: Building2,
      },
      {
        id: 'achievements',
        labelKey: 'nav_achievements',
        fallbackLabel: 'Achievements',
        href: '/achievements',
        icon: Award,
        moduleKey: 'achievements',
      },
    ],
  },
  {
    id: 'needs',
    titleKey: 'nav_group_needs',
    fallbackTitle: 'Needs',
    items: [
      {
        id: 'need-pool',
        labelKey: 'nav_need_pool',
        fallbackLabel: 'Need Pool',
        href: '/needs/pool',
        icon: HeartHandshake,
        moduleKey: 'need_pool',
      },
      {
        id: 'active-needs',
        labelKey: 'nav_active_needs',
        fallbackLabel: 'My Active Needs',
        href: '/needs/active',
        icon: ClipboardCheck,
        moduleKey: 'active_needs',
        badgeType: 'active_needs',
      },
    ],
  },
  {
    id: 'operations',
    titleKey: 'nav_group_operations',
    fallbackTitle: 'Operations & Membership',
    items: [
      {
        id: 'membership-requests',
        labelKey: 'nav_membership_requests',
        fallbackLabel: 'Membership Requests',
        href: '/membership-requests',
        icon: UserPlus,
        moduleKey: 'membership_requests',
        badgeType: 'pending_membership',
      },
      {
        id: 'branches',
        labelKey: 'nav_branches',
        fallbackLabel: 'Branches',
        href: '/branches',
        icon: GitFork,
        requiredCapability: 'can_view_branches',
        moduleKey: 'branches',
      },
    ],
  },
  {
    id: 'governance',
    titleKey: 'nav_group_governance',
    fallbackTitle: 'Governance',
    items: [
      {
        id: 'administrators',
        labelKey: 'nav_administrators',
        fallbackLabel: 'Administrators',
        href: '/administrators',
        icon: Users,
        moduleKey: 'administrators',
      },
      {
        id: 'invitations',
        labelKey: 'nav_invitations',
        fallbackLabel: 'Invitations',
        href: '/invitations',
        icon: MailCheck,
        moduleKey: 'governance',
      },
      {
        id: 'ownership',
        labelKey: 'nav_ownership',
        fallbackLabel: 'Ownership',
        href: '/ownership',
        icon: ShieldAlert,
        moduleKey: 'governance',
      },
      {
        id: 'governance-policy',
        labelKey: 'nav_governance_policy',
        fallbackLabel: 'Governance Policy',
        href: '/governance/policy',
        icon: Sliders,
        moduleKey: 'governance',
      },
    ],
  },
];

export interface SidebarProps {
  onNavigate?: () => void;
  showCloseButton?: boolean;
  onClose?: () => void;
}

export function Sidebar({ onNavigate, showCloseButton = false, onClose }: SidebarProps = {}) {
  const rawPathname = usePathname();
  const pathname = rawPathname || '/';
  const { organization, dashboard } = useAuth();
  const { t } = useLanguage();

  const permittedModules = dashboard?.operational_summary?.permitted_modules ?? [];
  const moduleEnabledMap = new Map(permittedModules.map((m) => [m.key, m.enabled]));

  const isItemVisible = (item: NavItemConfig): boolean => {
    if (item.requiredCapability && organization?.capabilities) {
      if (!organization.capabilities[item.requiredCapability]) {
        return false;
      }
    }
    if (item.moduleKey && moduleEnabledMap.has(item.moduleKey)) {
      if (!moduleEnabledMap.get(item.moduleKey)) {
        return false;
      }
    }
    return true;
  };

  const pendingMembershipCount =
    dashboard?.operational_summary?.pending_membership_requests_count ?? 0;
  const activeNeedsCount = dashboard?.operational_summary?.active_needs_count ?? 0;

  return (
    <aside className="w-64 bg-slate-900 text-slate-200 flex flex-col min-h-screen border-r border-slate-800 shrink-0 font-sans">
      <div className="p-6 border-b border-slate-800 flex items-center justify-between gap-2">
        <div className="flex items-center space-x-3">
          <div className="w-9 h-9 rounded-lg bg-teal-600 flex items-center justify-center text-white font-bold">
            <Building2 className="w-5 h-5 text-white" />
          </div>
          <div>
            <h1 className="text-base font-bold text-white tracking-wide">
              {t.platform_name || 'UniteCare'}
            </h1>
            <p className="text-xs text-slate-400">
              {t.header_portal_subtitle || 'NGO Management Portal'}
            </p>
          </div>
        </div>
        {showCloseButton && onClose && (
          <button
            type="button"
            onClick={onClose}
            aria-label="Close navigation menu"
            className="p-1.5 rounded-lg text-slate-400 hover:text-white hover:bg-slate-800 transition-colors"
          >
            <X className="w-5 h-5" />
          </button>
        )}
      </div>

      <nav className="flex-1 p-4 space-y-5 overflow-y-auto" aria-label="NGO Workspace Navigation">
        {NAVIGATION_GROUPS.map((group) => {
          const visibleItems = group.items.filter(isItemVisible);
          if (visibleItems.length === 0) return null;

          return (
            <div key={group.id} className="space-y-1">
              <div className="px-3 py-1.5 text-[11px] font-semibold text-slate-400 uppercase tracking-wider">
                {t[group.titleKey] || group.fallbackTitle}
              </div>
              {visibleItems.map((item) => {
                const isActive =
                  item.href === '/overview'
                    ? pathname === '/overview'
                    : pathname === item.href || pathname.startsWith(`${item.href}/`);
                const Icon = item.icon;
                const label = t[item.labelKey] || item.fallbackLabel;

                return (
                  <Link
                    key={item.id}
                    href={item.href}
                    onClick={onNavigate}
                    aria-current={isActive ? 'page' : undefined}
                    data-testid={`sidebar-link-${item.id}`}
                    className={`flex items-center justify-between px-3 py-2.5 rounded-lg text-sm font-medium transition-colors ${
                      isActive
                        ? 'bg-teal-600 text-white shadow-sm'
                        : 'text-slate-300 hover:bg-slate-800 hover:text-white'
                    }`}
                  >
                    <span className="flex items-center space-x-3 min-w-0">
                      <Icon className={`w-4 h-4 shrink-0 ${isActive ? 'text-white' : 'text-slate-400'}`} />
                      <span className="truncate">{label}</span>
                    </span>
                    {item.badgeType === 'pending_membership' && pendingMembershipCount > 0 && (
                      <span
                        data-testid="sidebar-pending-membership-badge"
                        className="px-2 py-0.5 text-[10px] font-bold rounded-full bg-amber-500 text-slate-950 shrink-0"
                      >
                        {pendingMembershipCount}
                      </span>
                    )}
                    {item.badgeType === 'active_needs' && activeNeedsCount > 0 && (
                      <span
                        data-testid="sidebar-active-needs-badge"
                        className="px-2 py-0.5 text-[10px] font-bold rounded-full bg-teal-400/20 text-teal-200 border border-teal-400/40 shrink-0"
                      >
                        {activeNeedsCount}
                      </span>
                    )}
                  </Link>
                );
              })}
            </div>
          );
        })}
      </nav>

      <div className="p-4 border-t border-slate-800">
        <div className="p-3 rounded-lg bg-slate-800/60 border border-slate-700/50">
          <div className="flex items-center space-x-2">
            <span className="w-2 h-2 rounded-full bg-emerald-400 animate-pulse"></span>
            <span className="text-xs font-medium text-slate-300">UniteCare Core</span>
          </div>
          <p className="text-[11px] text-slate-400 mt-1 truncate">
            {organization?.name
              ? `${organization.name}`
              : t.sidebar_footer_note || 'Capability-scoped NGO workspace'}
          </p>
        </div>
      </div>
    </aside>
  );
}
