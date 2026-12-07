/**
 * Shared Canonical Identity Profile Screen
 *
 * Used by both Volunteer / NGO Field Worker and Independent Social Worker / Field Reporter
 * modes on the same canonical account identity:
 * - Shows backend-resolved identity, account status, and approved capabilities.
 * - Shows backend-resolved NGO membership, home branch, and honest Member ID status.
 * - Provides the approved capability switcher when a user holds multiple capabilities.
 * - Supports primary phone number updates via WP5-C OTP phone-change endpoints.
 * - Allows independent users to submit a Path A volunteer membership request or redeem a
 *   Path B NGO invitation on the same account without duplicating accounts.
 * - Provides EN/HI/BN language switcher and Sign Out / Sign Out All Devices.
 */

import React, { useState } from 'react';
import { RefreshControl, ScrollView, StyleSheet, Text, View } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { useAuth } from '../context/AuthContext';
import { useLocale } from '../context/LocaleContext';
import {
  AlertBanner,
  CapabilitySwitcherBar,
  FormField,
  LanguageSwitcher,
  MobileButton,
  SectionCard,
  StatusBadge,
} from '../components/MobileUI';
import { JoinNgoPanel } from '../components/JoinNgoPanel';
import { formatRoleLabel } from '../services/capabilities';
import { isValidE164Phone, normalizeExplicitInternationalPhone } from '../services/auth';
import { tDynamic } from '../localization/i18n';
import { colors, radii, spacing, typography } from '../theme/tokens';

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

  const [showPhoneForm, setShowPhoneForm] = useState(false);
  const [newPhone, setNewPhone] = useState('');
  const [phoneChallengeId, setPhoneChallengeId] = useState<string | null>(null);
  const [phoneOtp, setPhoneOtp] = useState('');
  const [phoneBusy, setPhoneBusy] = useState(false);
  const [phoneFeedback, setPhoneFeedback] = useState<{
    tone: 'success' | 'danger';
    text: string;
  } | null>(null);
  const [showJoinNgo, setShowJoinNgo] = useState(false);
  const [resigning, setResigning] = useState(false);
  const [membershipFeedback, setMembershipFeedback] = useState<{
    tone: 'success' | 'danger';
    text: string;
  } | null>(null);

  if (!user) return null;

  const handleLeaveNgo = async () => {
    if (!user.membership.activeMembershipId || resigning) return;
    setResigning(true);
    setMembershipFeedback(null);
    try {
      await authService.resignMembership(
        user.membership.activeMembershipId,
        'Volunteer resigned via Android app'
      );
      setMembershipFeedback({
        tone: 'success',
        text: 'You have formally left this NGO membership. Historical records are preserved.',
      });
      await refreshProfile();
    } catch (err) {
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
              onSwitch={(cap) => void switchCapability(cap)}
            />
          </SectionCard>
        ) : null}

        <SectionCard
          title={t('accountSection')}
          rightElement={
            <StatusBadge
              label={user.accountStatus.toUpperCase()}
              tone={user.isRestricted ? 'warning' : 'success'}
            />
          }
        >
          <InfoRow label={t('fullName')} value={user.fullName} />
          <InfoRow label={t('phone')} value={user.phone || '—'} />
          <InfoRow label={t('email')} value={user.email || '—'} />
          <InfoRow
            label={t('roles')}
            value={user.roles.map(formatRoleLabel).join(', ') || '—'}
          />
          <Text style={styles.helperNote}>{t('profileEditNote')}</Text>

          {phoneFeedback ? (
            <View style={styles.feedbackWrap}>
              <AlertBanner tone={phoneFeedback.tone} message={phoneFeedback.text} />
            </View>
          ) : null}

          {!user.isRestricted ? (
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
              {user.membership.volunteerSkills.length > 0 ? (
                <InfoRow
                  label="Skills"
                  value={user.membership.volunteerSkills.join(', ')}
                />
              ) : null}
              {user.membership.volunteerAvailability ? (
                <InfoRow
                  label="Availability"
                  value={user.membership.volunteerAvailability}
                />
              ) : null}
              {user.membership.activeMembershipId && !user.isRestricted ? (
                <View style={styles.actionGap}>
                  <MobileButton
                    label="Leave Current NGO Membership"
                    variant="outline"
                    loading={resigning}
                    onPress={() => void handleLeaveNgo()}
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
                      {req.organization_display_name || req.organization_name || req.organization_id}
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
  helperNote: {
    fontSize: typography.micro,
    color: colors.textMuted,
    marginTop: spacing.sm,
    lineHeight: 16,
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
