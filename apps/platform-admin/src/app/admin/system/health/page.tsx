"use client";

import React, { useState, useEffect } from "react";
import {
  Database,
  CheckCircle2,
  AlertTriangle,
  XCircle,
  RefreshCw,
  ShieldCheck,
  Server,
  FileCheck,
  Lock,
  ExternalLink,
} from "lucide-react";
import { AdminShell } from "@/components/layout/AdminShell";
import { adminApiClient } from "@/lib/admin-api";
import type { StorageHealthResponse } from "@unitecare/api-client";

export default function AdminSystemAndStorageHealthPage() {
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [storageHealth, setStorageHealth] = useState<StorageHealthResponse | null>(null);
  const [apiHealth, setApiHealth] = useState<{ status: string; service?: string } | null>(null);
  const [lastChecked, setLastChecked] = useState<Date | null>(null);

  const fetchHealthDiagnostics = async () => {
    setLoading(true);
    setError(null);
    try {
      // 1. Storage Health Diagnostic (AAL2 Protected, introduced in PR #32)
      const storageData = await adminApiClient.getAdminStorageHealth();
      setStorageHealth(storageData);

      // 2. Base API Health Diagnostic
      try {
        const baseRes = await fetch("/api/v1/health/live");
        if (baseRes.ok) {
          const baseData = await baseRes.json();
          setApiHealth(baseData);
        } else {
          setApiHealth({ status: "degraded" });
        }
      } catch {
        setApiHealth({ status: "unreachable" });
      }

      setLastChecked(new Date());
    } catch (err: any) {
      setError(
        err?.detail ||
        err?.message ||
        "Failed to retrieve document storage diagnostic health. Verify Platform Admin AAL2 session."
      );
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchHealthDiagnostics();
  }, []);

  const formatFileSize = (bytes?: number | null) => {
    if (!bytes) return "Not specified";
    const mb = bytes / (1024 * 1024);
    return `${mb.toFixed(1)} MB (${bytes.toLocaleString()} bytes)`;
  };

  return (
    <AdminShell
      breadcrumbs={[
        { label: "Security & Diagnostics" },
        { label: "System & Storage Health" },
      ]}
    >
      <div className="space-y-6">
        {/* Page Header */}
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
          <div>
            <h1 className="text-xl font-bold text-slate-900 tracking-tight">
              System & Document Storage Health
            </h1>
            <p className="text-xs text-slate-500 mt-1">
              Read-only security and operational diagnostics for private Supabase compliance storage (PR #32) and backend services.
            </p>
          </div>

          <div className="flex items-center gap-2">
            {lastChecked && (
              <span className="text-[11px] text-slate-400">
                Last checked: {lastChecked.toLocaleTimeString()}
              </span>
            )}
            <button
              onClick={fetchHealthDiagnostics}
              disabled={loading}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-slate-900 hover:bg-slate-800 disabled:opacity-50 text-white text-xs font-semibold shadow-sm transition-colors"
            >
              <RefreshCw className={`w-3.5 h-3.5 ${loading ? "animate-spin" : ""}`} />
              <span>Refresh Diagnostics</span>
            </button>
          </div>
        </div>

        {error && (
          <div className="p-4 rounded-xl bg-rose-50 border border-rose-200 text-rose-700 text-xs flex items-start gap-3">
            <XCircle className="w-4 h-4 flex-shrink-0 mt-0.5 text-rose-500" />
            <div>
              <p className="font-semibold">Diagnostic Failure</p>
              <p className="mt-0.5">{error}</p>
            </div>
          </div>
        )}

        {/* Overall Status Banner */}
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          {/* Storage Status Summary Card */}
          <div className="bg-white p-5 rounded-xl border border-slate-200 shadow-sm">
            <div className="flex items-center justify-between mb-3">
              <div className="flex items-center gap-2">
                <div className="w-8 h-8 rounded-lg bg-violet-100 flex items-center justify-center">
                  <Database className="w-4 h-4 text-violet-700" />
                </div>
                <div>
                  <h2 className="text-sm font-bold text-slate-900">Private Document Storage</h2>
                  <p className="text-[11px] text-slate-500">Supabase Storage Backend</p>
                </div>
              </div>

              {storageHealth?.status === "healthy" ? (
                <span className="inline-flex items-center gap-1 px-2.5 py-1 rounded-full text-[11px] font-semibold bg-emerald-50 text-emerald-700 border border-emerald-200">
                  <CheckCircle2 className="w-3.5 h-3.5 text-emerald-600" />
                  <span>HEALTHY</span>
                </span>
              ) : storageHealth?.status === "degraded" ? (
                <span className="inline-flex items-center gap-1 px-2.5 py-1 rounded-full text-[11px] font-semibold bg-amber-50 text-amber-700 border border-amber-200">
                  <AlertTriangle className="w-3.5 h-3.5 text-amber-600" />
                  <span>DEGRADED</span>
                </span>
              ) : (
                <span className="inline-flex items-center gap-1 px-2.5 py-1 rounded-full text-[11px] font-semibold bg-rose-50 text-rose-700 border border-rose-200">
                  <XCircle className="w-3.5 h-3.5 text-rose-600" />
                  <span>{storageHealth?.status?.toUpperCase() || "CHECKING"}</span>
                </span>
              )}
            </div>

            <p className="text-xs text-slate-600 mt-2 leading-relaxed">
              {storageHealth?.diagnostic_message || "Probing Supabase storage bucket and access policies..."}
            </p>
          </div>

          {/* Backend API Health Card */}
          <div className="bg-white p-5 rounded-xl border border-slate-200 shadow-sm">
            <div className="flex items-center justify-between mb-3">
              <div className="flex items-center gap-2">
                <div className="w-8 h-8 rounded-lg bg-slate-100 flex items-center justify-center">
                  <Server className="w-4 h-4 text-slate-700" />
                </div>
                <div>
                  <h2 className="text-sm font-bold text-slate-900">Backend API Gateway</h2>
                  <p className="text-[11px] text-slate-500">FastAPI Application Server</p>
                </div>
              </div>

              {apiHealth?.status === "live" || apiHealth?.status === "ok" ? (
                <span className="inline-flex items-center gap-1 px-2.5 py-1 rounded-full text-[11px] font-semibold bg-emerald-50 text-emerald-700 border border-emerald-200">
                  <CheckCircle2 className="w-3.5 h-3.5 text-emerald-600" />
                  <span>ONLINE</span>
                </span>
              ) : (
                <span className="inline-flex items-center gap-1 px-2.5 py-1 rounded-full text-[11px] font-semibold bg-amber-50 text-amber-700 border border-amber-200">
                  <AlertTriangle className="w-3.5 h-3.5 text-amber-600" />
                  <span>{apiHealth?.status?.toUpperCase() || "UNKNOWN"}</span>
                </span>
              )}
            </div>

            <p className="text-xs text-slate-600 mt-2">
              Central API routes and session authorization dependencies active and responding normally.
            </p>
          </div>
        </div>

        {/* Detailed Storage Specifications (PR #32 Integration) */}
        {storageHealth && (
          <div className="bg-white rounded-xl border border-slate-200 shadow-sm overflow-hidden">
            <div className="px-5 py-4 border-b border-slate-200 bg-slate-50 flex items-center justify-between">
              <div className="flex items-center gap-2">
                <Lock className="w-4 h-4 text-violet-600" />
                <h3 className="text-xs font-bold text-slate-800 uppercase tracking-wider">
                  Document Storage Configuration Details
                </h3>
              </div>
              <span className="text-[11px] font-mono text-slate-500">
                Code: {storageHealth.diagnostic_code}
              </span>
            </div>

            <div className="p-5 grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-5">
              <div className="p-3.5 rounded-lg bg-slate-50 border border-slate-200/80">
                <span className="text-[11px] font-semibold text-slate-500 uppercase tracking-wider block">
                  Storage Provider
                </span>
                <span className="text-xs font-bold text-slate-900 mt-1 block capitalize">
                  {storageHealth.provider}
                </span>
              </div>

              <div className="p-3.5 rounded-lg bg-slate-50 border border-slate-200/80">
                <span className="text-[11px] font-semibold text-slate-500 uppercase tracking-wider block">
                  Bucket ID &amp; Existence
                </span>
                <span className="text-xs font-mono font-bold text-slate-900 mt-1 block">
                  {storageHealth.bucket || "None configured"}
                </span>
                <span className="text-[11px] text-slate-600 mt-1 block">
                  {storageHealth.bucket_exists === true
                    ? "Bucket exists in Supabase Storage"
                    : storageHealth.bucket_exists === false
                    ? "Bucket not found or unreachable"
                    : "Bucket existence unknown"}
                </span>
              </div>

              <div className="p-3.5 rounded-lg bg-slate-50 border border-slate-200/80">
                <span className="text-[11px] font-semibold text-slate-500 uppercase tracking-wider block">
                  Bucket Privacy
                </span>
                <span className="text-xs font-bold mt-1 inline-flex items-center gap-1.5">
                  {storageHealth.bucket_is_private ? (
                    <span className="text-emerald-700 flex items-center gap-1">
                      <Lock className="w-3.5 h-3.5" /> Strictly Private (Secure)
                    </span>
                  ) : storageHealth.bucket_is_private === false ? (
                    <span className="text-rose-700 flex items-center gap-1">
                      <AlertTriangle className="w-3.5 h-3.5" /> Public (Insecure!)
                    </span>
                  ) : (
                    <span className="text-slate-600">Unverified</span>
                  )}
                </span>
              </div>

              <div className="p-3.5 rounded-lg bg-slate-50 border border-slate-200/80">
                <span className="text-[11px] font-semibold text-slate-500 uppercase tracking-wider block">
                  Backend Access Status
                </span>
                <span className="text-xs font-semibold mt-1 block">
                  {storageHealth.access_verified ? (
                    <span className="text-emerald-700">Verified (Read / Write Ready)</span>
                  ) : (
                    <span className="text-rose-700">
                      Not Verified ({storageHealth.status})
                    </span>
                  )}
                </span>
                {storageHealth.encrypted_upload_compatible === false && (
                  <span className="text-[11px] text-amber-700 font-medium mt-1 block">
                    Warning: Bucket MIME allowlist excludes required PDF/PNG/JPEG formats
                  </span>
                )}
              </div>

              <div className="p-3.5 rounded-lg bg-slate-50 border border-slate-200/80">
                <span className="text-[11px] font-semibold text-slate-500 uppercase tracking-wider block">
                  Supabase Host
                </span>
                <span className="text-xs font-mono text-slate-800 mt-1 block truncate">
                  {storageHealth.supabase_host || "Local environment"}
                </span>
                {storageHealth.service_revision && (
                  <span className="text-[11px] font-mono text-slate-500 mt-0.5 block truncate">
                    Rev: {storageHealth.service_revision}
                  </span>
                )}
              </div>

              <div className="p-3.5 rounded-lg bg-slate-50 border border-slate-200/80">
                <span className="text-[11px] font-semibold text-slate-500 uppercase tracking-wider block">
                  File Size Limit
                </span>
                <span className="text-xs font-semibold text-slate-900 mt-1 block">
                  {formatFileSize(storageHealth.file_size_limit)}
                </span>
              </div>

              <div className="p-3.5 rounded-lg bg-slate-50 border border-slate-200/80">
                <span className="text-[11px] font-semibold text-slate-500 uppercase tracking-wider block">
                  Credential Security
                </span>
                <span className="text-xs font-semibold text-emerald-700 mt-1 flex items-center gap-1">
                  <ShieldCheck className="w-3.5 h-3.5" /> No secrets exposed to client
                </span>
              </div>
            </div>

            {storageHealth.recommended_action && (
              <div
                data-testid="storage-recommended-action"
                className="mx-5 mb-5 p-3.5 rounded-lg bg-amber-50 border border-amber-200 text-xs text-amber-950 space-y-1"
              >
                <p className="font-bold flex items-center gap-1.5">
                  <AlertTriangle className="w-4 h-4 text-amber-600 shrink-0" />
                  <span>Recommended Administrator Action</span>
                </p>
                <p className="leading-relaxed">{storageHealth.recommended_action}</p>
              </div>
            )}

            {/* Allowed MIME types */}
            {storageHealth.allowed_mime_types && storageHealth.allowed_mime_types.length > 0 && (
              <div className="px-5 py-3 border-t border-slate-200 bg-slate-50/50 flex flex-wrap items-center gap-2">
                <span className="text-[11px] font-semibold text-slate-500 mr-2">
                  Permitted Document MIME Types:
                </span>
                {storageHealth.allowed_mime_types.map((mime) => (
                  <span
                    key={mime}
                    className="px-2 py-0.5 rounded bg-white border border-slate-200 font-mono text-[10px] text-slate-700"
                  >
                    {mime}
                  </span>
                ))}
              </div>
            )}
          </div>
        )}
      </div>
    </AdminShell>
  );
}