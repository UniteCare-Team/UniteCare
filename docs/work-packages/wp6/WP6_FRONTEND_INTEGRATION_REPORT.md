# UNITÉCARE — WORK PACKAGE 6 FRONTEND INTEGRATION REPORT
## Unified Web Architecture, Shared Design System, Dual Portals & Mobile Foundation

- **Frontend Architect / QA Lead:** Senior Integration & Quality Assurance Lead
- **Target Branch:** `integration/wp6-foundation`
- **Worktree Directory:** `/home/dev2/.gemini/antigravity/worktrees/UniteCare/wp6_integration`
- **Portals:** `apps/ngo-portal` (NGO Portal), `apps/platform-admin` (Platform Admin), `apps/android` (Mobile Client)
- **SDK Package:** `packages/api-client`
- **Date:** November 15, 2026

---

## 1. Executive Summary & Web Architecture

Work Package 6 delivers a cohesive, role-segregated web and mobile architecture conforming to ADR 004 (Next.js App Router for Web Portals), ADR 005 (Expo React Native for Mobile), and ADR 006 (Shared TypeScript API Client).

Rather than producing disjointed user interfaces, the integration unifies the contributions of all four developers into:
1. **ONE Canonical NGO Portal (`apps/ngo-portal`)**: Serves NGO leaders, administrators, branch operators, and applicant organizations.
2. **ONE Canonical Platform Admin Portal (`apps/platform-admin`)**: Serves platform operators and statutory verifiers with strict MFA enforcement.
3. **ONE Mobile Foundation (`apps/android`)**: Provides field reporters and volunteers with OTP-based mobile authentication.
4. **ONE Shared Design System & Token Palette**: Professional enterprise SaaS aesthetic with humanitarian warmth.

---

## 2. Shared Design Tokens & Visual Hierarchy

The integrated portals standardize on Krishnendu's approved Tailwind design tokens:

| Token Name | Hex Value | Primary Semantic Purpose |
|---|---|---|
| **Deep Navy Navigation** | `#0f172a` (Slate 900) | Sidebar, dark navigation surfaces, brand headers |
| **Teal Primary Action** | `#0d9488` (Teal 600) | Primary buttons, active navigation pills, verified badges |
| **Warm Amber Accent** | `#d97706` (Amber 600) | Review warnings, pending notices, standby indicators |
| **Workspace Background** | `#f8fafc` (Slate 50) | Main canvas, application body, neutral workspace |
| **Card & Modal Surface** | `#ffffff` (White) | Content containers, dialogs, forms, data tables |
| **Subtle Border** | `#e2e8f0` (Slate 200) | Card boundaries, table dividers, form field borders |

Typography is standardized on system font stacks (`Inter`, `-apple-system`, `BlinkMacSystemFont`, `Segoe UI`, `Roboto`), ensuring crisp legibility without external font-fetching latencies.

Icons are unified under `lucide-react` across all web portals, eliminating mismatched icon libraries.

---

## 3. NGO Portal (`apps/ngo-portal`) Route Architecture

```
apps/ngo-portal/src/app
├── layout.tsx                                 (Unified Shell: LanguageProvider + AuthProvider)
├── globals.css                                (Tailwind base + components + tokens)
├── page.tsx                                   (HQ Dashboard with Branch Overview & Summary)
│
├── (Auth & Registration - WP6-B)
│   ├── login/page.tsx                         (NGO Admin Login)
│   ├── register/page.tsx                      (6-Step Multi-Stage NGO Registration Wizard)
│   ├── verify-email/page.tsx                  (Applicant Token Redemption & Canonical Activation)
│   ├── forgot-password/page.tsx               (Password Recovery Challenge Request)
│   ├── reset-password/page.tsx                (Password Reset Token Form)
│   └── invitation/
│       ├── page.tsx                           (Password Setup for Invited Administrators)
│       └── accept/page.tsx                    (WP6-C In-Portal Invitation Acceptance)
│
├── (Organization Core - WP6-A)
│   ├── profile/page.tsx                       (Organization Profile, Legal Identifiers, HQ Address)
│   └── branches/
│       ├── page.tsx                           (Branch Directory, Filters, Status Counts)
│       └── [id]/page.tsx                      (Branch Details, Operational Status, Coordinates)
│
├── (Onboarding Tracking - WP6-B)
│   └── applications/
│       ├── page.tsx                           (Application Lifecycle Status Queue)
│       └── [id]/page.tsx                      (Application Inspection, Revision History, Inline Correction)
│
└── (Governance & Access - WP6-C)
    ├── administrators/page.tsx                (Administrators Directory, Scope Boundaries, Revocations)
    ├── invitations/page.tsx                   (Active Invitations, Resend, Revoke Workflows)
    ├── ownership/page.tsx                     (Multi-Owner Appointments, Transfer Workflows)
    └── governance/policy/page.tsx             (Governance Policy, Quorum Rules, Voting Modes)
```

