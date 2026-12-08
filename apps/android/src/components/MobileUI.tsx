/**
 * UniteCare Mobile Native UI Primitives
 *
 * 100% React Native native components (View, Text, Pressable, TextInput, Modal,
 * ActivityIndicator, StyleSheet) with 48dp Android accessibility touch targets.
 */

import React, { useEffect, useState } from 'react';
import {
  ActivityIndicator,
  Modal,
  Pressable,
  ScrollView,
  StyleSheet,
  Text,
  TextInput,
  View,
  type KeyboardTypeOptions,
  type StyleProp,
  type ViewStyle,
} from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import {
  colors,
  lineHeights,
  MIN_TOUCH_TARGET,
  radii,
  spacing,
  typography,
} from '../theme/tokens';
import {
  LOCALE_LABELS,
  SUPPORTED_LOCALES,
  type SupportedLocale,
} from '../localization/i18n';
import type { MobileCapability } from '../services/capabilities';

// ============================================================================
// MobileButton
// ============================================================================

export interface MobileButtonProps {
  label: string;
  onPress: () => void;
  disabled?: boolean;
  loading?: boolean;
  variant?: 'primary' | 'secondary' | 'outline' | 'danger';
  accessibilityHint?: string;
  style?: StyleProp<ViewStyle>;
}

export function MobileButton({
  label,
  onPress,
  disabled = false,
  loading = false,
  variant = 'primary',
  accessibilityHint,
  style,
}: MobileButtonProps) {
  const isDisabled = disabled || loading;

  return (
    <Pressable
      accessibilityRole="button"
      accessibilityLabel={label}
      accessibilityHint={accessibilityHint}
      accessibilityState={{ disabled: isDisabled, busy: loading }}
      onPress={onPress}
      disabled={isDisabled}
      style={({ pressed }) => [
        styles.buttonBase,
        variant === 'primary' && styles.buttonPrimary,
        variant === 'secondary' && styles.buttonSecondary,
        variant === 'outline' && styles.buttonOutline,
        variant === 'danger' && styles.buttonDanger,
        pressed && !isDisabled && styles.buttonPressed,
        isDisabled && styles.buttonDisabled,
        style,
      ]}
    >
      {loading ? (
        <ActivityIndicator
          size="small"
          color={variant === 'outline' ? colors.primary : colors.textInverse}
        />
      ) : (
        <Text
          style={[
            styles.buttonText,
            variant === 'outline' && styles.buttonOutlineText,
          ]}
        >
          {label}
        </Text>
      )}
    </Pressable>
  );
}

// ============================================================================
// CountdownTimer
// ============================================================================

export interface CountdownTimerProps {
  initialSeconds: number;
  onTimeout?: () => void;
  formatText?: (seconds: number) => string;
}

export function CountdownTimer({
  initialSeconds,
  onTimeout,
  formatText,
}: CountdownTimerProps) {
  const [seconds, setSeconds] = useState(initialSeconds);

  useEffect(() => {
    setSeconds(initialSeconds);
  }, [initialSeconds]);

  useEffect(() => {
    if (seconds <= 0) {
      if (onTimeout) onTimeout();
      return;
    }
    const timer = setInterval(() => {
      setSeconds((prev) => {
        if (prev <= 1) {
          clearInterval(timer);
          if (onTimeout) onTimeout();
          return 0;
        }
        return prev - 1;
      });
    }, 1000);
    return () => clearInterval(timer);
  }, [seconds, onTimeout]);

  if (seconds <= 0) return null;

  return (
    <Text style={styles.countdownText} accessibilityLiveRegion="polite">
      {formatText ? formatText(seconds) : `Resend in ${seconds}s`}
    </Text>
  );
}

// ============================================================================
// StatusBadge
// ============================================================================

export type BadgeTone = 'neutral' | 'primary' | 'success' | 'warning' | 'danger' | 'info';

export function StatusBadge({
  label,
  tone = 'neutral',
}: {
  label: string;
  tone?: BadgeTone;
}) {
  const toneStyle = badgeToneStyles[tone];
  return (
    <View style={[styles.badge, { backgroundColor: toneStyle.bg }]}>
      <Text style={[styles.badgeText, { color: toneStyle.fg }]}>{label}</Text>
    </View>
  );
}

