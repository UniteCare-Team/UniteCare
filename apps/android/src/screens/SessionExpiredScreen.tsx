/**
 * Native Mobile Session Expired Screen
 *
 * Local offline drafts remain preserved on the device while prompting re-authentication.
 */

import React from 'react';
import { StyleSheet, Text, View } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { useLocale } from '../context/LocaleContext';
import { MobileButton } from '../components/MobileUI';
import { colors, radii, spacing, typography } from '../theme/tokens';

export interface SessionExpiredScreenProps {
  onReAuthenticate: () => void;
}

export function SessionExpiredScreen({ onReAuthenticate }: SessionExpiredScreenProps) {
  const { t } = useLocale();

  return (
    <SafeAreaView style={styles.safeArea}>
      <View style={styles.container}>
        <View style={styles.iconBox}>
          <Text style={styles.iconText}>!</Text>
        </View>
        <Text style={styles.title}>{t('sessionExpiredTitle')}</Text>
        <Text style={styles.subtitle}>{t('sessionExpiredSubtitle')}</Text>

        <View style={styles.card}>
          <MobileButton
            label={t('reAuthenticateButton')}
            onPress={onReAuthenticate}
            variant="primary"
          />
        </View>
      </View>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  safeArea: {
    flex: 1,
    backgroundColor: colors.surfaceDark,
  },
  container: {
    flex: 1,
    padding: spacing.xl,
    justifyContent: 'center',
    alignItems: 'center',
  },
  iconBox: {
    width: 64,
    height: 64,
    borderRadius: radii.lg,
    backgroundColor: colors.warningSoft,
    alignItems: 'center',
    justifyContent: 'center',
    marginBottom: spacing.lg,
  },
  iconText: {
    color: colors.warningText,
    fontSize: 30,
    fontWeight: '800',
  },
  title: {
    color: colors.textInverse,
    fontSize: typography.title,
    fontWeight: '700',
    textAlign: 'center',
    marginBottom: spacing.sm,
  },
  subtitle: {
    color: '#CBD5E1',
    fontSize: typography.body,
    textAlign: 'center',
    lineHeight: 20,
    marginBottom: spacing.xl,
  },
  card: {
    width: '100%',
    backgroundColor: colors.surface,
    borderRadius: radii.lg,
    padding: spacing.lg,
  },
});
