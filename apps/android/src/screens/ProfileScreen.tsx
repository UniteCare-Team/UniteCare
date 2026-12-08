/**
 * Shared Canonical Identity Profile Screen
 *
 * Used across NGO Volunteer / Field Worker, Independent Social Worker / Field Reporter,
 * and Donor modes on the same canonical account identity:
 * - Complete role-aware Edit Profile form persisted via PATCH /api/v1/me/profile.
 * - Live Volunteer Availability toggle synchronized with backend assignment lock state.
 * - Safe "Leave NGO" confirmation dialog preventing accidental membership removal.
 * - Excludes "NGO Owner" from volunteer-facing mobile role labels without affecting
 *   backend organizational ownership or NGO Portal governance.
 * - Supports primary phone updates via WP5-C OTP phone-change endpoints.
 * - Supports optional Path A volunteer requests / Path B invitation redemption.
 */

import React, { useState } from 'react';
import {
  Image,
  RefreshControl,
  ScrollView,
  StyleSheet,
  Switch,
  Text,
  View,
} from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { useAuth } from '../context/AuthContext';
import { useLocale } from '../context/LocaleContext';
import {
  AlertBanner,
  CapabilitySwitcherBar,
  ConfirmationModal,
  FormField,
  LanguageSwitcher,
  MobileButton,
  SectionCard,
  StatusBadge,
} from '../components/MobileUI';
import { JoinNgoPanel } from '../components/JoinNgoPanel';
import { formatRoleLabel } from '../services/capabilities';
import { isValidE164Phone, normalizeExplicitInternationalPhone } from '../services/auth';
import { ExpoAttachmentFileReader, pickPhotoFromLibrary } from '../services/attachments';
import { tDynamic } from '../localization/i18n';
import { colors, radii, spacing, typography } from '../theme/tokens';

function parseCommaList(raw: string): string[] {
  return raw
    .split(',')
    .map((item) => item.trim())
    .filter(Boolean);
}

