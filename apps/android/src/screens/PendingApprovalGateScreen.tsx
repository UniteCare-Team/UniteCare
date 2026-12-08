/**
 * Pending NGO Approval / Capability Onboarding Gate
 *
 * Shown when an authenticated user holds neither an approved NGO volunteer/field
 * membership nor an independent social worker / field reporter role.
 * Never introduces a generic Public/General account.
 */

import React from 'react';
import { RefreshControl, ScrollView, StyleSheet, Text, View } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { useAuth } from '../context/AuthContext';
import { useLocale } from '../context/LocaleContext';
import {
  AlertBanner,
  LanguageSwitcher,
  MobileButton,
  SectionCard,
  StatusBadge,
} from '../components/MobileUI';
import { JoinNgoPanel } from '../components/JoinNgoPanel';
import { tDynamic } from '../localization/i18n';
import { colors, spacing, typography } from '../theme/tokens';

export function PendingApprovalGateScreen() {
  const { user, refreshing, refreshProfile, signOut } = useAuth();
  const { locale, setLocale, t } = useLocale();

  if (!user) return null;

  const pendingReq = user.membership.latestPendingRequest;
  const pendingInvite = user.membership.pendingInvitations[0] ?? null;
  const isEnded =
    user.membership.membershipStatus === 'deactivated' ||
    user.membership.membershipStatus === 'removed';

  return (
    <SafeAreaView style={styles.safeArea}>
      <ScrollView
        contentContainerStyle={styles.content}
        refreshControl={
          <RefreshControl refreshing={refreshing} onRefresh={() => void refreshProfile()} />
        }
      >
        <View style={styles.topBar}>
          <Text style={styles.title}>{t('appName')}</Text>
          <LanguageSwitcher current={locale} onChange={(l) => void setLocale(l)} />
        </View>

        {user.isRestricted ? (
          <AlertBanner
            tone="warning"
            title={t('accountRestrictedTitle')}
            message={t('accountRestrictedBody')}
          />
        ) : null}

        {pendingReq ? (
          <AlertBanner
            tone="info"
            title={t('pendingApprovalTitle')}
            message={t('pendingApprovalBody', {
              org: pendingReq.organization_display_name || pendingReq.organization_name || 'NGO',
            })}
          />
        ) : pendingInvite ? (
          <AlertBanner
            tone="info"
            title="Volunteer Invitation Pending"
            message={`You have a pending volunteer invitation (${pendingInvite.invite_code}) from ${pendingInvite.organization_name || 'an NGO'}. Accept it below to begin onboarding.`}
          />
        ) : isEnded ? (
          <AlertBanner
            tone="warning"
            title="NGO Membership Ended"
            message="Your previous NGO volunteer membership has ended. You can join another verified NGO or accept an invitation below."
          />
        ) : (
          <AlertBanner
            tone="warning"
            title={t('noCapabilityTitle')}
            message={t('noCapabilityBody')}
          />
        )}

        {user.membership.membershipRequests.length > 0 ? (
          <SectionCard title={t('membershipRequests')}>
            {user.membership.membershipRequests.map((req) => (
              <View key={req.id} style={styles.reqRow}>
                <View style={styles.reqInfo}>
                  <Text style={styles.reqOrg}>
                    {req.organization_display_name || req.organization_name || req.organization_id}
                  </Text>
                  {req.decision_reason ? (
                    <Text style={styles.reqReason}>{req.decision_reason}</Text>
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
          </SectionCard>
        ) : null}

        {!pendingReq && !user.isRestricted ? <JoinNgoPanel /> : null}

        <View style={styles.actions}>
          <MobileButton
            label={t('refresh')}
            onPress={() => void refreshProfile()}
            loading={refreshing}
            variant="outline"
          />
          <MobileButton
            label={t('signOut')}
            onPress={() => void signOut()}
            variant="secondary"
          />
        </View>
      </ScrollView>
    </SafeAreaView>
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
  topBar: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    justifyContent: 'space-between',
    alignItems: 'center',
    marginBottom: spacing.lg,
    gap: spacing.sm,
  },
  title: {
    fontSize: typography.heading,
    fontWeight: '700',
    color: colors.textPrimary,
    flex: 1,
    minWidth: 140,
  },
  reqRow: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    alignItems: 'center',
    justifyContent: 'space-between',
    paddingVertical: spacing.sm,
    borderBottomWidth: 1,
    borderBottomColor: colors.border,
    gap: spacing.sm,
  },
  reqInfo: {
    flex: 1,
    minWidth: 140,
  },
  reqOrg: {
    fontSize: typography.body,
    fontWeight: '600',
    color: colors.textPrimary,
  },
  reqReason: {
    fontSize: typography.caption,
    color: colors.textSecondary,
    marginTop: 2,
  },
  actions: {
    gap: spacing.sm,
    marginTop: spacing.md,
  },
});
