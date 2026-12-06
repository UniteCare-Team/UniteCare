import React, { useState } from 'react';
import { MobileButton } from '../components/MobileUI';
import { t } from '../localization/i18n';
import { MobileAuthService, MobileUserProfile } from '../services/auth';

export interface PendingApprovalScreenProps {
  authService: MobileAuthService;
  profile: MobileUserProfile | null;
  memberCode?: string | null;
  membershipStatus?: string | null;
  onApproved: (profile: MobileUserProfile) => void;
  onUploadGovId: () => void;
  onLogout: () => void;
}

export const PendingApprovalScreen: React.FC<PendingApprovalScreenProps> = ({
  authService,
  profile,
  memberCode,
  membershipStatus,
  onApproved,
  onUploadGovId,
  onLogout,
}) => {
  const [refreshing, setRefreshing] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const primaryMembership = profile?.memberships?.[0];
  const displayStatus = primaryMembership?.status || membershipStatus || 'pending_approval';
  const displayMemberCode = profile?.member_code || memberCode || '—';

  const handleRefresh = async () => {
    setRefreshing(true);
    setError(null);
    try {
      const latest = await authService.getMyProfile();
      const hasActive = latest.memberships.some((m) => m.status === 'active');
      if (hasActive) {
        onApproved(latest);
      }
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : t('networkError'));
    } finally {
      setRefreshing(false);
    }
  };

  return (
    <div className="max-w-md mx-auto p-6 bg-white rounded-xl shadow-sm border border-amber-200 space-y-5">
      <div className="p-4 bg-amber-50 rounded-lg border border-amber-200">
        <h1 className="text-xl font-bold text-amber-900">{t('pendingApprovalTitle')}</h1>
        <p className="text-sm text-amber-800 mt-1">{t('pendingApprovalMessage')}</p>
      </div>

      <div className="space-y-2 text-sm bg-gray-50 p-4 rounded-lg">
        <div className="flex justify-between">
          <span className="text-gray-500">{t('memberCodeLabel')}</span>
          <span className="font-mono font-semibold">{displayMemberCode}</span>
        </div>
        <div className="flex justify-between">
          <span className="text-gray-500">{t('statusLabel')}</span>
          <span className="font-semibold uppercase text-amber-700">{displayStatus}</span>
        </div>
        {primaryMembership?.organization_name && (
          <div className="flex justify-between">
            <span className="text-gray-500">NGO</span>
            <span className="font-medium">{primaryMembership.organization_name}</span>
          </div>
        )}
        {primaryMembership?.branch_name && (
          <div className="flex justify-between">
            <span className="text-gray-500">Branch</span>
            <span className="font-medium">{primaryMembership.branch_name}</span>
          </div>
        )}
        <div className="flex justify-between">
          <span className="text-gray-500">Government ID</span>
          <span className="font-medium">
            {profile?.government_id
              ? `${profile.government_id.document_type} (${profile.government_id.verification_status})`
              : 'Not uploaded'}
          </span>
        </div>
      </div>

      {error && (
        <div role="alert" className="p-3 text-sm text-red-700 bg-red-50 rounded-lg">
          {error}
        </div>
      )}

      <div className="space-y-2">
        {!profile?.government_id && (
          <MobileButton onClick={onUploadGovId} variant="primary">
            {t('govIdTitle')}
          </MobileButton>
        )}
        <MobileButton onClick={handleRefresh} loading={refreshing} variant="secondary">
          {t('refreshStatusButton')}
        </MobileButton>
        <MobileButton onClick={onLogout} variant="danger">
          {t('logoutButton')}
        </MobileButton>
      </div>
    </div>
  );
};