export function ProfileScreen() {
  const {
    user,
    activeCapability,
    switchCapability,
    authService,
    refreshing,
    refreshProfile,
    signOut,
    signOutAll,
    handleApiError,
  } = useAuth();
  const { locale, setLocale, t } = useLocale();

  // Edit Profile state
  const [editingProfile, setEditingProfile] = useState(false);
  const [fullNameInput, setFullNameInput] = useState('');
  const [emailInput, setEmailInput] = useState('');
  const [photoDataUrl, setPhotoDataUrl] = useState<string | null>(null);
  const [addressLineInput, setAddressLineInput] = useState('');
  const [localityInput, setLocalityInput] = useState('');
  const [cityInput, setCityInput] = useState('');
  const [districtInput, setDistrictInput] = useState('');
  const [stateInput, setStateInput] = useState('');
  const [postalCodeInput, setPostalCodeInput] = useState('');
  const [skillsInput, setSkillsInput] = useState('');
  const [qualificationsInput, setQualificationsInput] = useState('');
  const [languagesInput, setLanguagesInput] = useState('');
  const [availabilityPrefInput, setAvailabilityPrefInput] = useState('');
  const [experienceInput, setExperienceInput] = useState('');
  const [roleNotesInput, setRoleNotesInput] = useState('');
  const [emergencyNameInput, setEmergencyNameInput] = useState('');
  const [emergencyPhoneInput, setEmergencyPhoneInput] = useState('');
  const [profileSaving, setProfileSaving] = useState(false);
  const [profileFeedback, setProfileFeedback] = useState<{
    tone: 'success' | 'danger';
    text: string;
  } | null>(null);

  // Availability toggle state
  const [availabilityBusy, setAvailabilityBusy] = useState(false);
  const [availabilityFeedback, setAvailabilityFeedback] = useState<{
    tone: 'success' | 'danger' | 'info';
    text: string;
  } | null>(null);

  // Phone change OTP state
  const [showPhoneForm, setShowPhoneForm] = useState(false);
  const [newPhone, setNewPhone] = useState('');
  const [phoneChallengeId, setPhoneChallengeId] = useState<string | null>(null);
  const [phoneOtp, setPhoneOtp] = useState('');
  const [phoneBusy, setPhoneBusy] = useState(false);
  const [phoneFeedback, setPhoneFeedback] = useState<{
    tone: 'success' | 'danger';
    text: string;
  } | null>(null);

  // NGO membership & Leave confirmation modal state
  const [showJoinNgo, setShowJoinNgo] = useState(false);
  const [leaveConfirmOpen, setLeaveConfirmOpen] = useState(false);
  const [resigning, setResigning] = useState(false);
  const [membershipFeedback, setMembershipFeedback] = useState<{
    tone: 'success' | 'danger';
    text: string;
  } | null>(null);

  if (!user) return null;

  const isDonorOnly =
    activeCapability === 'donor' && !user.availableCapabilities.includes('volunteer');
  const displayRoles = user.mobileDisplayRoles;

  const openEditProfile = () => {
    setFullNameInput(user.fullName === 'UniteCare Member' ? '' : user.fullName);
    setEmailInput(user.profile.contactEmail || user.email || '');
    setPhotoDataUrl(user.profile.profilePhotoUrl);
    setAddressLineInput(user.profile.addressLine || '');
    setLocalityInput(user.profile.locationLocality || '');
    setCityInput(user.profile.locationCity || '');
    setDistrictInput(user.profile.locationDistrict || '');
    setStateInput(user.profile.locationState || '');
    setPostalCodeInput(user.profile.locationPostalCode || '');
    setSkillsInput(user.profile.skills.join(', '));
    setQualificationsInput(user.profile.qualifications.join(', '));
    setLanguagesInput(user.profile.languages.join(', '));
    setAvailabilityPrefInput(user.profile.availability || '');
    setExperienceInput(user.profile.experienceSummary || '');
    setRoleNotesInput(user.profile.roleSpecificNotes || '');
    setEmergencyNameInput(user.profile.emergencyContactName || '');
    setEmergencyPhoneInput(user.profile.emergencyContactPhone || '');
    setProfileFeedback(null);
    setEditingProfile(true);
  };

  const handlePickProfilePhoto = async () => {
    setProfileFeedback(null);
    try {
      const picked = await pickPhotoFromLibrary();
      if (!picked) return;
      if (picked.fileSizeBytes > 350 * 1024) {
        setProfileFeedback({
          tone: 'danger',
          text: 'Please choose a profile photo under 350 KB.',
        });
        return;
      }
      const reader = new ExpoAttachmentFileReader();
      const base64 = await reader.readBase64(picked.uri);
      setPhotoDataUrl(`data:${picked.mimeType};base64,${base64}`);
    } catch (err) {
      setProfileFeedback({
        tone: 'danger',
        text: err instanceof Error ? err.message : 'Unable to select profile photo.',
      });
    }
  };

  const handleSaveProfile = async () => {
    setProfileFeedback(null);
    const trimmedName = fullNameInput.trim();
    if (trimmedName.length < 2) {
      setProfileFeedback({
        tone: 'danger',
        text: 'Full name must be at least 2 characters.',
      });
      return;
    }
    const trimmedEmail = emailInput.trim();
    if (
      trimmedEmail &&
      (!trimmedEmail.includes('@') || !trimmedEmail.split('@')[1]?.includes('.'))
    ) {
      setProfileFeedback({
        tone: 'danger',
        text: 'Please enter a valid email address or leave email blank.',
      });
      return;
    }

    setProfileSaving(true);
    try {
      await authService.updateMyProfile({
        full_name: trimmedName,
        contact_email: trimmedEmail || '',
        profile_photo_url: photoDataUrl || '',
        address_line: addressLineInput.trim(),
        location_locality: localityInput.trim(),
        location_city: cityInput.trim(),
        location_district: districtInput.trim(),
        location_state: stateInput.trim(),
        location_postal_code: postalCodeInput.trim(),
        skills: isDonorOnly ? undefined : parseCommaList(skillsInput),
        qualifications: isDonorOnly ? undefined : parseCommaList(qualificationsInput),
        languages: parseCommaList(languagesInput),
        availability: isDonorOnly ? undefined : availabilityPrefInput.trim(),
        experience_summary: isDonorOnly ? undefined : experienceInput.trim(),
        role_specific_notes: roleNotesInput.trim(),
        emergency_contact_name: isDonorOnly ? undefined : emergencyNameInput.trim(),
        emergency_contact_phone: isDonorOnly ? undefined : emergencyPhoneInput.trim(),
      });
      await refreshProfile();
      setEditingProfile(false);
      setProfileFeedback({
        tone: 'success',
        text: 'Profile updated and saved securely.',
      });
    } catch (err) {
      if (!handleApiError(err)) {
        setProfileFeedback({
          tone: 'danger',
          text: err instanceof Error ? err.message : 'Unable to save profile changes.',
        });
      }
    } finally {
      setProfileSaving(false);
    }
  };

  const handleToggleAvailability = async (nextAvailable: boolean) => {
    if (availabilityBusy || user.profile.availabilityLocked || user.isRestricted) return;
    setAvailabilityBusy(true);
    setAvailabilityFeedback(null);
    try {
      await authService.updateMyAvailability({
        is_available: nextAvailable,
        unavailable_reason: nextAvailable ? null : 'Manually marked unavailable',
      });
      await refreshProfile();
      setAvailabilityFeedback({
        tone: 'success',
        text: nextAvailable
          ? 'You are now marked Available for NGO assignments.'
          : 'You are now marked Unavailable.',
      });
    } catch (err) {
      if (!handleApiError(err)) {
        setAvailabilityFeedback({
          tone: 'danger',
          text: err instanceof Error ? err.message : 'Unable to update availability.',
        });
      }
    } finally {
      setAvailabilityBusy(false);
    }
  };

  const handleConfirmLeaveNgo = async () => {
    if (!user.membership.activeMembershipId || resigning) return;
    setResigning(true);
    setMembershipFeedback(null);
    try {
      await authService.resignMembership(
        user.membership.activeMembershipId,
        'Volunteer confirmed leaving NGO via Android app'
      );
      setLeaveConfirmOpen(false);
      setMembershipFeedback({
        tone: 'success',
        text: 'You have left this NGO membership. Historical records are preserved.',
      });
      await refreshProfile();
    } catch (err) {
      setLeaveConfirmOpen(false);
      if (!handleApiError(err)) {
        setMembershipFeedback({
          tone: 'danger',
          text: err instanceof Error ? err.message : 'Unable to leave NGO membership.',
        });
      }
    } finally {
      setResigning(false);
    }
  };

  const handleAcceptPendingInvite = async (inviteCode: string) => {
    setMembershipFeedback(null);
    try {
      await authService.redeemVolunteerInvitation(inviteCode);
      setMembershipFeedback({
        tone: 'success',
        text: `Invitation ${inviteCode} accepted! Your membership is now pending NGO confirmation.`,
      });
      await refreshProfile();
    } catch (err) {
      if (!handleApiError(err)) {
        setMembershipFeedback({
          tone: 'danger',
          text: err instanceof Error ? err.message : 'Unable to accept invitation.',
        });
      }
    }
  };

  const handleRequestPhoneOtp = async () => {
    setPhoneFeedback(null);
    const normalized = normalizeExplicitInternationalPhone(newPhone);
    if (!isValidE164Phone(normalized)) {
      setPhoneFeedback({ tone: 'danger', text: t('invalidPhoneError') });
      return;
    }
    setPhoneBusy(true);
    try {
      const res = await authService.requestPhoneChange(normalized);
      if (res.challenge_id) {
        setPhoneChallengeId(res.challenge_id);
      }
    } catch (err) {
      if (!handleApiError(err)) {
        setPhoneFeedback({
          tone: 'danger',
          text: err instanceof Error ? err.message : 'Unable to send phone-change code.',
        });
      }
    } finally {
      setPhoneBusy(false);
    }
  };

  const handleVerifyPhoneOtp = async () => {
    if (!phoneChallengeId) return;
    setPhoneFeedback(null);
    setPhoneBusy(true);
    try {
      await authService.verifyPhoneChange(phoneChallengeId, phoneOtp);
      setPhoneFeedback({ tone: 'success', text: t('phoneUpdated') });
      setPhoneChallengeId(null);
      setNewPhone('');
      setPhoneOtp('');
      setShowPhoneForm(false);
      await refreshProfile();
    } catch (err) {
      if (!handleApiError(err)) {
        setPhoneFeedback({
          tone: 'danger',
          text: err instanceof Error ? err.message : 'Unable to verify code.',
        });
      }
    } finally {
      setPhoneBusy(false);
    }
  };

  return (
    <SafeAreaView style={styles.safeArea} edges={['top']}>
      <ScrollView
        contentContainerStyle={styles.content}
        refreshControl={
          <RefreshControl refreshing={refreshing} onRefresh={() => void refreshProfile()} />
        }
      >
        <Text style={styles.screenTitle}>{t('profileTitle')}</Text>

        {user.isRestricted ? (
          <AlertBanner
            tone="warning"
            title={t('accountRestrictedTitle')}
            message={t('accountRestrictedBody')}
          />
        ) : null}

        {user.canSwitchCapabilities && activeCapability ? (
          <SectionCard title={t('switchCapability')}>
            <CapabilitySwitcherBar
              active={activeCapability}
              available={user.availableCapabilities}
              volunteerLabel={t('capabilityVolunteer')}
              independentLabel={t('capabilityIndependent')}
              donorLabel="Donor"
              onSwitch={(cap) => void switchCapability(cap)}
            />
          </SectionCard>
        ) : null}

        {/* Account & Editable Profile Card */}
        <SectionCard
          title={t('accountSection')}
          rightElement={
            <StatusBadge
              label={user.accountStatus.toUpperCase()}
              tone={user.isRestricted ? 'warning' : 'success'}
            />
          }
        >
          {profileFeedback ? (
            <AlertBanner tone={profileFeedback.tone} message={profileFeedback.text} />
          ) : null}

          {!editingProfile ? (
            <View>
              {user.profile.profilePhotoUrl ? (
                <View style={styles.avatarRow}>
                  <Image
                    source={{ uri: user.profile.profilePhotoUrl }}
                    style={styles.avatarImage}
                    accessibilityLabel="Profile photo"
                  />
                  <View style={styles.avatarMeta}>
                    <Text style={styles.avatarName}>{user.fullName}</Text>
                    <Text style={styles.avatarSub}>
                      {displayRoles.map(formatRoleLabel).join(', ') || 'UniteCare Member'}
                    </Text>
                  </View>
                </View>
              ) : null}

              <InfoRow label={t('fullName')} value={user.fullName} />
              <InfoRow label={t('phone')} value={user.phone || '—'} />
              <InfoRow label={t('email')} value={user.email || '—'} />
              <InfoRow
                label={t('roles')}
                value={displayRoles.map(formatRoleLabel).join(', ') || '—'}
              />
              <InfoRow
                label="Location"
                value={
                  [
                    user.profile.addressLine,
                    user.profile.locationLocality,
                    user.profile.locationCity,
                    user.profile.locationDistrict,
                    user.profile.locationState,
                    user.profile.locationPostalCode,
                  ]
                    .filter(Boolean)
                    .join(', ') || '—'
                }
              />
              {!isDonorOnly ? (
                <>
                  <InfoRow
                    label="Skills"
                    value={user.profile.skills.join(', ') || '—'}
                  />
                  <InfoRow
                    label="Qualifications"
                    value={user.profile.qualifications.join(', ') || '—'}
                  />
                  <InfoRow
                    label="Experience"
                    value={user.profile.experienceSummary || '—'}
                  />
                  <InfoRow
                    label="Availability Pref."
                    value={user.profile.availability || '—'}
                  />
                  {user.profile.emergencyContactName || user.profile.emergencyContactPhone ? (
                    <InfoRow
                      label="Emergency Contact"
                      value={[
                        user.profile.emergencyContactName,
                        user.profile.emergencyContactPhone,
                      ]
                        .filter(Boolean)
                        .join(' · ')}
                    />
                  ) : null}
                </>
              ) : null}
              <InfoRow
                label="Languages"
                value={user.profile.languages.join(', ') || '—'}
              />
              {user.profile.roleSpecificNotes ? (
                <InfoRow
                  label={isDonorOnly ? 'Support Focus' : 'Role Notes'}
                  value={user.profile.roleSpecificNotes}
                />
              ) : null}

              {!user.isRestricted ? (
                <View style={styles.actionGap}>
                  <MobileButton label="Edit Profile" onPress={openEditProfile} />
                </View>
              ) : null}
            </View>
          ) : (
            <View>
              <View style={styles.photoEditRow}>
                {photoDataUrl ? (
                  <Image
                    source={{ uri: photoDataUrl }}
                    style={styles.avatarImage}
                    accessibilityLabel="Selected profile photo"
                  />
                ) : (
                  <View style={styles.avatarPlaceholder}>
                    <Text style={styles.avatarPlaceholderText}>
                      {(fullNameInput || user.fullName || 'U').slice(0, 1).toUpperCase()}
                    </Text>
                  </View>
                )}
                <View style={styles.photoEditBtns}>
                  <MobileButton
                    label={photoDataUrl ? 'Change Photo' : 'Add Profile Photo'}
                    variant="outline"
                    onPress={() => void handlePickProfilePhoto()}
                  />
                  {photoDataUrl ? (
                    <MobileButton
                      label="Remove Photo"
                      variant="secondary"
                      onPress={() => setPhotoDataUrl(null)}
                    />
                  ) : null}
                </View>
              </View>

              <FormField
                label="Full Name *"
                value={fullNameInput}
                onChangeText={setFullNameInput}
                placeholder="Your full name"
                maxLength={255}
              />
              <FormField
                label="Email Address"
                value={emailInput}
                onChangeText={setEmailInput}
                placeholder="name@example.org"
                keyboardType="email-address"
                autoCapitalize="none"
                maxLength={320}
              />
              <FormField
                label="Address"
                value={addressLineInput}
                onChangeText={setAddressLineInput}
                placeholder="Street, house, or landmark"
                maxLength={500}
              />
              <FormField
                label="Locality / Village"
                value={localityInput}
                onChangeText={setLocalityInput}
                placeholder="Ward, locality, or village"
                maxLength={150}
              />
              <FormField
                label="City / Town"
                value={cityInput}
                onChangeText={setCityInput}
                maxLength={128}
              />
              <FormField
                label="District"
                value={districtInput}
                onChangeText={setDistrictInput}
                maxLength={128}
              />
              <FormField
                label="State / Province"
                value={stateInput}
                onChangeText={setStateInput}
                maxLength={128}
              />
              <FormField
                label="PIN / Postal Code"
                value={postalCodeInput}
                onChangeText={(v) => setPostalCodeInput(v.replace(/\D/g, '').slice(0, 10))}
                keyboardType="number-pad"
                maxLength={10}
              />
              <FormField
                label="Languages (comma-separated)"
                value={languagesInput}
                onChangeText={setLanguagesInput}
                placeholder="e.g. English, Bengali, Hindi"
              />

              {!isDonorOnly ? (
                <>
                  <FormField
                    label="Skills (comma-separated)"
                    value={skillsInput}
                    onChangeText={setSkillsInput}
                    placeholder="e.g. First Aid, Logistics, Surveying"
                  />
                  <FormField
                    label="Qualifications (comma-separated)"
                    value={qualificationsInput}
                    onChangeText={setQualificationsInput}
                    placeholder="e.g. CPR Certified, BSW, Nursing Diploma"
                  />
                  <FormField
                    label="Experience Summary"
                    value={experienceInput}
                    onChangeText={setExperienceInput}
                    placeholder="Field coordination, relief drives, medical camps..."
                    multiline
                    numberOfLines={3}
                    maxLength={2000}
                  />
                  <FormField
                    label="Availability Preferences"
                    value={availabilityPrefInput}
                    onChangeText={setAvailabilityPrefInput}
                    placeholder="e.g. Weekends & emergency evenings"
                    maxLength={128}
                  />
                  <FormField
                    label="Emergency Contact Name (Private)"
                    value={emergencyNameInput}
                    onChangeText={setEmergencyNameInput}
                    maxLength={255}
                  />
                  <FormField
                    label="Emergency Contact Phone (Private)"
                    value={emergencyPhoneInput}
                    onChangeText={setEmergencyPhoneInput}
                    keyboardType="phone-pad"
                    maxLength={32}
                    helperText="Stored privately for safety coordination only; never exposed publicly."
                  />
                </>
              ) : null}

              <FormField
                label={isDonorOnly ? 'Support Focus & Areas of Interest' : 'Role-Specific Notes'}
                value={roleNotesInput}
                onChangeText={setRoleNotesInput}
                placeholder={
                  isDonorOnly
                    ? 'e.g. Medical camps, emergency food kits, child nutrition'
                    : 'Optional notes relevant to your field role'
                }
                multiline
                numberOfLines={2}
                maxLength={2000}
              />

              <View style={styles.rowBtns}>
                <View style={styles.half}>
                  <MobileButton
                    label={t('cancel')}
                    variant="outline"
                    onPress={() => {
                      setEditingProfile(false);
                      setProfileFeedback(null);
                    }}
                  />
                </View>
                <View style={styles.half}>
                  <MobileButton
                    label="Save Changes"
                    loading={profileSaving}
                    onPress={() => void handleSaveProfile()}
                  />
                </View>
              </View>
            </View>
          )}

          {phoneFeedback ? (
            <View style={styles.feedbackWrap}>
              <AlertBanner tone={phoneFeedback.tone} message={phoneFeedback.text} />
            </View>
          ) : null}

          {!user.isRestricted && !editingProfile ? (
            !showPhoneForm ? (
              <View style={styles.actionGap}>
                <MobileButton
                  label={t('updatePhone')}
                  variant="outline"
                  onPress={() => {
                    setShowPhoneForm(true);
                    setPhoneFeedback(null);
                  }}
                />
              </View>
            ) : (
              <View style={styles.phoneForm}>
                <FormField
                  label={t('newPhone')}
                  value={newPhone}
                  onChangeText={setNewPhone}
                  placeholder={t('phonePlaceholder')}
                  keyboardType="phone-pad"
                  autoCapitalize="none"
                />
                {!phoneChallengeId ? (
                  <View style={styles.rowBtns}>
                    <View style={styles.half}>
                      <MobileButton
                        label={t('cancel')}
                        variant="outline"
                        onPress={() => setShowPhoneForm(false)}
                      />
                    </View>
                    <View style={styles.half}>
                      <MobileButton
                        label={t('sendCode')}
                        loading={phoneBusy}
                        disabled={!newPhone.trim()}
                        onPress={() => void handleRequestPhoneOtp()}
                      />
                    </View>
                  </View>
                ) : (
                  <View>
                    <FormField
                      label={t('otpPlaceholder')}
                      value={phoneOtp}
                      onChangeText={(v) => setPhoneOtp(v.replace(/\D/g, '').slice(0, 6))}
                      keyboardType="number-pad"
                      maxLength={6}
                    />
                    <View style={styles.rowBtns}>
                      <View style={styles.half}>
                        <MobileButton
                          label={t('cancel')}
                          variant="outline"
                          onPress={() => {
                            setPhoneChallengeId(null);
                            setPhoneOtp('');
                            setShowPhoneForm(false);
                          }}
                        />
                      </View>
                      <View style={styles.half}>
                        <MobileButton
                          label={t('confirm')}
                          loading={phoneBusy}
                          disabled={phoneOtp.length !== 6}
                          onPress={() => void handleVerifyPhoneOtp()}
                        />
                      </View>
                    </View>
                  </View>
                )}
              </View>
            )
          ) : null}
        </SectionCard>

        {/* Volunteer Availability Control (for Volunteers & Field Workers) */}
        {user.availableCapabilities.includes('volunteer') ? (
          <SectionCard
            title="Volunteer Availability"
            rightElement={
              <StatusBadge
                label={
                  user.profile.availabilityLocked
                    ? 'LOCKED · ON ASSIGNMENT'
                    : user.profile.isAvailable
                      ? 'AVAILABLE'
                      : 'UNAVAILABLE'
                }
                tone={
                  user.profile.availabilityLocked
                    ? 'warning'
                    : user.profile.isAvailable
                      ? 'success'
                      : 'neutral'
                }
              />
            }
          >
            {availabilityFeedback ? (
              <AlertBanner
                tone={availabilityFeedback.tone}
                message={availabilityFeedback.text}
              />
            ) : null}

            <View style={styles.availabilityRow}>
              <View style={styles.availabilityTextWrap}>
                <Text style={styles.availabilityTitle}>
                  {user.profile.isAvailable ? 'Available for Assignments' : 'Currently Unavailable'}
                </Text>
                <Text style={styles.availabilitySub}>
                  {user.profile.availabilityLocked
                    ? user.profile.availabilityLockReason ||
                      'Availability is temporarily locked while you complete an accepted assignment.'
                    : 'Toggle whether your NGO coordinators can dispatch new field assignments to you.'}
                </Text>
              </View>
              <Switch
                accessibilityLabel="Volunteer availability toggle"
                value={user.profile.isAvailable}
                disabled={
                  availabilityBusy || user.profile.availabilityLocked || user.isRestricted
                }
                onValueChange={(next) => void handleToggleAvailability(next)}
                trackColor={{ false: colors.borderStrong, true: colors.primary }}
              />
            </View>
          </SectionCard>
        ) : null}

        {/* NGO Membership Card */}
        <SectionCard
          title={t('membershipSection')}
          rightElement={
            user.membership.membershipStatus ? (
              <StatusBadge
                label={user.membership.membershipStatus.replace(/_/g, ' ').toUpperCase()}
                tone={
                  user.membership.membershipStatus === 'active'
                    ? 'success'
                    : user.membership.membershipStatus === 'deactivated' ||
                        user.membership.membershipStatus === 'removed'
                      ? 'danger'
                      : 'warning'
                }
              />
            ) : undefined
          }
        >
          {membershipFeedback ? (
            <View style={styles.feedbackWrap}>
              <AlertBanner tone={membershipFeedback.tone} message={membershipFeedback.text} />
            </View>
          ) : null}

          {user.membership.organizationId ? (
            <View>
              <InfoRow
                label={t('ngoName')}
                value={user.membership.organizationName || '—'}
              />
              {user.membership.organizationOfficialReference ? (
                <InfoRow
                  label={t('ngoReference')}
                  value={user.membership.organizationOfficialReference}
                />
              ) : null}
              <InfoRow
                label={t('memberId')}
                value={user.membership.backendMemberId || t('memberIdNotIssued')}
              />
              <InfoRow
                label={t('homeBranch')}
                value={
                  user.membership.homeBranch
                    ? user.membership.homeBranch.branch_code
                      ? `${user.membership.homeBranch.name} (${user.membership.homeBranch.branch_code})`
                      : user.membership.homeBranch.name
                    : '—'
                }
              />
              <InfoRow
                label={t('membershipScope')}
                value={
                  user.membership.isOrgWideScope ? t('scopeOrgWide') : t('scopeBranch')
                }
              />
              {user.membership.activeMembershipId && !user.isRestricted ? (
                <View style={styles.actionGap}>
                  <MobileButton
                    label="Leave NGO"
                    variant="danger"
                    loading={resigning}
                    onPress={() => setLeaveConfirmOpen(true)}
                  />
                </View>
              ) : null}
            </View>
          ) : (
            <View>
              <Text style={styles.mutedText}>
                {user.membership.membershipStatus === 'deactivated' ||
                user.membership.membershipStatus === 'removed'
                  ? 'Your previous NGO membership has ended. You may apply to or accept an invitation from another NGO.'
                  : isDonorOnly
                    ? 'Donors operate independently and do not require NGO membership. You may optionally join an NGO as a volunteer if you wish.'
                    : t('noMembership')}
              </Text>
              {user.membership.pendingInvitations.length > 0 ? (
                <View style={styles.reqSection}>
                  <Text style={styles.reqHeading}>Pending Volunteer Invitations</Text>
                  {user.membership.pendingInvitations.map((inv) => (
                    <View key={inv.id} style={styles.reqRow}>
                      <View style={styles.reqInfo}>
                        <Text style={styles.reqOrg}>
                          {inv.organization_name || inv.organization_id}
                        </Text>
                        <Text style={styles.reqMeta}>Code: {inv.invite_code}</Text>
                      </View>
                      <MobileButton
                        label="Accept"
                        onPress={() => void handleAcceptPendingInvite(inv.invite_code)}
                      />
                    </View>
                  ))}
                </View>
              ) : null}
              {!user.isRestricted && !user.membership.latestPendingRequest ? (
                <View style={styles.actionGap}>
                  <MobileButton
                    label={showJoinNgo ? t('close') : t('pathJoinNgo')}
                    variant="outline"
                    onPress={() => setShowJoinNgo((prev) => !prev)}
                  />
                </View>
              ) : null}
            </View>
          )}

          {user.membership.membershipRequests.length > 0 ? (
            <View style={styles.reqSection}>
              <Text style={styles.reqHeading}>{t('membershipRequests')}</Text>
              {user.membership.membershipRequests.map((req) => (
                <View key={req.id} style={styles.reqRow}>
                  <View style={styles.reqInfo}>
                    <Text style={styles.reqOrg}>
                      {req.organization_display_name ||
                        req.organization_name ||
                        req.organization_id}
                    </Text>
                    {req.branch_name ? (
                      <Text style={styles.reqMeta}>{req.branch_name}</Text>
                    ) : null}
                    {req.decision_reason ? (
                      <Text style={styles.reqMeta}>{req.decision_reason}</Text>
                    ) : null}
                  </View>
                  <StatusBadge
                    label={tDynamic('requestStatus_', req.status)}
                    tone={
                      req.status === 'approved'
                        ? 'success'
                        : req.status === 'rejected' || req.status === 'revoked'
                          ? 'danger'
                          : 'warning'
                    }
                  />
                </View>
              ))}
            </View>
          ) : null}
        </SectionCard>

        {showJoinNgo && !user.membership.organizationId ? (
          <JoinNgoPanel onSuccess={() => setShowJoinNgo(false)} />
        ) : null}

        <SectionCard title={t('languageSection')}>
          <LanguageSwitcher
            current={locale}
            onChange={(loc) => void setLocale(loc)}
          />
        </SectionCard>

        <View style={styles.signOutBlock}>
          <MobileButton
            label={t('signOut')}
            variant="secondary"
            onPress={() => void signOut()}
          />
          <MobileButton
            label={t('signOutAll')}
            variant="danger"
            onPress={() => void signOutAll()}
          />
        </View>
      </ScrollView>

      {/* Safe Confirmation Dialog Before Leaving NGO */}
      <ConfirmationModal
        visible={leaveConfirmOpen}
        title="Leave this NGO?"
        body="Leaving this NGO may remove your access to its assignments, activities, and organization-specific features. You may need approval to join again."
        confirmLabel="Leave NGO"
        cancelLabel={t('cancel')}
        danger
        loading={resigning}
        onCancel={() => {
          if (!resigning) setLeaveConfirmOpen(false);
        }}
        onConfirm={() => void handleConfirmLeaveNgo()}
      />
    </SafeAreaView>
  );
}