const badgeToneStyles: Record<BadgeTone, { bg: string; fg: string }> = {
  neutral: { bg: colors.surfaceMuted, fg: colors.textSecondary },
  primary: { bg: colors.primarySoft, fg: colors.primaryDarkText },
  success: { bg: colors.successSoft, fg: colors.successText },
  warning: { bg: colors.warningSoft, fg: colors.warningText },
  danger: { bg: colors.dangerSoft, fg: colors.dangerText },
  info: { bg: colors.infoSoft, fg: colors.infoText },
};

// ============================================================================
// SectionCard & EmptyStateCard
// ============================================================================

export function SectionCard({
  title,
  subtitle,
  rightElement,
  children,
  style,
}: {
  title?: string;
  subtitle?: string;
  rightElement?: React.ReactNode;
  children: React.ReactNode;
  style?: StyleProp<ViewStyle>;
}) {
  return (
    <View style={[styles.card, style]}>
      {(title || rightElement) && (
        <View style={styles.cardHeader}>
          <View style={styles.cardHeaderText}>
            {title ? <Text style={styles.cardTitle}>{title}</Text> : null}
            {subtitle ? <Text style={styles.cardSubtitle}>{subtitle}</Text> : null}
          </View>
          {rightElement}
        </View>
      )}
      {children}
    </View>
  );
}

export function EmptyStateCard({
  title,
  description,
  iconName,
  actionLabel,
  onAction,
}: {
  title: string;
  description: string;
  iconName?: keyof typeof Ionicons.glyphMap;
  actionLabel?: string;
  onAction?: () => void;
}) {
  return (
    <View style={styles.emptyCard} accessibilityRole="summary">
      {iconName ? (
        <View style={styles.emptyIconWrap}>
          <Ionicons name={iconName} size={22} color={colors.textMuted} />
        </View>
      ) : null}
      <Text style={styles.emptyTitle}>{title}</Text>
      <Text style={styles.emptyDesc}>{description}</Text>
      {actionLabel && onAction ? (
        <View style={styles.emptyAction}>
          <MobileButton label={actionLabel} onPress={onAction} variant="outline" />
        </View>
      ) : null}
    </View>
  );
}

// ============================================================================
// AlertBanner
// ============================================================================

export function AlertBanner({
  tone = 'info',
  title,
  message,
}: {
  tone?: 'info' | 'warning' | 'danger' | 'success';
  title?: string;
  message: string;
}) {
  const palette = badgeToneStyles[tone];
  return (
    <View
      accessibilityRole="alert"
      style={[
        styles.banner,
        {
          backgroundColor: palette.bg,
          borderColor: palette.fg,
        },
      ]}
    >
      {title ? (
        <Text style={[styles.bannerTitle, { color: palette.fg }]}>{title}</Text>
      ) : null}
      <Text style={[styles.bannerMessage, { color: palette.fg }]}>{message}</Text>
    </View>
  );
}

// ============================================================================
// FormField & ChipSelector
// ============================================================================

export interface FormFieldProps {
  label: string;
  value: string;
  onChangeText: (text: string) => void;
  placeholder?: string;
  helperText?: string;
  multiline?: boolean;
  numberOfLines?: number;
  keyboardType?: KeyboardTypeOptions;
  autoCapitalize?: 'none' | 'sentences' | 'words' | 'characters';
  editable?: boolean;
  maxLength?: number;
  secureTextEntry?: boolean;
}

export function FormField({
  label,
  value,
  onChangeText,
  placeholder,
  helperText,
  multiline = false,
  numberOfLines = 1,
  keyboardType = 'default',
  autoCapitalize = 'sentences',
  editable = true,
  maxLength,
  secureTextEntry = false,
}: FormFieldProps) {
  return (
    <View style={styles.fieldWrapper}>
      <Text style={styles.fieldLabel}>{label}</Text>
      <TextInput
        accessibilityLabel={label}
        value={value}
        onChangeText={onChangeText}
        placeholder={placeholder}
        placeholderTextColor={colors.textMuted}
        multiline={multiline}
        numberOfLines={numberOfLines}
        keyboardType={keyboardType}
        autoCapitalize={autoCapitalize}
        editable={editable}
        maxLength={maxLength}
        secureTextEntry={secureTextEntry}
        textAlignVertical={multiline ? 'top' : 'center'}
        style={[
          styles.input,
          multiline && styles.inputMultiline,
          !editable && styles.inputDisabled,
        ]}
      />
      {helperText ? <Text style={styles.fieldHelper}>{helperText}</Text> : null}
    </View>
  );
}

