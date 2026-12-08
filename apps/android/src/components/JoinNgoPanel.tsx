/**
 * Reusable NGO Volunteer Onboarding Panel
 *
 * Supports BOTH approved volunteer onboarding paths on a canonical identity:
 * - Path A: Discover verified active NGOs & submit a volunteer membership request
 *   (POST /api/v1/onboarding/membership-requests, requested_role='volunteer').
 * - Path B: Inspect & accept an NGO pre-enrollment invitation token
 *   (POST /api/v1/invitations/details & POST /api/v1/invitations/accept).
 */

import React, { useCallback, useEffect, useState } from 'react';
import { Pressable, StyleSheet, Text, View } from 'react-native';
import type {
  EligibleOrganizationItem,
  InvitationDetailsResponse,
} from '@unitecare/api-client';
import { useAuth } from '../context/AuthContext';
import { useLocale } from '../context/LocaleContext';
import {
  AlertBanner,
  FormField,
  MobileButton,
  SectionCard,
  StatusBadge,
} from '../components/MobileUI';
import { colors, radii, spacing, typography } from '../theme/tokens';

export interface JoinNgoPanelProps {
  onSuccess?: () => void;
}

export function JoinNgoPanel({ onSuccess }: JoinNgoPanelProps) {
  const { authService, user, refreshProfile, handleApiError } = useAuth();
  const { t } = useLocale();

  const [tab, setTab] = useState<'join_ngo' | 'invitation'>('join_ngo');
  const [search, setSearch] = useState('');
  const [orgs, setOrgs] = useState<EligibleOrganizationItem[]>([]);
  const [loadingOrgs, setLoadingOrgs] = useState(false);
  const [selectedOrg, setSelectedOrg] = useState<EligibleOrganizationItem | null>(null);
  const [emailInput, setEmailInput] = useState(user?.email ?? '');
  const [fullNameInput, setFullNameInput] = useState(user?.fullName ?? '');
  const [messageInput, setMessageInput] = useState('');
  const [submitting, setSubmitting] = useState(false);

  const [inviteToken, setInviteToken] = useState('');
  const [inviteDetails, setInviteDetails] = useState<InvitationDetailsResponse | null>(null);
  const [checkingInvite, setCheckingInvite] = useState(false);
  const [acceptingInvite, setAcceptingInvite] = useState(false);

  const [feedback, setFeedback] = useState<{ tone: 'success' | 'danger'; text: string } | null>(
    null
  );

  const loadOrganizations = useCallback(
    async (query?: string) => {
      setLoadingOrgs(true);
      try {
        const res = await authService.listEligibleOrganizations(query);
        setOrgs(res.items ?? []);
      } catch (err) {
        if (!handleApiError(err)) {
          setFeedback({
            tone: 'danger',
            text: err instanceof Error ? err.message : 'Unable to load verified NGOs.',
          });
        }
      } finally {
        setLoadingOrgs(false);
      }
    },
    [authService, handleApiError]
  );

  useEffect(() => {
    if (tab === 'join_ngo') {
      void loadOrganizations(search);
    }
  }, [tab, loadOrganizations]);

  const handleSubmitMembership = async () => {
    if (!selectedOrg) return;
    setFeedback(null);
    setSubmitting(true);
    try {
      await authService.submitVolunteerMembershipRequest({
        organization_id: selectedOrg.id,
        applicant_full_name: fullNameInput.trim() || user?.fullName || 'Volunteer Applicant',
        applicant_email: emailInput.trim() || user?.email || undefined,
        applicant_phone: user?.phone ?? undefined,
        message: messageInput.trim() || undefined,
      });
      setFeedback({ tone: 'success', text: t('requestSent') });
      setSelectedOrg(null);
      setMessageInput('');
      await refreshProfile();
      onSuccess?.();
    } catch (err) {
      if (!handleApiError(err)) {
        setFeedback({
          tone: 'danger',
          text: err instanceof Error ? err.message : 'Could not submit membership request.',
        });
      }
    } finally {
      setSubmitting(false);
    }
  };

  const handleCheckInvitation = async () => {
    setFeedback(null);
    setInviteDetails(null);
    setCheckingInvite(true);
    try {
      const details = await authService.getInvitationDetails(inviteToken);
      setInviteDetails(details);
      if (!details.is_valid || details.is_expired) {
        setFeedback({ tone: 'danger', text: t('invitationInvalid') });
      }
    } catch (err) {
      if (!handleApiError(err)) {
        setFeedback({
          tone: 'danger',
          text: err instanceof Error ? err.message : t('invitationInvalid'),
        });
      }
    } finally {
      setCheckingInvite(false);
    }
  };

  const handleAcceptInvitation = async () => {
    setFeedback(null);
    setAcceptingInvite(true);
    try {
      await authService.acceptInvitation(inviteToken);
      setFeedback({ tone: 'success', text: t('invitationAccepted') });
      setInviteToken('');
      setInviteDetails(null);
      await refreshProfile();
      onSuccess?.();
    } catch (err) {
      if (!handleApiError(err)) {
        setFeedback({
          tone: 'danger',
          text: err instanceof Error ? err.message : 'Unable to accept invitation.',
        });
      }
    } finally {
      setAcceptingInvite(false);
    }
  };

  return (
    <SectionCard title={tab === 'join_ngo' ? t('joinNgoTitle') : t('invitationTitle')}>
      <View style={styles.tabRow}>
        <Pressable
          accessibilityRole="tab"
          accessibilityState={{ selected: tab === 'join_ngo' }}
          onPress={() => {
            setTab('join_ngo');
            setFeedback(null);
          }}
          style={[styles.tabBtn, tab === 'join_ngo' && styles.tabBtnActive]}
        >
          <Text style={[styles.tabText, tab === 'join_ngo' && styles.tabTextActive]}>
            {t('pathJoinNgo')}
          </Text>
        </Pressable>
        <Pressable
          accessibilityRole="tab"
          accessibilityState={{ selected: tab === 'invitation' }}
          onPress={() => {
            setTab('invitation');
            setFeedback(null);
          }}
          style={[styles.tabBtn, tab === 'invitation' && styles.tabBtnActive]}
        >
          <Text style={[styles.tabText, tab === 'invitation' && styles.tabTextActive]}>
            {t('pathAcceptInvitation')}
          </Text>
        </Pressable>
      </View>

      {feedback ? <AlertBanner tone={feedback.tone} message={feedback.text} /> : null}

      {tab === 'join_ngo' ? (
        <View>
          <Text style={styles.bodyText}>{t('joinNgoBody')}</Text>

          <FormField
            label={t('searchNgos')}
            value={search}
            onChangeText={(txt) => {
              setSearch(txt);
              void loadOrganizations(txt);
            }}
            placeholder={t('searchNgos')}
          />

          {loadingOrgs ? (
            <Text style={styles.mutedText}>{t('loading')}</Text>
          ) : (
            <View style={styles.orgList}>
              {orgs.slice(0, 8).map((org) => {
                const isSelected = selectedOrg?.id === org.id;
                return (
                  <Pressable
                    key={org.id}
                    accessibilityRole="radio"
                    accessibilityState={{ selected: isSelected }}
                    onPress={() => setSelectedOrg(org)}
                    style={[styles.orgRow, isSelected && styles.orgRowSelected]}
                  >
                    <View style={styles.orgInfo}>
                      <Text style={styles.orgName}>{org.display_name || org.name}</Text>
                      <Text style={styles.orgMeta}>
                        {org.city}, {org.state_province}
                      </Text>
                    </View>
                    {isSelected ? <StatusBadge label="✓" tone="primary" /> : null}
                  </Pressable>
                );
              })}
            </View>
          )}

          {selectedOrg ? (
            <View style={styles.formSection}>
              <Text style={styles.selectedHeader}>
                {t('selectedNgo')}: {selectedOrg.display_name || selectedOrg.name}
              </Text>
              <FormField
                label={t('fullName')}
                value={fullNameInput}
                onChangeText={setFullNameInput}
              />
              <FormField
                label={t('email')}
                value={emailInput}
                onChangeText={setEmailInput}
                keyboardType="email-address"
                autoCapitalize="none"
                helperText={t('requestEmailHint')}
              />
              <FormField
                label={t('messageToNgo')}
                value={messageInput}
                onChangeText={setMessageInput}
                multiline
                numberOfLines={3}
              />
              <MobileButton
                label={t('submitRequest')}
                onPress={() => void handleSubmitMembership()}
                loading={submitting}
                disabled={!emailInput.trim() || !fullNameInput.trim()}
              />
            </View>
          ) : null}
        </View>
      ) : (
        <View>
          <FormField
            label={t('invitationToken')}
            value={inviteToken}
            onChangeText={setInviteToken}
            autoCapitalize="none"
          />
          <MobileButton
            label={t('checkInvitation')}
            onPress={() => void handleCheckInvitation()}
            loading={checkingInvite}
            disabled={!inviteToken.trim()}
            variant="outline"
          />

          {inviteDetails && inviteDetails.is_valid && !inviteDetails.is_expired ? (
            <View style={styles.inviteBox}>
              <Text style={styles.orgName}>{inviteDetails.invitation.recipientEmail}</Text>
              <Text style={styles.orgMeta}>
                {t('invitationRole', { role: inviteDetails.invitation.intendedRole })}
              </Text>
              <View style={styles.inviteAcceptWrap}>
                <MobileButton
                  label={t('acceptInvitation')}
                  onPress={() => void handleAcceptInvitation()}
                  loading={acceptingInvite}
                />
              </View>
            </View>
          ) : null}
        </View>
      )}
    </SectionCard>
  );
}

