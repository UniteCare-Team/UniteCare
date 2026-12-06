# UniteCare Original WP7 — Volunteer & Field Operations Android App

Expo + React Native + TypeScript mobile application for:
- **Volunteers / NGO Field Workers** (Home, Assignments, Reports, Activity, Profile)
- **Independent Social Workers / Field Reporters** (Home, Report a Need, My Reports, Opportunities, Profile)

## Key Guarantees
- **Canonical Identity & Capability Switcher:** Reuses WP5-A/WP5-C/WP5-D identity and Android Bearer sessions stored in `expo-secure-store`. Users holding both approved volunteer and independent capabilities switch seamlessly without duplicate accounts.
- **Backend-Authoritative Authorization:** Role, NGO, home branch, and submission permissions are resolved strictly from backend APIs (`/api/v1/auth/session`, `/api/v1/needs-officer/context`, `/api/v1/onboarding/dashboard`, `/api/v1/onboarding/membership-requests/mine`).
- **Offline-Safe Field Reports:** Drafts persist locally in `AsyncStorage` scoped per user with explicit `Draft`, `Pending Sync`, `Submitted`, and `Failed · Retry` states. Reports require explicit human confirmation before submission and never mark themselves submitted until the backend confirms HTTP 201.
- **Private Evidence & Privacy:** Private attachments upload only after explicit human submission confirmation and are never uploaded silently. Android location permissions (`ACCESS_FINE_LOCATION`, `ACCESS_COARSE_LOCATION`, `ACCESS_BACKGROUND_LOCATION`) are explicitly blocked in `app.json`.
- **Trilingual Localization:** English (`en`), Hindi (`hi`), and Bengali (`bn`).

## Scripts
```bash
pnpm --filter @unitecare/android start
pnpm --filter @unitecare/android android
pnpm --filter @unitecare/android typecheck
pnpm --filter @unitecare/android test
```
