'use client';

import React from 'react';
import { DEMO_CONTEXT } from '@/lib/api';
import { ShieldCheck, ChevronDown, UserCircle, Bell } from 'lucide-react';

export function Header() {
  return (
    <header className="h-16 bg-white border-b border-slate-200 px-8 flex items-center justify-between sticky top-0 z-20">
      <div className="flex items-center space-x-4">
        <div className="flex items-center space-x-2 px-3 py-1.5 bg-slate-100 hover:bg-slate-200/80 rounded-md border border-slate-300 text-sm font-medium text-slate-800 cursor-pointer">
          <span className="font-semibold">{DEMO_CONTEXT.currentOrgName}</span>
          <ChevronDown className="w-4 h-4 text-slate-500" />
        </div>
        <span className="text-xs px-2.5 py-0.5 rounded-full bg-teal-50 text-teal-700 border border-teal-200 font-medium">
          Verified NGO
        </span>
      </div>

      <div className="flex items-center space-x-5">
        <button className="text-slate-400 hover:text-slate-600 relative p-1.5 rounded-lg hover:bg-slate-100">
          <Bell className="w-5 h-5" />
          <span className="absolute top-1 right-1 w-2 h-2 rounded-full bg-amber-500"></span>
        </button>

        <div className="h-6 w-px bg-slate-200" />

        <div className="flex items-center space-x-3">
          <div className="text-right">
            <p className="text-sm font-semibold text-slate-800 leading-tight">
              {DEMO_CONTEXT.currentUser.name}
            </p>
            <div className="flex items-center justify-end space-x-1 mt-0.5">
              <ShieldCheck className="w-3 h-3 text-teal-600" />
              <p className="text-xs text-slate-500 font-medium capitalize">
                NGO Owner
              </p>
            </div>
          </div>
          <div className="w-9 h-9 rounded-full bg-teal-100 border border-teal-300 text-teal-700 flex items-center justify-center font-bold text-sm">
            AM
          </div>
        </div>
      </div>
    </header>
  );
}

