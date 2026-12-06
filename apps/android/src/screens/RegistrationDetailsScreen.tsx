import React, { useState } from 'react';
import { MobileButton } from '../components/MobileUI';
import { t } from '../localization/i18n';
import { MobileAuthService, OTPRegisterResponse } from '../services/auth';
import type { MobileAccountCategory } from './AccountCategoryScreen';

export interface RegistrationDetailsScreenProps {
  authService: MobileAuthService;
  category: MobileAccountCategory;
  phone: string;
  challengeId: string;
  otpCode: string;
  onRegistered: (response: OTPRegisterResponse) => void;
  onBack: () => void;
}

export const RegistrationDetailsScreen: React.FC<RegistrationDetailsScreenProps> = ({
  authService,
  category,
  phone,
  challengeId,
  otpCode,
  onRegistered,
  onBack,
}) => {
  const [fullName, setFullName] = useState('');
  const [independentRole, setIndependentRole] = useState<
    'independent_social_worker' | 'field_reporter'
  >('independent_social_worker');
  const [inviteCode, setInviteCode] = useState('');
  const [organizationId, setOrganizationId] = useState('');
  const [skills, setSkills] = useState('');
  const [languages, setLanguages] = useState('English');
  const [availability, setAvailability] = useState('');
  const [experienceSummary, setExperienceSummary] = useState('');
  const [locationCity, setLocationCity] = useState('');
  const [locationState, setLocationState] = useState('');
  const [emergencyName, setEmergencyName] = useState('');
  const [emergencyPhone, setEmergencyPhone] = useState('');
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    if (fullName.trim().length < 2) {
      setError('Full name is required.');
      return;
    }

    setLoading(true);
    try {
      const idempotencyKey = `reg-${challengeId}`;
      const response = await authService.registerWithOtp(
        {
          challenge_id: challengeId,
          otp_code: otpCode,
          role_code: category === 'volunteer' ? 'volunteer' : independentRole,
          scope_type: 'platform',
          full_name: fullName.trim(),
          account_category: category,
          invite_code: category === 'volunteer' && inviteCode.trim() ? inviteCode.trim() : undefined,
          organization_id:
            category === 'volunteer' && !inviteCode.trim() && organizationId.trim()
              ? organizationId.trim()
              : undefined,
          skills: skills
            .split(',')
            .map((s) => s.trim())
            .filter(Boolean),
          languages: languages
            .split(',')
            .map((s) => s.trim())
            .filter(Boolean),
          availability: availability.trim() || undefined,
          experience_summary: experienceSummary.trim() || undefined,
          location_city: locationCity.trim() || undefined,
          location_state: locationState.trim() || undefined,
          emergency_contact_name:
            category === 'volunteer' && emergencyName.trim() ? emergencyName.trim() : undefined,
          emergency_contact_phone:
            category === 'volunteer' && emergencyPhone.trim() ? emergencyPhone.trim() : undefined,
        },
        idempotencyKey
      );
      onRegistered(response);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : t('networkError'));
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="max-w-md mx-auto p-6 bg-white rounded-xl shadow-sm border border-gray-100 space-y-4">
      <button
        type="button"
        onClick={onBack}
        className="text-sm text-gray-500 hover:text-gray-800"
      >
        ← {t('backButton')}
      </button>

      <div>
        <h1 className="text-xl font-bold text-gray-900">{t('detailsTitle')}</h1>
        <p className="text-xs text-gray-500 mt-1">{phone}</p>
      </div>

      <form onSubmit={handleSubmit} className="space-y-3">
        <div>
          <label htmlFor="full-name" className="block text-xs font-medium text-gray-700 mb-1">
            {t('fullNameLabel')} *
          </label>
          <input
            id="full-name"
            type="text"
            required
            value={fullName}
            onChange={(e) => setFullName(e.target.value)}
            className="w-full px-3 py-2 border border-gray-300 rounded-lg text-sm"
            disabled={loading}
          />
        </div>

        {category === 'independent_worker' ? (
          <div>
            <label htmlFor="ind-role" className="block text-xs font-medium text-gray-700 mb-1">
              {t('roleSelectLabel')} *
            </label>
            <select
              id="ind-role"
              value={independentRole}
              onChange={(e) =>
                setIndependentRole(
                  e.target.value as 'independent_social_worker' | 'field_reporter'
                )
              }
              className="w-full px-3 py-2 border border-gray-300 rounded-lg bg-white text-sm"
              disabled={loading}
            >
              <option value="independent_social_worker">{t('roleSocialWorker')}</option>
              <option value="field_reporter">{t('roleFieldReporter')}</option>
            </select>
          </div>
        ) : (
          <>
            <div>
              <label htmlFor="invite-code" className="block text-xs font-medium text-gray-700 mb-1">
                {t('inviteCodeLabel')}
              </label>
              <input
                id="invite-code"
                type="text"
                value={inviteCode}
                onChange={(e) => setInviteCode(e.target.value)}
                placeholder={t('inviteCodePlaceholder')}
                className="w-full px-3 py-2 border border-gray-300 rounded-lg text-sm uppercase"
                disabled={loading}
              />
            </div>

            {!inviteCode.trim() && (
              <div>
                <label htmlFor="ngo-org-id" className="block text-xs font-medium text-gray-700 mb-1">
                  {t('ngoOrgIdLabel')}
                </label>
                <input
                  id="ngo-org-id"
                  type="text"
                  value={organizationId}
                  onChange={(e) => setOrganizationId(e.target.value)}
                  placeholder="NGO UUID"
                  className="w-full px-3 py-2 border border-gray-300 rounded-lg text-sm"
                  disabled={loading}
                />
              </div>
            )}
          </>
        )}

        <div>
          <label htmlFor="skills-input" className="block text-xs font-medium text-gray-700 mb-1">
            {t('skillsLabel')}
          </label>
          <input
            id="skills-input"
            type="text"
            value={skills}
            onChange={(e) => setSkills(e.target.value)}
            placeholder="First Aid, Food Relief, Counseling"
            className="w-full px-3 py-2 border border-gray-300 rounded-lg text-sm"
            disabled={loading}
          />
        </div>

        <div className="grid grid-cols-2 gap-2">
          <div>
            <label htmlFor="loc-city" className="block text-xs font-medium text-gray-700 mb-1">
              {t('locationCityLabel')}
            </label>
            <input
              id="loc-city"
              type="text"
              value={locationCity}
              onChange={(e) => setLocationCity(e.target.value)}
              className="w-full px-3 py-2 border border-gray-300 rounded-lg text-sm"
              disabled={loading}
            />
          </div>
          <div>
            <label htmlFor="loc-state" className="block text-xs font-medium text-gray-700 mb-1">
              {t('locationStateLabel')}
            </label>
            <input
              id="loc-state"
              type="text"
              value={locationState}
              onChange={(e) => setLocationState(e.target.value)}
              className="w-full px-3 py-2 border border-gray-300 rounded-lg text-sm"
              disabled={loading}
            />
          </div>
        </div>

        {category === 'volunteer' ? (
          <>
            <div>
              <label htmlFor="avail-input" className="block text-xs font-medium text-gray-700 mb-1">
                {t('availabilityLabel')}
              </label>
              <input
                id="avail-input"
                type="text"
                value={availability}
                onChange={(e) => setAvailability(e.target.value)}
                placeholder="Weekends / Full-time"
                className="w-full px-3 py-2 border border-gray-300 rounded-lg text-sm"
                disabled={loading}
              />
            </div>
            <div className="grid grid-cols-2 gap-2">
              <div>
                <label htmlFor="em-name" className="block text-xs font-medium text-gray-700 mb-1">
                  {t('emergencyNameLabel')}
                </label>
                <input
                  id="em-name"
                  type="text"
                  value={emergencyName}
                  onChange={(e) => setEmergencyName(e.target.value)}
                  className="w-full px-3 py-2 border border-gray-300 rounded-lg text-sm"
                  disabled={loading}
                />
              </div>
              <div>
                <label htmlFor="em-phone" className="block text-xs font-medium text-gray-700 mb-1">
                  {t('emergencyPhoneLabel')}
                </label>
                <input
                  id="em-phone"
                  type="tel"
                  value={emergencyPhone}
                  onChange={(e) => setEmergencyPhone(e.target.value)}
                  className="w-full px-3 py-2 border border-gray-300 rounded-lg text-sm"
                  disabled={loading}
                />
              </div>
            </div>
          </>
        ) : (
          <>
            <div>
              <label htmlFor="lang-input" className="block text-xs font-medium text-gray-700 mb-1">
                {t('languagesLabel')}
              </label>
              <input
                id="lang-input"
                type="text"
                value={languages}
                onChange={(e) => setLanguages(e.target.value)}
                className="w-full px-3 py-2 border border-gray-300 rounded-lg text-sm"
                disabled={loading}
              />
            </div>
            <div>
              <label htmlFor="exp-input" className="block text-xs font-medium text-gray-700 mb-1">
                {t('experienceLabel')}
              </label>
              <textarea
                id="exp-input"
                rows={2}
                value={experienceSummary}
                onChange={(e) => setExperienceSummary(e.target.value)}
                className="w-full px-3 py-2 border border-gray-300 rounded-lg text-sm"
                disabled={loading}
              />
            </div>
          </>
        )}

        {error && (
          <div role="alert" className="p-3 text-sm text-red-700 bg-red-50 rounded-lg">
            {error}
          </div>
        )}

        <MobileButton type="submit" loading={loading} variant="primary">
          {t('completeRegistrationButton')}
        </MobileButton>
      </form>
    </div>
  );
};
