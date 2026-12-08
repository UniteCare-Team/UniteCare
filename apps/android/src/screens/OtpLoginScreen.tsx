/**
 * Native Mobile OTP Login & Role-Aware Onboarding Entry Screen
 *
 * Supports all 5 UniteCare mobile user profiles on a single canonical identity:
 * 1. NGO Volunteer (NGO-governed membership — OTP Sign In)
 * 2. NGO Field Worker / Reporter (NGO-governed membership — OTP Sign In)
 * 3. Independent Field Reporter (OTP Sign In or Platform-Scope Registration)
 * 4. Independent Social Worker (OTP Sign In or Platform-Scope Registration)
 * 5. Donor (OTP Sign In or Platform-Scope Registration)
 *
 * Never self-assigns privileged roles or NGO Owner, and never creates duplicate accounts.
 */

import React, { useState } from 'react';
import {
  KeyboardAvoidingView,
  Platform,
  Pressable,
  ScrollView,
  StyleSheet,
  Text,
  View,
} from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { useLocale } from '../context/LocaleContext';
import {
  classifyAuthError,
  isValidE164Phone,
  MobileAuthService,
  normalizeExplicitInternationalPhone,
  type IndependentRegistrationRole,
  type MobileOnboardingProfile,
} from '../services/auth';
import {
  MOBILE_ONBOARDING_PROFILES,
  type MobileOnboardingProfileOption,
} from '../services/onboardingProfiles';
import {
  AlertBanner,
  FormField,
  LanguageSwitcher,
  MobileButton,
} from '../components/MobileUI';
import { colors, radii, spacing, typography } from '../theme/tokens';

export { MOBILE_ONBOARDING_PROFILES };

export type OtpFlowMode = 'login' | 'register_independent';

export interface OtpLoginScreenProps {
  authService: MobileAuthService;
  initialError?: string | null;
  onOtpSent: (params: {
    challengeId: string;
    phone: string;
    mode: OtpFlowMode;
    selectedProfile: MobileOnboardingProfile;
    registrationRole?: IndependentRegistrationRole;
    resendCooldownSeconds: number;
  }) => void;
}

type ProfileOption = MobileOnboardingProfileOption;

