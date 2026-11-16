# UniteCare Android Mobile Foundation (WP6-C)

## Status Classification
**Classification:** Preliminary Mobile-Compatible Authentication Shell & Component Foundation (Non-Native Prototype).

This package implements the bounded mobile authentication logic assigned under WP6-C, integrating directly with canonical WP5-C Mobile OTP and WP5-D session endpoints.

### Implemented Foundation:
- **Multilingual Localization (`src/localization/i18n.ts`):** Complete i18n support for English (`en`), Hindi (`hi`), and Bengali (`bn`) with parameter interpolation.
- **Mobile Auth Service (`src/services/auth.ts`):** Client for E.164 phone formatting, OTP requests (`POST /api/v1/auth/otp/request`), and OTP login (`POST /api/v1/auth/otp/login`).
- **Stateful Navigation Shell (`src/navigation/NavigationShell.tsx`):** Screen states for Login, OTP Verification, Authenticated Dashboard, and Session Expired renewal.
- **Mobile UI Primitives (`src/components/MobileUI.tsx`):** Resend countdown timer (30s) and action buttons.

### Explicit Operational Boundaries:
- **Native Android Compilation Incomplete:** This is a preliminary TypeScript prototype. Full React Native native dependencies, Gradle wrappers, EAS CLI configuration, and APK/AAB compilation are not included in this work package and are scheduled for the dedicated mobile/volunteer workstream (WP7).
- **Web DOM Elements:** Prototype components utilize web-compatible markup and should be migrated to `react-native` primitives (`View`, `Text`, `TouchableOpacity`, `StyleSheet`) upon integration with the full React Native mobile runtime.
