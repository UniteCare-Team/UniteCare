"use client";

import React, { useState, useEffect } from "react";
import Link from "next/link";
import { useLanguage } from "../../context/LanguageContext";
import {
  UniteCareApiClient,
  ApplicationSummary,
  PendingApplicantVerificationItem,
  getSafeUserErrorMessage,
} from "@unitecare/api-client";

export default function AdminApplicationsDashboard() {
  const { t } = useLanguage();

  const [applications, setApplications] = useState<ApplicationSummary[]>([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [pageSize] = useState(15);
  const [totalPages, setTotalPages] = useState(1);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  // Controlled staging/non-production applicant account verification queue
  const [adminVerificationEnabled, setAdminVerificationEnabled] = useState(false);
  const [pendingApplicants, setPendingApplicants] = useState<PendingApplicantVerificationItem[]>([]);
  const [verifyingChallengeId, setVerifyingChallengeId] = useState<string | null>(null);
  const [verificationFeedback, setVerificationFeedback] = useState<string | null>(null);
  const [verificationError, setVerificationError] = useState<string | null>(null);

  // Filters
  const [search, setSearch] = useState("");
  const [statusFilter, setStatusFilter] = useState("submitted");
  const [categoryFilter, setCategoryFilter] = useState("");
  const [districtFilter, setDistrictFilter] = useState("");

  useEffect(() => {
    fetchApplications();
  }, [page, statusFilter, categoryFilter, districtFilter]);

  useEffect(() => {
    fetchPendingApplicants();
  }, []);

  const fetchPendingApplicants = async () => {
    setVerificationError(null);
    try {
      const client = new UniteCareApiClient();
      const res = await client.listPendingApplicantVerifications();
      if (res.enabled) {
        setAdminVerificationEnabled(true);
        setPendingApplicants(res.items || []);
      } else {
        setAdminVerificationEnabled(false);
        setPendingApplicants([]);
      }
    } catch (err: any) {
      // Disabled in production or unauthorized -> keep section hidden silently
      setAdminVerificationEnabled(false);
      setPendingApplicants([]);
    }
  };

  const handleVerifyPendingApplicant = async (item: PendingApplicantVerificationItem) => {
    if (verifyingChallengeId) return;
    setVerifyingChallengeId(item.id);
    setVerificationError(null);
    setVerificationFeedback(null);
    try {
      const client = new UniteCareApiClient();
      await client.verifyPendingApplicant(item.id);
      setVerificationFeedback(
        `Verified applicant account for ${item.email}. They may now sign in to submit their NGO application.`
      );
      await fetchPendingApplicants();
    } catch (err: any) {
      setVerificationError(
        getSafeUserErrorMessage(err, "Failed to verify pending applicant account.")
      );
    } finally {
      setVerifyingChallengeId(null);
    }
  };

  const fetchApplications = async () => {
    setLoading(true);
    setError(null);
    try {
      const client = new UniteCareApiClient();
      const res = await client.listApplicationsForReview({
        status: statusFilter || undefined,
        category: categoryFilter || undefined,
        district: districtFilter || undefined,
        search: search.trim() || undefined,
        page,
        pageSize,
      });

      setApplications(res.items);
      setTotal(res.total);
      setTotalPages(res.total_pages);
    } catch (err: any) {
      if (
        (err?.status === 403 || err?.status === 401) &&
        !err?.isUpstreamChallenge &&
        err?.code !== "UPSTREAM_CHALLENGE"
      ) {
        setError("Unauthorized: Platform Admin credentials and active session required.");
      } else {
        setError(getSafeUserErrorMessage(err, t.error_state));
      }
    } finally {
      setLoading(false);
    }
  };

  const handleSearchSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    setPage(1);
    fetchApplications();
  };

  const getStatusBadge = (status: string) => `badge badge-${status.toLowerCase()}`;

  return (
    <div className="container" style={{ padding: "2.5rem 1rem" }}>
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: "2rem" }}>
        <div>
          <h1 style={{ fontSize: "2rem", color: "var(--primary-navy)", fontWeight: 800 }}>
            {t.admin_workspace_title}
          </h1>
          <p style={{ color: "var(--text-muted)", fontSize: "0.95rem" }}>
            Review, verify, and make determinations on non-profit onboarding applications.
          </p>
        </div>
        <div style={{ display: "flex", gap: "0.5rem" }}>
          <button
            onClick={() => {
              fetchApplications();
              fetchPendingApplicants();
            }}
            className="btn btn-secondary"
            title="Refresh application queue"
          >
            ↻ Refresh
          </button>
        </div>
      </div>

      {/* Staging / Non-Production Controlled Applicant Account Verifications */}
      {adminVerificationEnabled && (
        <div
          className="card"
          style={{
            padding: "1.25rem",
            marginBottom: "1.5rem",
            borderLeft: "4px solid var(--primary-teal)",
          }}
        >
          <div
            style={{
              display: "flex",
              justifyContent: "space-between",
              alignItems: "center",
              marginBottom: "0.75rem",
              flexWrap: "wrap",
              gap: "0.5rem",
            }}
          >
            <div>
              <h2
                style={{
                  fontSize: "1.1rem",
                  color: "var(--primary-navy)",
                  fontWeight: 700,
                  marginBottom: "0.15rem",
                }}
              >
                Pending Applicant Account Verifications ({pendingApplicants.length})
              </h2>
              <p style={{ color: "var(--text-muted)", fontSize: "0.85rem", margin: 0 }}>
                Controlled staging verification queue. Verifying an applicant activates only their applicant login; NGO approval still requires full application review.
              </p>
            </div>
          </div>

          {verificationFeedback && (
            <div className="alert alert-success" style={{ marginBottom: "0.75rem" }}>
              ✓ {verificationFeedback}
            </div>
          )}
          {verificationError && (
            <div className="alert alert-error" style={{ marginBottom: "0.75rem" }}>
              ⚠ {verificationError}
            </div>
          )}

          {pendingApplicants.length === 0 ? (
            <p style={{ color: "var(--text-muted)", fontSize: "0.875rem", margin: 0 }}>
              No pending applicant account registrations awaiting verification.
            </p>
          ) : (
            <div style={{ overflowX: "auto" }}>
              <table style={{ width: "100%", borderCollapse: "collapse", textAlign: "left", fontSize: "0.875rem" }}>
                <thead style={{ background: "#F8FAFC", borderBottom: "1px solid var(--border-color)" }}>
                  <tr>
                    <th style={{ padding: "0.65rem 0.85rem", fontWeight: 700, color: "var(--primary-navy)" }}>Applicant</th>
                    <th style={{ padding: "0.65rem 0.85rem", fontWeight: 700, color: "var(--primary-navy)" }}>Phone</th>
                    <th style={{ padding: "0.65rem 0.85rem", fontWeight: 700, color: "var(--primary-navy)" }}>Requested</th>
                    <th style={{ padding: "0.65rem 0.85rem", fontWeight: 700, color: "var(--primary-navy)" }}>Action</th>
                  </tr>
                </thead>
                <tbody>
                  {pendingApplicants.map((item) => (
                    <tr key={item.id} style={{ borderBottom: "1px solid var(--border-color)" }}>
                      <td style={{ padding: "0.65rem 0.85rem" }}>
                        <div style={{ fontWeight: 700, color: "var(--primary-navy)" }}>{item.full_name}</div>
                        <div style={{ fontSize: "0.8rem", color: "var(--text-muted)" }}>{item.email}</div>
                      </td>
                      <td style={{ padding: "0.65rem 0.85rem" }}>{item.phone || "—"}</td>
                      <td style={{ padding: "0.65rem 0.85rem", fontSize: "0.8rem", color: "var(--text-muted)" }}>
                        {new Date(item.created_at).toLocaleString()}
                      </td>
                      <td style={{ padding: "0.65rem 0.85rem" }}>
                        <button
                          type="button"
                          className="btn btn-primary"
                          disabled={verifyingChallengeId === item.id}
                          onClick={() => handleVerifyPendingApplicant(item)}
                          style={{ padding: "0.35rem 0.75rem", fontSize: "0.8rem" }}
                        >
                          {verifyingChallengeId === item.id
                            ? "Verifying..."
                            : "Verify Applicant Account"}
                        </button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      )}

      {/* Search & Filter Bar */}
      <div className="card" style={{ padding: "1.25rem", marginBottom: "1.5rem" }}>
        <form onSubmit={handleSearchSubmit} style={{ display: "grid", gridTemplateColumns: "2fr 1fr 1fr 1fr auto", gap: "1rem", alignItems: "flex-end" }}>
          <div className="form-group" style={{ marginBottom: 0 }}>
            <label className="form-label">Search</label>
            <input
              type="text"
              className="form-input"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Legal name, reg #, email..."
            />
          </div>

          <div className="form-group" style={{ marginBottom: 0 }}>
            <label className="form-label">{t.filter_status}</label>
            <select
              className="form-select"
              value={statusFilter}
              onChange={(e) => {
                setStatusFilter(e.target.value);
                setPage(1);
              }}
            >
              <option value="">All Statuses</option>
              <option value="submitted">Submitted (Pending Review)</option>
              <option value="under_review">Under Review</option>
              <option value="correction_requested">Correction Requested</option>
              <option value="approved">Approved & Verified</option>
              <option value="rejected">Rejected</option>
              <option value="withdrawn">Withdrawn</option>
            </select>
          </div>

          <div className="form-group" style={{ marginBottom: 0 }}>
            <label className="form-label">{t.filter_category}</label>
            <select
              className="form-select"
              value={categoryFilter}
              onChange={(e) => {
                setCategoryFilter(e.target.value);
                setPage(1);
              }}
            >
              <option value="">All Categories</option>
              <option value="society">Society</option>
              <option value="trust">Trust</option>
              <option value="section_8">Section 8 Company</option>
              <option value="cooperative">Cooperative</option>
            </select>
          </div>

          <div className="form-group" style={{ marginBottom: 0 }}>
            <label className="form-label">District (WB)</label>
            <select
              className="form-select"
              value={districtFilter}
              onChange={(e) => {
                setDistrictFilter(e.target.value);
                setPage(1);
              }}
            >
              <option value="">All Districts</option>
              <option value="Kolkata">Kolkata</option>
              <option value="Howrah">Howrah</option>
              <option value="North 24 Parganas">North 24 Parganas</option>
              <option value="South 24 Parganas">South 24 Parganas</option>
              <option value="Hooghly">Hooghly</option>
            </select>
          </div>

          <div>
            <button type="submit" className="btn btn-primary" style={{ width: "100%" }}>
              Search
            </button>
          </div>
        </form>
      </div>

      {loading && <div className="alert alert-info">{t.loading}</div>}
      {error && <div className="alert alert-error">{error}</div>}

      {/* Applications Table */}
      {!loading && !error && applications.length === 0 && (
        <div className="card" style={{ textAlign: "center", padding: "3rem" }}>
          <p style={{ color: "var(--text-muted)", fontSize: "1.1rem" }}>
            {t.empty_state} No applications match the selected criteria.
          </p>
        </div>
      )}

      {!loading && applications.length > 0 && (
        <div className="card" style={{ padding: 0, overflow: "hidden" }}>
          <div style={{ overflowX: "auto" }}>
            <table style={{ width: "100%", borderCollapse: "collapse", textAlign: "left", fontSize: "0.9rem" }}>
              <thead style={{ background: "#F8FAFC", borderBottom: "1px solid var(--border-color)" }}>
                <tr>
                  <th style={{ padding: "0.85rem 1rem", fontWeight: 700, color: "var(--primary-navy)" }}>Organization</th>
                  <th style={{ padding: "0.85rem 1rem", fontWeight: 700, color: "var(--primary-navy)" }}>Category</th>
                  <th style={{ padding: "0.85rem 1rem", fontWeight: 700, color: "var(--primary-navy)" }}>Registration #</th>
                  <th style={{ padding: "0.85rem 1rem", fontWeight: 700, color: "var(--primary-navy)" }}>Location</th>
                  <th style={{ padding: "0.85rem 1rem", fontWeight: 700, color: "var(--primary-navy)" }}>Revision</th>
                  <th style={{ padding: "0.85rem 1rem", fontWeight: 700, color: "var(--primary-navy)" }}>Status</th>
                  <th style={{ padding: "0.85rem 1rem", fontWeight: 700, color: "var(--primary-navy)" }}>Actions</th>
                </tr>
              </thead>
              <tbody>
                {applications.map((app) => (
                  <tr key={app.id} style={{ borderBottom: "1px solid var(--border-color)" }}>
                    <td style={{ padding: "0.85rem 1rem" }}>
                      <div style={{ fontWeight: 700, color: "var(--primary-navy)" }}>{app.legal_name}</div>
                      <div style={{ fontSize: "0.8rem", color: "var(--text-muted)" }}>{app.official_email}</div>
                    </td>
                    <td style={{ padding: "0.85rem 1rem", textTransform: "capitalize" }}>{app.ngo_category}</td>
                    <td style={{ padding: "0.85rem 1rem" }}>
                      <code>{app.registration_number}</code>
                    </td>
                    <td style={{ padding: "0.85rem 1rem" }}>{app.district}, {app.state}</td>
                    <td style={{ padding: "0.85rem 1rem" }}>Rev #{app.current_revision_number}</td>
                    <td style={{ padding: "0.85rem 1rem" }}>
                      <span className={getStatusBadge(app.status)}>
                        {app.status.replace("_", " ")}
                      </span>
                    </td>
                    <td style={{ padding: "0.85rem 1rem" }}>
                      <Link href={`/applications/${app.id}`} className="btn btn-secondary" style={{ padding: "0.35rem 0.75rem", fontSize: "0.8rem" }}>
                        Review Workspace →
                      </Link>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          {/* Pagination Bar */}
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", padding: "1rem", background: "#F8FAFC", borderTop: "1px solid var(--border-color)" }}>
            <span style={{ fontSize: "0.85rem", color: "var(--text-muted)" }}>
              Showing {applications.length} of {total} applications (Page {page} of {totalPages})
            </span>
            <div style={{ display: "flex", gap: "0.5rem" }}>
              <button
                className="btn btn-secondary"
                disabled={page <= 1}
                onClick={() => setPage(page - 1)}
                style={{ padding: "0.35rem 0.75rem", fontSize: "0.8rem" }}
              >
                Previous
              </button>
              <button
                className="btn btn-secondary"
                disabled={page >= totalPages}
                onClick={() => setPage(page + 1)}
                style={{ padding: "0.35rem 0.75rem", fontSize: "0.8rem" }}
              >
                Next
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
