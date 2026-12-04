'use client';

import React, { useEffect, useState } from 'react';
import {
  Building2,
  ShieldCheck,
  Lock,
  Mail,
  Phone,
  Globe,
  MapPin,
  FileText,
  Save,
  CheckCircle2,
  RefreshCw,
} from 'lucide-react';
import { AppShell } from '@/components/layout/AppShell';
import { useAuth } from '@/lib/auth-context';
import { useLanguage } from '@/context/LanguageContext';
import { apiClient } from '@/lib/api';
import type { OrganizationCategory, OrganizationUpdateInput } from '@unitecare/api-client';
import { Card, CardHeader, CardTitle, CardDescription, CardContent } from '@/components/ui/Card';
import { Badge } from '@/components/ui/Badge';
import { Button } from '@/components/ui/Button';
import { Input } from '@/components/ui/Input';
import { Select } from '@/components/ui/Select';
import { Alert, Skeleton } from '@/components/ui/Alert';

export default function OrganizationProfilePage() {
  const { organization, isLoading: authLoading, refreshOrganization } = useAuth();
  const { locale, t } = useLanguage();

  const [isEditing, setIsEditing] = useState(false);
  const [isSaving, setIsSaving] = useState(false);
  const [successMessage, setSuccessMessage] = useState<string | null>(null);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);

  const [formData, setFormData] = useState<OrganizationUpdateInput>({});

  useEffect(() => {
    if (organization) {
      setFormData({
        display_name: organization.display_name,
        category: organization.category,
        description: organization.description,
        mission_statement: organization.mission_statement,
        contact_email: organization.contact_email,
        contact_phone: organization.contact_phone,
        website_url: organization.website_url,
        address_line1: organization.address_line1,
        address_line2: organization.address_line2,
        city: organization.city,
        state_province: organization.state_province,
        postal_code: organization.postal_code,
        country_code: organization.country_code,
        operating_areas: organization.operating_areas,
        jurisdiction: organization.jurisdiction,
      });
    }
  }, [organization]);

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!organization?.id) return;
    setIsSaving(true);
    setErrorMessage(null);
    setSuccessMessage(null);

    try {
      await apiClient.organizations.update(organization.id, {
        ...formData,
        country_code: formData.country_code ? formData.country_code.trim().toUpperCase() : null,
      });
      await refreshOrganization();
      setIsEditing(false);
      setSuccessMessage('Organization profile successfully updated.');
      setTimeout(() => setSuccessMessage(null), 5000);
    } catch (err) {
      console.error('Failed to update organization profile:', err);
      setErrorMessage(err instanceof Error ? err.message : 'Failed to update profile');
    } finally {
      setIsSaving(false);
    }
  };

  const categoryOptions = [
    { label: 'Community Development', value: 'community_development' },
    { label: 'Disaster Relief', value: 'disaster_relief' },
    { label: 'Healthcare & Medical Assistance', value: 'healthcare' },
    { label: 'Education & Youth', value: 'education' },
    { label: 'Child Welfare', value: 'child_welfare' },
    { label: 'Food & Nutrition', value: 'food_and_nutrition' },
    { label: 'Housing & Shelter', value: 'housing_and_shelter' },
    { label: 'Environment & Climate', value: 'environment' },
    { label: 'Other', value: 'other' },
  ];

  return (
    <AppShell breadcrumbs={[{ label: 'Organization Profile' }]}>
      <div className="space-y-6">
        {/* Header Bar */}
        <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
          <div>
            <h1 className="text-xl sm:text-2xl font-bold text-slate-900 tracking-tight">
              {t.profile_title || 'Organization Profile'}
            </h1>
            <p className="text-xs sm:text-sm text-slate-500 mt-1">
              {t.profile_subtitle || 'Verified organizational standing, headquarters details, and operational areas.'}
            </p>
          </div>

          <div className="flex items-center gap-2">
            {organization?.capabilities?.can_update_profile && (
              !isEditing ? (
                <Button
                  variant="primary"
                  size="sm"
                  onClick={() => setIsEditing(true)}
                  disabled={authLoading || !organization}
                >
                  {locale === 'en' ? 'Edit Permitted Fields' : t.profile_edit_btn || 'Edit Permitted Fields'}
                </Button>
              ) : (
                <Button
                  variant="outline"
                  size="sm"
                  onClick={() => {
                    setIsEditing(false);
                    setErrorMessage(null);
                  }}
                  disabled={isSaving}
                >
                  Cancel
                </Button>
              )
            )}
          </div>
        </div>

        {successMessage && (
          <Alert variant="success" title="Success">
            {successMessage}
          </Alert>
        )}

        {errorMessage && (
          <Alert variant="error" title="Update Error">
            {errorMessage}
          </Alert>
        )}

        {authLoading || !organization ? (
          <div className="space-y-4">
            <Skeleton className="h-48 w-full" />
            <Skeleton className="h-64 w-full" />
          </div>
        ) : (
          <form onSubmit={handleSave} className="space-y-6">
            {/* Legal Identity & Status Card */}
            <Card>
              <CardHeader>
                <div>
                  <CardTitle className="flex items-center gap-2">
                    <Building2 className="w-4 h-4 text-teal-600" />
                    Legal Identity & Standing
                  </CardTitle>
                  <CardDescription>
                    Official verified credentials and organization categories.
                  </CardDescription>
                </div>
                <div className="flex items-center gap-2">
                  <Badge variant={organization.verification_status as any} className="text-xs">
                    {organization.verification_status}
                  </Badge>
                  <Badge variant={organization.status as any} className="text-xs">
                    {organization.status}
                  </Badge>
                </div>
              </CardHeader>
              <CardContent className="space-y-4">
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                  <div>
                    <span className="text-slate-400 text-xs font-medium uppercase tracking-wider block mb-1">
                      Legal Name (Immutable)
                    </span>
                    <p className="text-sm font-semibold text-slate-800">{organization.name}</p>
                    {isEditing && (
                      <p className="text-xs text-slate-400 mt-1">
                        Legal entity name requires re-verification and cannot be changed here.
                      </p>
                    )}
                  </div>

                  {isEditing ? (
                    <Input
                      label="Display / Public Name"
                      placeholder="Optional trading or common name"
                      value={formData.display_name || ''}
                      onChange={(e) => setFormData({ ...formData, display_name: e.target.value })}
                    />
                  ) : (
                    <div>
                      <span className="text-slate-400 text-xs font-medium uppercase tracking-wider block mb-1">
                        Display / Public Name
                      </span>
                      <p className="text-sm font-semibold text-slate-800">
                        {organization.display_name || 'Same as legal name'}
                      </p>
                    </div>
                  )}
                </div>

                <div className="grid grid-cols-1 sm:grid-cols-2 gap-4 pt-2">
                  {isEditing ? (
                    <Select
                      label="Humanitarian Domain Category"
                      options={categoryOptions}
                      value={formData.category || 'community_development'}
                      onChange={(e) =>
                        setFormData({
                          ...formData,
                          category: e.target.value as OrganizationCategory,
                        })
                      }
                    />
                  ) : (
                    <div>
                      <span className="text-slate-400 text-xs font-medium uppercase tracking-wider block mb-1">
                        Humanitarian Category
                      </span>
                      <p className="text-sm text-slate-700 capitalize">
                        {organization.category.replace(/_/g, ' ')}
                      </p>
                    </div>
                  )}

                  <div>
                    <span className="text-slate-400 text-xs font-medium uppercase tracking-wider block mb-1">
                      Organization URL Slug
                    </span>
                    <p className="text-sm font-mono text-slate-600 bg-slate-50 px-2 py-1 rounded border border-slate-200 inline-block">
                      {organization.slug}
                    </p>
                  </div>
                </div>

                {/* Protected Legal Credentials Section */}
                <div className="mt-4 pt-4 border-t border-slate-100 bg-slate-50/50 -mx-6 -mb-6 p-6 rounded-b-xl border border-slate-100">
                  <div className="flex items-center gap-2 mb-3">
                    <Lock className="w-3.5 h-3.5 text-slate-400" />
                    <span className="text-xs font-semibold text-slate-600 uppercase tracking-wider">
                      Protected Legal & Registration Records (Read-Only)
                    </span>
                  </div>
                  <div className="grid grid-cols-1 sm:grid-cols-3 gap-4 text-xs">
                    <div>
                      <span className="text-slate-400 block mb-0.5">Registration Number</span>
                      <p className="font-mono font-medium text-slate-800">
                        {organization.registration_number || 'Pending documentation'}
                      </p>
                    </div>
                    <div>
                      <span className="text-slate-400 block mb-0.5">Tax / Exemption Identifier</span>
                      <p className="font-mono font-medium text-slate-800">
                        {organization.tax_identifier || 'Not registered'}
                      </p>
                    </div>
                    <div>
                      <span className="text-slate-400 block mb-0.5">Registration Date</span>
                      <p className="font-medium text-slate-800">
                        {organization.registration_date
                          ? new Date(organization.registration_date).toLocaleDateString()
                          : 'Not recorded'}
                      </p>
                    </div>
                  </div>
                </div>
              </CardContent>
            </Card>

            {/* Mission & Purpose Card */}
            <Card>
              <CardHeader>
                <CardTitle className="flex items-center gap-2">
                  <FileText className="w-4 h-4 text-teal-600" />
                  Mission & Operating Description
                </CardTitle>
                <CardDescription>
                  Public mission statement and operational scope.
                </CardDescription>
              </CardHeader>
              <CardContent className="space-y-4">
                {isEditing ? (
                  <div className="space-y-4">
                    <div>
                      <label className="block text-xs font-medium text-slate-700 mb-1">
                        Mission Statement
                      </label>
                      <textarea
                        rows={3}
                        className="w-full px-3 py-2 text-sm bg-white border border-slate-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-teal-500/20 focus:border-teal-600"
                        placeholder="State your organization's core humanitarian mission..."
                        value={formData.mission_statement || ''}
                        onChange={(e) =>
                          setFormData({ ...formData, mission_statement: e.target.value })
                        }
                      />
                    </div>
                    <div>
                      <label className="block text-xs font-medium text-slate-700 mb-1">
                        Detailed Description
                      </label>
                      <textarea
                        rows={4}
                        className="w-full px-3 py-2 text-sm bg-white border border-slate-300 rounded-lg focus:outline-none focus:ring-2 focus:ring-teal-500/20 focus:border-teal-600"
                        placeholder="Describe your history, focus areas, and community programs..."
                        value={formData.description || ''}
                        onChange={(e) =>
                          setFormData({ ...formData, description: e.target.value })
                        }
                      />
                    </div>
                  </div>
                ) : (
                  <div className="space-y-4 text-xs">
                    <div>
                      <span className="text-slate-400 font-medium uppercase tracking-wider block mb-1">
                        Mission Statement
                      </span>
                      <p className="text-slate-700 italic text-sm leading-relaxed">
                        {organization.mission_statement
                          ? `“${organization.mission_statement}”`
                          : 'No mission statement configured.'}
                      </p>
                    </div>
                    <div>
                      <span className="text-slate-400 font-medium uppercase tracking-wider block mb-1">
                        Description
                      </span>
                      <p className="text-slate-700 text-sm leading-relaxed whitespace-pre-line">
                        {organization.description || 'No detailed description provided.'}
                      </p>
                    </div>
                  </div>
                )}
              </CardContent>
            </Card>

            {/* Official Contact & HQ Location Card */}
            <Card>
              <CardHeader>
                <CardTitle className="flex items-center gap-2">
                  <MapPin className="w-4 h-4 text-teal-600" />
                  Headquarters & Official Channels
                </CardTitle>
                <CardDescription>
                  Central office address and official communication contacts.
                </CardDescription>
              </CardHeader>
              <CardContent className="space-y-4">
                <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
                  {isEditing ? (
                    <Input
                      label="Contact Email"
                      type="email"
                      value={formData.contact_email || ''}
                      onChange={(e) => setFormData({ ...formData, contact_email: e.target.value })}
                    />
                  ) : (
                    <div className="text-xs">
                      <span className="text-slate-400 font-medium uppercase tracking-wider block mb-1">
                        Official Email
                      </span>
                      <p className="text-sm font-semibold text-slate-800 flex items-center gap-1.5">
                        <Mail className="w-3.5 h-3.5 text-slate-400" />
                        {organization.contact_email || 'Not configured'}
                      </p>
                    </div>
                  )}

                  {isEditing ? (
                    <Input
                      label="Contact Phone"
                      value={formData.contact_phone || ''}
                      onChange={(e) => setFormData({ ...formData, contact_phone: e.target.value })}
                    />
                  ) : (
                    <div className="text-xs">
                      <span className="text-slate-400 font-medium uppercase tracking-wider block mb-1">
                        Official Phone
                      </span>
                      <p className="text-sm font-semibold text-slate-800 flex items-center gap-1.5">
                        <Phone className="w-3.5 h-3.5 text-slate-400" />
                        {organization.contact_phone || 'Not configured'}
                      </p>
                    </div>
                  )}

                  {isEditing ? (
                    <Input
                      label="Website URL"
                      placeholder="https://organization.org"
                      value={formData.website_url || ''}
                      onChange={(e) => setFormData({ ...formData, website_url: e.target.value })}
                    />
                  ) : (
                    <div className="text-xs">
                      <span className="text-slate-400 font-medium uppercase tracking-wider block mb-1">
                        Website
                      </span>
                      <p className="text-sm font-semibold text-slate-800 flex items-center gap-1.5">
                        <Globe className="w-3.5 h-3.5 text-slate-400" />
                        {organization.website_url ? (
                          <a
                            href={organization.website_url}
                            target="_blank"
                            rel="noopener noreferrer"
                            className="text-teal-600 hover:underline"
                          >
                            {organization.website_url}
                          </a>
                        ) : (
                          'None'
                        )}
                      </p>
                    </div>
                  )}
                </div>

                <div className="grid grid-cols-1 sm:grid-cols-2 gap-4 pt-2">
                  {isEditing ? (
                    <Input
                      label="Headquarters Address Line 1"
                      value={formData.address_line1 || ''}
                      onChange={(e) => setFormData({ ...formData, address_line1: e.target.value })}
                    />
                  ) : (
                    <div className="text-xs">
                      <span className="text-slate-400 font-medium uppercase tracking-wider block mb-1">
                        HQ Address
                      </span>
                      <p className="text-sm text-slate-800">
                        {organization.address_line1 || 'No street address specified'}
                      </p>
                    </div>
                  )}

                  {isEditing ? (
                    <Input
                      label="Address Line 2"
                      value={formData.address_line2 || ''}
                      onChange={(e) => setFormData({ ...formData, address_line2: e.target.value })}
                    />
                  ) : (
                    <div className="text-xs">
                      <span className="text-slate-400 font-medium uppercase tracking-wider block mb-1">
                        Suite / Unit
                      </span>
                      <p className="text-sm text-slate-800">
                        {organization.address_line2 || 'None'}
                      </p>
                    </div>
                  )}
                </div>

                <div className="grid grid-cols-1 sm:grid-cols-3 gap-4 pt-2">
                  {isEditing ? (
                    <Input
                      label="City"
                      value={formData.city || ''}
                      onChange={(e) => setFormData({ ...formData, city: e.target.value })}
                    />
                  ) : (
                    <div className="text-xs">
                      <span className="text-slate-400 font-medium uppercase tracking-wider block mb-1">
                        City
                      </span>
                      <p className="text-sm text-slate-800">{organization.city || 'None'}</p>
                    </div>
                  )}

                  {isEditing ? (
                    <Input
                      label="State / Province"
                      value={formData.state_province || ''}
                      onChange={(e) => setFormData({ ...formData, state_province: e.target.value })}
                    />
                  ) : (
                    <div className="text-xs">
                      <span className="text-slate-400 font-medium uppercase tracking-wider block mb-1">
                        State / Province
                      </span>
                      <p className="text-sm text-slate-800">{organization.state_province || 'None'}</p>
                    </div>
                  )}

                  {isEditing ? (
                    <Input
                      label="Country Code"
                      maxLength={2}
                      value={formData.country_code || ''}
                      onChange={(e) => setFormData({ ...formData, country_code: e.target.value })}
                    />
                  ) : (
                    <div className="text-xs">
                      <span className="text-slate-400 font-medium uppercase tracking-wider block mb-1">
                        Country
                      </span>
                      <p className="text-sm text-slate-800">{organization.country_code || 'None'}</p>
                    </div>
                  )}
                </div>

                {/* Operating Areas & Jurisdiction */}
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-4 pt-2">
                  {isEditing ? (
                    <Input
                      label="Operating Areas / Districts"
                      placeholder="e.g. West Bengal, Odisha, Assam"
                      value={formData.operating_areas || ''}
                      onChange={(e) => setFormData({ ...formData, operating_areas: e.target.value })}
                    />
                  ) : (
                    <div className="text-xs">
                      <span className="text-slate-400 font-medium uppercase tracking-wider block mb-1">
                        Operating Areas
                      </span>
                      <p className="text-sm text-slate-800">
                        {organization.operating_areas || 'Unrestricted / Pan-jurisdiction'}
                      </p>
                    </div>
                  )}

                  {isEditing ? (
                    <Input
                      label="Legal Jurisdiction"
                      placeholder="e.g. IN-WB"
                      value={formData.jurisdiction || ''}
                      onChange={(e) => setFormData({ ...formData, jurisdiction: e.target.value })}
                    />
                  ) : (
                    <div className="text-xs">
                      <span className="text-slate-400 font-medium uppercase tracking-wider block mb-1">
                        Jurisdiction
                      </span>
                      <p className="text-sm text-slate-800">{organization.jurisdiction || 'None'}</p>
                    </div>
                  )}
                </div>
              </CardContent>
            </Card>

            {/* Save Buttons when Editing */}
            {isEditing && (
              <div className="flex justify-end gap-3 pt-2">
                <Button
                  type="button"
                  variant="outline"
                  size="sm"
                  onClick={() => setIsEditing(false)}
                  disabled={isSaving}
                >
                  Cancel
                </Button>
                <Button type="submit" variant="primary" size="sm" isLoading={isSaving}>
                  <Save className="w-4 h-4 mr-1.5" />
                  Save Changes
                </Button>
              </div>
            )}
          </form>
        )}
      </div>
    </AppShell>
  );
}