export function ChipSelector<T extends string>({
  label,
  options,
  selected,
  onSelect,
  disabled = false,
}: {
  label?: string;
  options: Array<{ value: T; label: string }>;
  selected: T;
  onSelect: (value: T) => void;
  disabled?: boolean;
}) {
  return (
    <View style={styles.fieldWrapper}>
      {label ? <Text style={styles.fieldLabel}>{label}</Text> : null}
      <View style={styles.chipRow}>
        {options.map((opt) => {
          const active = opt.value === selected;
          return (
            <Pressable
              key={opt.value}
              accessibilityRole="radio"
              accessibilityState={{ selected: active, disabled }}
              disabled={disabled}
              onPress={() => onSelect(opt.value)}
              style={[
                styles.chip,
                active && styles.chipActive,
                disabled && styles.buttonDisabled,
              ]}
            >
              <Text style={[styles.chipText, active && styles.chipTextActive]}>
                {opt.label}
              </Text>
            </Pressable>
          );
        })}
      </View>
    </View>
  );
}

// ============================================================================
// LanguageSwitcher & CapabilitySwitcherBar
// ============================================================================

export function LanguageSwitcher({
  current,
  onChange,
  dark = false,
}: {
  current: SupportedLocale;
  onChange: (loc: SupportedLocale) => void;
  dark?: boolean;
}) {
  return (
    <View style={styles.langRow} accessibilityRole="radiogroup" accessibilityLabel="Language">
      {SUPPORTED_LOCALES.map((loc) => {
        const active = current === loc;
        return (
          <Pressable
            key={loc}
            accessibilityRole="radio"
            accessibilityState={{ selected: active }}
            accessibilityLabel={LOCALE_LABELS[loc]}
            onPress={() => onChange(loc)}
            style={[
              styles.langPill,
              dark ? styles.langPillDark : styles.langPillLight,
              active && styles.langPillActive,
            ]}
          >
            <Text
              style={[
                styles.langText,
                dark ? styles.langTextDark : styles.langTextLight,
                active && styles.langTextActive,
              ]}
            >
              {LOCALE_LABELS[loc]}
            </Text>
          </Pressable>
        );
      })}
    </View>
  );
}

export function CapabilitySwitcherBar({
  active,
  available,
  volunteerLabel,
  independentLabel,
  donorLabel = 'Donor',
  onSwitch,
}: {
  active: MobileCapability;
  available: MobileCapability[];
  volunteerLabel: string;
  independentLabel: string;
  donorLabel?: string;
  onSwitch: (cap: MobileCapability) => void;
}) {
  if (available.length < 2) return null;

  return (
    <View style={styles.capBar} accessibilityRole="tablist">
      {available.map((cap) => {
        const selected = cap === active;
        const label =
          cap === 'volunteer'
            ? volunteerLabel
            : cap === 'donor'
              ? donorLabel
              : independentLabel;
        return (
          <Pressable
            key={cap}
            accessibilityRole="tab"
            accessibilityState={{ selected }}
            onPress={() => onSwitch(cap)}
            style={[styles.capTab, selected && styles.capTabActive]}
          >
            <Text style={[styles.capTabText, selected && styles.capTabTextActive]}>
              {label}
            </Text>
          </Pressable>
        );
      })}
    </View>
  );
}

// ============================================================================
// ConfirmationModal
// ============================================================================

export function ConfirmationModal({
  visible,
  title,
  body,
  checkboxLabel,
  confirmLabel,
  cancelLabel,
  loading = false,
  danger = false,
  onConfirm,
  onCancel,
}: {
  visible: boolean;
  title: string;
  body: string;
  checkboxLabel?: string;
  confirmLabel: string;
  cancelLabel: string;
  loading?: boolean;
  danger?: boolean;
  onConfirm: () => void;
  onCancel: () => void;
}) {
  const [checked, setChecked] = useState(false);

  useEffect(() => {
    if (!visible) setChecked(false);
  }, [visible]);

  const canConfirm = !checkboxLabel || checked;

  return (
    <Modal
      visible={visible}
      transparent
      animationType="fade"
      onRequestClose={onCancel}
    >
      <View style={styles.modalOverlay}>
        <View style={styles.modalCard}>
          <ScrollView
            showsVerticalScrollIndicator={false}
            keyboardShouldPersistTaps="handled"
          >
            <Text style={styles.modalTitle}>{title}</Text>
            <Text style={styles.modalBody}>{body}</Text>

            {checkboxLabel ? (
              <Pressable
                accessibilityRole="checkbox"
                accessibilityState={{ checked }}
                onPress={() => setChecked((prev) => !prev)}
                style={styles.checkboxRow}
              >
                <View style={[styles.checkboxBox, checked && styles.checkboxBoxChecked]}>
                  {checked ? <Text style={styles.checkboxMark}>✓</Text> : null}
                </View>
                <Text style={styles.checkboxLabel}>{checkboxLabel}</Text>
              </Pressable>
            ) : null}

            <View style={styles.modalActions}>
              <View style={styles.modalActionHalf}>
                <MobileButton
                  label={cancelLabel}
                  onPress={onCancel}
                  variant="outline"
                  disabled={loading}
                />
              </View>
              <View style={styles.modalActionHalf}>
                <MobileButton
                  label={confirmLabel}
                  onPress={onConfirm}
                  variant={danger ? 'danger' : 'primary'}
                  disabled={!canConfirm}
                  loading={loading}
                />
              </View>
            </View>
          </ScrollView>
        </View>
      </View>
    </Modal>
  );
}

