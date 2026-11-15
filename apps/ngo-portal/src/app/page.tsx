'use client';

import React, { useEffect, useState } from 'react';
import Link from 'next/link';
import {
  Building2,
  GitFork,
  ShieldCheck,
  PlusCircle,
  MapPin,
  Clock,
  ArrowRight,
  RefreshCw,
  Activity,
  AlertCircle,
} from 'lucide-react';
import { AppShell } from '@/components/layout/AppShell';
import { useAuth } from '@/lib/auth-context';
import { apiClient } from '@/lib/api';
import type { OrganizationSummary } from '@unitecare/api-client';
import { Card, CardHeader, CardTitle, CardDescription, CardContent } from '@/components/ui/Card';
import { Badge } from '@/components/ui/Badge';
import { Button } from '@/components/ui/Button';
import { Alert, Skeleton } from '@/components/ui/Alert';

export default function DashboardPage() {
  const { organization, isLoading: authLoading } = useAuth();
  const [summary, setSummary] = useState<OrganizationSummary | null>(null);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const fetchSummary = async () => {
    if (!organization?.id) return;
    setIsLoading(true);
    setError(null);
    try {
      const data = await apiClient.organizations.getSummary(organization.id);
      setSummary(data);
    } catch (err) {
      console.error('Failed to load organization summary:', err);
      setError(err instanceof Error ? err.message : 'Failed to load organizational summary');
    } finally {
      setIsLoading(false);
    }
  };

  useEffect(() => {
    if (organization?.id) {
      fetchSummary();
    } else if (!authLoading && !organization) {
      setIsLoading(false);
    }
  }, [organization?.id, authLoading]);

  return (
    <AppShell breadcrumbs={[{ label: 'Dashboard' }]}>
      <div className="space-y-6">
        {/* Welcome Header */}
        <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
          <div>
            <h1 className="text-xl sm:text-2xl font-bold text-slate-900 tracking-tight">
              NGO Headquarters Dashboard
            </h1>
            <p className="text-xs sm:text-sm text-slate-500 mt-1">
              Operational overview and branch management for humanitarian coordination.
            </p>
          </div>
          <div className="flex items-center gap-2">
            <Button
              variant="outline"
              size="sm"
              onClick={fetchSummary}
              disabled={isLoading}
              title="Refresh metrics"
            >
              <RefreshCw className={`w-3.5 h-3.5 mr-1.5 ${isLoading ? 'animate-spin' : ''}`} />
              Refresh
            </Button>
            <Link href="/branches?action=new">
              <Button variant="primary" size="sm">
                <PlusCircle className="w-4 h-4 mr-1.5" />
                Add Branch
              </Button>
            </Link>
          </div>
        </div>

        {error && (
          <Alert variant="error" title="Failed to Load Operational Data">
            {error}
          </Alert>
        )}

        {/* Loading Skeleton */}
        {(isLoading || authLoading) && !summary ? (
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
            {[1, 2, 3, 4].map((i) => (
              <div key={i} className="p-5 bg-white rounded-xl border border-slate-200">
                <Skeleton className="h-4 w-24 mb-3" />
                <Skeleton className="h-8 w-16 mb-2" />
                <Skeleton className="h-3 w-32" />
              </div>
            ))}
          </div>
        ) : !organization ? (
          /* Empty / Unassociated State */
          <Card>
            <CardContent className="text-center py-12">
              <Building2 className="w-12 h-12 text-slate-300 mx-auto mb-3" />
              <h3 className="text-base font-semibold text-slate-800">
                No Organization Associated
              </h3>
              <p className="text-xs text-slate-500 max-w-md mx-auto mt-1 mb-6">
                Your authenticated account is not currently bound to an active NGO organization.
                Please sign in with authorized NGO Administrator credentials.
              </p>
              <Link href="/login">
                <Button variant="primary" size="sm">
                  Sign in with Administrator Account
                </Button>
              </Link>
            </CardContent>
          </Card>
        ) : (
          <>
            {/* Top Metrics Grid */}
            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
              {/* Total Branches */}
              <Card className="p-5 hover:border-slate-300 transition-colors">
                <div className="flex items-center justify-between text-slate-500 mb-2">
                  <span className="text-xs font-medium uppercase tracking-wider">
                    Total Branches
                  </span>
                  <div className="p-2 bg-teal-50 rounded-lg text-teal-600">
                    <GitFork className="w-4 h-4" />
                  </div>
                </div>
                <div className="text-2xl font-bold text-slate-900">
                  {summary?.branch_counts.total ?? 0}
                </div>
                <p className="text-xs text-slate-500 mt-1 flex items-center gap-1">
                  <span>Headquarters:</span>
                  <span className="font-semibold text-slate-700">
                    {summary?.has_headquarters ? summary.headquarters_city || 'Designated' : 'Unassigned'}
                  </span>
                </p>
              </Card>

              {/* Active Branches */}
              <Card className="p-5 hover:border-slate-300 transition-colors">
                <div className="flex items-center justify-between text-slate-500 mb-2">
                  <span className="text-xs font-medium uppercase tracking-wider">
                    Active Operations
                  </span>
                  <div className="p-2 bg-emerald-50 rounded-lg text-emerald-600">
                    <Activity className="w-4 h-4" />
                  </div>
                </div>
                <div className="text-2xl font-bold text-emerald-600">
                  {summary?.branch_counts.active ?? 0}
                </div>
                <p className="text-xs text-slate-500 mt-1">Ready for field missions</p>
              </Card>

              {/* Standby Branches */}
              <Card className="p-5 hover:border-slate-300 transition-colors">
                <div className="flex items-center justify-between text-slate-500 mb-2">
                  <span className="text-xs font-medium uppercase tracking-wider">
                    Standby Capacity
                  </span>
                  <div className="p-2 bg-amber-50 rounded-lg text-amber-600">
                    <Clock className="w-4 h-4" />
                  </div>
                </div>
                <div className="text-2xl font-bold text-amber-600">
                  {summary?.branch_counts.standby ?? 0}
                </div>
                <p className="text-xs text-slate-500 mt-1">Reserve or standby locations</p>
              </Card>

              {/* Verification & Legal Status */}
              <Card className="p-5 hover:border-slate-300 transition-colors">
                <div className="flex items-center justify-between text-slate-500 mb-2">
                  <span className="text-xs font-medium uppercase tracking-wider">
                    Verification Standing
                  </span>
                  <div className="p-2 bg-slate-100 rounded-lg text-slate-600">
                    <ShieldCheck className="w-4 h-4" />
                  </div>
                </div>
                <div className="mt-1">
                  <Badge variant={organization.verification_status as any} className="text-xs px-2.5 py-1 font-semibold">
                    {organization.verification_status}
                  </Badge>
                </div>
                <p className="text-xs text-slate-500 mt-2 truncate font-mono">
                  {organization.registration_number ? `Reg: ${organization.registration_number}` : 'Unregistered legal entity'}
                </p>
              </Card>
            </div>

            {/* Organization Identity & Profile Overview Card */}
            <Card>
              <CardHeader>
                <div>
                  <CardTitle className="text-base flex items-center gap-2">
                    <Building2 className="w-4 h-4 text-teal-600" />
                    <span>{organization.display_name || organization.name}</span>
                    <Badge variant={organization.status as any} className="text-[10px]">
                      {organization.status}
                    </Badge>
                  </CardTitle>
                  <CardDescription>
                    Official NGO identity and designated operating headquarters.
                  </CardDescription>
                </div>
                <Link href="/profile">
                  <Button variant="outline" size="sm">
                    View Full Profile
                    <ArrowRight className="w-3.5 h-3.5 ml-1.5" />
                  </Button>
                </Link>
              </CardHeader>
              <CardContent>
                <div className="grid grid-cols-1 md:grid-cols-3 gap-6 text-xs">
                  <div>
                    <span className="text-slate-400 block font-medium uppercase tracking-wider mb-1">
                      Legal Name & Category
                    </span>
                    <p className="font-semibold text-slate-800 text-sm">{organization.name}</p>
                    <p className="text-slate-600 mt-0.5 capitalize">
                      {organization.category.replace(/_/g, ' ')}
                    </p>
                  </div>

                  <div>
                    <span className="text-slate-400 block font-medium uppercase tracking-wider mb-1">
                      Official Contact
                    </span>
                    <p className="text-slate-700">{organization.contact_email || 'No official email configured'}</p>
                    <p className="text-slate-700 mt-0.5">{organization.contact_phone || 'No phone number'}</p>
                  </div>

                  <div>
                    <span className="text-slate-400 block font-medium uppercase tracking-wider mb-1">
                      Designated Headquarters
                    </span>
                    <p className="text-slate-700 flex items-start gap-1">
                      <MapPin className="w-3.5 h-3.5 text-slate-400 mt-0.5 flex-shrink-0" />
                      <span>
                        {organization.address_line1 ? (
                          <>
                            {organization.address_line1}
                            {organization.city ? `, ${organization.city}` : ''}
                            {organization.country_code ? ` (${organization.country_code})` : ''}
                          </>
                        ) : (
                          'Headquarters address not yet configured'
                        )}
                      </span>
                    </p>
                  </div>
                </div>

                {organization.mission_statement && (
                  <div className="mt-4 pt-4 border-t border-slate-100 text-xs">
                    <span className="text-slate-400 font-medium uppercase tracking-wider block mb-1">
                      Mission Statement
                    </span>
                    <p className="text-slate-600 leading-relaxed italic">
                      &ldquo;{organization.mission_statement}&rdquo;
                    </p>
                  </div>
                )}
              </CardContent>
            </Card>

            {/* Quick Actions & Recent Activity Grid */}
            <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
              {/* Branch Network Snapshot */}
              <Card>
                <CardHeader>
                  <div>
                    <CardTitle>Branch Network Management</CardTitle>
                    <CardDescription>
                      Maintain local field branches, contact channels, and operational readiness.
                    </CardDescription>
                  </div>
                  <Link href="/branches">
                    <Button variant="ghost" size="sm">
                      Directory
                      <ArrowRight className="w-3.5 h-3.5 ml-1.5" />
                    </Button>
                  </Link>
                </CardHeader>
                <CardContent>
                  {summary?.branch_counts.total === 0 ? (
                    <div className="py-8 text-center text-xs text-slate-500 bg-slate-50 rounded-xl border border-dashed border-slate-200">
                      <GitFork className="w-8 h-8 text-slate-300 mx-auto mb-2" />
                      <p className="font-semibold text-slate-700">No Branches Configured</p>
                      <p className="max-w-xs mx-auto mt-1 mb-4">
                        Add regional offices or your main headquarters to coordinate field resources.
                      </p>
                      <Link href="/branches?action=new">
                        <Button variant="primary" size="sm">
                          <PlusCircle className="w-4 h-4 mr-1.5" />
                          Create First Branch
                        </Button>
                      </Link>
                    </div>
                  ) : (
                    <div className="space-y-3">
                      <div className="flex items-center justify-between text-xs py-2 border-b border-slate-100">
                        <span className="text-slate-600 flex items-center gap-2">
                          <span className="w-2 h-2 rounded-full bg-emerald-500" />
                          Active Operational Branches
                        </span>
                        <span className="font-bold text-slate-900">{summary?.branch_counts.active}</span>
                      </div>
                      <div className="flex items-center justify-between text-xs py-2 border-b border-slate-100">
                        <span className="text-slate-600 flex items-center gap-2">
                          <span className="w-2 h-2 rounded-full bg-amber-500" />
                          Standby Branches
                        </span>
                        <span className="font-bold text-slate-900">{summary?.branch_counts.standby}</span>
                      </div>
                      <div className="flex items-center justify-between text-xs py-2 border-b border-slate-100">
                        <span className="text-slate-600 flex items-center gap-2">
                          <span className="w-2 h-2 rounded-full bg-orange-500" />
                          Temporarily Closed Branches
                        </span>
                        <span className="font-bold text-slate-900">{summary?.branch_counts.temporarily_closed}</span>
                      </div>
                      <div className="flex items-center justify-between text-xs py-2">
                        <span className="text-slate-600 flex items-center gap-2">
                          <span className="w-2 h-2 rounded-full bg-slate-400" />
                          Inactive Branches
                        </span>
                        <span className="font-bold text-slate-900">{summary?.branch_counts.inactive}</span>
                      </div>
                    </div>
                  )}
                </CardContent>
              </Card>

              {/* Activity / Audit Telemetry Placeholder */}
              <Card>
                <CardHeader>
                  <div>
                    <CardTitle>Recent Organizational Activity</CardTitle>
                    <CardDescription>
                      Security and governance audit log integration.
                    </CardDescription>
                  </div>
                </CardHeader>
                <CardContent>
                  <div className="py-8 text-center text-xs text-slate-500 bg-slate-50 rounded-xl border border-slate-200">
                    <Activity className="w-8 h-8 text-slate-300 mx-auto mb-2" />
                    <p className="font-semibold text-slate-700">Audit Stream In Progress</p>
                    <p className="max-w-xs mx-auto mt-1 text-slate-500">
                      Live organizational audit and activity events are managed by the unified security audit logging pipeline.
                    </p>
                    <div className="mt-4 inline-flex items-center gap-1.5 px-2.5 py-1 rounded bg-slate-200/70 text-slate-600 text-[11px] font-mono">
                      <span>Telemetry Module: WP10</span>
                    </div>
                  </div>
                </CardContent>
              </Card>
            </div>
          </>
        )}
      </div>
    </AppShell>
  );
}
