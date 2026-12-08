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
  iconName:
    | 'people-outline'
    | 'briefcase-outline'
    | 'megaphone-outline'
    | 'medkit-outline'
    | 'heart-outline';
  supportsSelfRegistration: boolean;
  registrationRole?: IndependentRegistrationRole;
}

export const MOBILE_ONBOARDING_PROFILES: readonly MobileOnboardingProfileOption[] = [
  {
    key: 'ngo_volunteer',
    label: 'NGO Volunteer',
    subtitle: 'Receive assignments and submit reports for your NGO.',
    iconName: 'people-outline',
    supportsSelfRegistration: false,
  },
  {
    key: 'ngo_field_worker',
    label: 'NGO Field Worker / Reporter',
    subtitle: 'Coordinate ground surveys and branch operations.',
    iconName: 'briefcase-outline',
    supportsSelfRegistration: false,
  },
  {
    key: 'independent_field_reporter',
    label: 'Independent Field Reporter',
    subtitle: 'Report community needs independently.',
    iconName: 'megaphone-outline',
    supportsSelfRegistration: true,
    registrationRole: 'field_reporter',
  },
  {
    key: 'independent_social_worker',
    label: 'Independent Social Worker',
    subtitle: 'Submit community need assessments independently.',
    iconName: 'medkit-outline',
    supportsSelfRegistration: true,
    registrationRole: 'independent_social_worker',
  },
  {
    key: 'donor',
    label: 'Donor',
    subtitle: 'Support verified community relief efforts.',
    iconName: 'heart-outline',
    supportsSelfRegistration: true,
    registrationRole: 'donor',
  },
] as const;
