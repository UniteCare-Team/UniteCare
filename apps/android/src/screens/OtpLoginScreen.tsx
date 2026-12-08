/**
 * Native Mobile OTP Login & Role-Aware Onboarding Entry Screen
 *
 * Supports all 5 UniteCare mobile user profiles on a single canonical identity:
 * 1. NGO Volunteer
 * 2. NGO Field Worker / Reporter
 * 3. Independent Field Reporter
 * 4. Independent Social Worker
 * 5. Donor
 *
 * Never self-assigns privileged roles or NGO Owner, and never creates duplicate accounts.
 */

import React, { useMemo, useState } from 'react';
import {
  Image,
  KeyboardAvoidingView,
  Platform,
  Pressable,
  ScrollView,
  StyleSheet,
  Text,
  TextInput,
  useWindowDimensions,
  View,
} from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { Ionicons } from '@expo/vector-icons';
import { useLocale } from '../context/LocaleContext';
import {
  classifyAuthError,
  composePhoneWithCountryCode,
  isValidE164Phone,
  MobileAuthService,
  PHONE_COUNTRY_OPTIONS,
  type IndependentRegistrationRole,
  type MobileOnboardingProfile,
} from '../services/auth';
import {
  MOBILE_ONBOARDING_PROFILES,
  type MobileOnboardingProfileOption,
} from '../services/onboardingProfiles';
import {
  AlertBanner,
  LanguageSwitcher,
  MobileButton,
} from '../components/MobileUI';
import {
  breakpoints,
  colors,
  lineHeights,
  MIN_TOUCH_TARGET,
  radii,
  spacing,
  typography,
} from '../theme/tokens';

