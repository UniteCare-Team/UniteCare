'use client';

import React from 'react';
import { Building2, GitFork, LogOut, Mail, Phone, ShieldCheck, UserCircle } from 'lucide-react';
import { useAuth } from '@/lib/auth-context';
import { useOfficerWorkspace } from '@/lib/officer-context';
import { formatRoleLabel } from '@/components/officer/officer-utils';

export default function OfficerProfilePage() {
  const { logout } = useAuth();
  const { context } = useOfficerWorkspace();

  if (!context) return null;

  return (
    <div className="space-y-6 max-w-3xl">
      <div className="flex items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-bold text-slate-900">My Profile</h1>
          <p className="text-xs text-slate-500 mt-0.5">
            Your Needs Officer identity, organization assignment, and authorized scope.
          </p>
        </div>
        <button
          type="button"
          onClick={() => logout()}
          className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg border border-rose-200 bg-rose-50 hover:bg-rose-100 text-rose-800 text-xs font-semibold"
        >
          <LogOut className="w-3.5 h-3.5" />
          <span>Sign Out</span>
        </button>
      </div>

      <div className="bg-white rounded-xl border border-slate-200 p-6 shadow-xs space-y-5">
        <div className="flex items-center gap-4">
          <div className="w-12 h-12 rounded-xl bg-teal-50 border border-teal-200 flex items-center justify-center text-teal-700">
            <UserCircle className="w-7 h-7" />
          </div>
          <div>
            <h2 className="text-base font-bold text-slate-900">{context.user_full_name}</h2>
            <p className="text-xs text-teal-700 font-semibold">
              {formatRoleLabel(context.primary_actor_role)}
            </p>
          </div>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-2 gap-4 pt-2 border-t border-slate-100 text-xs">
          <div className="space-y-1">
            <span className="text-slate-400 font-medium flex items-center gap-1.5">
              <Mail className="w-3.5 h-3.5" /> Email
            </span>
            <p className="font-semibold text-slate-800">{context.user_email || '—'}</p>
          </div>
          <div className="space-y-1">
            <span className="text-slate-400 font-medium flex items-center gap-1.5">
              <Phone className="w-3.5 h-3.5" /> Phone
            </span>
            <p className="font-semibold text-slate-800">{context.user_phone || '—'}</p>
          </div>
          <div className="space-y-1">
            <span className="text-slate-400 font-medium flex items-center gap-1.5">
              <Building2 className="w-3.5 h-3.5" /> Assigned Organization
            </span>
            <p className="font-semibold text-slate-800">{context.organization_name || '—'}</p>
          </div>
          <div className="space-y-1">
            <span className="text-slate-400 font-medium flex items-center gap-1.5">
              <GitFork className="w-3.5 h-3.5" /> Branch Scope
            </span>
            <p className="font-semibold text-slate-800">
              {context.is_org_wide_scope
                ? `Organization-wide (${context.accessible_branches.length} branches)`
                : `${context.accessible_branches.length} assigned branch${context.accessible_branches.length === 1 ? '' : 'es'}`}
            </p>
          </div>
        </div>

        <div className="pt-4 border-t border-slate-100 space-y-2">
          <p className="text-xs font-semibold text-slate-700 flex items-center gap-1.5">
            <ShieldCheck className="w-4 h-4 text-teal-600" />
            <span>Granted Permissions</span>
          </p>
          <div className="flex flex-wrap gap-2 text-[11px]">
            {context.roles.map((r) => (
              <span
                key={r}
                className="px-2.5 py-1 rounded-full bg-slate-100 border border-slate-200 font-semibold text-slate-700"
              >
                {formatRoleLabel(r)}
              </span>
            ))}
            {context.can_approve_ordinary_needs && (
              <span className="px-2.5 py-1 rounded-full bg-emerald-50 border border-emerald-200 font-semibold text-emerald-800">
                Ordinary Need Approver
              </span>
            )}
            {context.can_additional_approve && (
              <span className="px-2.5 py-1 rounded-full bg-teal-50 border border-teal-200 font-semibold text-teal-800">
                Additional Approval Eligible
              </span>
            )}
          </div>
        </div>

        {context.accessible_branches.length > 0 && (
          <div className="pt-4 border-t border-slate-100 space-y-2">
            <p className="text-xs font-semibold text-slate-700">Authorized Branches</p>
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
              {context.accessible_branches.map((b) => (
                <div
                  key={b.id}
                  className="p-2.5 rounded-lg bg-slate-50 border border-slate-200 text-xs"
                >
                  <p className="font-semibold text-slate-800">
                    {b.name} {b.is_headquarters ? '(HQ)' : ''}
                  </p>
                  <p className="text-[11px] text-slate-500">
                    {b.city}, {b.state_province} • {b.branch_code}
                  </p>
                </div>
              ))}
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
