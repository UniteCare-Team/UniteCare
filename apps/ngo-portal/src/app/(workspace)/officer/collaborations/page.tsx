'use client';

import React, { Suspense, useCallback, useEffect, useState } from 'react';
import Link from 'next/link';
import { useSearchParams } from 'next/navigation';
import { AlertCircle, Handshake, Loader2, Lock, Plus, X } from 'lucide-react';
import {
  getSafeUserErrorMessage,
  type ApprovedNeedListItem,
  type AssistanceType,
  type NeedUrgency,
  type OfficerCollaborationRequestListItem,
} from '@unitecare/api-client';
import { apiClient } from '@/lib/api';
import { useOfficerWorkspace } from '@/lib/officer-context';
import {
  COLLAB_REQ_STATUS_LABELS,
  COLLAB_REQ_STATUS_STYLES,
  URGENCY_LABELS,
  URGENCY_STYLES,
  formatOfficerDate,
} from '@/components/officer/officer-utils';

function OfficerCollaborationRequestsContent() {
  const searchParams = useSearchParams();
  const preselectedNeedId = searchParams?.get('createForNeed') || '';
  const { selectedBranchId } = useOfficerWorkspace();

  const [requests, setRequests] = useState<OfficerCollaborationRequestListItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [createOpen, setCreateOpen] = useState(Boolean(preselectedNeedId));
  const [approvedNeeds, setApprovedNeeds] = useState<ApprovedNeedListItem[]>([]);
  const [sourceNeedId, setSourceNeedId] = useState(preselectedNeedId);
  const [title, setTitle] = useState('');
  const [assistanceSought, setAssistanceSought] = useState('');
  const [assistanceType, setAssistanceType] = useState<AssistanceType>('mixed');
  const [resourceName, setResourceName] = useState('');
  const [resourceQty, setResourceQty] = useState('');
  const [resourceUnit, setResourceUnit] = useState('');
  const [manpowerNeeded, setManpowerNeeded] = useState('');
  const [urgency, setUrgency] = useState<NeedUrgency>('medium');
  const [publishNow, setPublishNow] = useState(false);
  const [creating, setCreating] = useState(false);
  const [createErr, setCreateErr] = useState<string | null>(null);

  const loadRequests = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await apiClient.needsOfficer.listCollaborationRequests({
        branch_id: selectedBranchId || undefined,
        limit: 50,
      });
      setRequests(res.items);
    } catch (err) {
      setError(getSafeUserErrorMessage(err, 'Unable to load Collaboration Requests.'));
    } finally {
      setLoading(false);
    }
  }, [selectedBranchId]);

  useEffect(() => {
    loadRequests();
  }, [loadRequests]);

  const loadApprovedOptions = useCallback(async () => {
    try {
      const res = await apiClient.needsOfficer.listApproved({
        branch_id: selectedBranchId || undefined,
        limit: 50,
      });
      setApprovedNeeds(res.items);
      if (!sourceNeedId && res.items[0]) {
        setSourceNeedId(res.items[0].id);
      }
    } catch {
      setApprovedNeeds([]);
    }
  }, [selectedBranchId, sourceNeedId]);

  useEffect(() => {
    if (createOpen) {
      loadApprovedOptions();
    }
  }, [createOpen, loadApprovedOptions]);

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    setCreateErr(null);
    if (!sourceNeedId) {
      setCreateErr('Select an approved NGO Need first.');
      return;
    }
    setCreating(true);
    try {
      const requested_resources =
        resourceName.trim() && resourceQty && Number(resourceQty) > 0
          ? [
              {
                name: resourceName.trim(),
                quantity: Number(resourceQty),
                unit: resourceUnit.trim() || 'units',
              },
            ]
          : [];
      await apiClient.needsOfficer.createCollaborationRequest({
        source_need_id: sourceNeedId,
        title: title.trim(),
        assistance_sought: assistanceSought.trim(),
        assistance_type: assistanceType,
        requested_resources,
        manpower_needed: manpowerNeeded ? Number(manpowerNeeded) : null,
        urgency,
        publish_immediately: publishNow,
      });
      setCreateOpen(false);
      setTitle('');
      setAssistanceSought('');
      setResourceName('');
      setResourceQty('');
      setResourceUnit('');
      setManpowerNeeded('');
      setPublishNow(false);
      await loadRequests();
    } catch (err) {
      setCreateErr(getSafeUserErrorMessage(err, 'Unable to create Collaboration Request.'));
    } finally {
      setCreating(false);
    }
  };

  return (
    <div className="space-y-5">
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
        <div>
          <h1 className="text-xl font-bold text-slate-900">Collaboration Requests</h1>
          <p className="text-xs text-slate-500 mt-0.5">
            Publish sanitized requests for assistance into the{' '}
            <Link href="/needs/pool" className="text-teal-700 font-semibold hover:underline">
              Need Pool
            </Link>{' '}
            while keeping your original NGO Need and private field evidence protected.
          </p>
        </div>
        <button
          type="button"
          onClick={() => setCreateOpen(true)}
          data-testid="create-collab-request-btn"
          className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg bg-teal-600 hover:bg-teal-700 text-white text-xs font-semibold self-start"
        >
          <Plus className="w-3.5 h-3.5" />
          <span>New Collaboration Request</span>
        </button>
      </div>

      {error && (
        <div className="p-4 rounded-xl bg-rose-50 border border-rose-200 text-xs text-rose-800 flex items-center gap-2">
          <AlertCircle className="w-4 h-4 shrink-0" />
          <span>{error}</span>
        </div>
      )}

      <div className="bg-white rounded-xl border border-slate-200 shadow-xs overflow-hidden">
        {loading ? (
          <div className="p-10 flex flex-col items-center justify-center text-slate-500">
            <Loader2 className="w-6 h-6 animate-spin text-teal-600 mb-2" />
            <span className="text-xs">Loading collaboration requests...</span>
          </div>
        ) : requests.length === 0 ? (
          <div data-testid="collaborations-empty-state" className="p-10 text-center space-y-2">
            <Handshake className="w-7 h-7 text-slate-300 mx-auto" />
            <p className="text-sm font-semibold text-slate-800">No Collaboration Requests yet</p>
            <p className="text-xs text-slate-500 max-w-md mx-auto">
              When your NGO needs external resources, specialized skills, or manpower for an
              approved Need, create a Collaboration Request to publish into the Need Pool.
            </p>
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left border-collapse">
              <thead>
                <tr className="bg-slate-50 border-b border-slate-200 text-[11px] font-semibold text-slate-500 uppercase tracking-wider">
                  <th className="py-2.5 px-4">Request &amp; Related Need</th>
                  <th className="py-2.5 px-3">Assistance / Resource / Manpower</th>
                  <th className="py-2.5 px-3">Urgency</th>
                  <th className="py-2.5 px-3">Published</th>
                  <th className="py-2.5 px-3">Response Status</th>
                  <th className="py-2.5 px-3">Accepted NGO</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 text-xs">
                {requests.map((r) => (
                  <tr key={r.id} className="hover:bg-slate-50/70">
                    <td className="py-3 px-4 max-w-xs">
                      <Link
                        href={`/officer/collaborations/${r.id}`}
                        className="font-semibold text-slate-900 hover:text-teal-700 block truncate"
                      >
                        {r.title}
                      </Link>
                      <p className="text-[11px] text-slate-500 truncate mt-0.5">
                        Related Need: {r.source_need_title}
                      </p>
                    </td>
                    <td className="py-3 px-3 max-w-xs">
                      <p className="text-slate-700 line-clamp-2">{r.assistance_sought}</p>
                      <p className="text-[11px] text-slate-500 mt-0.5">
                        {r.requested_resources
                          .map((res) => `${res.quantity} ${res.unit} ${res.name}`)
                          .join(', ')}
                        {r.manpower_needed ? ` • ${r.manpower_needed} manpower` : ''}
                      </p>
                    </td>
                    <td className="py-3 px-3 whitespace-nowrap">
                      <span
                        className={`px-2 py-0.5 rounded-full border text-[10px] font-semibold ${URGENCY_STYLES[r.urgency]}`}
                      >
                        {URGENCY_LABELS[r.urgency]}
                      </span>
                    </td>
                    <td className="py-3 px-3 whitespace-nowrap text-slate-600">
                      {r.published_at ? formatOfficerDate(r.published_at) : 'Not published'}
                    </td>
                    <td className="py-3 px-3 whitespace-nowrap">
                      <span
                        className={`inline-flex px-2 py-0.5 rounded-full border text-[10px] font-semibold ${COLLAB_REQ_STATUS_STYLES[r.status]}`}
                      >
                        {COLLAB_REQ_STATUS_LABELS[r.status]}
                      </span>
                      {r.response_count > 0 && (
                        <span className="block text-[10px] text-slate-500 mt-0.5">
                          {r.response_count} response(s)
                          {r.pending_response_count > 0
                            ? ` (${r.pending_response_count} pending)`
                            : ''}
                        </span>
                      )}
                    </td>
                    <td className="py-3 px-3 text-slate-700">
                      {r.accepted_ngo_names.length > 0 ? r.accepted_ngo_names.join(', ') : '—'}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {/* Create Collaboration Request Modal */}
      {createOpen && (
        <div
          role="dialog"
          aria-modal="true"
          aria-label="Create Collaboration Request"
          className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/60 p-4"
        >
          <div className="bg-white rounded-xl border border-slate-200 shadow-xl w-full max-w-lg max-h-[90vh] overflow-y-auto">
            <div className="px-5 py-3.5 border-b border-slate-200 flex items-center justify-between">
              <h2 className="text-sm font-bold text-slate-900">New Collaboration Request</h2>
              <button
                type="button"
                onClick={() => setCreateOpen(false)}
                className="p-1 text-slate-400 hover:text-slate-700"
              >
                <X className="w-4 h-4" />
              </button>
            </div>
            <form onSubmit={handleCreate} className="p-5 space-y-3.5 text-xs">
              {createErr && (
                <div className="p-2.5 rounded bg-rose-50 border border-rose-200 text-rose-800">
                  {createErr}
                </div>
              )}

              <div className="p-3 rounded-lg bg-slate-50 border border-slate-200 text-[11px] text-slate-600 flex items-start gap-2">
                <Lock className="w-4 h-4 text-teal-600 shrink-0 mt-0.5" />
                <span>
                  Publishing to the Need Pool creates a sanitized cross-NGO coordination entry. Your
                  original NGO Need, private exact address, and source field submissions are never
                  exposed publicly.
                </span>
              </div>

              <div>
                <label className="block font-semibold text-slate-700 mb-1">
                  Related Approved NGO Need *
                </label>
                <select
                  required
                  value={sourceNeedId}
                  onChange={(e) => setSourceNeedId(e.target.value)}
                  className="w-full px-3 py-2 rounded-lg border border-slate-300 bg-white"
                >
                  {approvedNeeds.length === 0 && (
                    <option value="">No approved internal Needs available</option>
                  )}
                  {approvedNeeds.map((n) => (
                    <option key={n.id} value={n.id}>
                      {n.title} ({n.city})
                    </option>
                  ))}
                </select>
              </div>
              <div>
                <label className="block font-semibold text-slate-700 mb-1">Request Title *</label>
                <input
                  type="text"
                  required
                  value={title}
                  onChange={(e) => setTitle(e.target.value)}
                  placeholder="e.g. Support Needed: Portable Water Filters & Medical Staff"
                  className="w-full px-3 py-2 rounded-lg border border-slate-300"
                />
              </div>
              <div>
                <label className="block font-semibold text-slate-700 mb-1">
                  Assistance Sought *
                </label>
                <textarea
                  required
                  rows={3}
                  value={assistanceSought}
                  onChange={(e) => setAssistanceSought(e.target.value)}
                  placeholder="Describe the specific resources, skills, or manpower needed from partner NGOs..."
                  className="w-full px-3 py-2 rounded-lg border border-slate-300"
                />
              </div>
              <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
                <div>
                  <label className="block font-semibold text-slate-700 mb-1">Assistance Type</label>
                  <select
                    value={assistanceType}
                    onChange={(e) => setAssistanceType(e.target.value as AssistanceType)}
                    className="w-full px-3 py-2 rounded-lg border border-slate-300 bg-white"
                  >
                    <option value="mixed">Mixed</option>
                    <option value="resource">Resources</option>
                    <option value="skill">Specialized Skills</option>
                    <option value="manpower">Manpower</option>
                  </select>
                </div>
                <div>
                  <label className="block font-semibold text-slate-700 mb-1">Urgency</label>
                  <select
                    value={urgency}
                    onChange={(e) => setUrgency(e.target.value as NeedUrgency)}
                    className="w-full px-3 py-2 rounded-lg border border-slate-300 bg-white"
                  >
                    <option value="critical">Critical</option>
                    <option value="high">High</option>
                    <option value="medium">Medium</option>
                    <option value="low">Low</option>
                  </select>
                </div>
                <div>
                  <label className="block font-semibold text-slate-700 mb-1">Manpower Needed</label>
                  <input
                    type="number"
                    min={0}
                    value={manpowerNeeded}
                    onChange={(e) => setManpowerNeeded(e.target.value)}
                    placeholder="Optional"
                    className="w-full px-3 py-2 rounded-lg border border-slate-300"
                  />
                </div>
              </div>
              <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
                <div>
                  <label className="block font-semibold text-slate-700 mb-1">Resource Item</label>
                  <input
                    type="text"
                    value={resourceName}
                    onChange={(e) => setResourceName(e.target.value)}
                    placeholder="e.g. Water Filters"
                    className="w-full px-3 py-2 rounded-lg border border-slate-300"
                  />
                </div>
                <div>
                  <label className="block font-semibold text-slate-700 mb-1">Quantity</label>
                  <input
                    type="number"
                    min={1}
                    value={resourceQty}
                    onChange={(e) => setResourceQty(e.target.value)}
                    className="w-full px-3 py-2 rounded-lg border border-slate-300"
                  />
                </div>
                <div>
                  <label className="block font-semibold text-slate-700 mb-1">Unit</label>
                  <input
                    type="text"
                    value={resourceUnit}
                    onChange={(e) => setResourceUnit(e.target.value)}
                    placeholder="e.g. units"
                    className="w-full px-3 py-2 rounded-lg border border-slate-300"
                  />
                </div>
              </div>
              <label className="flex items-center gap-2 text-slate-700">
                <input
                  type="checkbox"
                  checked={publishNow}
                  onChange={(e) => setPublishNow(e.target.checked)}
                  className="rounded border-slate-300 text-teal-600"
                />
                <span>Publish immediately to the Need Pool</span>
              </label>

              <div className="pt-2 flex justify-end gap-2">
                <button
                  type="button"
                  onClick={() => setCreateOpen(false)}
                  className="px-3.5 py-2 rounded-lg border border-slate-300 font-semibold text-slate-700"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={creating}
                  data-testid="confirm-create-collab-request-btn"
                  className="px-4 py-2 rounded-lg bg-teal-600 hover:bg-teal-700 text-white font-semibold disabled:opacity-50"
                >
                  {creating ? 'Saving...' : publishNow ? 'Create & Publish' : 'Save Request'}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
}

export default function OfficerCollaborationRequestsPage() {
  return (
    <Suspense
      fallback={
        <div className="py-12 flex justify-center">
          <Loader2 className="w-6 h-6 animate-spin text-teal-600" />
        </div>
      }
    >
      <OfficerCollaborationRequestsContent />
    </Suspense>
  );
}
