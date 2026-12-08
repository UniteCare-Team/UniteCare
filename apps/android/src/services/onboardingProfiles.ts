/**
 * Pure configuration for UniteCare mobile onboarding user profiles.
 * Separated from React Native UI so it stays testable and extensible.
 */

import type {
  IndependentRegistrationRole,
  MobileOnboardingProfile,
} from './auth';

export interface MobileOnboardingProfileOption {
  key: MobileOnboardingProfile;
  label: string;
  subtitle: string;
  supportsSelfRegistration: boolean;
  registrationRole?: IndependentRegistrationRole;
}

export const MOBILE_ONBOARDING_PROFILES: readonly MobileOnboardingProfileOption[] = [
  {
    key: 'ngo_volunteer',
    label: 'NGO Volunteer',
    subtitle: 'Receive NGO assignments & submit field reports with an approved NGO.',
    supportsSelfRegistration: false,
  },
  {
    key: 'ngo_field_worker',
    label: 'NGO Field Worker / Reporter',
    subtitle: 'Coordinate ground surveys and branch operations for your NGO.',
    supportsSelfRegistration: false,
  },
  {
    key: 'independent_field_reporter',
    label: 'Independent Field Reporter',
    subtitle: 'Report verified community needs independently without mandatory NGO membership.',
    supportsSelfRegistration: true,
    registrationRole: 'field_reporter',
  },
  {
    key: 'independent_social_worker',
    label: 'Independent Social Worker',
    subtitle: 'Submit community need assessments independently on your own profile.',
    supportsSelfRegistration: true,
    registrationRole: 'independent_social_worker',
  },
  {
    key: 'donor',
    label: 'Donor',
    subtitle: 'Support verified community relief efforts without mandatory NGO membership.',
    supportsSelfRegistration: true,
    registrationRole: 'donor',
  },
] as const;
