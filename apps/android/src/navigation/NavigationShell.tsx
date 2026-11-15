/**
 * UniteCare Mobile Navigation Shell
 */

import React, { useState } from 'react';
import { OtpLoginScreen } from '../screens/OtpLoginScreen';
import { OtpVerifyScreen } from '../screens/OtpVerifyScreen';
import { SessionExpiredScreen } from '../screens/SessionExpiredScreen';
import type { VerifyOtpResponse } from '../services/auth';

export type ScreenState =
  | { name: 'login' }
  | { name: 'verify'; challengeId: string; phone: string }
  | { name: 'dashboard'; user: VerifyOtpResponse }
  | { name: 'session_expired' };

export function NavigationShell() {
  const [screen, setScreen] = useState<ScreenState>({ name: 'login' });

  switch (screen.name) {
    case 'login':
      return (
        <OtpLoginScreen
          onOtpSent={(challengeId, phone) => {
            setScreen({ name: 'verify', challengeId, phone });
          }}
        />
      );

    case 'verify':
      return (
        <OtpVerifyScreen
          challengeId={screen.challengeId}
          phone={screen.phone}
          onBack={() => setScreen({ name: 'login' })}
          onSuccess={(user) => {
            setScreen({ name: 'dashboard', user });
          }}
        />
      );

    case 'session_expired':
      return (
        <SessionExpiredScreen
          onReAuthenticate={() => setScreen({ name: 'login' })}
        />
      );

    case 'dashboard':
      return (
        <div className="min-h-screen bg-[#0f172a] text-white p-6 max-w-md mx-auto flex flex-col justify-between">
          <div className="space-y-4">
            <h1 className="text-xl font-bold">Field Volunteer Portal</h1>
            <div className="p-4 bg-slate-800 rounded-xl border border-slate-700 text-xs space-y-2">
              <p>User ID: {screen.user.user_id}</p>
              <p>Assurance Level: {screen.user.assurance_level}</p>
              <p>Roles: {screen.user.roles.join(', ')}</p>
            </div>
          </div>
          <button
            onClick={() => setScreen({ name: 'session_expired' })}
            className="text-xs text-amber-400 underline py-2"
          >
            Simulate Session Expiry
          </button>
        </div>
      );
  }
}

