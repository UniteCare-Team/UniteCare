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
  ClipboardList,
  Inbox,
  Layers,
  FileEdit,
  CheckSquare,
  CheckCircle2,
  Truck,
  UserCircle,
  LogOut,
  ArrowLeft,
  ShieldCheck,
  Sparkles,
  X,
} from 'lucide-react';
import { useAuth } from '@/lib/auth-context';
import { useLanguage } from '@/context/LanguageContext';
import { useOptionalOfficerWorkspace } from '@/lib/officer-context';
import { BrandIconBadge } from '@/components/BrandLogo';

interface NavItemConfig {
  id: string;
  labelKey: string;
  fallbackLabel: string;
  href: string;
  icon: React.ComponentType<{ className?: string }>;
  requiredCapability?: 'can_view_branches';
  moduleKey?: string;
  requireExplicitModuleEnabled?: boolean;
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
        fallbackLabel: 'Verified Needs Pool',
        href: '/needs/pool',
        icon: HeartHandshake,
        moduleKey: 'need_pool',
      },
      {
        id: 'reporter-submissions',
        labelKey: 'nav_reporter_submissions',
        fallbackLabel: 'Reporter Submissions',
        href: '/needs/reporter-submissions',
        icon: Inbox,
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
      {
        id: 'volunteer-assignments',
        labelKey: 'nav_volunteer_assignments',
        fallbackLabel: 'Volunteer Assignments',
        href: '/assignments',
        icon: ClipboardList,
        moduleKey: 'active_needs',
      },
      {
        id: 'deliveries-impact',
        labelKey: 'nav_deliveries_impact',
        fallbackLabel: 'Deliveries & Impact',
        href: '/deliveries',
        icon: Truck,
        moduleKey: 'active_needs',
      },
      {
        id: 'needs-officer-workspace',
        labelKey: 'nav_needs_officer_workspace',
        fallbackLabel: 'Needs Officer Workspace',
        href: '/officer/overview',
        icon: ShieldCheck,
        moduleKey: 'needs_officer_workspace',
        requireExplicitModuleEnabled: true,
      },
    ],
  },
  {
    id: 'operations',
    titleKey: 'nav_group_operations',
    fallbackTitle: 'Operations & Membership',
    items: [
      {
        id: 'members',
        labelKey: 'nav_members',
        fallbackLabel: 'Members & Volunteers',
        href: '/members',
        icon: Users,
      },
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
  const { organization, dashboard, logout } = useAuth();
  const { t } = useLanguage();
  const officerCtx = useOptionalOfficerWorkspace();

  const permittedModules = dashboard?.operational_summary?.permitted_modules ?? [];
  const moduleEnabledMap = new Map(permittedModules.map((m) => [m.key, m.enabled]));
  const userRoles = dashboard?.user?.roles ?? [];
  const isAdminRole = userRoles.some((r) =>
    ['ngo_owner', 'ngo_hq_admin', 'branch_admin', 'platform_admin'].includes(r)
  );
  const isDedicatedNeedsOfficer =
    userRoles.includes('needs_officer') && !isAdminRole;
  const isOfficerMode = pathname.startsWith('/officer') || isDedicatedNeedsOfficer;

  const isItemVisible = (item: NavItemConfig): boolean => {
    if (
      item.id === 'volunteer-assignments' &&
      userRoles.length > 0 &&
      !userRoles.some((r) =>
        [
          'ngo_owner',
          'ngo_hq_admin',
          'branch_admin',
          'department_operations_manager',
          'needs_officer',
          'field_coordinator',
          'platform_admin',
        ].includes(r)
      )
    ) {
      return false;
    }
    if (item.requiredCapability && organization?.capabilities) {
      if (!organization.capabilities[item.requiredCapability]) {
        return false;
      }
    }
    if (item.requireExplicitModuleEnabled && item.moduleKey) {
      return moduleEnabledMap.get(item.moduleKey) === true;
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

  if (isOfficerMode) {
    const canFullWorkspace =
      officerCtx?.context?.can_access_workspace ??
      (moduleEnabledMap.get('needs_officer_workspace') === true ||
        userRoles.includes('needs_officer'));
    const canApprovalQueue =
      officerCtx?.context?.can_access_approval_queue ??
      (canFullWorkspace || moduleEnabledMap.get('needs_officer_approvals') === true);
    const counts = officerCtx?.counts;

    const officerNavItems = [
      {
        id: 'officer-overview',
        label: t.nav_officer_overview || 'Overview',
        href: '/officer/overview',
        icon: LayoutDashboard,
        visible: canFullWorkspace,
        badge: 0,
      },
      {
        id: 'officer-ai-intake',
        label: 'AI Need Intake',
        href: '/officer/drafts/new?intake=ai',
        icon: Sparkles,
        visible: canFullWorkspace,
        badge: 0,
      },
      {
        id: 'officer-requests',
        label: t.nav_officer_requests || 'Need Requests',
        href: '/officer/requests',
        icon: ClipboardList,
        visible: canFullWorkspace,
        badge:
          (counts?.need_requests_pending_count ?? 0) +
          (counts?.need_requests_inquiry_count ?? 0),
      },
      {
        id: 'officer-submissions',
        label: t.nav_officer_submissions || 'Field Submissions',
        href: '/officer/submissions',
        icon: Inbox,
        visible: canFullWorkspace,
        badge: counts?.new_submissions_awaiting_review ?? 0,
      },
      {
        id: 'officer-groups',
        label: t.nav_officer_groups || 'Assessment Groups',
        href: '/officer/groups',
        icon: Layers,
        visible: canFullWorkspace,
        badge: 0,
      },
      {
        id: 'officer-drafts',
        label: t.nav_officer_drafts || 'Need Drafts',
        href: '/officer/drafts',
        icon: FileEdit,
        visible: canFullWorkspace,
        badge: counts?.drafts_in_progress ?? 0,
      },
      {
        id: 'officer-approvals',
        label: t.nav_officer_approvals || 'Approval Queue',
        href: '/officer/approvals',
        icon: CheckSquare,
        visible: canApprovalQueue,
        badge: counts?.needs_awaiting_approval ?? 0,
      },
      {
        id: 'officer-approved',
        label: 'Approved Needs / Archive',
        href: '/officer/approved',
        icon: CheckCircle2,
        visible: canFullWorkspace,
        badge: 0,
      },
    ].filter((item) => item.visible);

    const profileActive = pathname === '/officer/profile';

    return (
      <aside className="w-64 bg-slate-900 text-slate-200 flex flex-col min-h-screen border-r border-slate-800 shrink-0 font-sans">
        <div className="p-5 border-b border-slate-800 flex items-center justify-between gap-2">
          <div className="flex items-center space-x-3">
            <BrandIconBadge size="md" />
            <div>
              <h1 className="text-base font-bold text-white tracking-wide">
                {t.platform_name || 'UniteCare'}
              </h1>
              <p className="text-[11px] text-teal-300 font-medium">
                {t.nav_needs_officer_workspace || 'Needs Officer Workspace'}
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

        <nav
          className="flex-1 p-3.5 space-y-1 overflow-y-auto"
          aria-label="Needs Officer Workspace Navigation"
        >
          <div className="px-3 py-1.5 text-[11px] font-semibold text-slate-400 uppercase tracking-wider">
            Needs Operations
          </div>
          {officerNavItems.map((item) => {
            const isActive =
              item.href === '/officer/overview'
                ? pathname === '/officer' || pathname === '/officer/overview'
                : pathname === item.href || pathname.startsWith(`${item.href}/`);
            const Icon = item.icon;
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
                  <span className="truncate">{item.label}</span>
                </span>
                {item.badge > 0 && (
                  <span
                    data-testid={`sidebar-badge-${item.id}`}
                    className="px-2 py-0.5 text-[10px] font-bold rounded-full bg-amber-500 text-slate-950 shrink-0"
                  >
                    {item.badge}
                  </span>
                )}
              </Link>
            );
          })}

          <div className="pt-4 mt-4 border-t border-slate-800 space-y-1">
            <Link
              href="/officer/profile"
              onClick={onNavigate}
              aria-current={profileActive ? 'page' : undefined}
              data-testid="sidebar-link-officer-profile"
              className={`flex items-center space-x-3 px-3 py-2.5 rounded-lg text-sm font-medium transition-colors ${
                profileActive
                  ? 'bg-teal-600 text-white shadow-sm'
                  : 'text-slate-300 hover:bg-slate-800 hover:text-white'
              }`}
            >
              <UserCircle
                className={`w-4 h-4 shrink-0 ${profileActive ? 'text-white' : 'text-slate-400'}`}
              />
              <span>{t.nav_officer_profile || 'My Profile'}</span>
            </Link>

            {isAdminRole && (
              <Link
                href="/overview"
                onClick={onNavigate}
                data-testid="sidebar-link-back-ngo-portal"
                className="flex items-center space-x-3 px-3 py-2 rounded-lg text-xs font-medium text-slate-400 hover:bg-slate-800 hover:text-white transition-colors"
              >
                <ArrowLeft className="w-3.5 h-3.5 shrink-0" />
                <span>NGO Admin Portal</span>
              </Link>
            )}

            <button
              type="button"
              onClick={() => logout()}
              data-testid="sidebar-officer-logout"
              className="w-full flex items-center space-x-3 px-3 py-2.5 rounded-lg text-sm font-medium text-slate-300 hover:bg-rose-950/60 hover:text-rose-200 transition-colors"
            >
              <LogOut className="w-4 h-4 shrink-0 text-slate-400" />
              <span>Logout</span>
            </button>
          </div>
        </nav>

        <div className="p-4 border-t border-slate-800">
          <div className="p-3 rounded-lg bg-slate-800/60 border border-slate-700/50">
            <div className="flex items-center space-x-2">
              <span className="w-2 h-2 rounded-full bg-emerald-400"></span>
              <span className="text-xs font-medium text-slate-300">Restricted Workspace</span>
            </div>
            <p className="text-[11px] text-slate-400 mt-1 truncate">
              {organization?.display_name || organization?.name || 'Verified NGO'}
            </p>
          </div>
        </div>
      </aside>
    );
  }

  return (
    <aside className="w-64 bg-slate-900 text-slate-200 flex flex-col min-h-screen border-r border-slate-800 shrink-0 font-sans">
      <div className="p-6 border-b border-slate-800 flex items-center justify-between gap-2">
        <div className="flex items-center space-x-3">
          <BrandIconBadge size="md" />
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
