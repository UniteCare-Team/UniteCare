/**
 * Native React Native Visual Urgency Slider
 *
 * Mirrors the Need Draft form urgency scale 1:1 with existing backend NeedUrgency enums:
 *   low      -> Low
 *   medium   -> Moderate
 *   high     -> High
 *   critical -> Critical
 */

import React from 'react';
import { Pressable, StyleSheet, Text, View } from 'react-native';
import type { NeedUrgency } from '@unitecare/api-client';
import { colors, MIN_TOUCH_TARGET, radii, spacing, typography } from '../theme/tokens';
import {
  getMobileUrgencyLevel,
  MOBILE_URGENCY_SCALE,
  type MobileUrgencyLevel,
} from '../services/urgencyScale';

export { getMobileUrgencyLevel, MOBILE_URGENCY_SCALE, type MobileUrgencyLevel };

export interface UrgencySliderProps {
  label?: string;
  value: NeedUrgency;
  onChange: (next: NeedUrgency) => void;
  disabled?: boolean;
  aiSuggested?: boolean;
}

export function UrgencySlider({
  label = 'Urgency Level *',
  value,
  onChange,
  disabled = false,
  aiSuggested = false,
}: UrgencySliderProps) {
  const current = getMobileUrgencyLevel(value);

  return (
    <View
      style={styles.container}
      accessible
      accessibilityRole="adjustable"
      accessibilityLabel={`${label}, ${current.label}`}
      accessibilityValue={{
        min: 0,
        max: MOBILE_URGENCY_SCALE.length - 1,
        now: current.index,
        text: `${current.label} — ${current.description}`,
      }}
    >
      <View style={styles.headerRow}>
        <View style={styles.titleWrap}>
          <Text style={styles.label}>{label}</Text>
          {aiSuggested ? (
            <Text style={styles.aiTag}>AI Suggested — please verify</Text>
          ) : null}
        </View>
        <View
          style={[
            styles.valuePill,
            { backgroundColor: current.softBg, borderColor: current.accentColor },
          ]}
        >
          <View style={[styles.dot, { backgroundColor: current.accentColor }]} />
          <Text style={[styles.valuePillText, { color: current.textColor }]}>
            {current.label}
          </Text>
        </View>
      </View>

      <Text style={styles.explanation}>{current.description}</Text>

      {/* Visual 4-segment severity track */}
      <View style={styles.trackRow} accessibilityElementsHidden>
        {MOBILE_URGENCY_SCALE.map((stop) => {
          const filled = stop.index <= current.index;
          return (
            <View
              key={stop.value}
              style={[
                styles.trackSegment,
                {
                  backgroundColor: filled ? current.accentColor : colors.borderStrong,
                },
              ]}
            />
          );
        })}
      </View>

      {/* Interactive 48dp touch-target scale buttons */}
      <View style={styles.stopsRow}>
        {MOBILE_URGENCY_SCALE.map((stop) => {
          const selected = stop.value === value;
          return (
            <Pressable
              key={stop.value}
              accessibilityRole="button"
              accessibilityLabel={`${stop.label} urgency`}
              accessibilityState={{ selected, disabled }}
              disabled={disabled}
              onPress={() => onChange(stop.value)}
              style={[
                styles.stopBtn,
                selected && {
                  backgroundColor: stop.softBg,
                  borderColor: stop.accentColor,
                },
                disabled && styles.stopBtnDisabled,
              ]}
            >
              <Text
                style={[
                  styles.stopBtnText,
                  selected && { color: stop.textColor, fontWeight: '800' },
                ]}
              >
                {stop.label}
              </Text>
            </Pressable>
          );
        })}
      </View>
    </View>
  );
}

const styles = StyleSheet.create({
  container: {
    borderWidth: 1,
    borderColor: colors.borderStrong,
    borderRadius: radii.md,
    backgroundColor: colors.background,
    padding: spacing.md,
    marginBottom: spacing.md,
  },
  headerRow: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    alignItems: 'center',
    justifyContent: 'space-between',
    gap: spacing.sm,
    marginBottom: spacing.xs,
  },
  titleWrap: {
    flex: 1,
    minWidth: 120,
  },
  label: {
    fontSize: typography.caption,
    fontWeight: '700',
    color: colors.textSecondary,
  },
  aiTag: {
    fontSize: typography.micro,
    fontWeight: '700',
    color: colors.warningText,
    marginTop: 2,
  },
  valuePill: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 6,
    paddingHorizontal: spacing.sm,
    paddingVertical: 4,
    borderRadius: radii.full,
    borderWidth: 1,
  },
  dot: {
    width: 8,
    height: 8,
    borderRadius: 4,
  },
  valuePillText: {
    fontSize: typography.caption,
    fontWeight: '800',
  },
  explanation: {
    fontSize: typography.micro,
    color: colors.textSecondary,
    lineHeight: 16,
    marginBottom: spacing.sm,
  },
  trackRow: {
    flexDirection: 'row',
    gap: 6,
    marginBottom: spacing.sm,
  },
  trackSegment: {
    flex: 1,
    height: 8,
    borderRadius: radii.full,
  },
  stopsRow: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    gap: 6,
  },
  stopBtn: {
    flex: 1,
    minWidth: 68,
    minHeight: MIN_TOUCH_TARGET - 6,
    borderRadius: radii.sm,
    borderWidth: 1,
    borderColor: colors.borderStrong,
    backgroundColor: colors.surface,
    alignItems: 'center',
    justifyContent: 'center',
    paddingHorizontal: 4,
    paddingVertical: 4,
  },
  stopBtnDisabled: {
    opacity: 0.55,
  },
  stopBtnText: {
    fontSize: typography.micro,
    lineHeight: 15,
    fontWeight: '600',
    color: colors.textSecondary,
    textAlign: 'center',
    flexShrink: 1,
  },
});
