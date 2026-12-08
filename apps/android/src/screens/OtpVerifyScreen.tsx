/**
 * Native Mobile OTP Verification Screen
 *
 * Handles both OTP login (ClientType.ANDROID Bearer token) and independent reporter
 * self-registration, displaying clear feedback for invalid OTP, cooldowns, blocked
 * accounts, and unapproved volunteer memberships.
 */

import React, { useState } from 'react';
import {
  KeyboardAvoidingView,
  Platform,
  Pressable,
  ScrollView,
  StyleSheet,
  Text,
  TextInput,
  View,
} from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { useLocale } from '../context/LocaleContext';
import {
  classifyAuthError,
  MobileAuthService,
  type IndependentRegistrationRole,
} from '../services/auth';
import { AlertBanner, CountdownTimer, MobileButton } from '../components/MobileUI';
import { colors, MIN_TOUCH_TARGET, radii, spacing, typography } from '../theme/tokens';
import type { OtpFlowMode } from './OtpLoginScreen';

export interface OtpVerifyScreenProps {
  challengeId: string;
  phone: string;
  mode: OtpFlowMode;
  registrationRole?: IndependentRegistrationRole;
  resendCooldownSeconds?: number;
  authService: MobileAuthService;
  onAuthenticated: (hints: { isRestricted?: boolean; roles?: string[] }) => void;
  onBack: () => void;
}