const styles = StyleSheet.create({
  buttonBase: {
    minHeight: MIN_TOUCH_TARGET,
    paddingHorizontal: spacing.lg,
    paddingVertical: spacing.md,
    borderRadius: radii.md,
    alignItems: 'center',
    justifyContent: 'center',
  },
  buttonPrimary: {
    backgroundColor: colors.primary,
  },
  buttonSecondary: {
    backgroundColor: colors.surfaceDark,
  },
  buttonOutline: {
    backgroundColor: colors.surface,
    borderWidth: 1.5,
    borderColor: colors.primary,
  },
  buttonDanger: {
    backgroundColor: colors.danger,
  },
  buttonPressed: {
    opacity: 0.85,
  },
  buttonDisabled: {
    opacity: 0.45,
  },
  buttonText: {
    color: colors.textInverse,
    fontSize: typography.subheading,
    lineHeight: lineHeights.subheading,
    fontWeight: '600',
    textAlign: 'center',
    flexShrink: 1,
  },
  buttonOutlineText: {
    color: colors.primaryDarkText,
  },
  countdownText: {
    fontSize: typography.caption,
    lineHeight: lineHeights.caption,
    fontWeight: '600',
    color: colors.textMuted,
  },
  badge: {
    paddingHorizontal: spacing.sm,
    paddingVertical: spacing.xs,
    borderRadius: radii.full,
    alignSelf: 'flex-start',
    maxWidth: '100%',
    flexShrink: 1,
  },
  badgeText: {
    fontSize: typography.micro,
    lineHeight: lineHeights.micro,
    fontWeight: '700',
    flexShrink: 1,
  },
  card: {
    backgroundColor: colors.surface,
    borderRadius: radii.lg,
    borderWidth: 1,
    borderColor: colors.border,
    padding: spacing.lg,
    marginBottom: spacing.md,
  },
  cardHeader: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    alignItems: 'flex-start',
    justifyContent: 'space-between',
    marginBottom: spacing.md,
    gap: spacing.sm,
  },
  cardHeaderText: {
    flex: 1,
    minWidth: 160,
  },
  cardTitle: {
    fontSize: typography.subheading,
    lineHeight: lineHeights.subheading,
    fontWeight: '700',
    color: colors.textPrimary,
  },
  cardSubtitle: {
    fontSize: typography.caption,
    lineHeight: lineHeights.caption,
    color: colors.textSecondary,
    marginTop: 2,
  },
  emptyCard: {
    backgroundColor: colors.surface,
    borderRadius: radii.lg,
    borderWidth: 1,
    borderColor: colors.border,
    borderStyle: 'dashed',
    padding: spacing.xl,
    alignItems: 'center',
    marginBottom: spacing.md,
  },
  emptyIconWrap: {
    width: 40,
    height: 40,
    borderRadius: radii.full,
    backgroundColor: colors.surfaceMuted,
    alignItems: 'center',
    justifyContent: 'center',
    marginBottom: spacing.sm,
  },
  emptyTitle: {
    fontSize: typography.subheading,
    fontWeight: '700',
    color: colors.textPrimary,
    textAlign: 'center',
    marginBottom: spacing.xs,
  },
  emptyDesc: {
    fontSize: typography.body,
    color: colors.textSecondary,
    textAlign: 'center',
    lineHeight: 20,
  },
  emptyAction: {
    marginTop: spacing.md,
    width: '100%',
  },
  banner: {
    borderRadius: radii.md,
    borderWidth: 1,
    padding: spacing.md,
    marginBottom: spacing.md,
  },
  bannerTitle: {
    fontSize: typography.body,
    fontWeight: '700',
    marginBottom: 2,
  },
  bannerMessage: {
    fontSize: typography.caption,
    lineHeight: 18,
  },
  fieldWrapper: {
    marginBottom: spacing.md,
  },
  fieldLabel: {
    fontSize: typography.caption,
    fontWeight: '700',
    color: colors.textSecondary,
    marginBottom: spacing.xs,
  },
  fieldHelper: {
    fontSize: typography.micro,
    color: colors.textMuted,
    marginTop: spacing.xs,
  },
  input: {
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
  inputMultiline: {
    minHeight: 104,
    paddingTop: spacing.md,
  },
  inputDisabled: {
    backgroundColor: colors.surfaceMuted,
    color: colors.textMuted,
  },
  chipRow: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    gap: spacing.sm,
  },
  chip: {
    minHeight: 38,
    paddingHorizontal: spacing.md,
    paddingVertical: spacing.xs,
    borderRadius: radii.full,
    borderWidth: 1,
    borderColor: colors.borderStrong,
    backgroundColor: colors.surface,
    justifyContent: 'center',
  },
  chipActive: {
    backgroundColor: colors.primary,
    borderColor: colors.primary,
  },
  chipText: {
    fontSize: typography.caption,
    fontWeight: '600',
    color: colors.textSecondary,
  },
  chipTextActive: {
    color: colors.textInverse,
  },
  langRow: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    gap: spacing.xs,
  },
  langPill: {
    paddingHorizontal: spacing.md,
    paddingVertical: spacing.xs,
    borderRadius: radii.full,
    minHeight: 36,
    justifyContent: 'center',
    alignItems: 'center',
  },
  langPillLight: {
    backgroundColor: colors.surfaceMuted,
  },
  langPillDark: {
    backgroundColor: colors.surfaceDarkCard,
  },
  langPillActive: {
    backgroundColor: colors.primary,
  },
  langText: {
    fontSize: typography.caption,
    lineHeight: lineHeights.caption,
    fontWeight: '600',
  },
  langTextLight: {
    color: colors.textSecondary,
  },
  langTextDark: {
    color: '#CBD5E1',
  },
  langTextActive: {
    color: colors.textInverse,
  },
  capBar: {
    flexDirection: 'row',
    backgroundColor: colors.surfaceMuted,
    borderRadius: radii.md,
    padding: 4,
    marginBottom: spacing.md,
    gap: 4,
  },
  capTab: {
    flex: 1,
    minWidth: 0,
    minHeight: 42,
    borderRadius: radii.sm,
    alignItems: 'center',
    justifyContent: 'center',
    paddingHorizontal: spacing.xs,
    paddingVertical: spacing.xs,
  },
  capTabActive: {
    backgroundColor: colors.primary,
  },
  capTabText: {
    fontSize: typography.caption,
    lineHeight: 16,
    fontWeight: '700',
    color: colors.textSecondary,
    textAlign: 'center',
    flexShrink: 1,
  },
  capTabTextActive: {
    color: colors.textInverse,
  },
  modalOverlay: {
    flex: 1,
    backgroundColor: 'rgba(15, 23, 42, 0.6)',
    justifyContent: 'center',
    padding: spacing.lg,
  },
  modalCard: {
    backgroundColor: colors.surface,
    borderRadius: radii.lg,
    padding: spacing.xl,
    maxHeight: '85%',
  },
  modalTitle: {
    fontSize: typography.heading,
    fontWeight: '700',
    color: colors.textPrimary,
    marginBottom: spacing.sm,
  },
  modalBody: {
    fontSize: typography.body,
    color: colors.textSecondary,
    lineHeight: 20,
    marginBottom: spacing.lg,
  },
  checkboxRow: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: spacing.md,
    marginBottom: spacing.lg,
    minHeight: MIN_TOUCH_TARGET,
  },
  checkboxBox: {
    width: 24,
    height: 24,
    borderRadius: 6,
    borderWidth: 2,
    borderColor: colors.borderStrong,
    alignItems: 'center',
    justifyContent: 'center',
  },
  checkboxBoxChecked: {
    backgroundColor: colors.primary,
    borderColor: colors.primary,
  },
  checkboxMark: {
    color: colors.textInverse,
    fontSize: 14,
    fontWeight: '700',
  },
  checkboxLabel: {
    flex: 1,
    fontSize: typography.body,
    color: colors.textPrimary,
    lineHeight: 20,
  },
  modalActions: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    gap: spacing.sm,
  },
  modalActionHalf: {
    flex: 1,
    minWidth: 110,
  },
});
