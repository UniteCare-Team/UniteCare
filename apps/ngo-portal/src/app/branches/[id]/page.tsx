'use client';

import React, { useEffect, useState, use } from 'react';
import Link from 'next/link';
import { useRouter } from 'next/navigation';
import {
  GitFork,
  Building,
  MapPin,
  Phone,
  Mail,
  Compass,
  ArrowLeft,
  Edit3,
  Calendar,
  CheckCircle,
  RefreshCw,
  AlertTriangle,
} from 'lucide-react';
import { AppShell } from '@/components/layout/AppShell';
import { apiClient } from '@/lib/api';
import type { Branch, BranchOperationalStatus, BranchUpdateInput } from '@unitecare/api-client';
import { Card, CardHeader, CardTitle, CardDescription, CardContent } from '@/components/ui/Card';
import { Badge } from '@/components/ui/Badge';
import { Button } from '@/components/ui/Button';
import { Input } from '@/components/ui/Input';
import { Select } from '@/components/ui/Select';
import { Modal } from '@/components/ui/Modal';
import { Alert, Skeleton } from '@/components/ui/Alert';

export default function BranchDetailPage({ params }: { params: Promise<{ id: string }> }) {
  const resolvedParams = use(params);
  const branchId = resolvedParams.id;
  const router = useRouter();

  const [branch, setBranch] = useState<Branch | null>(null);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  // Status Change State
  const [isChangingStatus, setIsChangingStatus] = useState(false);
  const [statusSuccess, setStatusSuccess] = useState<string | null>(null);

  // Edit Modal State
  const [isEditModalOpen, setIsEditModalOpen] = useState(false);
  const [isSaving, setIsSaving] = useState(false);
  const [editError, setEditError] = useState<string | null>(null);
  const [editFormData, setEditFormData] = useState<BranchUpdateInput>({});

  const fetchBranch = async () => {
    setIsLoading(true);
    setError(null);
    try {
      const data = await apiClient.branches.get(branchId);
      setBranch(data);
      setEditFormData({
        name: data.name,
        branch_code: data.branch_code,
        is_headquarters: data.is_headquarters,
        contact_email: data.contact_email,
        contact_phone: data.contact_phone,
        address_line1: data.address_line1,
        address_line2: data.address_line2,
        city: data.city,
        state_province: data.state_province,
        postal_code: data.postal_code,
        country_code: data.country_code,
        latitude: data.latitude,
        longitude: data.longitude,
        coverage_area: data.coverage_area,
      });
    } catch (err) {
      console.error('Failed to load branch:', err);
      setError(err instanceof Error ? err.message : 'Failed to load branch details');
    } finally {
      setIsLoading(false);
    }
  };

  useEffect(() => {
    fetchBranch();
  }, [branchId]);

  const handleStatusChange = async (newStatus: BranchOperationalStatus) => {
    if (!branch) return;
    setIsChangingStatus(true);
    setStatusSuccess(null);
    setError(null);
    try {
      const updated = await apiClient.branches.updateStatus(branch.id, newStatus);
      setBranch(updated);
      setStatusSuccess(`Operational status updated to ${newStatus.replace(/_/g, ' ')}`);
      setTimeout(() => setStatusSuccess(null), 4000);
    } catch (err) {
      console.error('Failed to change branch status:', err);
      setError(err instanceof Error ? err.message : 'Failed to change branch status');
    } finally {
      setIsChangingStatus(false);
    }
  };

  const handleSaveBranch = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!branch) return;
    setIsSaving(true);
    setEditError(null);
    try {
      const payload: BranchUpdateInput = {
        name: editFormData.name,
        contact_email: editFormData.contact_email,
        contact_phone: editFormData.contact_phone,
        address_line1: editFormData.address_line1,
        address_line2: editFormData.address_line2,
        city: editFormData.city,
        state_province: editFormData.state_province,
        country_code: editFormData.country_code?.trim().toUpperCase() || null,
        postal_code: editFormData.postal_code,
        latitude: editFormData.latitude ? Number(editFormData.latitude) : null,
        longitude: editFormData.longitude ? Number(editFormData.longitude) : null,
        coverage_area: editFormData.coverage_area,
      };

      if (branch.capabilities?.can_manage_structural_fields) {
        if (editFormData.branch_code) {
          payload.branch_code = editFormData.branch_code;
        }
        if (editFormData.is_headquarters !== undefined) {
          payload.is_headquarters = editFormData.is_headquarters;
        }
      }

      const updated = await apiClient.branches.update(branch.id, payload);
      setBranch(updated);
      setIsEditModalOpen(false);
    } catch (err) {
      console.error('Failed to update branch:', err);
      setEditError(err instanceof Error ? err.message : 'Failed to update branch');
    } finally {
      setIsSaving(false);
    }
  };

  return (
    <AppShell
      breadcrumbs={[
        { label: 'Branch Directory', href: '/branches' },
        { label: branch?.name || 'Branch Details' },
      ]}
    >
      <div className="space-y-6">
        {/* Back Link & Title Header */}
        <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
          <div className="flex items-center gap-3">
            <Link href="/branches">
              <Button variant="outline" size="sm" className="p-2">
                <ArrowLeft className="w-4 h-4" />
              </Button>
            </Link>
            <div>
              <div className="flex items-center gap-2">
                <h1 className="text-xl sm:text-2xl font-bold text-slate-900 tracking-tight">
                  {branch?.name || 'Loading Branch Details...'}
                </h1>
                {branch?.is_headquarters && (
                  <Badge variant="primary" className="text-xs">
                    Headquarters
                  </Badge>
                )}
              </div>
              <p className="text-xs sm:text-sm text-slate-500 font-mono mt-0.5">
                Branch Identifier: {branch?.branch_code || '...'}
              </p>
            </div>
          </div>

          <div className="flex items-center gap-2">
            <Button
              variant="outline"
              size="sm"
              onClick={fetchBranch}
              disabled={isLoading}
              title="Refresh branch details"
            >
              <RefreshCw className={`w-3.5 h-3.5 mr-1.5 ${isLoading ? 'animate-spin' : ''}`} />
              Refresh
            </Button>
            {branch?.capabilities?.can_update && (
              <Button
                variant="primary"
                size="sm"
                onClick={() => setIsEditModalOpen(true)}
                disabled={isLoading || !branch}
              >
                <Edit3 className="w-4 h-4 mr-1.5" />
                Edit Information
              </Button>
            )}
          </div>
        </div>

        {error && (
          <Alert variant="error" title="Access Error">
            {error}
          </Alert>
        )}

        {statusSuccess && (
          <Alert variant="success" title="Status Updated">
            {statusSuccess}
          </Alert>
        )}

        {isLoading && !branch ? (
          <div className="space-y-4">
            <Skeleton className="h-32 w-full" />
            <Skeleton className="h-64 w-full" />
          </div>
        ) : !branch ? (
          <Card>
            <CardContent className="text-center py-12">
              <AlertTriangle className="w-12 h-12 text-slate-300 mx-auto mb-3" />
              <h3 className="text-base font-semibold text-slate-800">Branch Not Found</h3>
              <p className="text-xs text-slate-500 max-w-sm mx-auto mt-1 mb-6">
                This branch does not exist or you do not have permission to view its details.
              </p>
              <Link href="/branches">
                <Button variant="primary" size="sm">
                  Return to Branch Directory
                </Button>
              </Link>
            </CardContent>
          </Card>
        ) : (
          <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
            {/* Left 2 Cols: Main Operational Profile */}
            <div className="lg:col-span-2 space-y-6">
              {/* Location & Address Card */}
              <Card>
                <CardHeader>
                  <CardTitle className="flex items-center gap-2">
                    <MapPin className="w-4 h-4 text-teal-600" />
                    Physical Location & Address
                  </CardTitle>
                  <CardDescription>
                    Official premises address for dispatch and field response.
                  </CardDescription>
                </CardHeader>
                <CardContent className="space-y-4 text-xs">
                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                    <div>
                      <span className="text-slate-400 font-medium uppercase tracking-wider block mb-1">
                        Street Address
                      </span>
                      <p className="text-sm font-semibold text-slate-800">
                        {branch.address_line1 || 'No street address specified'}
                      </p>
                      {branch.address_line2 && (
                        <p className="text-slate-600">{branch.address_line2}</p>
                      )}
                    </div>

                    <div>
                      <span className="text-slate-400 font-medium uppercase tracking-wider block mb-1">
                        City & State
                      </span>
                      <p className="text-sm font-semibold text-slate-800">
                        {branch.city ? `${branch.city}, ` : ''}
                        {branch.state_province || 'Not specified'}
                      </p>
                      <p className="text-slate-600">
                        {branch.postal_code ? `Postal Code: ${branch.postal_code}` : ''}
                        {branch.country_code ? ` (${branch.country_code})` : ''}
                      </p>
                    </div>
                  </div>

                  {/* Geographic Coordinates & Coverage Area */}
                  <div className="pt-4 border-t border-slate-100 grid grid-cols-1 sm:grid-cols-2 gap-4">
                    <div>
                      <span className="text-slate-400 font-medium uppercase tracking-wider block mb-1">
                        Geographic Coordinates
                      </span>
                      <p className="text-slate-700 font-mono flex items-center gap-1.5">
                        <Compass className="w-3.5 h-3.5 text-slate-400" />
                        {typeof branch.latitude === 'number' && typeof branch.longitude === 'number'
                          ? `${branch.latitude.toFixed(6)}, ${branch.longitude.toFixed(6)}`
                          : 'Coordinates not calibrated'}
                      </p>
                    </div>

                    <div>
                      <span className="text-slate-400 font-medium uppercase tracking-wider block mb-1">
                        Coverage / Service Area
                      </span>
                      <p className="text-slate-700">
                        {branch.coverage_area || 'Standard municipal coverage'}
                      </p>
                    </div>
                  </div>
                </CardContent>
              </Card>

              {/* Contact Channels Card */}
              <Card>
                <CardHeader>
                  <CardTitle className="flex items-center gap-2">
                    <Phone className="w-4 h-4 text-teal-600" />
                    Direct Contact Channels
                  </CardTitle>
                  <CardDescription>
                    Official communication endpoints for field volunteers and coordinators.
                  </CardDescription>
                </CardHeader>
                <CardContent className="grid grid-cols-1 sm:grid-cols-2 gap-4 text-xs">
                  <div>
                    <span className="text-slate-400 font-medium uppercase tracking-wider block mb-1">
                      Phone Number
                    </span>
                    <p className="text-sm font-semibold text-slate-800 flex items-center gap-1.5">
                      <Phone className="w-4 h-4 text-slate-400" />
                      {branch.contact_phone || 'None recorded'}
                    </p>
                  </div>

                  <div>
                    <span className="text-slate-400 font-medium uppercase tracking-wider block mb-1">
                      Official Email
                    </span>
                    <p className="text-sm font-semibold text-slate-800 flex items-center gap-1.5">
                      <Mail className="w-4 h-4 text-slate-400" />
                      {branch.contact_email || 'None recorded'}
                    </p>
                  </div>
                </CardContent>
              </Card>
            </div>

            {/* Right Col: Operational Status & Controls */}
            <div className="space-y-6">
              {/* Operational Status Control Card */}
              <Card>
                <CardHeader>
                  <CardTitle>Operational Status</CardTitle>
                  <CardDescription>Current branch availability standing</CardDescription>
                </CardHeader>
                <CardContent className="space-y-4">
                  <div className="flex items-center justify-between p-3 bg-slate-50 border border-slate-200 rounded-xl">
                    <span className="text-xs font-medium text-slate-600">Current Standing:</span>
                    <Badge variant={branch.operational_status as any} className="text-xs px-2.5 py-1">
                      {branch.operational_status.replace(/_/g, ' ')}
                    </Badge>
                  </div>

                  <div className="space-y-2">
                    <span className="text-[11px] font-semibold text-slate-500 uppercase tracking-wider block">
                      Change Branch Status
                    </span>
                    <div className="grid grid-cols-2 gap-2">
                      <Button
                        variant={branch.operational_status === 'active' ? 'primary' : 'outline'}
                        size="sm"
                        disabled={
                          isChangingStatus ||
                          branch.operational_status === 'active' ||
                          !branch.capabilities?.allowed_status_transitions?.includes('active')
                        }
                        onClick={() => handleStatusChange('active')}
                        className="text-xs"
                        title={
                          !branch.capabilities?.allowed_status_transitions?.includes('active')
                            ? 'Reactivation requires Organization Headquarters authorization'
                            : 'Set branch operational'
                        }
                      >
                        Active
                      </Button>
                      <Button
                        variant={branch.operational_status === 'standby' ? 'secondary' : 'outline'}
                        size="sm"
                        disabled={
                          isChangingStatus ||
                          branch.operational_status === 'standby' ||
                          !branch.capabilities?.allowed_status_transitions?.includes('standby')
                        }
                        onClick={() => handleStatusChange('standby')}
                        className="text-xs"
                        title="Place branch on standby"
                      >
                        Standby
                      </Button>
                      <Button
                        variant={branch.operational_status === 'temporarily_closed' ? 'secondary' : 'outline'}
                        size="sm"
                        disabled={
                          isChangingStatus ||
                          branch.operational_status === 'temporarily_closed' ||
                          !branch.capabilities?.allowed_status_transitions?.includes('temporarily_closed')
                        }
                        onClick={() => handleStatusChange('temporarily_closed')}
                        className="text-xs"
                        title={
                          !branch.capabilities?.allowed_status_transitions?.includes('temporarily_closed')
                            ? 'Operational closure requires Organization Headquarters authorization'
                            : 'Mark temporarily closed'
                        }
                      >
                        Temp Closed
                      </Button>
                      <Button
                        variant={branch.operational_status === 'inactive' ? 'danger' : 'outline'}
                        size="sm"
                        disabled={
                          isChangingStatus ||
                          branch.operational_status === 'inactive' ||
                          !branch.capabilities?.allowed_status_transitions?.includes('inactive')
                        }
                        onClick={() => handleStatusChange('inactive')}
                        className="text-xs opacity-50 cursor-not-allowed"
                        title="Permanent deactivation is governed by lifecycle workflow (WP6-D)"
                      >
                        Inactive
                      </Button>
                    </div>
                    <p className="text-[11px] text-slate-500 mt-2 leading-relaxed">
                      {branch.capabilities?.can_manage_structural_fields
                        ? 'Operational status transitions (Active, Standby, Temp Closed) are managed at the organization level. Permanent deactivation is governed by WP6-D.'
                        : 'Branch administrators may only transition active branches to standby. Reactivation and operational closure require organization headquarters authorization.'}
                    </p>
                  </div>
                </CardContent>
              </Card>

              {/* Metadata & Audit Card */}
              <Card className="p-5 text-xs space-y-3">
                <span className="text-slate-400 font-semibold uppercase tracking-wider block">
                  Branch Metadata
                </span>

                <div className="flex items-center justify-between text-slate-600">
                  <span>Parent NGO:</span>
                  <Link href="/profile" className="font-semibold text-teal-600 hover:underline">
                    View Organization
                  </Link>
                </div>

                <div className="flex items-center justify-between text-slate-600">
                  <span>Internal UUID:</span>
                  <span className="font-mono text-[10px] text-slate-500 truncate max-w-[120px]">
                    {branch.id}
                  </span>
                </div>

                <div className="flex items-center justify-between text-slate-600">
                  <span>Created:</span>
                  <span>{new Date(branch.created_at).toLocaleDateString()}</span>
                </div>

                <div className="flex items-center justify-between text-slate-600">
                  <span>Last Updated:</span>
                  <span>{new Date(branch.updated_at).toLocaleDateString()}</span>
                </div>
              </Card>
            </div>
          </div>
        )}

        {/* Edit Branch Modal */}
        <Modal
          isOpen={isEditModalOpen}
          onClose={() => setIsEditModalOpen(false)}
          title={`Edit ${branch?.name || 'Branch'}`}
          description="Update permitted operational parameters and contact information."
        >
          <form onSubmit={handleSaveBranch} className="space-y-4">
            {editError && (
              <Alert variant="error" title="Update Failed">
                {editError}
              </Alert>
            )}

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              <Input
                label="Branch Name"
                required
                value={editFormData.name || ''}
                onChange={(e) => setEditFormData({ ...editFormData, name: e.target.value })}
              />
              <Input
                label="Branch Code"
                disabled={!branch?.capabilities?.can_manage_structural_fields}
                value={editFormData.branch_code || ''}
                onChange={(e) => setEditFormData({ ...editFormData, branch_code: e.target.value })}
                helperText={
                  branch?.capabilities?.can_manage_structural_fields
                    ? 'Unique identifier code within the organization.'
                    : 'Branch identifier codes are permanent and cannot be modified.'
                }
              />
            </div>

            <div className="flex items-center py-2">
              <label
                className={`flex items-center gap-2 text-xs font-medium ${
                  branch?.capabilities?.can_manage_structural_fields
                    ? 'text-slate-700 cursor-pointer'
                    : 'text-slate-500 cursor-not-allowed'
                }`}
              >
                <input
                  type="checkbox"
                  disabled={!branch?.capabilities?.can_manage_structural_fields}
                  checked={Boolean(editFormData.is_headquarters)}
                  onChange={(e) =>
                    setEditFormData({ ...editFormData, is_headquarters: e.target.checked })
                  }
                  className={`w-4 h-4 text-teal-600 rounded border-slate-300 focus:ring-teal-500 ${
                    !branch?.capabilities?.can_manage_structural_fields
                      ? 'opacity-60 cursor-not-allowed'
                      : ''
                  }`}
                />
                <span>Designated Headquarters Branch (Managed by Organization HQ)</span>
              </label>
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              <Input
                label="Contact Email"
                type="email"
                value={editFormData.contact_email || ''}
                onChange={(e) => setEditFormData({ ...editFormData, contact_email: e.target.value })}
              />
              <Input
                label="Contact Phone"
                value={editFormData.contact_phone || ''}
                onChange={(e) => setEditFormData({ ...editFormData, contact_phone: e.target.value })}
              />
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              <Input
                label="Street Address 1"
                value={editFormData.address_line1 || ''}
                onChange={(e) => setEditFormData({ ...editFormData, address_line1: e.target.value })}
              />
              <Input
                label="Address Line 2"
                value={editFormData.address_line2 || ''}
                onChange={(e) => setEditFormData({ ...editFormData, address_line2: e.target.value })}
              />
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
              <Input
                label="City"
                value={editFormData.city || ''}
                onChange={(e) => setEditFormData({ ...editFormData, city: e.target.value })}
              />
              <Input
                label="State / Province"
                value={editFormData.state_province || ''}
                onChange={(e) => setEditFormData({ ...editFormData, state_province: e.target.value })}
              />
              <Input
                label="Country Code"
                maxLength={2}
                value={editFormData.country_code || ''}
                onChange={(e) => setEditFormData({ ...editFormData, country_code: e.target.value })}
              />
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              <Input
                label="Latitude (-90 to +90)"
                type="number"
                step="any"
                value={editFormData.latitude ?? ''}
                onChange={(e) =>
                  setEditFormData({
                    ...editFormData,
                    latitude: e.target.value ? parseFloat(e.target.value) : undefined,
                  })
                }
              />
              <Input
                label="Longitude (-180 to +180)"
                type="number"
                step="any"
                value={editFormData.longitude ?? ''}
                onChange={(e) =>
                  setEditFormData({
                    ...editFormData,
                    longitude: e.target.value ? parseFloat(e.target.value) : undefined,
                  })
                }
              />
            </div>

            <Input
              label="Coverage Area"
              placeholder="e.g. North 24 Parganas district"
              value={editFormData.coverage_area || ''}
              onChange={(e) => setEditFormData({ ...editFormData, coverage_area: e.target.value })}
            />

            <div className="flex justify-end gap-2 pt-4 border-t border-slate-100">
              <Button
                type="button"
                variant="outline"
                size="sm"
                onClick={() => setIsEditModalOpen(false)}
                disabled={isSaving}
              >
                Cancel
              </Button>
              <Button type="submit" variant="primary" size="sm" isLoading={isSaving}>
                Save Changes
              </Button>
            </div>
          </form>
        </Modal>
      </div>
    </AppShell>
  );
}
