/**
 * Donor — Home Screen
 *
 * Provides Donors with an independent mobile experience without forcing NGO membership
 * or exposing private beneficiary PII or internal NGO operational records.
 */

import React, { useCallback, useState } from 'react';
import { RefreshControl, ScrollView, StyleSheet, Text, View } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { useAuth } from '../../context/AuthContext';
import { useLocale } from '../../context/LocaleContext';
import {
  AlertBanner,
  CapabilitySwitcherBar,
  MobileButton,
  SectionCard,
  StatusBadge,
} from '../../components/MobileUI';
import { colors, spacing, typography } from '../../theme/tokens';

export interface DonorHomeScreenProps {
  onOpenProfile: () => void;
}

export function DonorHomeScreen({ onOpenProfile }: DonorHomeScreenProps) {
  const { user, activeCapability, switchCapability, refreshProfile } = useAuth();
  const { t } = useLocale();
  const [refreshing, setRefreshing] = useState(false);

  const onRefresh = useCallback(async () => {
    setRefreshing(true);
    try {
      await refreshProfile();
    } finally {
      setRefreshing(false);
    }
  }, [refreshProfile]);

  if (!user) return null;

  const profileComplete = Boolean(
    user.fullName &&
      user.fullName !== 'UniteCare Member' &&
      (user.profile.locationCity || user.profile.locationState)
  );

  return (
    <SafeAreaView style={styles.safeArea} edges={['top']}>
      <ScrollView
        contentContainerStyle={styles.content}
        refreshControl={
          <RefreshControl refreshing={refreshing} onRefresh={() => void onRefresh()} />
        }
      >
        {user.canSwitchCapabilities && activeCapability ? (
          <CapabilitySwitcherBar
            active={activeCapability}
            available={user.availableCapabilities}
            volunteerLabel={t('capabilityVolunteer')}
            independentLabel={t('capabilityIndependent')}
            donorLabel={t('capabilityDonor')}
            onSwitch={(cap) => void switchCapability(cap)}
          />
        ) : null}

        <View style={styles.headerBlock}>
          <Text style={styles.greeting}>
            {t('homeGreeting', { name: user.fullName })}
          </Text>
          <Text style={styles.subLine}>Donor · Independent Community Supporter</Text>
        </View>

        {user.isRestricted ? (
          <AlertBanner
            tone="warning"
            title={t('accountRestrictedTitle')}
            message={t('accountRestrictedBody')}
          />
        ) : null}

        <SectionCard
          title="Donor Profile Standing"
          rightElement={
            <StatusBadge
              label={profileComplete ? 'PROFILE READY' : 'COMPLETE PROFILE'}
              tone={profileComplete ? 'success' : 'info'}
            />
          }
        >
          <Text style={styles.bodyText}>
            You are signed in as an independent UniteCare Donor. NGO membership is not required.
            Verified NGOs coordinate assistance safely while keeping private beneficiary records
            protected.
          </Text>
          {user.profile.roleSpecificNotes ? (
            <View style={styles.focusBox}>
              <Text style={styles.focusLabel}>Your Support Focus</Text>
              <Text style={styles.focusText}>{user.profile.roleSpecificNotes}</Text>
            </View>
          ) : null}
          <View style={styles.actionGap}>
            <MobileButton
              label={profileComplete ? 'Edit Donor Profile' : 'Complete Your Profile'}
              variant="outline"
              onPress={onOpenProfile}
            />
          </View>
        </SectionCard>

        <SectionCard
          title="Privacy & Verification Safeguards"
          subtitle="How UniteCare protects communities and donors"
        >
          <Text style={styles.bodyText}>
            • Community needs are verified by NGO Needs Officers before becoming Active Needs.
          </Text>
          <Text style={styles.bodyText}>
            • Beneficiary personal identities, addresses, and private contact details are never
            exposed publicly.
          </Text>
          <Text style={styles.bodyText}>
            • You may optionally join an NGO as a volunteer later on the same canonical account
            without creating a duplicate account.
          </Text>
        </SectionCard>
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
  headerBlock: {
    marginBottom: spacing.md,
  },
  greeting: {
    fontSize: typography.title,
    fontWeight: '700',
    color: colors.textPrimary,
  },
  subLine: {
    fontSize: typography.body,
    color: colors.primaryDarkText,
    fontWeight: '600',
    marginTop: 2,
  },
  bodyText: {
    fontSize: typography.body,
    color: colors.textSecondary,
    lineHeight: 20,
    marginBottom: spacing.xs,
  },
  focusBox: {
    backgroundColor: colors.surfaceMuted,
    padding: spacing.sm,
    borderRadius: 8,
    marginTop: spacing.xs,
  },
  focusLabel: {
    fontSize: typography.micro,
    fontWeight: '700',
    color: colors.textSecondary,
    textTransform: 'uppercase',
  },
  focusText: {
    fontSize: typography.body,
    color: colors.textPrimary,
    marginTop: 2,
  },
  actionGap: {
    marginTop: spacing.md,
  },
});
