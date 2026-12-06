'use client';

import React, { useEffect, useState, useCallback, useTransition } from 'react';
import Link from 'next/link';
import { useSearchParams } from 'next/navigation';
import {
  GitFork,
  Search,
  PlusCircle,
  Building,
  Phone,
  Mail,
  MapPin,
  RefreshCw,
  ChevronRight,
  Filter,
} from 'lucide-react';
import { AppShell } from '@/components/layout/AppShell';
import { useAuth } from '@/lib/auth-context';
import { useLanguage } from '@/context/LanguageContext';
import { apiClient } from '@/lib/api';
import type { Branch, BranchCreateInput, BranchOperationalStatus } from '@unitecare/api-client';
import { Card, CardHeader, CardTitle, CardDescription, CardContent } from '@/components/ui/Card';
import { Badge } from '@/components/ui/Badge';
import { Button } from '@/components/ui/Button';
import { Input } from '@/components/ui/Input';
import { Select } from '@/components/ui/Select';
import { Modal } from '@/components/ui/Modal';
import { Alert, Skeleton } from '@/components/ui/Alert';

function BranchDirectoryContent() {
  const { organization } = useAuth();
  const { locale, t } = useLanguage();
  const searchParams = useSearchParams();

  const [branches, setBranches] = useState<Branch[]>([]);
  const [totalCount, setTotalCount] = useState(0);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  // Filters
  const [search, setSearch] = useState('');
  const [statusFilter, setStatusFilter] = useState<string>('all');

  // Modal State
  const [isModalOpen, setIsModalOpen] = useState(false);
  const [modalError, setModalError] = useState<string | null>(null);
  const [isSubmitting, setIsSubmitting] = useState(false);

  // Form State
  const [formData, setFormData] = useState<BranchCreateInput>({
    name: '',
    branch_code: '',
    is_headquarters: false,
    operational_status: 'active',
    contact_email: '',
    contact_phone: '',
    address_line1: '',
    address_line2: '',
    city: '',
    state_province: '',
    postal_code: '',
    country_code: '',
    coverage_area: '',
  });

  const fetchBranches = useCallback(async () => {
    if (!organization?.id) return;
    setIsLoading(true);
    setError(null);
    try {
      const res = await apiClient.organizations.getBranches(organization.id, {
        search: search.trim() || undefined,
        operational_status: statusFilter !== 'all' ? (statusFilter as BranchOperationalStatus) : undefined,
        limit: 100,
      });
      setBranches(res.items);
      setTotalCount(res.total);
    } catch (err) {
      console.error('Failed to load branches:', err);
      setError(err instanceof Error ? err.message : 'Failed to load branches');
    } finally {
      setIsLoading(false);
    }
  }, [organization?.id, search, statusFilter]);

  useEffect(() => {
    fetchBranches();
  }, [fetchBranches]);

  useEffect(() => {
    if (searchParams.get('action') === 'new' && organization?.capabilities?.can_create_branches) {
      setIsModalOpen(true);
    }
  }, [searchParams, organization?.capabilities?.can_create_branches]);

  const handleCreateBranch = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!organization?.id) return;
    setModalError(null);
    setIsSubmitting(true);

    try {
      await apiClient.organizations.createBranch(organization.id, {
        ...formData,
        branch_code: formData.branch_code.trim().toUpperCase(),
        country_code: formData.country_code ? formData.country_code.trim().toUpperCase() : undefined,
        latitude: formData.latitude ? Number(formData.latitude) : undefined,
        longitude: formData.longitude ? Number(formData.longitude) : undefined,
      });
      setIsModalOpen(false);
      setFormData({
        name: '',
        branch_code: '',
        is_headquarters: false,
        operational_status: 'active',
        contact_email: '',
        contact_phone: '',
        address_line1: '',
        address_line2: '',
        city: '',
        state_province: '',
        postal_code: '',
        country_code: '',
        coverage_area: '',
      });
      fetchBranches();
    } catch (err) {
      console.error('Failed to create branch:', err);
      setModalError(err instanceof Error ? err.message : 'Failed to create branch');
    } finally {
      setIsSubmitting(false);
    }
  };

  return (
    <AppShell breadcrumbs={[{ label: 'Branch Directory' }]}>
      <div className="space-y-6">
        {/* Page Title & Actions */}
        <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
          <div>
            <h1 className="text-xl sm:text-2xl font-bold text-slate-900 tracking-tight">
              {locale === 'en' ? 'Branch Directory' : t.branches_title || 'Branch Directory'}
            </h1>
            <p className="text-xs sm:text-sm text-slate-500 mt-1">
              {locale === 'en'
                ? `Operational field offices, regional hubs, and headquarters for ${organization?.name || 'organization'}.`
                : t.branches_subtitle || 'Operational field offices and regional hubs.'}
            </p>
          </div>
          {organization?.capabilities?.can_create_branches && (
            <Button variant="primary" size="sm" onClick={() => setIsModalOpen(true)}>
              <PlusCircle className="w-4 h-4 mr-1.5" />
              {locale === 'en' ? 'Add New Branch' : t.branches_add_btn || 'Add New Branch'}
            </Button>
          )}
        </div>

        {error && (
          <Alert variant="error" title="Failed to Load Branches">
            {error}
          </Alert>
        )}

        {/* Filter and Search Bar */}
        <Card className="p-4">
          <div className="flex flex-col md:flex-row items-center gap-3">
            <div className="relative flex-1 w-full">
              <Search className="w-4 h-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2 pointer-events-none" />
              <input
                type="text"
                placeholder="Search branches by name, code (e.g. BR-KOL-01), or city..."
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                className="w-full pl-9 pr-4 py-2 text-xs sm:text-sm bg-slate-50 border border-slate-200 rounded-lg focus:outline-none focus:ring-2 focus:ring-teal-500/20 focus:border-teal-600 transition-colors"
              />
            </div>

            <div className="flex items-center gap-2 w-full md:w-auto">
              <div className="w-40">
                <Select
                  options={[
                    { label: 'All Statuses', value: 'all' },
                    { label: 'Active', value: 'active' },
                    { label: 'Standby', value: 'standby' },
                    { label: 'Temporarily Closed', value: 'temporarily_closed' },
                    { label: 'Inactive', value: 'inactive' },
                  ]}
                  value={statusFilter}
                  onChange={(e) => setStatusFilter(e.target.value)}
                />
              </div>

              <Button
                variant="outline"
                size="sm"
                onClick={fetchBranches}
                disabled={isLoading}
                title="Refresh branches list"
              >
                <RefreshCw className={`w-3.5 h-3.5 ${isLoading ? 'animate-spin' : ''}`} />
              </Button>
            </div>
          </div>
        </Card>

        {/* Branch List Grid */}
        {isLoading && branches.length === 0 ? (
          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
            {[1, 2, 3, 4, 5, 6].map((i) => (
              <div key={i} className="p-5 bg-white rounded-xl border border-slate-200">
                <Skeleton className="h-5 w-40 mb-2" />
                <Skeleton className="h-4 w-24 mb-4" />
                <Skeleton className="h-3 w-48 mb-2" />
                <Skeleton className="h-3 w-32" />
              </div>
            ))}
          </div>
        ) : branches.length === 0 ? (
          <Card>
            <CardContent className="text-center py-12">
              <GitFork className="w-12 h-12 text-slate-300 mx-auto mb-3" />
              <h3 className="text-base font-semibold text-slate-800">
                {search || statusFilter !== 'all' ? 'No Matching Branches' : 'No Branches Registered Yet'}
              </h3>
              <p className="text-xs text-slate-500 max-w-sm mx-auto mt-1 mb-6">
                {search || statusFilter !== 'all'
                  ? 'Try clearing your search query or status filter to see all branches.'
                  : 'Start by creating your main headquarters branch or local regional field offices.'}
              </p>
              {search || statusFilter !== 'all' ? (
                <Button
                  variant="outline"
                  size="sm"
                  onClick={() => {
                    setSearch('');
                    setStatusFilter('all');
                  }}
                >
                  Clear Filters
                </Button>
              ) : organization?.capabilities?.can_create_branches ? (
                <Button variant="primary" size="sm" onClick={() => setIsModalOpen(true)}>
                  <PlusCircle className="w-4 h-4 mr-1.5" />
                  Add First Branch
                </Button>
              ) : null}
            </CardContent>
          </Card>
        ) : (
          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
            {branches.map((branch) => (
              <Link
                key={branch.id}
                href={`/branches/${branch.id}`}
                className="block group"
              >
                <Card className="h-full p-5 hover:border-teal-500/50 hover:shadow-md transition-all">
                  <div className="flex items-start justify-between gap-2 mb-3">
                    <div className="min-w-0">
                      <div className="flex items-center gap-2">
                        <h3 className="text-sm font-bold text-slate-900 group-hover:text-teal-600 transition-colors truncate">
                          {branch.name}
                        </h3>
                        {branch.is_headquarters && (
                          <span className="inline-flex items-center gap-1 text-[10px] font-semibold bg-teal-50 text-teal-700 border border-teal-200/80 px-1.5 py-0.5 rounded font-mono">
                            <Building className="w-2.5 h-2.5" />
                            HQ
                          </span>
                        )}
                      </div>
                      <span className="text-[11px] font-mono text-slate-500 block mt-0.5">
                        Code: {branch.branch_code}
                      </span>
                    </div>
                    <Badge variant={branch.operational_status as any} className="text-[10px]">
                      {branch.operational_status.replace(/_/g, ' ')}
                    </Badge>
                  </div>

                  <div className="space-y-1.5 text-xs text-slate-600 pt-2 border-t border-slate-100">
                    <div className="flex items-start gap-2">
                      <MapPin className="w-3.5 h-3.5 text-slate-400 mt-0.5 flex-shrink-0" />
                      <span className="truncate">
                        {branch.city ? `${branch.city}, ` : ''}
                        {branch.state_province || branch.country_code || 'Address on file'}
                      </span>
                    </div>

                    {branch.contact_phone && (
                      <div className="flex items-center gap-2">
                        <Phone className="w-3.5 h-3.5 text-slate-400 flex-shrink-0" />
                        <span className="truncate">{branch.contact_phone}</span>
                      </div>
                    )}

                    {branch.contact_email && (
                      <div className="flex items-center gap-2">
                        <Mail className="w-3.5 h-3.5 text-slate-400 flex-shrink-0" />
                        <span className="truncate">{branch.contact_email}</span>
                      </div>
                    )}
                  </div>

                  <div className="mt-4 pt-3 border-t border-slate-100 flex items-center justify-between text-xs text-teal-600 font-medium group-hover:translate-x-0.5 transition-transform">
                    <span>Manage Branch</span>
                    <ChevronRight className="w-4 h-4" />
                  </div>
                </Card>
              </Link>
            ))}
          </div>
        )}

        {/* Total Summary Footer */}
        {branches.length > 0 && (
          <div className="text-xs text-slate-500 text-right">
            Showing {branches.length} of {totalCount} total branches
          </div>
        )}

        {/* Add Branch Modal */}
        <Modal
          isOpen={isModalOpen}
          onClose={() => setIsModalOpen(false)}
          title="Create New Operational Branch"
          description="Register a new regional field branch or headquarters office for this organization."
        >
          <form onSubmit={handleCreateBranch} className="space-y-4">
            {modalError && (
              <Alert variant="error" title="Creation Failed">
                {modalError}
              </Alert>
            )}

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              <Input
                label="Branch Name"
                required
                placeholder="e.g. Kolkata Regional Office"
                value={formData.name}
                onChange={(e) => setFormData({ ...formData, name: e.target.value })}
              />

              <Input
                label="Branch Code"
                required
                placeholder="e.g. BR-KOL-01"
                helperText="2-64 alphanumeric chars (unique within NGO)"
                value={formData.branch_code}
                onChange={(e) => setFormData({ ...formData, branch_code: e.target.value })}
              />
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              <Select
                label="Operational Status"
                options={[
                  { label: 'Active', value: 'active' },
                  { label: 'Standby', value: 'standby' },
                  { label: 'Temporarily Closed', value: 'temporarily_closed' },
                  { label: 'Inactive', value: 'inactive' },
                ]}
                value={formData.operational_status}
                onChange={(e) =>
                  setFormData({
                    ...formData,
                    operational_status: e.target.value as BranchOperationalStatus,
                  })
                }
              />

              <div className="flex items-center pt-6">
                <label className="flex items-center gap-2 cursor-pointer text-xs font-medium text-slate-700">
                  <input
                    type="checkbox"
                    checked={formData.is_headquarters}
                    onChange={(e) =>
                      setFormData({ ...formData, is_headquarters: e.target.checked })
                    }
                    className="w-4 h-4 text-teal-600 rounded border-slate-300 focus:ring-teal-500"
                  />
                  <span>Designate as Organization Headquarters</span>
                </label>
              </div>
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              <Input
                label="Contact Email"
                type="email"
                placeholder="branch@organization.org"
                value={formData.contact_email || ''}
                onChange={(e) => setFormData({ ...formData, contact_email: e.target.value })}
              />
              <Input
                label="Contact Phone"
                placeholder="+919876543210"
                value={formData.contact_phone || ''}
                onChange={(e) => setFormData({ ...formData, contact_phone: e.target.value })}
              />
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              <Input
                label="Street Address Line 1"
                placeholder="Street address or building"
                value={formData.address_line1 || ''}
                onChange={(e) => setFormData({ ...formData, address_line1: e.target.value })}
              />
              <Input
                label="Address Line 2"
                placeholder="Suite, floor, or unit"
                value={formData.address_line2 || ''}
                onChange={(e) => setFormData({ ...formData, address_line2: e.target.value })}
              />
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
              <Input
                label="City"
                placeholder="City"
                value={formData.city || ''}
                onChange={(e) => setFormData({ ...formData, city: e.target.value })}
              />
              <Input
                label="State / Province"
                placeholder="State / Province"
                value={formData.state_province || ''}
                onChange={(e) => setFormData({ ...formData, state_province: e.target.value })}
              />
              <Input
                label="Country Code (ISO)"
                placeholder="IN"
                maxLength={2}
                value={formData.country_code || ''}
                onChange={(e) => setFormData({ ...formData, country_code: e.target.value })}
              />
            </div>

            <div className="flex justify-end gap-2 pt-4 border-t border-slate-100">
              <Button
                type="button"
                variant="outline"
                size="sm"
                onClick={() => setIsModalOpen(false)}
                disabled={isSubmitting}
              >
                Cancel
              </Button>
              <Button type="submit" variant="primary" size="sm" isLoading={isSubmitting}>
                Save Branch
              </Button>
            </div>
          </form>
        </Modal>
      </div>
    </AppShell>
  );
}

export default function BranchDirectoryPage() {
  return (
    <React.Suspense
      fallback={
        <AppShell breadcrumbs={[{ label: 'Branch Directory' }]}>
          <div className="space-y-4">
            <Skeleton className="h-8 w-48 mb-2" />
            <Skeleton className="h-64 w-full" />
          </div>
        </AppShell>
      }
    >
      <BranchDirectoryContent />
    </React.Suspense>
  );
}
