import React, { useMemo, useState } from 'react';
import type { Locale } from '../localization/i18n';
import {
  AccountCategoryScreen,
  MobileAccountCategory,
} from '../screens/AccountCategoryScreen';
import { AuthEntryScreen } from '../screens/AuthEntryScreen';
import { GovernmentIdUploadScreen } from '../screens/GovernmentIdUploadScreen';
import { OtpLoginScreen } from '../screens/OtpLoginScreen';
import { OtpVerifyScreen } from '../screens/OtpVerifyScreen';
import { PendingApprovalScreen } from '../screens/PendingApprovalScreen';
import { RegistrationDetailsScreen } from '../screens/RegistrationDetailsScreen';
import { SessionExpiredScreen } from '../screens/SessionExpiredScreen';
import { WorkerDashboardScreen } from '../screens/WorkerDashboardScreen';
import {
  MobileAuthService,
  MobileUserProfile,
  OTPLoginResponse,
  OTPRegisterResponse,
} from '../services/auth';

export type ScreenState =
  | 'entry'
  | 'category'
  | 'phone'
  | 'verify'
  | 'details'
  | 'gov_id'
  | 'pending_approval'
  | 'dashboard'
  | 'session_expired';

export interface NavigationShellProps {
  apiBaseUrl?: string;
}

export const NavigationShell: React.FC<NavigationShellProps> = ({
  apiBaseUrl = '/api/v1',
}) => {
  const authService = useMemo(() => new MobileAuthService(apiBaseUrl), [apiBaseUrl]);
  const [screen, setScreen] = useState<ScreenState>('entry');
  const [flowMode, setFlowMode] = useState<'login' | 'registration'>('login');
  const [category, setCategory] = useState<MobileAccountCategory>('volunteer');
  const [phone, setPhone] = useState('');
  const [challengeId, setChallengeId] = useState('');
  const [resendCooldown, setResendCooldown] = useState(30);
  const [verifiedOtpCode, setVerifiedOtpCode] = useState('');
  const [roles, setRoles] = useState<string[]>([]);
  const [memberCode, setMemberCode] = useState<string | null>(null);
  const [membershipStatus, setMembershipStatus] = useState<string | null>(null);
  const [profile, setProfile] = useState<MobileUserProfile | null>(null);
  const [, setLocaleTick] = useState<Locale>('en');

  const refreshProfileAndRoute = async (
    initialRoles: string[],
    initialMembershipStatus?: string | null
  ) => {
    try {
      const prof = await authService.getMyProfile();
      setProfile(prof);
      setRoles(prof.roles.length ? prof.roles : initialRoles);
      setMemberCode(prof.member_code || null);

      if (!prof.government_id) {
        setScreen('gov_id');
        return;
      }

      const isIndependent =
        prof.roles.includes('independent_social_worker') ||
        prof.roles.includes('field_reporter') ||
        prof.account_category === 'independent_worker';

      if (isIndependent) {
        setScreen('dashboard');
        return;
      }

      const hasActive = prof.memberships.some((m) => m.status === 'active');
      if (hasActive || initialMembershipStatus === 'active') {
        setScreen('dashboard');
      } else {
        setScreen('pending_approval');
      }
    } catch {
      setScreen(initialMembershipStatus === 'active' ? 'dashboard' : 'pending_approval');
    }
  };

  const handleLoginSuccess = async (resp: OTPLoginResponse) => {
    setRoles(resp.roles);
    setMemberCode(resp.member_code || null);
    setMembershipStatus(resp.membership_status || null);
    await refreshProfileAndRoute(resp.roles, resp.membership_status);
  };

  const handleRegistered = async (resp: OTPRegisterResponse) => {
    setRoles([resp.role_code]);
    setMemberCode(resp.member_code || null);
    setMembershipStatus(resp.membership_status || null);
    // Screen 5: Government ID upload immediately after OTP registration
    setScreen('gov_id');
  };

  const handleLogout = async () => {
    await authService.logout();
    setProfile(null);
    setRoles([]);
    setPhone('');
    setChallengeId('');
    setVerifiedOtpCode('');
    setScreen('entry');
  };

  return (
    <div className="min-h-screen bg-gray-50 flex flex-col justify-center py-8 px-4">
      {screen === 'entry' && (
        <AuthEntryScreen
          onSignIn={() => {
            setFlowMode('login');
            setScreen('phone');
          }}
          onRegister={() => {
            setFlowMode('registration');
            setScreen('category');
          }}
          onLocaleChange={setLocaleTick}
        />
      )}

      {screen === 'category' && (
        <AccountCategoryScreen
          selected={category}
          onSelect={setCategory}
          onContinue={() => setScreen('phone')}
          onBack={() => setScreen('entry')}
        />
      )}

      {screen === 'phone' && (
        <OtpLoginScreen
          authService={authService}
          purpose={flowMode}
          onBack={() => setScreen(flowMode === 'registration' ? 'category' : 'entry')}
          onOtpRequested={(p, cid, cooldown) => {
            setPhone(p);
            setChallengeId(cid);
            if (cooldown) setResendCooldown(cooldown);
            setScreen('verify');
          }}
        />
      )}

      {screen === 'verify' && (
        <OtpVerifyScreen
          phone={phone}
          challengeId={challengeId}
          purpose={flowMode}
          resendCooldownSeconds={resendCooldown}
          authService={authService}
          onLoginSuccess={handleLoginSuccess}
          onRegistrationOtpReady={(cid, otp) => {
            setChallengeId(cid);
            setVerifiedOtpCode(otp);
            setScreen('details');
          }}
          onBack={() => setScreen('phone')}
        />
      )}

      {screen === 'details' && (
        <RegistrationDetailsScreen
          authService={authService}
          category={category}
          phone={phone}
          challengeId={challengeId}
          otpCode={verifiedOtpCode}
          onRegistered={handleRegistered}
          onBack={() => setScreen('verify')}
        />
      )}

      {screen === 'gov_id' && (
        <GovernmentIdUploadScreen
          authService={authService}
          onUploaded={async () => {
            await refreshProfileAndRoute(roles, membershipStatus);
          }}
        />
      )}

      {screen === 'pending_approval' && (
        <PendingApprovalScreen
          authService={authService}
          profile={profile}
          memberCode={memberCode}
          membershipStatus={membershipStatus}
          onApproved={(prof) => {
            setProfile(prof);
            setScreen('dashboard');
          }}
          onUploadGovId={() => setScreen('gov_id')}
          onLogout={handleLogout}
        />
      )}

      {screen === 'dashboard' && (
        <WorkerDashboardScreen
          authService={authService}
          profile={profile}
          roles={roles}
          onSessionExpired={() => setScreen('session_expired')}
          onLogout={handleLogout}
        />
      )}

      {screen === 'session_expired' && (
        <SessionExpiredScreen
          onReAuthenticate={() => {
            setFlowMode('login');
            setScreen('entry');
          }}
        />
      )}
    </div>
  );
};