function InfoRow({ label, value }: { label: string; value: string }) {
  return (
    <View style={styles.infoRow}>
      <Text style={styles.infoLabel}>{label}</Text>
      <Text style={styles.infoValue}>{value}</Text>
    </View>
  );
}

const styles = StyleSheet.create({
  safeArea: {
    flex: 1,
    backgroundColor: colors.background,
  },
  content: {
    padding: spacing.lg,
  },
  screenTitle: {
    fontSize: typography.title,
    fontWeight: '700',
    color: colors.textPrimary,
    marginBottom: spacing.md,
  },
  avatarRow: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: spacing.md,
    marginBottom: spacing.md,
  },
  avatarImage: {
    width: 56,
    height: 56,
    borderRadius: 28,
    backgroundColor: colors.surfaceMuted,
  },
  avatarPlaceholder: {
    width: 56,
    height: 56,
    borderRadius: 28,
    backgroundColor: colors.primarySoft,
    alignItems: 'center',
    justifyContent: 'center',
  },
  avatarPlaceholderText: {
    fontSize: 22,
    fontWeight: '800',
    color: colors.primaryDarkText,
  },
  avatarMeta: {
    flex: 1,
  },
  avatarName: {
    fontSize: typography.subheading,
    fontWeight: '700',
    color: colors.textPrimary,
  },
  avatarSub: {
    fontSize: typography.caption,
    color: colors.textSecondary,
    marginTop: 2,
  },
  photoEditRow: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: spacing.md,
    marginBottom: spacing.md,
  },
  photoEditBtns: {
    flex: 1,
    gap: spacing.xs,
  },
  infoRow: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    paddingVertical: spacing.xs,
    borderBottomWidth: 1,
    borderBottomColor: colors.border,
    gap: spacing.md,
  },
  infoLabel: {
    fontSize: typography.caption,
    color: colors.textSecondary,
    fontWeight: '600',
  },
  infoValue: {
    fontSize: typography.body,
    color: colors.textPrimary,
    fontWeight: '600',
    textAlign: 'right',
    flexShrink: 1,
  },
  availabilityRow: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    gap: spacing.md,
  },
  availabilityTextWrap: {
    flex: 1,
  },
  availabilityTitle: {
    fontSize: typography.body,
    fontWeight: '700',
    color: colors.textPrimary,
  },
  availabilitySub: {
    fontSize: typography.caption,
    color: colors.textSecondary,
    marginTop: 2,
    lineHeight: 18,
  },
  feedbackWrap: {
    marginTop: spacing.sm,
  },
  actionGap: {
    marginTop: spacing.md,
  },
  phoneForm: {
    marginTop: spacing.md,
    paddingTop: spacing.md,
    borderTopWidth: 1,
    borderTopColor: colors.border,
  },
  rowBtns: {
    flexDirection: 'row',
    gap: spacing.sm,
  },
  half: {
    flex: 1,
  },
  mutedText: {
    fontSize: typography.body,
    color: colors.textMuted,
  },
  reqSection: {
    marginTop: spacing.md,
    paddingTop: spacing.md,
    borderTopWidth: 1,
    borderTopColor: colors.border,
  },
  reqHeading: {
    fontSize: typography.caption,
    fontWeight: '700',
    color: colors.textSecondary,
    marginBottom: spacing.xs,
  },
  reqRow: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    paddingVertical: spacing.xs,
    gap: spacing.sm,
  },
  reqInfo: {
    flex: 1,
  },
  reqOrg: {
    fontSize: typography.body,
    fontWeight: '600',
    color: colors.textPrimary,
  },
  reqMeta: {
    fontSize: typography.caption,
    color: colors.textSecondary,
  },
  signOutBlock: {
    gap: spacing.sm,
    marginTop: spacing.sm,
    marginBottom: spacing.xl,
  },
});