const styles = StyleSheet.create({
  tabRow: {
    flexDirection: 'row',
    gap: spacing.xs,
    marginBottom: spacing.md,
  },
  tabBtn: {
    flex: 1,
    minWidth: 0,
    minHeight: 42,
    borderRadius: radii.sm,
    backgroundColor: colors.surfaceMuted,
    alignItems: 'center',
    justifyContent: 'center',
    paddingHorizontal: spacing.xs,
    paddingVertical: spacing.xs,
  },
  tabBtnActive: {
    backgroundColor: colors.primary,
  },
  tabText: {
    fontSize: typography.micro,
    lineHeight: 15,
    fontWeight: '700',
    color: colors.textSecondary,
    textAlign: 'center',
    flexShrink: 1,
  },
  tabTextActive: {
    color: colors.textInverse,
  },
  bodyText: {
    fontSize: typography.caption,
    color: colors.textSecondary,
    lineHeight: 18,
    marginBottom: spacing.md,
  },
  mutedText: {
    fontSize: typography.caption,
    color: colors.textMuted,
    marginBottom: spacing.md,
  },
  orgList: {
    gap: spacing.xs,
    marginBottom: spacing.md,
  },
  orgRow: {
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    padding: spacing.md,
    borderRadius: radii.md,
    borderWidth: 1,
    borderColor: colors.border,
    backgroundColor: colors.background,
  },
  orgRowSelected: {
    borderColor: colors.primary,
    backgroundColor: colors.primarySoft,
  },
  orgInfo: {
    flex: 1,
    paddingRight: spacing.sm,
  },
  orgName: {
    fontSize: typography.body,
    fontWeight: '700',
    color: colors.textPrimary,
  },
  orgMeta: {
    fontSize: typography.caption,
    color: colors.textSecondary,
    marginTop: 2,
  },
  formSection: {
    marginTop: spacing.sm,
    paddingTop: spacing.md,
    borderTopWidth: 1,
    borderTopColor: colors.border,
  },
  selectedHeader: {
    fontSize: typography.body,
    fontWeight: '700',
    color: colors.primaryDarkText,
    marginBottom: spacing.md,
  },
  inviteBox: {
    marginTop: spacing.md,
    padding: spacing.md,
    borderRadius: radii.md,
    backgroundColor: colors.background,
    borderWidth: 1,
    borderColor: colors.border,
  },
  inviteAcceptWrap: {
    marginTop: spacing.md,
  },
});
