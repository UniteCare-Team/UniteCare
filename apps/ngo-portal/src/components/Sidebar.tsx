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
  FileText,
} from 'lucide-react';
import { useAuth } from '@/lib/auth-context';

const navigationItems = [
  { name: 'Overview', href: '/overview', icon: LayoutDashboard },
  { name: 'Onboarding Applications', href: '/applications', icon: FileText },
  { name: 'Branches', href: '/branches', icon: GitFork, requiredCapability: 'can_view_branches' as const },
  { name: 'Organization Profile', href: '/profile', icon: Building2 },
  { name: 'Administrators', href: '/administrators', icon: Users },
  { name: 'Invitations', href: '/invitations', icon: MailCheck },
  { name: 'Ownership Workspace', href: '/ownership', icon: ShieldAlert },
  { name: 'Governance Policy', href: '/governance/policy', icon: Sliders },
];

export function Sidebar() {
  const rawPathname = usePathname();
  const pathname = rawPathname || '/';
  const { organization } = useAuth();

  const filteredNavItems = navigationItems.filter((item) => {
    if (item.requiredCapability && organization?.capabilities) {
      return Boolean(organization.capabilities[item.requiredCapability]);
    }
    return true;
  });

  return (
    <aside className="w-64 bg-slate-900 text-slate-200 flex flex-col min-h-screen border-r border-slate-800 shrink-0 font-sans">
      <div className="p-6 border-b border-slate-800 flex items-center space-x-3">
        <div className="w-9 h-9 rounded-lg bg-teal-600 flex items-center justify-center text-white font-bold">
          <Building2 className="w-5 h-5 text-white" />
        </div>
        <div>
          <h1 className="text-base font-bold text-white tracking-wide">UniteCare</h1>
          <p className="text-xs text-slate-400">NGO Management Portal</p>
        </div>
      </div>

      <nav className="flex-1 p-4 space-y-1">
        <div className="px-3 py-2 text-xs font-semibold text-slate-400 uppercase tracking-wider">
          Management & Governance
        </div>
        {filteredNavItems.map((item) => {
          const isActive = item.href === '/overview' ? pathname === '/overview' : pathname.startsWith(item.href);
          const Icon = item.icon;
          return (
            <Link
              key={item.name}
              href={item.href}
              className={`flex items-center space-x-3 px-3 py-2.5 rounded-lg text-sm font-medium transition-colors ${
                isActive
                  ? 'bg-teal-600 text-white shadow-sm'
                  : 'text-slate-300 hover:bg-slate-800 hover:text-white'
              }`}
            >
              <Icon className={`w-4 h-4 ${isActive ? 'text-white' : 'text-slate-400'}`} />
              <span>{item.name}</span>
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
          <p className="text-[11px] text-slate-400 mt-1">
            {organization?.name ? `${organization.name} Scoped` : 'Org Core & Governance Active'}
          </p>
        </div>
      </div>
    </aside>
  );
}
