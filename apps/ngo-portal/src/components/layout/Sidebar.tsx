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
  Mail,
  KeyRound,
  ShieldAlert,
  FileText,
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
      href: '/',
      icon: LayoutDashboard,
      active: pathname === '/',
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
    {
      name: 'Onboarding Applications',
      href: '/applications',
      icon: FileText,
      active: pathname.startsWith('/applications'),
    },
  ];

  const governanceNavItems = [
    {
      name: 'Administrators',
      href: '/administrators',
      icon: Users,
      active: pathname.startsWith('/administrators'),
    },
    {
      name: 'Invitations',
      href: '/invitations',
      icon: Mail,
      active: pathname.startsWith('/invitations'),
    },
    {
      name: 'Ownership & Transfers',
      href: '/ownership',
      icon: KeyRound,
      active: pathname.startsWith('/ownership'),
    },
    {
      name: 'Governance Policy',
      href: '/governance/policy',
      icon: ShieldAlert,
      active: pathname.startsWith('/governance/policy'),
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
                Current NGO
              </p>
              <h2 className="text-sm font-semibold text-white truncate mt-0.5">
                {organization?.display_name || organization?.name || 'Loading organization...'}
              </h2>
            </div>
            {organization?.verification_status && (
              <Badge
                variant={organization.verification_status === 'verified' ? 'success' : 'warning'}
                size="sm"
              >
                {organization.verification_status}
              </Badge>
            )}
          </div>
        </div>

        {/* Navigation List */}
        <nav className="flex-1 px-3 py-2 space-y-6 overflow-y-auto">
          {/* Main Navigation */}
          <div>
            <p className="px-3 text-[11px] font-semibold text-slate-500 uppercase tracking-wider mb-2">
              Organization Core
            </p>
            <ul className="space-y-1">
              {mainNavItems.map((item) => {
                const Icon = item.icon;
                return (
                  <li key={item.name}>
                    <Link
                      href={item.href}
                      onClick={onClose}
                      className={clsx(
                        'flex items-center gap-3 px-3 py-2 rounded-lg text-sm font-medium transition-colors',
                        item.active
                          ? 'bg-teal-500/10 text-teal-400 border border-teal-500/20'
                          : 'text-slate-400 hover:text-white hover:bg-slate-800/60'
                      )}
                    >
                      <Icon className="w-4 h-4 shrink-0" />
                      <span>{item.name}</span>
                    </Link>
                  </li>
                );
              })}
            </ul>
          </div>

          {/* Governance Navigation */}
          <div>
            <p className="px-3 text-[11px] font-semibold text-slate-500 uppercase tracking-wider mb-2">
              Governance & Access
            </p>
            <ul className="space-y-1">
              {governanceNavItems.map((item) => {
                const Icon = item.icon;
                return (
                  <li key={item.name}>
                    <Link
                      href={item.href}
                      onClick={onClose}
                      className={clsx(
                        'flex items-center gap-3 px-3 py-2 rounded-lg text-sm font-medium transition-colors',
                        item.active
                          ? 'bg-teal-500/10 text-teal-400 border border-teal-500/20'
                          : 'text-slate-400 hover:text-white hover:bg-slate-800/60'
                      )}
                    >
                      <Icon className="w-4 h-4 shrink-0" />
                      <span>{item.name}</span>
                    </Link>
                  </li>
                );
              })}
            </ul>
          </div>

          {/* Future Roadmap Modules */}
          <div>
            <p className="px-3 text-[11px] font-semibold text-slate-500 uppercase tracking-wider mb-2">
              Future Modules
            </p>
            <ul className="space-y-1">
              {futureModules.map((item) => {
                const Icon = item.icon;
                return (
                  <li key={item.name}>
                    <div className="flex items-center justify-between px-3 py-2 rounded-lg text-sm text-slate-600 cursor-not-allowed">
                      <div className="flex items-center gap-3">
                        <Icon className="w-4 h-4 shrink-0" />
                        <span>{item.name}</span>
                      </div>
                      <span className="text-[10px] font-semibold px-1.5 py-0.5 rounded bg-slate-800 text-slate-400 border border-slate-700">
                        {item.label}
                      </span>
                    </div>
                  </li>
                );
              })}
            </ul>
          </div>
        </nav>
      </aside>
    </>
  );
}
