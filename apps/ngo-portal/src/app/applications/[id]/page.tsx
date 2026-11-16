"use client";

import React, { useState, useEffect } from "react";
import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { AppShell } from "@/components/layout/AppShell";
import { useLanguage } from "../../../context/LanguageContext";
import {
  UniteCareApiClient,
  ApplicationDetail,
} from "@unitecare/api-client";

export default function ApplicationDetailPage() {
  const { t } = useLanguage();
  const params = useParams();
  const router = useRouter();
  const applicationId = params?.id as string;

  const [application, setApplication] = useState<ApplicationDetail | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [resubmitting, setResubmitting] = useState(false);
  const [resubmitNotes, setResubmitNotes] = useState("");
  const [resubmitSuccess, setResubmitSuccess] = useState<string | null>(null);

  // Correction inline edits
  const [addressLine1, setAddressLine1] = useState("");
  const [postalCode, setPostalCode] = useState("");
  const [savingEdits, setSavingEdits] = useState(false);

  useEffect(() => {
    if (applicationId) {
      fetchDetail();
    }
  }, [applicationId]);

  const fetchDetail = async () => {
    setLoading(true);
    setError(null);
    try {
      const client = new UniteCareApiClient();
      const data = await client.getApplication(applicationId);
      setApplication(data);
      setAddressLine1(data.address_line1);
      setPostalCode(data.postal_code);
    } catch (err: any) {
      setError(err?.detail || t.error_state);
    } finally {
      setLoading(false);
    }
  };

  const handleSaveCorrections = async () => {
    if (!applicationId) return;
    setSavingEdits(true);
    try {
      const client = new UniteCareApiClient();
      await client.updateDraftApplication(applicationId, {
        address_line1: addressLine1,
        postal_code: postalCode,
      });
      await fetchDetail();
      setResubmitSuccess("Corrections saved. You may now resubmit your application.");
    } catch (err: any) {
      setError(err?.detail || "Failed to save corrections.");
    } finally {
      setSavingEdits(false);
    }
  };

  const handleResubmit = async () => {
    if (!applicationId) return;
    setResubmitting(true);
    setError(null);
    try {
      const client = new UniteCareApiClient();
      await client.resubmitApplication(applicationId, resubmitNotes);
      setResubmitSuccess("Application successfully resubmitted for verification!");
      await fetchDetail();
    } catch (err: any) {
      setError(err?.detail || "Failed to resubmit application.");
    } finally {
      setResubmitting(false);
    }
  };

  const getStatusBadge = (status: string) => `badge badge-${status.toLowerCase()}`;

  if (loading) {
    return (
      <div className="container" style={{ padding: "4rem 1rem", textAlign: "center" }}>
        <p style={{ color: "var(--text-muted)" }}>{t.loading}</p>
      </div>
    );
  }

  if (error || !application) {
    return (
      <div className="container" style={{ padding: "4rem 1rem" }}>
        <div className="alert alert-error">{error || "Application not found"}</div>
        <Link href="/applications" className="btn btn-secondary">
          ← Back to Applications
        </Link>
      </div>
    );
  }

  const pendingCorrections = application.correction_requests.filter(
    (c) => c.status === "pending"
  );

  return (
    <AppShell breadcrumbs={[{ label: 'Applications', href: '/applications' }, { label: 'Application Details' }]}>
      <div className="container" style={{ padding: "2rem 0", maxWidth: "1000px" }}>
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start", marginBottom: "1.5rem" }}>
        <div>
          <Link href="/applications" style={{ fontSize: "0.85rem", color: "var(--text-muted)" }}>
            ← {t.application_tracking}
          </Link>
          <h1 style={{ fontSize: "2rem", color: "var(--primary-navy)", fontWeight: 800, marginTop: "0.35rem" }}>
            {application.legal_name}
          </h1>
          <p style={{ color: "var(--text-muted)", fontSize: "0.9rem" }}>
            Public name: {application.display_name} • Application ID: {application.id}
          </p>
        </div>

        <div style={{ textAlign: "right" }}>
          <div style={{ marginBottom: "0.35rem" }}>
            <span className={getStatusBadge(application.status)}>
              {application.status.replace("_", " ")}
            </span>
          </div>
          <span className="badge" style={{ background: "#EEF2F6", color: "#334155" }}>
            Revision #{application.current_revision_number}
          </span>
        </div>
      </div>

      {resubmitSuccess && <div className="alert alert-success">{resubmitSuccess}</div>}

      {/* Action Banners */}
      {application.status === "correction_requested" && (
        <div className="alert alert-warning" style={{ marginBottom: "2rem" }}>
          <h3 style={{ fontSize: "1.1rem", fontWeight: 700, marginBottom: "0.5rem" }}>
            {t.corrections_required_notice}
          </h3>
          {pendingCorrections.map((corr) => (
            <div key={corr.id} style={{ marginTop: "0.75rem" }}>
              <p><strong>{t.reviewer_comments}:</strong> {corr.general_comments}</p>
              <div style={{ marginTop: "0.5rem" }}>
                <strong>{t.requested_changes}:</strong>
                <ul style={{ paddingLeft: "1.25rem", marginTop: "0.25rem" }}>
                  {corr.requested_changes.map((item, idx) => (
                    <li key={idx}>
                      <code>{item.field_or_doc}</code>: {item.instructions}
                    </li>
                  ))}
                </ul>
              </div>
            </div>
          ))}

          {/* Inline Edit Form for Correction */}
          <div style={{ marginTop: "1.25rem", background: "#FFFFFF", padding: "1.25rem", borderRadius: "8px", border: "1px solid var(--border-color)" }}>
            <h4 style={{ fontSize: "0.95rem", fontWeight: 700, marginBottom: "0.75rem", color: "var(--primary-navy)" }}>
              Amend Requested Fields
            </h4>
            <div className="form-group">
              <label className="form-label">{t.address_line1}</label>
              <input
                type="text"
                className="form-input"
                value={addressLine1}
                onChange={(e) => setAddressLine1(e.target.value)}
              />
            </div>
            <div className="form-group">
              <label className="form-label">{t.postal_code}</label>
              <input
                type="text"
                className="form-input"
                value={postalCode}
                onChange={(e) => setPostalCode(e.target.value)}
              />
            </div>
            <div className="form-group">
              <label className="form-label">Notes for Reviewer (Optional)</label>
              <textarea
                className="form-textarea"
                rows={2}
                value={resubmitNotes}
                onChange={(e) => setResubmitNotes(e.target.value)}
                placeholder="Explain the amendments made..."
              />
            </div>
            <div style={{ display: "flex", gap: "0.75rem" }}>
              <button
                type="button"
                className="btn btn-secondary"
                onClick={handleSaveCorrections}
                disabled={savingEdits}
              >
                {savingEdits ? t.loading : t.save_draft}
              </button>
              <button
                type="button"
                className="btn btn-primary"
                onClick={handleResubmit}
                disabled={resubmitting}
              >
                {resubmitting ? t.loading : t.resubmit}
              </button>
            </div>
          </div>
        </div>
      )}

      {application.status === "approved" && (
        <div className="alert alert-success" style={{ marginBottom: "2rem" }}>
          <h3 style={{ fontSize: "1.1rem", fontWeight: 700 }}>
            🎉 Organization Verified and Approved!
          </h3>
          <p style={{ marginTop: "0.25rem" }}>
            Your organization has passed all verification reviews and is now fully active on the UniteCare network.
          </p>
        </div>
      )}

      {application.status === "rejected" && (
        <div className="alert alert-error" style={{ marginBottom: "2rem" }}>
          <h3 style={{ fontSize: "1.1rem", fontWeight: 700 }}>Application Rejected</h3>
          <p style={{ marginTop: "0.25rem" }}>
            <strong>Reason:</strong> {application.rejection_reason || "Requirements not satisfied."}
          </p>
          <div style={{ marginTop: "0.75rem" }}>
            <Link href="/register" className="btn btn-secondary">
              Submit a New Application
            </Link>
          </div>
        </div>
      )}

      {/* Two-Panel Info Grid */}
      <div className="two-panel-grid">
        {/* Left Column: Organization & Representative Information */}
        <div>
          <div className="card">
            <h3 className="card-title">Organization Details</h3>
            <div style={{ display: "flex", flexDirection: "column", gap: "0.75rem", fontSize: "0.9rem" }}>
              <div>
                <span style={{ color: "var(--text-muted)" }}>Registration Number: </span>
                <strong>{application.registration_number}</strong>
              </div>
              <div>
                <span style={{ color: "var(--text-muted)" }}>Category: </span>
                <span style={{ textTransform: "capitalize" }}>{application.ngo_category}</span>
              </div>
              <div>
                <span style={{ color: "var(--text-muted)" }}>Official Email: </span>
                <span>{application.official_email}</span>
              </div>
              <div>
                <span style={{ color: "var(--text-muted)" }}>Official Phone: </span>
                <span>{application.official_phone}</span>
              </div>
              <div>
                <span style={{ color: "var(--text-muted)" }}>Registered Office: </span>
                <span>
                  {application.address_line1}, {application.city}, {application.district},{" "}
                  {application.state} - {application.postal_code}
                </span>
              </div>
              {application.mission_statement && (
                <div style={{ marginTop: "0.5rem", borderTop: "1px solid var(--border-color)", paddingTop: "0.5rem" }}>
                  <div style={{ color: "var(--text-muted)", marginBottom: "0.25rem" }}>Mission Statement:</div>
                  <p style={{ fontStyle: "italic" }}>{application.mission_statement}</p>
                </div>
              )}
            </div>
          </div>

          <div className="card">
            <h3 className="card-title">Primary Representative</h3>
            <div style={{ display: "flex", flexDirection: "column", gap: "0.5rem", fontSize: "0.9rem" }}>
              <div>
                <span style={{ color: "var(--text-muted)" }}>Name: </span>
                <strong>{application.primary_representative_name}</strong>
              </div>
              <div>
                <span style={{ color: "var(--text-muted)" }}>Designation: </span>
                <span>{application.primary_representative_designation}</span>
              </div>
              <div>
                <span style={{ color: "var(--text-muted)" }}>Email: </span>
                <span>{application.primary_representative_email}</span>
              </div>
              <div>
                <span style={{ color: "var(--text-muted)" }}>Phone: </span>
                <span>{application.primary_representative_phone}</span>
              </div>
            </div>
          </div>
        </div>

        {/* Right Column: Documents & Review History */}
        <div>
          <div className="card">
            <h3 className="card-title">Submitted Documents ({application.documents.length})</h3>
            {application.documents.length === 0 ? (
              <p style={{ color: "var(--text-muted)", fontSize: "0.9rem" }}>No documents uploaded.</p>
            ) : (
              <div style={{ display: "flex", flexDirection: "column", gap: "0.65rem" }}>
                {application.documents.map((doc) => (
                  <div
                    key={doc.id}
                    style={{
                      padding: "0.75rem",
                      border: "1px solid var(--border-color)",
                      borderRadius: "6px",
                      display: "flex",
                      justifyContent: "space-between",
                      alignItems: "center",
                    }}
                  >
                    <div>
                      <div style={{ fontWeight: 600, fontSize: "0.9rem" }}>{doc.file_name}</div>
                      <div style={{ fontSize: "0.75rem", color: "var(--text-muted)" }}>
                        {doc.document_type.replace(/_/g, " ")} • {(doc.file_size_bytes / 1024).toFixed(1)} KB
                      </div>
                    </div>
                    <div>
                      <a
                        href={new UniteCareApiClient().getDocumentDownloadUrl(application.id, doc.id)}
                        className="btn btn-secondary"
                        style={{ padding: "0.25rem 0.65rem", fontSize: "0.75rem" }}
                        download
                      >
                        {t.download}
                      </a>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>

          <div className="card">
            <h3 className="card-title">Application Revisions ({application.revisions.length})</h3>
            {application.revisions.length === 0 ? (
              <p style={{ color: "var(--text-muted)", fontSize: "0.9rem" }}>Draft state (no revisions frozen yet).</p>
            ) : (
              <div style={{ display: "flex", flexDirection: "column", gap: "0.75rem" }}>
                {application.revisions.map((rev) => (
                  <div key={rev.id} style={{ borderLeft: "3px solid var(--primary-teal)", paddingLeft: "0.75rem" }}>
                    <div style={{ fontWeight: 700, fontSize: "0.9rem" }}>
                      Revision #{rev.revision_number}
                    </div>
                    <div style={{ fontSize: "0.75rem", color: "var(--text-muted)" }}>
                      {new Date(rev.created_at).toLocaleString()}
                    </div>
                    {rev.submission_notes && (
                      <div style={{ fontSize: "0.85rem", marginTop: "0.25rem", fontStyle: "italic" }}>
                        "{rev.submission_notes}"
                      </div>
                    )}
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>
      </div>
    </div>
  </AppShell>
  );
}
