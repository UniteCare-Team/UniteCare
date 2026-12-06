'use client';

import React from 'react';
import Link from 'next/link';
import { usePathname } from 'next/navigation';
import {
  Users,
  UserPlus,
  MailCheck,
  ShieldAlert,
  Sliders,
  LayoutDashboard,
  Building2,
  GitFork,
  FileText,
  Award,
  X,
} from 'lucide-react';
import { useAuth } from '@/lib/auth-context';

const navigationItems = [
  { name: 'Overview', href: '/overview', icon: LayoutDashboard },
  { name: 'Achievements', href: '/overview#achievements', icon: Award },
  { name: 'Onboarding Applications', href: '/applications', icon: FileText },
  { name: 'Branches', href: '/branches', icon: GitFork, requiredCapability: 'can_view_branches' as const },
  { name: 'Members & Volunteers', href: '/members', icon: UserPlus },
  { name: 'Organization Profile', href: '/profile', icon: Building2 },
  { name: 'Administrators', href: '/administrators', icon: Users },
  { name: 'Invitations', href: '/invitations', icon: MailCheck },
  { name: 'Ownership Workspace', href: '/ownership', icon: ShieldAlert },
  { name: 'Governance Policy', href: '/governance/policy', icon: Sliders },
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

  const filteredNavItems = navigationItems.filter((item) => {
    if (item.requiredCapability && organization?.capabilities) {
      return Boolean(organization.capabilities[item.requiredCapability]);
    }
    return true;
  });

  const pendingMembershipCount =
    dashboard?.operational_summary?.pending_membership_requests_count ?? 0;

  return (
    <aside className="w-64 bg-slate-900 text-slate-200 flex flex-col min-h-screen border-r border-slate-800 shrink-0 font-sans">
      <div className="p-6 border-b border-slate-800 flex items-center justify-between gap-2">
        <div className="flex items-center space-x-3">
          <div className="w-9 h-9 rounded-lg bg-teal-600 flex items-center justify-center text-white font-bold">
            <Building2 className="w-5 h-5 text-white" />
          </div>
          <div>
            <h1 className="text-base font-bold text-white tracking-wide">UniteCare</h1>
            <p className="text-xs text-slate-400">NGO Management Portal</p>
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

      <nav className="flex-1 p-4 space-y-1">
        <div className="px-3 py-2 text-xs font-semibold text-slate-400 uppercase tracking-wider">
          Management & Governance
        </div>
        {filteredNavItems.map((item) => {
          const baseHref = item.href.split('#')[0];
          const isActive =
            item.href === '/overview'
              ? pathname === '/overview'
              : item.href.includes('#')
                ? false
                : pathname.startsWith(baseHref);
          const Icon = item.icon;
          return (
            <Link
              key={item.name}
              href={item.href}
              onClick={onNavigate}
              className={`flex items-center justify-between px-3 py-2.5 rounded-lg text-sm font-medium transition-colors ${
                isActive
                  ? 'bg-teal-600 text-white shadow-sm'
                  : 'text-slate-300 hover:bg-slate-800 hover:text-white'
              }`}
            >
              <span className="flex items-center space-x-3">
                <Icon className={`w-4 h-4 ${isActive ? 'text-white' : 'text-slate-400'}`} />
                <span>{item.name}</span>
              </span>
              {item.href === '/administrators' && pendingMembershipCount > 0 && (
                <span className="px-2 py-0.5 text-[10px] font-bold rounded-full bg-amber-500 text-slate-950">
                  {pendingMembershipCount}
                </span>
              )}
            </Link>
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
            {organization?.name ? `${organization.name} Scoped` : 'Org Core & Governance Active'}
          </p>
        </div>
      </div>
    </aside>
  );
}
