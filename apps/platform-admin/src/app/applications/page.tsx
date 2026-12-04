"use client";

import React, { useState, useEffect } from "react";
import Link from "next/link";
import { AdminShell } from "@/components/layout/AdminShell";
import { useLanguage } from "../../context/LanguageContext";
import {
  UniteCareApiClient,
  ApplicationSummary,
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

  // Filters
  const [search, setSearch] = useState("");
  const [statusFilter, setStatusFilter] = useState("submitted");
  const [categoryFilter, setCategoryFilter] = useState("");
  const [districtFilter, setDistrictFilter] = useState("");

  useEffect(() => {
    fetchApplications();
  }, [page, statusFilter, categoryFilter, districtFilter]);

  const fetchApplications = async () => {
    setLoading(true);
    setError(null);
    try {
      const client = new UniteCareApiClient({
        baseUrl: typeof window !== "undefined" ? "" : undefined,
      });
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
    <AdminShell
      breadcrumbs={[
        { label: "NGO Onboarding" },
        { label: "Verification Workspace" },
      ]}
    >
      <div style={{ padding: "1rem 0" }}>
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: "2rem" }}>
        <div>
          <h1 style={{ fontSize: "2rem", color: "var(--primary-navy)", fontWeight: 800 }}>
            {t.admin_workspace_title}
          </h1>
          <p style={{ color: "var(--text-muted)", fontSize: "0.95rem" }}>
            {t.admin_queue_subtitle}
          </p>
        </div>
        <div style={{ display: "flex", gap: "0.5rem" }}>
          <button
            onClick={() => {
              fetchApplications();
            }}
            className="btn btn-secondary"
            title={t.refresh}
          >
            ↻ {t.refresh}
          </button>
        </div>
      </div>

      {/* Search & Filter Bar */}
      <div className="card" style={{ padding: "1.25rem", marginBottom: "1.5rem" }}>
        <form onSubmit={handleSearchSubmit} style={{ display: "grid", gridTemplateColumns: "2fr 1fr 1fr 1fr auto", gap: "1rem", alignItems: "flex-end" }}>
          <div className="form-group" style={{ marginBottom: 0 }}>
            <label className="form-label">{t.search}</label>
            <input
              type="text"
              className="form-input"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder={t.admin_search_placeholder}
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
              <option value="">{t.admin_all_statuses}</option>
              <option value="submitted">{t.status_submitted}</option>
              <option value="under_review">{t.status_under_review}</option>
              <option value="correction_requested">{t.status_correction_requested}</option>
              <option value="approved">{t.status_approved}</option>
              <option value="rejected">{t.status_rejected}</option>
              <option value="withdrawn">{t.status_withdrawn}</option>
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
              <option value="">{t.admin_all_categories}</option>
              <option value="society">Society</option>
              <option value="trust">Trust</option>
              <option value="section_8">Section 8 Company</option>
              <option value="cooperative">Cooperative</option>
            </select>
          </div>

          <div className="form-group" style={{ marginBottom: 0 }}>
            <label className="form-label">{t.admin_district_label}</label>
            <select
              className="form-select"
              value={districtFilter}
              onChange={(e) => {
                setDistrictFilter(e.target.value);
                setPage(1);
              }}
            >
              <option value="">{t.admin_all_districts}</option>
              <option value="Kolkata">Kolkata</option>
              <option value="Howrah">Howrah</option>
              <option value="North 24 Parganas">North 24 Parganas</option>
              <option value="South 24 Parganas">South 24 Parganas</option>
              <option value="Hooghly">Hooghly</option>
            </select>
          </div>

          <div>
            <button type="submit" className="btn btn-primary" style={{ width: "100%" }}>
              {t.search}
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
            {t.empty_state}
          </p>
        </div>
      )}

      {!loading && applications.length > 0 && (
        <div className="card" style={{ padding: 0, overflow: "hidden" }}>
          <div style={{ overflowX: "auto" }}>
            <table style={{ width: "100%", borderCollapse: "collapse", textAlign: "left", fontSize: "0.9rem" }}>
              <thead style={{ background: "#F8FAFC", borderBottom: "1px solid var(--border-color)" }}>
                <tr>
                  <th style={{ padding: "0.85rem 1rem", fontWeight: 700, color: "var(--primary-navy)" }}>{t.admin_col_organization}</th>
                  <th style={{ padding: "0.85rem 1rem", fontWeight: 700, color: "var(--primary-navy)" }}>{t.admin_col_category}</th>
                  <th style={{ padding: "0.85rem 1rem", fontWeight: 700, color: "var(--primary-navy)" }}>{t.admin_col_reg_number}</th>
                  <th style={{ padding: "0.85rem 1rem", fontWeight: 700, color: "var(--primary-navy)" }}>{t.admin_col_location}</th>
                  <th style={{ padding: "0.85rem 1rem", fontWeight: 700, color: "var(--primary-navy)" }}>{t.admin_col_revision}</th>
                  <th style={{ padding: "0.85rem 1rem", fontWeight: 700, color: "var(--primary-navy)" }}>{t.admin_col_status}</th>
                  <th style={{ padding: "0.85rem 1rem", fontWeight: 700, color: "var(--primary-navy)" }}>{t.admin_col_actions}</th>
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
                        {t.admin_review_workspace_btn || "Review Workspace →"}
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
                {t.previous}
              </button>
              <button
                className="btn btn-secondary"
                disabled={page >= totalPages}
                onClick={() => setPage(page + 1)}
                style={{ padding: "0.35rem 0.75rem", fontSize: "0.8rem" }}
              >
                {t.next_page}
              </button>
            </div>
          </div>
        </div>
      )}
      </div>
    </AdminShell>
  );
}
