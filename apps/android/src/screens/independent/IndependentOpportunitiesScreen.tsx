/**
 * Independent Social Worker / Field Reporter — Opportunities / Eligible Public Needs Screen
 *
 * Strictly honors backend authorization:
 * - Calls GET /api/v1/needs/pool only when the backend authorizes the caller to view the
 *   Need Pool (e.g. dual-role NGO + Independent users).
 * - When the backend restricts GET /api/v1/needs/pool to verified NGO staff (403 for
 *   pure independent accounts), clearly communicates that boundary without fabricating
 *   needs, and displays verified active NGOs from public GET /api/v1/onboarding/organizations.
 */

import React, { useCallback, useEffect, useState } from 'react';
import { RefreshControl, ScrollView, StyleSheet, Text, View } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import {
  ForbiddenError,
  type EligibleOrganizationItem,
  type NeedPoolItem,
} from '@unitecare/api-client';
import { useAuth } from '../../context/AuthContext';
import { useLocale } from '../../context/LocaleContext';
import {
  AlertBanner,
  EmptyStateCard,
  SectionCard,
  StatusBadge,
} from '../../components/MobileUI';
import { colors, spacing, typography } from '../../theme/tokens';

export function IndependentOpportunitiesScreen() {
  const { user, authService, handleApiError } = useAuth();
  const { t } = useLocale();

  const [poolNeeds, setPoolNeeds] = useState<NeedPoolItem[]>([]);
  const [verifiedNgos, setVerifiedNgos] = useState<EligibleOrganizationItem[]>([]);
  const [poolRestricted, setPoolRestricted] = useState(false);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const loadData = useCallback(async () => {
    if (!user) return;
    setLoading(true);
    setError(null);

    try {
      if (user.canViewNeedsPool) {
        try {
          const res = await authService.api.needs.listPool({ limit: 30 });
          setPoolNeeds(res.items ?? []);
          setPoolRestricted(false);
        } catch (err) {
          if (handleApiError(err)) return;
          if (err instanceof ForbiddenError) {
            setPoolRestricted(true);
            setPoolNeeds([]);
          } else {
            throw err;
          }
        }
      } else {
        setPoolRestricted(true);
        setPoolNeeds([]);
      }

      // Always safe public endpoint listing verified active NGOs
      const ngoResp = await authService.listEligibleOrganizations();
      setVerifiedNgos(ngoResp.items ?? []);
    } catch (err) {
      if (!handleApiError(err)) {
        setError(err instanceof Error ? err.message : 'Unable to load opportunities.');
      }
    } finally {
      setLoading(false);
    }
  }, [authService, handleApiError, user]);

  useEffect(() => {
    void loadData();
  }, [loadData]);

  return (
    <SafeAreaView style={styles.safeArea} edges={['top']}>
      <ScrollView
        contentContainerStyle={styles.content}
        refreshControl={
          <RefreshControl refreshing={loading} onRefresh={() => void loadData()} />
        }
      >
        <Text style={styles.screenTitle}>{t('opportunitiesTitle')}</Text>

        {error ? <AlertBanner tone="danger" message={error} /> : null}

        {poolRestricted ? (
          <EmptyStateCard
            title={t('opportunitiesUnavailableTitle')}
            description={t('opportunitiesUnavailableBody')}
          />
        ) : poolNeeds.length === 0 && !loading ? (
          <EmptyStateCard
            title={t('opportunitiesTitle')}
            description={t('opportunitiesEmpty')}
          />
        ) : (
          poolNeeds.map((need) => (
            <SectionCard
              key={need.id}
              title={need.title}
              subtitle={`${need.locality ? `${need.locality}, ` : ''}${need.city}, ${need.state_province}`}
              rightElement={
                <StatusBadge
                  label={need.urgency.toUpperCase()}
                  tone={
                    need.urgency === 'critical'
                      ? 'danger'
                      : need.urgency === 'high'
                        ? 'warning'
                        : 'info'
                  }
                />
              }
            >
              <Text style={styles.bodyText}>{need.description}</Text>
              <View style={styles.metaRow}>
                <StatusBadge label={need.category.replace(/_/g, ' ')} tone="neutral" />
                <StatusBadge label={need.status.replace(/_/g, ' ')} tone="primary" />
              </View>
            </SectionCard>
          ))
        )}

        {verifiedNgos.length > 0 ? (
          <SectionCard title={t('joinNgoTitle')} subtitle={t('joinNgoBody')}>
            {verifiedNgos.slice(0, 10).map((org) => (
              <View key={org.id} style={styles.ngoRow}>
                <View style={styles.ngoInfo}>
                  <Text style={styles.ngoName}>{org.display_name || org.name}</Text>
                  <Text style={styles.ngoMeta}>
                    {org.city}, {org.state_province}
                  </Text>
                </View>
                <StatusBadge label={org.category.replace(/_/g, ' ')} tone="neutral" />
              </View>
            ))}
          </SectionCard>
        ) : null}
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
  screenTitle: {
    fontSize: typography.title,
    fontWeight: '700',
    color: colors.textPrimary,
    marginBottom: spacing.md,
  },
  bodyText: {
    fontSize: typography.body,
    color: colors.textSecondary,
    lineHeight: 20,
    marginBottom: spacing.sm,
  },
  metaRow: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    gap: spacing.xs,
  },
  ngoRow: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    alignItems: 'center',
    justifyContent: 'space-between',
    paddingVertical: spacing.sm,
    borderBottomWidth: 1,
    borderBottomColor: colors.border,
    gap: spacing.sm,
  },
  ngoInfo: {
    flex: 1,
    minWidth: 140,
  },
  ngoName: {
    fontSize: typography.body,
    fontWeight: '700',
    color: colors.textPrimary,
  },
  ngoMeta: {
    fontSize: typography.caption,
    color: colors.textSecondary,
    marginTop: 2,
  },
});