### Component Hierarchy:
- **`AppShell` (`src/components/layout/AppShell.tsx`)**: Responsive container housing the mobile backdrop, fixed sidebar, sticky header, and breadcrumb bar. Wraps all operational workspace pages.
- **`Sidebar` (`src/components/layout/Sidebar.tsx`)**: Displays organization context pill, status badge, and categorized navigation:
  - *Organization Core*: HQ Dashboard, Branch Directory, Profile, Applications.
  - *Governance & Access*: Administrators, Invitations, Ownership, Governance Policy.
  - *Future Roadmap Previews*: Volunteer Dispatch (WP7), Resource Inventory (WP8), Community Needs (WP9).
- **`Header` (`src/components/layout/Header.tsx`)**: Features breadcrumb trails, live organization status pill, active user session avatar, sign-out button, and an integrated language switcher (`en`, `hi`, `bn`).
- **UI Component Library (`src/components/ui/`)**: Reusable atomic elements: `Alert`, `Badge`, `Button`, `Card`, `Input`, `Modal`, `Select`.

---

## 4. Platform Admin Portal (`apps/platform-admin`) Architecture

The administrative portal provides a dedicated workspace for platform operators:
- **Login (`/login`)**: Scoped credential authentication for Platform Administrators.
- **Mandatory MFA Challenge (`/mfa`)**: Enforces multi-factor authentication via 6-digit TOTP codes with fallback emergency recovery codes.
- **Verification Queue (`/applications`)**: Searchable, filterable queue displaying incoming applications categorized by district, status, and category.
- **Determination Workspace (`/applications/[id]`)**:
  - *Left Panel*: Legal profile, registered office address in West Bengal, primary representative details, operational scope, and immutable snapshot revision history.
  - *Right Panel*: Automated multi-signal duplicate detection warning with confidence score, submitted compliance documents with secure download inspection, interactive 7-point compliance checklist, and historical determinations.
  - *Sticky Actions Bar*: Modal workflows for **Approve** (with draft organization activation), **Request Corrections** (with itemized field/document selection and instructions), and **Reject** (with statutory justification).
  - *Conflict-of-Interest Guard*: Prevents reviewers from adjudicating their own submissions.

---

## 5. Android Mobile Client (`apps/android`)

Developed by Akash Mondal for field reporters and community volunteers:
- **Navigation Shell (`NavigationShell.tsx`)**: Clean screen orchestration for mobile authentication.
- **Mobile OTP Authentication**:
  - `OtpLoginScreen.tsx`: Phone number input and OTP challenge dispatch.
  - `OtpVerifyScreen.tsx`: 6-digit verification code input with resend countdown timers.
  - `SessionExpiredScreen.tsx`: Graceful recovery flow when mobile sessions lapse.
- **Decoupled Architecture**: Connects to the backend via `@unitecare/api-client` contracts without importing any web-only or Next.js dependencies.
- **Localization**: Localized mobile strings for English, Hindi, and Bengali (`localization/i18n.ts`).

---

## 6. Internationalization (i18n) Strategy

Trilingual localization is implemented via `@unitecare/api-client/src/i18n.ts`:
- **English (`en`)**: Primary enterprise reference.
- **Hindi (`hi`)**: Complete national localization.
- **Bengali (`bn`)**: Complete regional localization reflecting West Bengal operational focus.

`LanguageContext` provides instantaneous client-side language switching without page reloads across all web interfaces.