// eslint-disable-next-line @typescript-eslint/no-require-imports
const BRAND_MARK = require('../../assets/brand-mark.png');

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
  const { width } = useWindowDimensions();
  const isTwoColumn = width >= breakpoints.wideWidth;

  const [selectedProfile, setSelectedProfile] =
    useState<MobileOnboardingProfile>('ngo_volunteer');
  const [mode, setMode] = useState<OtpFlowMode>('login');
  const [countryCode, setCountryCode] = useState<string>('+91');
  const [countryPickerOpen, setCountryPickerOpen] = useState(false);
  const [phoneNumber, setPhoneNumber] = useState('');
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(initialError ?? null);

  const activeProfile =
    MOBILE_ONBOARDING_PROFILES.find((p) => p.key === selectedProfile) ??
    MOBILE_ONBOARDING_PROFILES[0];

  const activeCountry =
    PHONE_COUNTRY_OPTIONS.find((c) => c.code === countryCode) ??
    PHONE_COUNTRY_OPTIONS[0];

  const composedPhone = useMemo(
    () => composePhoneWithCountryCode(countryCode, phoneNumber),
    [countryCode, phoneNumber]
  );
  const phoneReady = isValidE164Phone(composedPhone);

  const handleSelectProfile = (profile: ProfileOption) => {
    setSelectedProfile(profile.key);
    setError(null);
    if (!profile.supportsSelfRegistration) {
      setMode('login');
    }
  };

  const handleSubmit = async () => {
    if (loading) return;
    setError(null);

    if (!phoneReady) {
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
      const res = await authService.requestOtp(composedPhone, purpose);
      onOtpSent({
        challengeId: res.challenge_id,
        phone: composedPhone,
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
          {/* Compact Header Row: Brand + Language Switcher */}
          <View style={styles.topRow}>
            <View style={styles.topBrand}>
              <View style={styles.logoBadge}>
                <Image
                  source={BRAND_MARK}
                  style={styles.logoImage}
                  resizeMode="contain"
                  accessibilityLabel="UniteCare"
                />
              </View>
              <Text style={styles.appTitle}>UniteCare</Text>
            </View>
            <LanguageSwitcher
              current={locale}
              onChange={(loc) => void setLocale(loc)}
              dark
            />
          </View>

          <View style={styles.headerBlock}>
            <Text style={styles.heading}>{t('loginTitle')}</Text>
            <Text style={styles.subtitle}>{t('loginSubtitle')}</Text>
          </View>

          {error ? <AlertBanner tone="danger" message={error} /> : null}

          <View style={styles.card}>
            <Text style={styles.sectionLabel}>Choose Your Role</Text>
            <View
              style={[
                styles.profileList,
                isTwoColumn && styles.profileGrid,
              ]}
            >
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
                      isTwoColumn && styles.profileCardTwoCol,
                      isSelected && styles.profileCardActive,
                    ]}
                  >
                    <View style={styles.profileRow}>
                      <View
                        style={[
                          styles.profileIconWrap,
                          isSelected && styles.profileIconWrapActive,
                        ]}
                      >
                        <Ionicons
                          name={profile.iconName}
                          size={18}
                          color={isSelected ? colors.textInverse : colors.primaryDarkText}
                        />
                      </View>
                      <View style={styles.profileTextCol}>
                        <Text
                          style={[
                            styles.profileTitle,
                            isSelected && styles.profileTitleActive,
                          ]}
                        >
                          {profile.label}
                        </Text>
                        <Text style={styles.profileSubtitle}>{profile.subtitle}</Text>
                      </View>
                      <View
                        style={[
                          styles.radioOuter,
                          isSelected && styles.radioOuterActive,
                        ]}
                      >
                        {isSelected ? <View style={styles.radioInner} /> : null}
                      </View>
                    </View>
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
                Existing NGO memberships and approved roles are restored automatically after OTP sign-in.
              </Text>
            )}

            {/* Phone Number Entry with Country Code Selector (Defaults to India +91) */}
            <View style={styles.phoneSection}>
              <Text style={styles.fieldLabel}>{t('phoneLabel')}</Text>
              <View style={styles.phoneInputRow}>
                <Pressable
                  accessibilityRole="button"
                  accessibilityLabel={`Country code ${activeCountry.label}`}
                  onPress={() => setCountryPickerOpen((prev) => !prev)}
                  style={styles.countryBtn}
                >
                  <Text style={styles.countryBtnText}>{activeCountry.shortLabel}</Text>
                  <Ionicons
                    name={countryPickerOpen ? 'chevron-up' : 'chevron-down'}
                    size={14}
                    color={colors.textSecondary}
                  />
                </Pressable>

                <TextInput
                  accessibilityLabel={t('phoneLabel')}
                  value={phoneNumber}
                  onChangeText={(val) => {
                    setPhoneNumber(val);
                    if (error) setError(null);
                  }}
                  placeholder={
                    countryCode === 'other'
                      ? activeCountry.sample
                      : activeCountry.sample
                  }
                  placeholderTextColor={colors.textMuted}
                  keyboardType="phone-pad"
                  autoCapitalize="none"
                  style={styles.phoneTextInput}
                />
              </View>

              {countryPickerOpen ? (
                <View style={styles.countryList}>
                  {PHONE_COUNTRY_OPTIONS.map((opt) => {
                    const selected = opt.code === countryCode;
                    return (
                      <Pressable
                        key={opt.code}
                        accessibilityRole="radio"
                        accessibilityState={{ selected }}
                        onPress={() => {
                          setCountryCode(opt.code);
                          setCountryPickerOpen(false);
                        }}
                        style={[
                          styles.countryPill,
                          selected && styles.countryPillActive,
                        ]}
                      >
                        <Text
                          style={[
                            styles.countryPillText,
                            selected && styles.countryPillTextActive,
                          ]}
                        >
                          {opt.label}
                        </Text>
                      </Pressable>
                    );
                  })}
                </View>
              ) : null}

              <Text style={styles.phoneHelper}>
                {countryCode === 'other'
                  ? 'Include your full country code starting with + (e.g. +65 9123 4567).'
                  : 'Defaulting to India (+91). Tap country code to switch for international numbers.'}
              </Text>
            </View>

            <MobileButton
              label={t('requestOtpButton')}
              onPress={() => void handleSubmit()}
              loading={loading}
              disabled={!phoneReady}
            />

            <Text style={styles.hintText}>
              {activeProfile.supportsSelfRegistration
                ? 'Using your existing phone number attaches this profile to your UniteCare account without losing NGO memberships. Verified via secure one-time SMS code.'
                : 'Verified via secure one-time SMS code. Volunteer access activates once an NGO approves your membership or invitation.'}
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
    padding: spacing.lg,
    paddingBottom: spacing.xxl,
  },
  topRow: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    alignItems: 'center',
    justifyContent: 'space-between',
    gap: spacing.sm,
    marginBottom: spacing.md,
  },
  topBrand: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: spacing.sm,
  },
  logoBadge: {
    width: 40,
    height: 40,
    borderRadius: radii.md,
    backgroundColor: colors.surface,
    alignItems: 'center',
    justifyContent: 'center',
    padding: 5,
  },
  logoImage: {
    width: 28,
    height: 28,
  },
  appTitle: {
    color: colors.textInverse,
    fontSize: typography.subheading,
    fontWeight: '700',
  },
  headerBlock: {
    marginBottom: spacing.md,
  },
  heading: {
    color: colors.textInverse,
    fontSize: typography.title,
    lineHeight: lineHeights.title,
    fontWeight: '700',
  },
  subtitle: {
    color: '#CBD5E1',
    fontSize: typography.body,
    lineHeight: lineHeights.body,
    marginTop: spacing.xs,
  },
  card: {
    backgroundColor: colors.surface,
    borderRadius: radii.lg,
    padding: spacing.lg,
  },
  sectionLabel: {
    fontSize: typography.caption,
    lineHeight: lineHeights.caption,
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
  profileGrid: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    gap: spacing.sm,
  },
  profileCard: {
    borderWidth: 1,
    borderColor: colors.borderStrong,
    borderRadius: radii.md,
    padding: spacing.sm,
    backgroundColor: colors.background,
  },
  profileCardTwoCol: {
    flexBasis: '48%',
    flexGrow: 1,
    minWidth: 220,
  },
  profileCardActive: {
    borderColor: colors.primary,
    backgroundColor: colors.primarySoft,
  },
  profileRow: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: spacing.sm,
  },
  profileIconWrap: {
    width: 34,
    height: 34,
    borderRadius: radii.sm,
    backgroundColor: colors.surface,
    borderWidth: 1,
    borderColor: colors.border,
    alignItems: 'center',
    justifyContent: 'center',
  },
  profileIconWrapActive: {
    backgroundColor: colors.primary,
    borderColor: colors.primary,
  },
  profileTextCol: {
    flex: 1,
    minWidth: 0,
  },
  profileTitle: {
    fontSize: typography.body,
    lineHeight: lineHeights.body,
    fontWeight: '700',
    color: colors.textPrimary,
  },
  profileTitleActive: {
    color: colors.primaryDarkText,
  },
  profileSubtitle: {
    fontSize: typography.micro,
    lineHeight: lineHeights.micro,
    color: colors.textSecondary,
    marginTop: 2,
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
    minWidth: 0,
    minHeight: 40,
    borderRadius: radii.sm,
    alignItems: 'center',
    justifyContent: 'center',
    paddingHorizontal: spacing.xs,
    paddingVertical: spacing.xs,
  },
  modeTabActive: {
    backgroundColor: colors.primary,
  },
  modeTabText: {
    color: colors.textSecondary,
    fontSize: typography.caption,
    lineHeight: 16,
    fontWeight: '700',
    textAlign: 'center',
    flexShrink: 1,
  },
  modeTabTextActive: {
    color: colors.textInverse,
  },
  ngoGuidance: {
    fontSize: typography.caption,
    lineHeight: lineHeights.caption,
    color: colors.textSecondary,
    backgroundColor: colors.surfaceMuted,
    padding: spacing.sm,
    borderRadius: radii.sm,
    marginBottom: spacing.md,
  },
  phoneSection: {
    marginBottom: spacing.md,
  },
  fieldLabel: {
    fontSize: typography.caption,
    lineHeight: lineHeights.caption,
    fontWeight: '700',
    color: colors.textSecondary,
    marginBottom: spacing.xs,
  },
  phoneInputRow: {
    flexDirection: 'row',
    alignItems: 'stretch',
    gap: spacing.xs,
  },
  countryBtn: {
    minHeight: MIN_TOUCH_TARGET,
    paddingHorizontal: spacing.sm,
    borderRadius: radii.md,
    borderWidth: 1,
    borderColor: colors.borderStrong,
    backgroundColor: colors.surfaceMuted,
    flexDirection: 'row',
    alignItems: 'center',
    gap: 4,
  },
  countryBtnText: {
    fontSize: typography.caption,
    fontWeight: '700',
    color: colors.textPrimary,
  },
  phoneTextInput: {
    flex: 1,
    minWidth: 0,
    minHeight: MIN_TOUCH_TARGET,
    backgroundColor: colors.surface,
    borderWidth: 1,
    borderColor: colors.borderStrong,
    borderRadius: radii.md,
    paddingHorizontal: spacing.md,
    paddingVertical: spacing.sm,
    fontSize: typography.body,
    color: colors.textPrimary,
  },
  countryList: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    gap: spacing.xs,
    marginTop: spacing.xs,
  },
  countryPill: {
    paddingHorizontal: spacing.sm,
    paddingVertical: 6,
    borderRadius: radii.full,
    borderWidth: 1,
    borderColor: colors.borderStrong,
    backgroundColor: colors.background,
  },
  countryPillActive: {
    backgroundColor: colors.primary,
    borderColor: colors.primary,
  },
  countryPillText: {
    fontSize: typography.micro,
    fontWeight: '600',
    color: colors.textSecondary,
  },
  countryPillTextActive: {
    color: colors.textInverse,
  },
  phoneHelper: {
    fontSize: typography.micro,
    lineHeight: lineHeights.micro,
    color: colors.textMuted,
    marginTop: spacing.xs,
  },
  hintText: {
    fontSize: typography.micro,
    lineHeight: lineHeights.micro,
    color: colors.textMuted,
    marginTop: spacing.md,
  },
});
