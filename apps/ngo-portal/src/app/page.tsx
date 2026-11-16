'use client';

import React from 'react';
import Link from 'next/link';
import {
  Users,
  MailCheck,
  ShieldAlert,
  ArrowRight,
  ShieldCheck,
  CheckCircle2,
  Building2,
  GitFork,
} from 'lucide-react';
import { DEMO_CONTEXT } from '@/lib/api';
import { useAuth } from '@/lib/auth-context';

export default function OverviewPage() {
  const { organization } = useAuth();
  const orgName = organization?.display_name || organization?.name || DEMO_CONTEXT.currentOrgName;

  return (
    <div className="space-y-6 max-w-7xl mx-auto">
      {/* Title */}
      <div>
        <h1 className="text-2xl font-bold text-slate-900">
          Organization Overview & Governance
        </h1>
        <p className="text-sm text-slate-500 mt-1">
          Operational organization core, branch network, and governance lifecycle for{' '}
          <span className="font-semibold text-slate-700">{orgName}</span>
        </p>
      </div>

      {/* Metric Cards */}
      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-5">
        <div className="bg-white p-5 rounded-xl border border-slate-200 shadow-sm">
          <div className="flex items-center justify-between">
            <div>
              <p className="text-xs font-semibold text-slate-500 uppercase tracking-wider">
                Branch Directory
              </p>
              <p className="text-2xl font-bold text-slate-900 mt-1">Active</p>
            </div>
            <div className="w-10 h-10 rounded-lg bg-teal-50 text-teal-600 flex items-center justify-center">
              <GitFork className="w-5 h-5" />
            </div>
          </div>
          <div className="mt-4 pt-3 border-t border-slate-100 flex items-center justify-between text-xs">
            <span className="text-slate-500">Regional Operations</span>
            <Link
              href="/branches"
              className="text-teal-600 font-semibold hover:text-teal-700 flex items-center space-x-1"
            >
              <span>Manage Branches</span>
              <ArrowRight className="w-3.5 h-3.5" />
            </Link>
          </div>
        </div>

        <div className="bg-white p-5 rounded-xl border border-slate-200 shadow-sm">
          <div className="flex items-center justify-between">
            <div>
              <p className="text-xs font-semibold text-slate-500 uppercase tracking-wider">
                Organization Profile
              </p>
              <p className="text-2xl font-bold text-slate-900 mt-1">HQ Core</p>
            </div>
            <div className="w-10 h-10 rounded-lg bg-sky-50 text-sky-600 flex items-center justify-center">
              <Building2 className="w-5 h-5" />
            </div>
          </div>
          <div className="mt-4 pt-3 border-t border-slate-100 flex items-center justify-between text-xs">
            <span className="text-slate-500">Legal & Verification</span>
            <Link
              href="/profile"
              className="text-teal-600 font-semibold hover:text-teal-700 flex items-center space-x-1"
            >
              <span>View Profile</span>
              <ArrowRight className="w-3.5 h-3.5" />
            </Link>
          </div>
        </div>

        <div className="bg-white p-5 rounded-xl border border-slate-200 shadow-sm">
          <div className="flex items-center justify-between">
            <div>
              <p className="text-xs font-semibold text-slate-500 uppercase tracking-wider">
                Active Administrators
              </p>
              <p className="text-2xl font-bold text-slate-900 mt-1">4</p>
            </div>
            <div className="w-10 h-10 rounded-lg bg-teal-50 text-teal-600 flex items-center justify-center">
              <Users className="w-5 h-5" />
            </div>
          </div>
          <div className="mt-4 pt-3 border-t border-slate-100 flex items-center justify-between text-xs">
            <span className="text-slate-500">Role & Scope Grants</span>
            <Link
              href="/administrators"
              className="text-teal-600 font-semibold hover:text-teal-700 flex items-center space-x-1"
            >
              <span>View Directory</span>
              <ArrowRight className="w-3.5 h-3.5" />
            </Link>
          </div>
        </div>

        <div className="bg-white p-5 rounded-xl border border-slate-200 shadow-sm">
          <div className="flex items-center justify-between">
            <div>
              <p className="text-xs font-semibold text-slate-500 uppercase tracking-wider">
                Pending Invitations
              </p>
              <p className="text-2xl font-bold text-amber-600 mt-1">2</p>
            </div>
            <div className="w-10 h-10 rounded-lg bg-amber-50 text-amber-600 flex items-center justify-center">
              <MailCheck className="w-5 h-5" />
            </div>
          </div>
          <div className="mt-4 pt-3 border-t border-slate-100 flex items-center justify-between text-xs">
            <span className="text-slate-500">7-day automatic expiry</span>
            <Link
              href="/invitations"
              className="text-teal-600 font-semibold hover:text-teal-700 flex items-center space-x-1"
            >
              <span>Manage Invitations</span>
              <ArrowRight className="w-3.5 h-3.5" />
            </Link>
          </div>
        </div>
      </div>

      {/* Feature Highlights Card */}
      <div className="bg-white rounded-xl border border-slate-200 p-6 shadow-sm space-y-4">
        <h2 className="text-base font-bold text-slate-900">
          UniteCare Architecture & Security Highlights
        </h2>
        <div className="grid grid-cols-1 md:grid-cols-3 gap-4 text-sm">
          <div className="flex items-start space-x-3 p-3 bg-slate-50 rounded-lg border border-slate-100">
            <CheckCircle2 className="w-5 h-5 text-teal-600 flex-shrink-0 mt-0.5" />
            <div>
              <p className="font-semibold text-slate-800">Organization & Branch Core</p>
              <p className="text-xs text-slate-600 mt-0.5">
                Strict multi-tenant organization scoping, branch operational lifecycle management, and server-computed capabilities.
              </p>
            </div>
          </div>

          <div className="flex items-start space-x-3 p-3 bg-slate-50 rounded-lg border border-slate-100">
            <CheckCircle2 className="w-5 h-5 text-teal-600 flex-shrink-0 mt-0.5" />
            <div>
              <p className="font-semibold text-slate-800">Decoupled Multi-Ownership</p>
              <p className="text-xs text-slate-600 mt-0.5">
                Organizational ownership is cleanly separated from technical role grants. NGOs support multiple concurrent co-owners, primary representation, and audited transfers.
              </p>
            </div>
          </div>

          <div className="flex items-start space-x-3 p-3 bg-slate-50 rounded-lg border border-slate-100">
            <ShieldCheck className="w-5 h-5 text-teal-600 flex-shrink-0 mt-0.5" />
            <div>
              <p className="font-semibold text-slate-800">Secure Invitation Security</p>
              <p className="text-xs text-slate-600 mt-0.5">
                Raw 32-byte cryptographically secure tokens are never stored plain text in the database. Tokens are hashed with SHA-256 and rotated on resend.
              </p>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