export function OtpLoginScreen({
  authService,
  initialError,
  onOtpSent,
}: OtpLoginScreenProps) {
  const { locale, setLocale, t } = useLocale();
  const [selectedProfile, setSelectedProfile] =
    useState<MobileOnboardingProfile>('ngo_volunteer');
  const [mode, setMode] = useState<OtpFlowMode>('login');
  const [phoneNumber, setPhoneNumber] = useState('');
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(initialError ?? null);

  const activeProfile =
    MOBILE_ONBOARDING_PROFILES.find((p) => p.key === selectedProfile) ??
    MOBILE_ONBOARDING_PROFILES[0];

  const handleSelectProfile = (profile: ProfileOption) => {
    setSelectedProfile(profile.key);
    setError(null);
    if (!profile.supportsSelfRegistration) {
      setMode('login');
    }
  };

  const handleSubmit = async () => {
    setError(null);
    const normalized = normalizeExplicitInternationalPhone(phoneNumber);
    if (!isValidE164Phone(normalized)) {
      setError(t('invalidPhoneError'));
      return;
    }

    const effectiveMode: OtpFlowMode =
      activeProfile.supportsSelfRegistration && mode === 'register_independent'
        ? 'register_independent'
        : 'login';

    setLoading(true);
    try {
      const purpose = effectiveMode === 'register_independent' ? 'registration' : 'login';
      const res = await authService.requestOtp(normalized, purpose);
      onOtpSent({
        challengeId: res.challenge_id,
        phone: normalized,
        mode: effectiveMode,
        selectedProfile,
        registrationRole:
          effectiveMode === 'register_independent'
            ? activeProfile.registrationRole
            : undefined,
        resendCooldownSeconds: res.resend_cooldown_seconds || 30,
      });
    } catch (err) {
      const classified = classifyAuthError(err);
      setError(classified.message);
    } finally {
      setLoading(false);
    }
  };

  return (
    <SafeAreaView style={styles.safeArea}>
      <KeyboardAvoidingView
        style={styles.flex}
        behavior={Platform.OS === 'ios' ? 'padding' : undefined}
      >
        <ScrollView
          contentContainerStyle={styles.scrollContent}
          keyboardShouldPersistTaps="handled"
        >
          <View style={styles.topRow}>
            <LanguageSwitcher
              current={locale}
              onChange={(loc) => void setLocale(loc)}
              dark
            />
          </View>

          <View style={styles.headerBlock}>
            <View style={styles.logoBadge}>
              <Text style={styles.logoText}>UC</Text>
            </View>
            <Text style={styles.appTitle}>{t('appName')}</Text>
            <Text style={styles.heading}>{t('loginTitle')}</Text>
            <Text style={styles.subtitle}>{t('loginSubtitle')}</Text>
          </View>

          {error ? <AlertBanner tone="danger" message={error} /> : null}

          <View style={styles.card}>
            <Text style={styles.sectionLabel}>Choose Your Profile</Text>
            <View style={styles.profileList}>
              {MOBILE_ONBOARDING_PROFILES.map((profile) => {
                const isSelected = profile.key === selectedProfile;
                return (
                  <Pressable
                    key={profile.key}
                    accessibilityRole="radio"
                    accessibilityState={{ selected: isSelected }}
                    onPress={() => handleSelectProfile(profile)}
                    style={[
                      styles.profileCard,
                      isSelected && styles.profileCardActive,
                    ]}
                  >
                    <View style={styles.profileHeader}>
                      <Text
                        style={[
                          styles.profileTitle,
                          isSelected && styles.profileTitleActive,
                        ]}
                      >
                        {profile.label}
                      </Text>
                      <View
                        style={[
                          styles.radioOuter,
                          isSelected && styles.radioOuterActive,
                        ]}
                      >
                        {isSelected ? <View style={styles.radioInner} /> : null}
                      </View>
                    </View>
                    <Text style={styles.profileSubtitle}>{profile.subtitle}</Text>
                  </Pressable>
                );
              })}
            </View>

            {activeProfile.supportsSelfRegistration ? (
              <View style={styles.modeRow} accessibilityRole="tablist">
                <Pressable
                  accessibilityRole="tab"
                  accessibilityState={{ selected: mode === 'login' }}
                  onPress={() => {
                    setMode('login');
                    setError(null);
                  }}
                  style={[styles.modeTab, mode === 'login' && styles.modeTabActive]}
                >
                  <Text
                    style={[
                      styles.modeTabText,
                      mode === 'login' && styles.modeTabTextActive,
                    ]}
                  >
                    {t('signInMode')}
                  </Text>
                </Pressable>
                <Pressable
                  accessibilityRole="tab"
                  accessibilityState={{ selected: mode === 'register_independent' }}
                  onPress={() => {
                    setMode('register_independent');
                    setError(null);
                  }}
                  style={[
                    styles.modeTab,
                    mode === 'register_independent' && styles.modeTabActive,
                  ]}
                >
                  <Text
                    style={[
                      styles.modeTabText,
                      mode === 'register_independent' && styles.modeTabTextActive,
                    ]}
                  >
                    New {activeProfile.label}
                  </Text>
                </Pressable>
              </View>
            ) : (
              <Text style={styles.ngoGuidance}>
                NGO Volunteers &amp; Field Workers sign in with their verified mobile number.
                Existing memberships and roles are automatically restored from the server.
              </Text>
            )}

            <FormField
              label={t('phoneLabel')}
              value={phoneNumber}
              onChangeText={setPhoneNumber}
              placeholder={t('phonePlaceholder')}
              keyboardType="phone-pad"
              autoCapitalize="none"
              helperText={t('invalidPhoneError')}
            />

            <MobileButton
              label={t('requestOtpButton')}
              onPress={() => void handleSubmit()}
              loading={loading}
              disabled={!phoneNumber.trim()}
            />

            <Text style={styles.hintText}>
              {activeProfile.supportsSelfRegistration
                ? 'Using an existing phone number attaches this profile to your existing UniteCare identity without creating duplicate accounts or losing NGO memberships.'
                : t('registerHint')}
            </Text>
          </View>
        </ScrollView>
      </KeyboardAvoidingView>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  safeArea: {
    flex: 1,
    backgroundColor: colors.surfaceDark,
  },
  flex: {
    flex: 1,
  },
  scrollContent: {
    flexGrow: 1,
    padding: spacing.xl,
  },
  topRow: {
    alignItems: 'flex-end',
    marginBottom: spacing.md,
  },
  headerBlock: {
    alignItems: 'center',
    marginBottom: spacing.lg,
  },
  logoBadge: {
    width: 52,
    height: 52,
    borderRadius: radii.lg,
    backgroundColor: colors.primary,
    alignItems: 'center',
    justifyContent: 'center',
    marginBottom: spacing.sm,
  },
  logoText: {
    color: colors.textInverse,
    fontSize: 20,
    fontWeight: '800',
  },
  appTitle: {
    color: colors.primarySoft,
    fontSize: typography.caption,
    fontWeight: '700',
    letterSpacing: 0.5,
    marginBottom: spacing.xs,
  },
  heading: {
    color: colors.textInverse,
    fontSize: typography.title,
    fontWeight: '700',
    textAlign: 'center',
  },
  subtitle: {
    color: '#CBD5E1',
    fontSize: typography.body,
    textAlign: 'center',
    marginTop: spacing.xs,
    lineHeight: 20,
  },
  card: {
    backgroundColor: colors.surface,
    borderRadius: radii.lg,
    padding: spacing.lg,
  },
  sectionLabel: {
    fontSize: typography.caption,
    fontWeight: '700',
    color: colors.textSecondary,
    textTransform: 'uppercase',
    letterSpacing: 0.4,
    marginBottom: spacing.sm,
  },
  profileList: {
    gap: spacing.xs,
    marginBottom: spacing.md,
  },
  profileCard: {
    borderWidth: 1,
    borderColor: colors.borderStrong,
    borderRadius: radii.md,
    padding: spacing.sm,
    backgroundColor: colors.background,
  },
  profileCardActive: {
    borderColor: colors.primary,
    backgroundColor: colors.primarySoft,
  },
  profileHeader: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    gap: spacing.sm,
  },
  profileTitle: {
    fontSize: typography.body,
    fontWeight: '700',
    color: colors.textPrimary,
    flex: 1,
  },
  profileTitleActive: {
    color: colors.primaryDarkText,
  },
  profileSubtitle: {
    fontSize: typography.micro,
    color: colors.textSecondary,
    marginTop: 2,
    lineHeight: 16,
  },
  radioOuter: {
    width: 18,
    height: 18,
    borderRadius: 9,
    borderWidth: 2,
    borderColor: colors.borderStrong,
    alignItems: 'center',
    justifyContent: 'center',
  },
  radioOuterActive: {
    borderColor: colors.primary,
  },
  radioInner: {
    width: 8,
    height: 8,
    borderRadius: 4,
    backgroundColor: colors.primary,
  },
  modeRow: {
    flexDirection: 'row',
    backgroundColor: colors.surfaceMuted,
    borderRadius: radii.md,
    padding: 4,
    marginBottom: spacing.md,
    gap: 4,
  },
  modeTab: {
    flex: 1,
    minHeight: 40,
    borderRadius: radii.sm,
    alignItems: 'center',
    justifyContent: 'center',
    paddingHorizontal: spacing.sm,
  },
  modeTabActive: {
    backgroundColor: colors.primary,
  },
  modeTabText: {
    color: colors.textSecondary,
    fontSize: typography.caption,
    fontWeight: '700',
    textAlign: 'center',
  },
  modeTabTextActive: {
    color: colors.textInverse,
  },
  ngoGuidance: {
    fontSize: typography.caption,
    color: colors.textSecondary,
    backgroundColor: colors.surfaceMuted,
    padding: spacing.sm,
    borderRadius: radii.sm,
    marginBottom: spacing.md,
    lineHeight: 18,
  },
  hintText: {
    fontSize: typography.micro,
    color: colors.textMuted,
    marginTop: spacing.md,
    lineHeight: 16,
  },
});
