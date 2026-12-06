/**
 * Native Mobile OTP Login & Independent Registration Entry Screen
 *
 * Uses React Native primitives (no HTML/DOM elements), preserves EN/HI/BN localization,
 * requires explicit international '+' E.164 phone numbers, and keeps volunteer approval
 * strictly NGO-governed while allowing independent social workers / field reporters
 * to self-register on a canonical identity.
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
} from '../services/auth';
import {
  AlertBanner,
  ChipSelector,
  FormField,
  LanguageSwitcher,
  MobileButton,
} from '../components/MobileUI';
import { colors, radii, spacing, typography } from '../theme/tokens';

export type OtpFlowMode = 'login' | 'register_independent';

export interface OtpLoginScreenProps {
  authService: MobileAuthService;
  initialError?: string | null;
  onOtpSent: (params: {
    challengeId: string;
    phone: string;
    mode: OtpFlowMode;
    registrationRole?: IndependentRegistrationRole;
    resendCooldownSeconds: number;
  }) => void;
}

export function OtpLoginScreen({
  authService,
  initialError,
  onOtpSent,
}: OtpLoginScreenProps) {
  const { locale, setLocale, t } = useLocale();
  const [mode, setMode] = useState<OtpFlowMode>('login');
  const [phoneNumber, setPhoneNumber] = useState('');
  const [registrationRole, setRegistrationRole] =
    useState<IndependentRegistrationRole>('independent_social_worker');
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(initialError ?? null);

  const handleSubmit = async () => {
    setError(null);
    const normalized = normalizeExplicitInternationalPhone(phoneNumber);
    if (!isValidE164Phone(normalized)) {
      setError(t('invalidPhoneError'));
      return;
    }

    setLoading(true);
    try {
      const purpose = mode === 'register_independent' ? 'registration' : 'login';
      const res = await authService.requestOtp(normalized, purpose);
      onOtpSent({
        challengeId: res.challenge_id,
        phone: normalized,
        mode,
        registrationRole: mode === 'register_independent' ? registrationRole : undefined,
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
                style={[styles.modeTabText, mode === 'login' && styles.modeTabTextActive]}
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
                {t('registerIndependentMode')}
              </Text>
            </Pressable>
          </View>

          {error ? <AlertBanner tone="danger" message={error} /> : null}

          <View style={styles.card}>
            {mode === 'register_independent' ? (
              <ChipSelector
                label={t('registerRoleLabel')}
                selected={registrationRole}
                onSelect={setRegistrationRole}
                options={[
                  {
                    value: 'independent_social_worker',
                    label: t('roleIndependentSocialWorker'),
                  },
                  {
                    value: 'field_reporter',
                    label: t('roleFieldReporter'),
                  },
                ]}
              />
            ) : null}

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

            <Text style={styles.hintText}>{t('registerHint')}</Text>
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
    justifyContent: 'space-between',
  },
  topRow: {
    alignItems: 'flex-end',
    marginBottom: spacing.lg,
  },
  headerBlock: {
    alignItems: 'center',
    marginBottom: spacing.xl,
  },
  logoBadge: {
    width: 56,
    height: 56,
    borderRadius: radii.lg,
    backgroundColor: colors.primary,
    alignItems: 'center',
    justifyContent: 'center',
    marginBottom: spacing.md,
  },
  logoText: {
    color: colors.textInverse,
    fontSize: 22,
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
  modeRow: {
    flexDirection: 'row',
    backgroundColor: colors.surfaceDarkCard,
    borderRadius: radii.md,
    padding: 4,
    marginBottom: spacing.md,
    gap: 4,
  },
  modeTab: {
    flex: 1,
    minHeight: 42,
    borderRadius: radii.sm,
    alignItems: 'center',
    justifyContent: 'center',
    paddingHorizontal: spacing.sm,
  },
  modeTabActive: {
    backgroundColor: colors.primary,
  },
  modeTabText: {
    color: '#CBD5E1',
    fontSize: typography.caption,
    fontWeight: '700',
    textAlign: 'center',
  },
  modeTabTextActive: {
    color: colors.textInverse,
  },
  card: {
    backgroundColor: colors.surface,
    borderRadius: radii.lg,
    padding: spacing.xl,
  },
  hintText: {
    fontSize: typography.caption,
    color: colors.textMuted,
    marginTop: spacing.md,
    lineHeight: 18,
  },
});