export function OtpVerifyScreen({
  challengeId,
  phone,
  mode,
  registrationRole = 'independent_social_worker',
  resendCooldownSeconds = 30,
  authService,
  onAuthenticated,
  onBack,
}: OtpVerifyScreenProps) {
  const { t } = useLocale();
  const [currentChallengeId, setCurrentChallengeId] = useState(challengeId);
  const [otpCode, setOtpCode] = useState('');
  const [resendAvailable, setResendAvailable] = useState(false);
  const [cooldownSeed, setCooldownSeed] = useState(resendCooldownSeconds);
  const [attemptsLeft, setAttemptsLeft] = useState(5);
  const [loading, setLoading] = useState(false);
  const [errorTitle, setErrorTitle] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const handleVerify = async () => {
    setError(null);
    setErrorTitle(null);

    if (otpCode.length !== 6) {
      setError(t('invalidOtpError'));
      return;
    }

    setLoading(true);
    try {
      if (mode === 'register_independent') {
        const reg = await authService.registerIndependentWithOtp(
          currentChallengeId,
          otpCode,
          registrationRole
        );
        onAuthenticated({ isRestricted: false, roles: [reg.role_code] });
      } else {
        const res = await authService.loginWithOtp(currentChallengeId, otpCode);
        onAuthenticated({
          isRestricted: res.is_restricted,
          roles: res.roles,
        });
      }
    } catch (err) {
      const classified = classifyAuthError(err);
      if (classified.category === 'invalid_otp') {
        setAttemptsLeft((prev) => Math.max(0, prev - 1));
      } else if (classified.category === 'challenge_locked') {
        setAttemptsLeft(0);
      } else if (classified.category === 'volunteer_approval_required') {
        setErrorTitle(t('volunteerApprovalRequiredTitle'));
      } else if (classified.category === 'account_blocked') {
        setErrorTitle(t('accountBlockedTitle'));
      }
      setError(classified.message);
    } finally {
      setLoading(false);
    }
  };

  const handleResend = async () => {
    setError(null);
    setErrorTitle(null);
    setResendAvailable(false);
    try {
      const purpose = mode === 'register_independent' ? 'registration' : 'login';
      const res = await authService.requestOtp(phone, purpose);
      setCurrentChallengeId(res.challenge_id);
      setAttemptsLeft(5);
      setCooldownSeed(res.resend_cooldown_seconds || 30);
    } catch (err) {
      const classified = classifyAuthError(err);
      setError(classified.message);
      setResendAvailable(true);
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
          <Pressable
            accessibilityRole="button"
            accessibilityLabel={t('changePhone')}
            onPress={onBack}
            style={styles.backButton}
          >
            <Text style={styles.backText}>← {t('changePhone')}</Text>
          </Pressable>

          <View style={styles.headerBlock}>
            <Text style={styles.heading}>{t('otpVerifyTitle')}</Text>
            <Text style={styles.subtitle}>{t('otpVerifySubtitle')}</Text>
            <Text style={styles.phoneBadge}>{phone}</Text>
          </View>

          {error ? (
            <AlertBanner tone="danger" title={errorTitle ?? undefined} message={error} />
          ) : null}

          <View style={styles.card}>
            <Text style={styles.codeLabel}>{t('otpPlaceholder')}</Text>
            <TextInput
              accessibilityLabel={t('otpPlaceholder')}
              value={otpCode}
              onChangeText={(val) => setOtpCode(val.replace(/\D/g, '').slice(0, 6))}
              keyboardType="number-pad"
              maxLength={6}
              placeholder="••••••"
              placeholderTextColor={colors.textMuted}
              autoFocus
              style={styles.otpInput}
            />

            <View style={styles.metaRow}>
              <Text style={styles.metaText}>
                {t('attemptsRemaining', { count: attemptsLeft })}
              </Text>
              {!resendAvailable ? (
                <CountdownTimer
                  key={currentChallengeId}
                  initialSeconds={cooldownSeed}
                  onTimeout={() => setResendAvailable(true)}
                  formatText={(sec) => t('resendIn', { seconds: sec })}
                />
              ) : (
                <Pressable
                  accessibilityRole="button"
                  onPress={() => void handleResend()}
                  style={styles.resendBtn}
                >
                  <Text style={styles.resendText}>{t('resendNow')}</Text>
                </Pressable>
              )}
            </View>

            <MobileButton
              label={mode === 'register_independent' ? t('registerButton') : t('verifyButton')}
              onPress={() => void handleVerify()}
              loading={loading}
              disabled={otpCode.length !== 6 || attemptsLeft <= 0}
            />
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
  backButton: {
    minHeight: MIN_TOUCH_TARGET,
    justifyContent: 'center',
    alignSelf: 'flex-start',
    marginBottom: spacing.md,
  },
  backText: {
    color: '#CBD5E1',
    fontSize: typography.body,
    fontWeight: '600',
  },
  headerBlock: {
    alignItems: 'center',
    marginBottom: spacing.xl,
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
  phoneBadge: {
    color: colors.primarySoft,
    fontSize: typography.subheading,
    fontWeight: '700',
    marginTop: spacing.sm,
  },
  card: {
    backgroundColor: colors.surface,
    borderRadius: radii.lg,
    padding: spacing.xl,
  },
  codeLabel: {
    fontSize: typography.caption,
    fontWeight: '700',
    color: colors.textSecondary,
    textAlign: 'center',
    marginBottom: spacing.sm,
    textTransform: 'uppercase',
  },
  otpInput: {
    minHeight: 56,
    borderWidth: 1.5,
    borderColor: colors.borderStrong,
    borderRadius: radii.md,
    textAlign: 'center',
    fontSize: 26,
    fontWeight: '700',
    letterSpacing: 10,
    color: colors.textPrimary,
    backgroundColor: colors.background,
    marginBottom: spacing.md,
  },
  metaRow: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    justifyContent: 'space-between',
    alignItems: 'center',
    gap: spacing.sm,
    marginBottom: spacing.lg,
  },
  metaText: {
    fontSize: typography.caption,
    color: colors.textMuted,
    flexShrink: 1,
  },
  resendBtn: {
    minHeight: 36,
    justifyContent: 'center',
    paddingHorizontal: spacing.xs,
  },
  resendText: {
    fontSize: typography.caption,
    fontWeight: '700',
    color: colors.primaryDarkText,
  },
});
