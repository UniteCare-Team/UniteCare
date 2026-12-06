import React, { useEffect, useState } from 'react';
import type { FieldSubmissionDTO } from '@unitecare/api-client';
import { MobileButton } from '../components/MobileUI';
import { t } from '../localization/i18n';
import { formatE164Phone, MobileAuthService, MobileUserProfile } from '../services/auth';

export interface WorkerDashboardScreenProps {
  authService: MobileAuthService;
  profile: MobileUserProfile | null;
  roles: string[];
  onSessionExpired: () => void;
  onLogout: () => void;
}

export const WorkerDashboardScreen: React.FC<WorkerDashboardScreenProps> = ({
  authService,
  profile,
  roles,
  onSessionExpired,
  onLogout,
}) => {
  const [submissions, setSubmissions] = useState<FieldSubmissionDTO[]>([]);
  const [title, setTitle] = useState('');
  const [description, setDescription] = useState('');
  const [orgIdsInput, setOrgIdsInput] = useState('');
  const [submitting, setSubmitting] = useState(false);
  const [showPhoneChange, setShowPhoneChange] = useState(false);
  const [newPhone, setNewPhone] = useState('');
  const [phoneChallengeId, setPhoneChallengeId] = useState<string | null>(null);
  const [phoneOtp, setPhoneOtp] = useState('');
  const [feedback, setFeedback] = useState<string | null>(null);

  const isIndependent =
    roles.includes('independent_social_worker') || roles.includes('field_reporter');

  useEffect(() => {
    authService
      .listMySubmissions()
      .then(setSubmissions)
      .catch((err: Error & { status?: number }) => {
        if (err.status === 401) onSessionExpired();
      });
  }, [authService, onSessionExpired]);

  const handleSubmitReport = async (e: React.FormEvent) => {
    e.preventDefault();
    setSubmitting(true);
    setFeedback(null);
    try {
      const orgIds = orgIdsInput
        .split(',')
        .map((s) => s.trim())
        .filter(Boolean);
      const created = await authService.createFieldSubmission({
        title,
        category: 'community_need',
        description,
        selected_organization_ids: orgIds,
      });
      setSubmissions((prev) => [created, ...prev]);
      setTitle('');
      setDescription('');
      setOrgIdsInput('');
      setFeedback('Report submitted for human review.');
    } catch (err: unknown) {
      setFeedback(err instanceof Error ? err.message : t('networkError'));
    } finally {
      setSubmitting(false);
    }
  };

  const handleRequestPhoneChange = async () => {
    setFeedback(null);
    try {
      const formatted = formatE164Phone(newPhone, '+91');
      const res = await authService.requestPhoneChange(formatted);
      setPhoneChallengeId(res.challenge_id);
      setFeedback(t('otpSentMessage'));
    } catch (err: unknown) {
      setFeedback(err instanceof Error ? err.message : t('networkError'));
    }
  };

  const handleVerifyPhoneChange = async () => {
    if (!phoneChallengeId) return;
    setFeedback(null);
    try {
      await authService.verifyPhoneChange(phoneChallengeId, phoneOtp);
      setShowPhoneChange(false);
      setPhoneChallengeId(null);
      setPhoneOtp('');
      setNewPhone('');
      setFeedback('Mobile number updated and re-verified.');
    } catch (err: unknown) {
      setFeedback(err instanceof Error ? err.message : t('networkError'));
    }
  };

  return (
    <div className="max-w-md mx-auto p-6 bg-white rounded-xl shadow-sm border border-gray-100 space-y-5">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-xl font-bold text-gray-900">{t('dashboardTitle')}</h1>
          <p className="text-xs text-gray-500">
            {profile?.full_name || 'UniteCare Worker'} ·{' '}
            <span className="font-mono">{profile?.member_code || '—'}</span>
          </p>
        </div>
        <button
          type="button"
          onClick={onLogout}
          className="text-xs font-medium text-red-600 hover:underline"
        >
          {t('logoutButton')}
        </button>
      </div>

      <div className="p-3 bg-gray-50 rounded-lg text-xs space-y-1">
        <div>
          <span className="text-gray-500">Phone:</span> {profile?.phone || 'Verified'}
        </div>
        <div>
          <span className="text-gray-500">Roles:</span> {roles.join(', ') || '—'}
        </div>
        <div>
          <span className="text-gray-500">Government ID:</span>{' '}
          {profile?.government_id?.verification_status || 'not_uploaded'}
        </div>
      </div>

      {isIndependent && (
        <form onSubmit={handleSubmitReport} className="space-y-3 border-t pt-4">
          <h2 className="text-sm font-semibold text-gray-900">{t('newSubmissionButton')}</h2>
          <input
            type="text"
            required
            placeholder={t('submissionTitleLabel')}
            value={title}
            onChange={(e) => setTitle(e.target.value)}
            className="w-full px-3 py-2 border border-gray-300 rounded-lg text-sm"
          />
          <textarea
            required
            rows={3}
            placeholder={t('submissionDescLabel')}
            value={description}
            onChange={(e) => setDescription(e.target.value)}
            className="w-full px-3 py-2 border border-gray-300 rounded-lg text-sm"
          />
          <input
            type="text"
            placeholder="Target NGO IDs (comma separated, optional)"
            value={orgIdsInput}
            onChange={(e) => setOrgIdsInput(e.target.value)}
            className="w-full px-3 py-2 border border-gray-300 rounded-lg text-xs"
          />
          <MobileButton type="submit" loading={submitting} variant="primary">
            {t('submitReportButton')}
          </MobileButton>
        </form>
      )}

      {submissions.length > 0 && (
        <div className="border-t pt-4 space-y-2">
          <h2 className="text-sm font-semibold text-gray-900">{t('submissionsTitle')}</h2>
          {submissions.map((sub) => (
            <div key={sub.id} className="p-3 border border-gray-200 rounded-lg text-xs">
              <div className="flex justify-between font-semibold">
                <span>{sub.title}</span>
                <span className="uppercase text-blue-600">{sub.status}</span>
              </div>
              <p className="text-gray-600 mt-1">{sub.description}</p>
            </div>
          ))}
        </div>
      )}

      <div className="border-t pt-4 space-y-2">
        <button
          type="button"
          onClick={() => setShowPhoneChange((v) => !v)}
          className="text-xs text-blue-600 font-medium hover:underline"
        >
          {t('phoneChangeTitle')}
        </button>

        {showPhoneChange && (
          <div className="p-3 bg-gray-50 rounded-lg space-y-2">
            <input
              type="tel"
              placeholder={t('newPhoneLabel')}
              value={newPhone}
              onChange={(e) => setNewPhone(e.target.value)}
              className="w-full px-3 py-2 border border-gray-300 rounded-lg text-sm"
            />
            {!phoneChallengeId ? (
              <MobileButton onClick={handleRequestPhoneChange} variant="secondary">
                {t('requestOtpButton')}
              </MobileButton>
            ) : (
              <>
                <input
                  type="text"
                  maxLength={6}
                  placeholder="6-digit OTP"
                  value={phoneOtp}
                  onChange={(e) => setPhoneOtp(e.target.value)}
                  className="w-full px-3 py-2 border border-gray-300 rounded-lg text-sm"
                />
                <MobileButton onClick={handleVerifyPhoneChange} variant="primary">
                  {t('updatePhoneButton')}
                </MobileButton>
              </>
            )}
          </div>
        )}
      </div>

      {feedback && (
        <div className="p-3 text-xs bg-blue-50 text-blue-800 rounded-lg">{feedback}</div>
      )}
    </div>
  );
};
