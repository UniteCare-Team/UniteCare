/**
 * Typed domain interfaces and DTOs for UniteCare (WP6-A).
 */

export type OrganizationCategory =
  | 'disaster_relief'
  | 'healthcare'
  | 'education'
  | 'child_welfare'
  | 'community_development'
  | 'food_and_nutrition'
  | 'housing_and_shelter'
  | 'environment'
  | 'other';

export type OrganizationStatus = 'active' | 'pending' | 'suspended' | 'inactive';

export type VerificationStatus = 'unverified' | 'pending' | 'verified' | 'rejected';

export type BranchOperationalStatus = 'active' | 'standby' | 'temporarily_closed' | 'inactive';

export interface OrganizationCapabilities {
  can_view_branches: boolean;
  can_create_branches: boolean;
  can_update_profile: boolean;
  can_view_full_summary: boolean;
}

export interface BranchCapabilities {
  can_update: boolean;
  can_manage_structural_fields: boolean;
  allowed_status_transitions: BranchOperationalStatus[];
}

export interface Organization {
  id: string;
  name: string;
  display_name: string | null;
  slug: string;
  category: OrganizationCategory;
  description: string | null;
  mission_statement: string | null;
  registration_number: string | null;
  tax_identifier: string | null;
  registration_date: string | null;
  status: OrganizationStatus;
  verification_status: VerificationStatus;
  verified_at: string | null;
  contact_email: string | null;
  contact_phone: string | null;
  website_url: string | null;
  address_line1: string | null;
  address_line2: string | null;
  city: string | null;
  state_province: string | null;
  postal_code: string | null;
  country_code: string | null;
  operating_areas: string | null;
  jurisdiction: string | null;
  created_at: string;
  updated_at: string;
  capabilities?: OrganizationCapabilities;
}

export interface BranchStatusBreakdown {
  active: number;
  standby: number;
  temporarily_closed: number;
  inactive: number;
  total: number;
}

export interface OrganizationSummary {
  organization: Organization;
  branch_counts: BranchStatusBreakdown;
  has_headquarters: boolean;
  headquarters_city: string | null;
}

export interface OrganizationListResponse {
  items: Organization[];
  total: number;
  skip: number;
  limit: number;
}

export interface Branch {
  id: string;
  organization_id: string;
  name: string;
  branch_code: string;
  is_headquarters: boolean;
  operational_status: BranchOperationalStatus;
  contact_email: string | null;
  contact_phone: string | null;
  address_line1: string | null;
  address_line2: string | null;
  city: string | null;
  state_province: string | null;
  postal_code: string | null;
  country_code: string | null;
  latitude: number | null;
  longitude: number | null;
  coverage_area: string | null;
  created_at: string;
  updated_at: string;
  capabilities?: BranchCapabilities;
}

export interface BranchListResponse {
  items: Branch[];
  total: number;
  skip: number;
  limit: number;
}

export interface OrganizationUpdateInput {
  display_name?: string | null;
  category?: OrganizationCategory;
  description?: string | null;
  mission_statement?: string | null;
  contact_email?: string | null;
  contact_phone?: string | null;
  website_url?: string | null;
  address_line1?: string | null;
  address_line2?: string | null;
  city?: string | null;
  state_province?: string | null;
  postal_code?: string | null;
  country_code?: string | null;
  operating_areas?: string | null;
  jurisdiction?: string | null;
}

export interface BranchCreateInput {
  name: string;
  branch_code: string;
  is_headquarters?: boolean;
  operational_status?: BranchOperationalStatus;
  contact_email?: string | null;
  contact_phone?: string | null;
  address_line1?: string | null;
  address_line2?: string | null;
  city?: string | null;
  state_province?: string | null;
  postal_code?: string | null;
  country_code?: string | null;
  latitude?: number | null;
  longitude?: number | null;
  coverage_area?: string | null;
}

export interface BranchUpdateInput {
  name?: string;
  branch_code?: string;
  is_headquarters?: boolean;
  contact_email?: string | null;
  contact_phone?: string | null;
  address_line1?: string | null;
  address_line2?: string | null;
  city?: string | null;
  state_province?: string | null;
  postal_code?: string | null;
  country_code?: string | null;
  latitude?: number | null;
  longitude?: number | null;
  coverage_area?: string | null;
}

export interface BranchStatusUpdateInput {
  operational_status: BranchOperationalStatus;
}

export interface SessionMetadata {
  session_id: string;
  user_id: string;
  client_type: string;
  original_auth_method: string;
  assurance_level: string;
  mfa_verified: boolean;
  created_at: string;
  expires_at: string;
}
