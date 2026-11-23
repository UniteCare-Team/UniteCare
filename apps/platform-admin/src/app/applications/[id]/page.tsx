"use client";

import React, { useState, useEffect } from "react";
import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { AdminShell } from "@/components/layout/AdminShell";
import { useLanguage } from "../../../context/LanguageContext";
import {
  UniteCareApiClient,
  ApplicationDetail,
  CorrectionItem,
  getSafeUserErrorMessage,
} from "@unitecare/api-client";

export default function AdminApplicationReviewWorkspace() {
  const { t } = useLanguage();
  const params = useParams();
  const router = useRouter();
  const applicationId = params?.id as string;

  const [application, setApplication] = useState<ApplicationDetail | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [actionSuccess, setActionSuccess] = useState<string | null>(null);

  // Review checklist state
  const [checklist, setChecklist] = useState({
    legal_identity_verified: false,
    pan_verified: false,
    tax_exemption_verified: false,
    fcra_verified: false,
    address_verified: false,
    representative_authorized: false,
    background_check_clean: false,
  });

  // Action Modals State
  const [showApproveModal, setShowApproveModal] = useState(false);
  const [approveReason, setApproveReason] = useState("");
  const [isApproving, setIsApproving] = useState(false);
  const [isStartingReview, setIsStartingReview] = useState(false);

  const [showRejectModal, setShowRejectModal] = useState(false);
  const [rejectReason, setRejectReason] = useState("");
  const [isRejecting, setIsRejecting] = useState(false);

  const [showCorrectionModal, setShowCorrectionModal] = useState(false);
  const [correctionComments, setCorrectionComments] = useState("");
  const [correctionItems, setCorrectionItems] = useState<CorrectionItem[]>([
    { field_or_doc: "registration_certificate", instructions: "" },
  ]);
  const [isRequestingCorrection, setIsRequestingCorrection] = useState(false);

  useEffect(() => {
    if (applicationId) {
      fetchApplication();
    }
  }, [applicationId]);

  const fetchApplication = async () => {
    setLoading(true);
    setError(null);
    try {
      const client = new UniteCareApiClient();
      const data = await client.getAdminApplicationReviewBundle(applicationId);
      setApplication(data);
    } catch (err: any) {
      if (
        (err?.status === 403 || err?.status === 401) &&
        !err?.isUpstreamChallenge &&
        err?.code !== "UPSTREAM_CHALLENGE"
      ) {
        setError("Unauthorized: Platform Admin credentials and active session required.");
      } else if (err?.status === 404) {
        setError("Application not found.");
      } else {
        setError(getSafeUserErrorMessage(err, t.error_state));
      }
    } finally {
      setLoading(false);
    }
  };

  const handleChecklistToggle = (key: keyof typeof checklist) => {
    setChecklist((prev) => ({ ...prev, [key]: !prev[key] }));
  };

  const handleStartReview = async () => {
    setIsStartingReview(true);
    setError(null);
    try {
      const client = new UniteCareApiClient();
      await client.startApplicationReview(applicationId);
      setActionSuccess("Application marked as Under Review.");
      await fetchApplication();
    } catch (err: any) {
      setError(getSafeUserErrorMessage(err, "Failed to start verification review."));
    } finally {
      setIsStartingReview(false);
    }
  };

  const handleApprove = async () => {
    if (!approveReason.trim()) {
      setError("A decision justification is mandatory for application approval.");
      return;
    }
    setIsApproving(true);
    setError(null);
    try {
      const client = new UniteCareApiClient();
      await client.approveApplication(applicationId, {
        decision_reason: approveReason,
        review_checklist: checklist,
      });
      setShowApproveModal(false);
      setActionSuccess("Application approved successfully! Draft organization activated.");
      await fetchApplication();
    } catch (err: any) {
      setError(getSafeUserErrorMessage(err, "Failed to approve application."));
    } finally {
      setIsApproving(false);
    }
  };

  const handleReject = async () => {
    if (!rejectReason.trim()) {
      setError("A formal rejection reason is mandatory.");
      return;
    }
    setIsRejecting(true);
    setError(null);
    try {
      const client = new UniteCareApiClient();
      await client.rejectApplication(applicationId, {
        rejection_reason: rejectReason,
      });
      setShowRejectModal(false);
      setActionSuccess("Application has been formally rejected.");
      await fetchApplication();
    } catch (err: any) {
      setError(getSafeUserErrorMessage(err, "Failed to reject application."));
    } finally {
      setIsRejecting(false);
    }
  };

  const handleAddCorrectionItem = () => {
    setCorrectionItems((prev) => [...prev, { field_or_doc: "address_line1", instructions: "" }]);
  };

  const handleRemoveCorrectionItem = (index: number) => {
    setCorrectionItems((prev) => prev.filter((_, i) => i !== index));
  };

  const handleCorrectionItemChange = (index: number, field: keyof CorrectionItem, value: string) => {
    setCorrectionItems((prev) => {
      const updated = [...prev];
      updated[index] = { ...updated[index], [field]: value };
      return updated;
    });
  };

  const handleRequestCorrection = async () => {
    if (!correctionComments.trim()) {
      setError("General comments are required when requesting corrections.");
      return;
    }
    const invalidItem = correctionItems.find((it) => !it.instructions.trim());
    if (invalidItem) {
      setError("All itemized correction items must have specific instructions.");
      return;
    }

    setIsRequestingCorrection(true);
    setError(null);
    try {
      const client = new UniteCareApiClient();
      await client.requestApplicationCorrection(applicationId, {
        general_comments: correctionComments,
        requested_changes: correctionItems,
      });
      setShowCorrectionModal(false);
      setActionSuccess("Correction request sent to applicant successfully.");
      await fetchApplication();
    } catch (err: any) {
      setError(getSafeUserErrorMessage(err, "Failed to request corrections."));
    } finally {
      setIsRequestingCorrection(false);
    }
  };

  const getStatusBadge = (status: string) => `badge badge-${status.toLowerCase()}`;

  if (loading) {
    return (
      <AdminShell breadcrumbs={[{ label: "NGO Onboarding", href: "/applications" }, { label: "Application Review" }]}>
        <div style={{ padding: "4rem 1rem", textAlign: "center" }}>
          <p style={{ color: "var(--text-muted)" }}>{t.loading}</p>
        </div>
      </AdminShell>
    );
  }

  if (error && !application) {
    return (
      <AdminShell breadcrumbs={[{ label: "NGO Onboarding", href: "/applications" }, { label: "Application Review" }]}>
        <div style={{ padding: "2rem 1rem" }}>
          <div className="alert alert-error">{error}</div>
          <Link href="/applications" className="btn btn-secondary">
            ← Back to Application Queue
          </Link>
        </div>
      </AdminShell>
    );
  }

  if (!application) return null;

  const canReview = application.status === "submitted" || application.status === "under_review";

  return (
    <AdminShell
      breadcrumbs={[
        { label: "NGO Onboarding", href: "/applications" },
        { label: application.legal_name || "Application Review" },
      ]}
    >
      <div style={{ padding: "1rem 0 5rem 0" }}>
      {/* Top Header / Breadcrumb */}
      <div style={{ marginBottom: "1.5rem" }}>
        <Link href="/applications" style={{ fontSize: "0.875rem", color: "var(--primary-teal)", fontWeight: 600 }}>
          ← Back to Verification Queue
        </Link>
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start", marginTop: "0.75rem", flexWrap: "wrap", gap: "1rem" }}>
          <div>
            <h1 style={{ fontSize: "1.85rem", color: "var(--primary-navy)", fontWeight: 800 }}>
              {application.legal_name}
            </h1>
            <p style={{ color: "var(--text-muted)", fontSize: "0.95rem" }}>
              Display Name: <strong style={{ color: "var(--text-dark)" }}>{application.display_name}</strong> • Reg #: <code>{application.registration_number}</code>
            </p>
          </div>
          <div style={{ display: "flex", gap: "0.75rem", alignItems: "center" }}>
            <span className={getStatusBadge(application.status)} style={{ padding: "0.4rem 0.85rem", fontSize: "0.85rem" }}>
              App: {application.status.toUpperCase()}
            </span>
            <span className="badge" style={{ background: "#E2E8F0", color: "#334155", padding: "0.4rem 0.85rem", fontSize: "0.85rem" }}>
              Verif: {application.verification_status.toUpperCase()}
            </span>
            <span className="badge" style={{ background: "#FEF3C7", color: "#92400E", padding: "0.4rem 0.85rem", fontSize: "0.85rem" }}>
              Rev #{application.current_revision_number}
            </span>
          </div>
        </div>
      </div>

      {actionSuccess && (
        <div className="alert alert-success" style={{ marginBottom: "1.5rem" }}>
          ✓ {actionSuccess}
        </div>
      )}

      {error && (
        <div className="alert alert-error" style={{ marginBottom: "1.5rem" }}>
          ⚠ {error}
        </div>
      )}

      {/* Two-Panel Review Workspace */}
      <div className="two-panel-grid">
        {/* LEFT PANEL: Organization Profile & Operational Profile */}
        <div>
          {/* Card: Legal & Registration Information */}
          <div className="card">
            <h2 className="card-title">1. Legal & Registration Profile</h2>
            <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: "1rem", fontSize: "0.92rem" }}>
              <div>
                <span style={{ color: "var(--text-muted)", display: "block" }}>Legal Entity Name</span>
                <strong>{application.legal_name}</strong>
              </div>
              <div>
                <span style={{ color: "var(--text-muted)", display: "block" }}>NGO Category</span>
                <strong>{application.ngo_category.toUpperCase()}</strong>
              </div>
              <div>
                <span style={{ color: "var(--text-muted)", display: "block" }}>Registration Number</span>
                <code>{application.registration_number}</code>
              </div>
              <div>
                <span style={{ color: "var(--text-muted)", display: "block" }}>Registration Date</span>
                <strong>{application.registration_date ? new Date(application.registration_date).toLocaleDateString() : "Not specified"}</strong>
              </div>
              <div>
                <span style={{ color: "var(--text-muted)", display: "block" }}>Official Email</span>
                <a href={`mailto:${application.official_email}`}>{application.official_email}</a>
              </div>
              <div>
                <span style={{ color: "var(--text-muted)", display: "block" }}>Official Phone</span>
                <strong>{application.official_phone}</strong>
              </div>
              {application.website_url && (
                <div style={{ gridColumn: "span 2" }}>
                  <span style={{ color: "var(--text-muted)", display: "block" }}>Official Website</span>
                  <a href={application.website_url} target="_blank" rel="noopener noreferrer">
                    {application.website_url}
                  </a>
                </div>
              )}
            </div>
          </div>

          {/* Card: Registered Office Address */}
          <div className="card">
            <h2 className="card-title">2. Registered Office Address (West Bengal Region)</h2>
            <p style={{ fontSize: "0.95rem", marginBottom: "0.5rem" }}>
              <strong>{application.address_line1}</strong>
              {application.address_line2 && <span>, {application.address_line2}</span>}
            </p>
            <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: "0.75rem", fontSize: "0.9rem", color: "var(--text-muted)" }}>
              <div>City / Locality: <strong style={{ color: "var(--text-dark)" }}>{application.city}</strong></div>
              <div>District: <strong style={{ color: "var(--text-dark)" }}>{application.district}</strong></div>
              <div>State: <strong style={{ color: "var(--text-dark)" }}>{application.state}</strong></div>
              <div>PIN Code: <strong style={{ color: "var(--text-dark)" }}>{application.postal_code}</strong></div>
              <div>Country: <strong style={{ color: "var(--text-dark)" }}>{application.country}</strong></div>
            </div>
          </div>

          {/* Card: Authorized Representative */}
          <div className="card">
            <h2 className="card-title">3. Primary Authorized Representative</h2>
            <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: "1rem", fontSize: "0.92rem" }}>
              <div>
                <span style={{ color: "var(--text-muted)", display: "block" }}>Full Name</span>
                <strong>{application.primary_representative_name}</strong>
              </div>
              <div>
                <span style={{ color: "var(--text-muted)", display: "block" }}>Designation</span>
                <strong>{application.primary_representative_designation}</strong>
              </div>
              <div>
                <span style={{ color: "var(--text-muted)", display: "block" }}>Contact Email</span>
                <a href={`mailto:${application.primary_representative_email}`}>{application.primary_representative_email}</a>
              </div>
              <div>
                <span style={{ color: "var(--text-muted)", display: "block" }}>Contact Phone</span>
                <strong>{application.primary_representative_phone}</strong>
              </div>
              <div style={{ gridColumn: "span 2", background: "#F8FAFC", padding: "0.6rem 0.85rem", borderRadius: "6px" }}>
                <span style={{ fontSize: "0.8rem", color: "var(--text-muted)" }}>
                  Applicant Account ID: <code>{application.applicant_user_id}</code> (Self-service verified email)
                </span>
              </div>
            </div>
          </div>

          {/* Card: Operations & Mission */}
          <div className="card">
            <h2 className="card-title">4. Operational Mandate & Focus Areas</h2>
            <div style={{ marginBottom: "1rem" }}>
              <span style={{ color: "var(--text-muted)", display: "block", fontSize: "0.85rem", marginBottom: "0.25rem" }}>
                Mission Statement / Overview
              </span>
              <p style={{ fontSize: "0.92rem", fontStyle: "italic", background: "#F8FAFC", padding: "0.75rem", borderRadius: "6px" }}>
                "{application.mission_statement || "No statement provided."}"
              </p>
            </div>
            <div style={{ marginBottom: "1rem" }}>
              <span style={{ color: "var(--text-muted)", display: "block", fontSize: "0.85rem", marginBottom: "0.35rem" }}>
                Assistance Categories
              </span>
              <div style={{ display: "flex", flexWrap: "wrap", gap: "0.4rem" }}>
                {application.assistance_categories.map((cat, idx) => (
                  <span key={idx} style={{ background: "#E0F2FE", color: "#0369A1", padding: "0.2rem 0.6rem", borderRadius: "4px", fontSize: "0.8rem", fontWeight: 600 }}>
                    {cat}
                  </span>
                ))}
              </div>
            </div>
            <div>
              <span style={{ color: "var(--text-muted)", display: "block", fontSize: "0.85rem", marginBottom: "0.35rem" }}>
                Operational Districts / Jurisdictions
              </span>
              <div style={{ display: "flex", flexWrap: "wrap", gap: "0.4rem" }}>
                {application.areas_of_operation.map((area, idx) => (
                  <span key={idx} style={{ background: "#F1F5F9", color: "#334155", padding: "0.2rem 0.6rem", borderRadius: "4px", fontSize: "0.8rem" }}>
                    📍 {area}
                  </span>
                ))}
              </div>
            </div>
          </div>

          {/* Card: Application Revision History */}
          <div className="card">
            <h2 className="card-title">5. Immutable Submission Revision History</h2>
            <div style={{ display: "flex", flexDirection: "column", gap: "0.75rem" }}>
              {application.revisions.length === 0 ? (
                <p style={{ color: "var(--text-muted)", fontSize: "0.875rem" }}>No snapshot revisions recorded yet.</p>
              ) : (
                application.revisions.map((rev) => (
                  <div key={rev.id} style={{ border: "1px solid var(--border-color)", borderRadius: "6px", padding: "0.75rem", fontSize: "0.85rem" }}>
                    <div style={{ display: "flex", justifyContent: "space-between", marginBottom: "0.25rem" }}>
                      <strong style={{ color: "var(--primary-navy)" }}>Revision #{rev.revision_number}</strong>
                      <span style={{ color: "var(--text-muted)" }}>{new Date(rev.created_at).toLocaleString()}</span>
                    </div>
                    <div style={{ color: "var(--text-muted)" }}>Submitted by: <code>{rev.submitted_by_user_id}</code></div>
                    {rev.submission_notes && (
                      <div style={{ marginTop: "0.35rem", fontStyle: "italic", color: "var(--text-dark)" }}>
                        Notes: "{rev.submission_notes}"
                      </div>
                    )}
                  </div>
                ))
              )}
            </div>
          </div>
        </div>

        {/* RIGHT PANEL: Verification, Compliance Documents & Review Controls */}
        <div>
          {/* Card: Duplicate Detection Assessment */}
          <div className="card">
            <h2 className="card-title">Duplicate Detection Signals</h2>
            {application.duplicate_candidates && application.duplicate_candidates.length > 0 ? (
              <div className="alert alert-warning" style={{ marginBottom: "1rem" }}>
                <strong>⚠ Warning: Potential Duplicate Organization Detected</strong>
                <p style={{ fontSize: "0.85rem", marginTop: "0.25rem" }}>
                  The automated multi-signal detection engine identified matching records:
                </p>
                {application.duplicate_candidates.map((cand) => (
                  <div key={cand.id} style={{ marginTop: "0.75rem", background: "#FFFFFF", padding: "0.75rem", borderRadius: "6px", border: "1px solid var(--accent-amber)" }}>
                    <div style={{ display: "flex", justifyContent: "space-between", fontWeight: 700, fontSize: "0.85rem" }}>
                      <span>Confidence Score: {(cand.confidence_score * 100).toFixed(0)}%</span>
                      <span>{cand.is_reviewed ? "Reviewed" : "Requires Review"}</span>
                    </div>
                    <ul style={{ margin: "0.5rem 0 0 1rem", fontSize: "0.8rem" }}>
                      {cand.match_signals.map((sig, sidx) => (
                        <li key={sidx}>
                          <strong>{sig.signal}</strong>: {sig.description} ({sig.target_value} matches {sig.matched_value})
                        </li>
                      ))}
                    </ul>
                  </div>
                ))}
              </div>
            ) : (
              <div className="alert alert-info" style={{ marginBottom: 0, fontSize: "0.875rem" }}>
                ✓ Clean Check: No duplicate NGO registration numbers, legal names, or contact credentials found.
              </div>
            )}
          </div>

          {/* Card: Compliance Documents Verification */}
          <div className="card">
            <h2 className="card-title">Submitted Compliance Documents</h2>
            <div style={{ display: "flex", flexDirection: "column", gap: "0.75rem" }}>
              {application.documents.length === 0 ? (
                <p style={{ color: "var(--text-muted)", fontSize: "0.875rem" }}>No documents uploaded.</p>
              ) : (
                application.documents.map((doc) => {
                  const client = new UniteCareApiClient();
                  const downloadUrl = client.getAdminDocumentDownloadUrl(application.id, doc.id);
                  return (
                    <div key={doc.id} style={{ border: "1px solid var(--border-color)", borderRadius: "6px", padding: "0.85rem", background: "#F8FAFC" }}>
                      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start" }}>
                        <div>
                          <strong style={{ fontSize: "0.95rem", color: "var(--primary-navy)", display: "block" }}>
                            {doc.document_type.replace(/_/g, " ").toUpperCase()}
                          </strong>
                          <span style={{ fontSize: "0.85rem", color: "var(--text-muted)" }}>
                            {doc.file_name} • {(doc.file_size_bytes / 1024).toFixed(1)} KB
                          </span>
                        </div>
                        <a
                          href={downloadUrl}
                          target="_blank"
                          rel="noopener noreferrer"
                          className="btn btn-secondary"
                          style={{ fontSize: "0.8rem", padding: "0.35rem 0.75rem" }}
                        >
                          ⬇ Inspect / Download
                        </a>
                      </div>
                      <div style={{ display: "flex", gap: "0.75rem", marginTop: "0.5rem", fontSize: "0.75rem" }}>
                        <span style={{ color: doc.scan_status === "clean" ? "var(--success-green)" : "var(--accent-amber)" }}>
                          Virus Scan: <strong>{doc.scan_status.toUpperCase()}</strong>
                        </span>
                        <span>•</span>
                        <span style={{ color: "var(--text-muted)" }}>
                          SHA-256: <code>{doc.checksum_sha256.substring(0, 12)}...</code>
                        </span>
                        <span>•</span>
                        <span>
                          Status: <strong>{doc.verification_status.toUpperCase()}</strong>
                        </span>
                      </div>
                    </div>
                  );
                })
              )}
            </div>
          </div>

          {/* Card: Verification Checklist (Interactive for Reviewer) */}
          <div className="card">
            <h2 className="card-title">Platform Admin Verification Checklist</h2>
            <p style={{ fontSize: "0.85rem", color: "var(--text-muted)", marginBottom: "1rem" }}>
              Confirm all compliance items before recording a final approval decision:
            </p>
            <div style={{ display: "flex", flexDirection: "column", gap: "0.6rem" }}>
              <label style={{ display: "flex", alignItems: "center", gap: "0.5rem", fontSize: "0.875rem", cursor: "pointer" }}>
                <input
                  type="checkbox"
                  checked={checklist.legal_identity_verified}
                  onChange={() => handleChecklistToggle("legal_identity_verified")}
                />
                Registration Certificate and Society/Trust Deed verified with authorities
              </label>
              <label style={{ display: "flex", alignItems: "center", gap: "0.5rem", fontSize: "0.875rem", cursor: "pointer" }}>
                <input
                  type="checkbox"
                  checked={checklist.pan_verified}
                  onChange={() => handleChecklistToggle("pan_verified")}
                />
                Permanent Account Number (PAN) matches official Income Tax records
              </label>
              <label style={{ display: "flex", alignItems: "center", gap: "0.5rem", fontSize: "0.875rem", cursor: "pointer" }}>
                <input
                  type="checkbox"
                  checked={checklist.tax_exemption_verified}
                  onChange={() => handleChecklistToggle("tax_exemption_verified")}
                />
                12A & 80G tax exemption certificates active and valid
              </label>
              <label style={{ display: "flex", alignItems: "center", gap: "0.5rem", fontSize: "0.875rem", cursor: "pointer" }}>
                <input
                  type="checkbox"
                  checked={checklist.fcra_verified}
                  onChange={() => handleChecklistToggle("fcra_verified")}
                />
                FCRA registration validated (or confirmed exempt for domestic operations)
              </label>
              <label style={{ display: "flex", alignItems: "center", gap: "0.5rem", fontSize: "0.875rem", cursor: "pointer" }}>
                <input
                  type="checkbox"
                  checked={checklist.address_verified}
                  onChange={() => handleChecklistToggle("address_verified")}
                />
                Physical registered address in West Bengal verified
              </label>
              <label style={{ display: "flex", alignItems: "center", gap: "0.5rem", fontSize: "0.875rem", cursor: "pointer" }}>
                <input
                  type="checkbox"
                  checked={checklist.representative_authorized}
                  onChange={() => handleChecklistToggle("representative_authorized")}
                />
                Primary representative board resolution / letter of authorization verified
              </label>
              <label style={{ display: "flex", alignItems: "center", gap: "0.5rem", fontSize: "0.875rem", cursor: "pointer" }}>
                <input
                  type="checkbox"
                  checked={checklist.background_check_clean}
                  onChange={() => handleChecklistToggle("background_check_clean")}
                />
                Adverse media and statutory sanctions screening clear
              </label>
            </div>
          </div>

          {/* Card: Verification History & Audit Records */}
          <div className="card">
            <h2 className="card-title">Determination History & Audit Log</h2>
            <div style={{ display: "flex", flexDirection: "column", gap: "0.75rem" }}>
              {application.reviews.length === 0 ? (
                <p style={{ color: "var(--text-muted)", fontSize: "0.875rem" }}>No formal reviews recorded yet.</p>
              ) : (
                application.reviews.map((rev) => (
                  <div key={rev.id} style={{ border: "1px solid var(--border-color)", borderRadius: "6px", padding: "0.75rem", fontSize: "0.85rem" }}>
                    <div style={{ display: "flex", justifyContent: "space-between" }}>
                      <strong style={{ color: rev.decision === "approve" ? "var(--success-green)" : "var(--danger-red)" }}>
                        Decision: {rev.decision.toUpperCase()}
                      </strong>
                      <span style={{ color: "var(--text-muted)" }}>{new Date(rev.created_at).toLocaleString()}</span>
                    </div>
                    <p style={{ marginTop: "0.35rem", color: "var(--text-dark)" }}>"{rev.decision_reason}"</p>
                    <span style={{ fontSize: "0.75rem", color: "var(--text-muted)" }}>
                      Reviewer ID: <code>{rev.reviewer_user_id}</code>
                    </span>
                  </div>
                ))
              )}
            </div>
          </div>
        </div>
      </div>

      {/* Sticky Bottom Actions Bar */}
      <div className="review-actions-bar">
        <div>
          <span style={{ fontWeight: 600, color: "var(--primary-navy)", display: "block" }}>
            Platform Admin Verification Authority
          </span>
          <span style={{ fontSize: "0.8rem", color: "var(--text-muted)" }}>
            Independent audit protection: applicants cannot review or approve their own submissions.
          </span>
        </div>

        {canReview ? (
          <div style={{ display: "flex", gap: "0.75rem", flexWrap: "wrap" }}>
            {application.status === "submitted" && (
              <button
                onClick={handleStartReview}
                disabled={isStartingReview}
                className="btn btn-secondary"
              >
                {isStartingReview ? "Updating..." : "▶ Start Review"}
              </button>
            )}
            <button
              onClick={() => setShowRejectModal(true)}
              className="btn btn-danger"
            >
              ✗ Reject Application
            </button>
            <button
              onClick={() => setShowCorrectionModal(true)}
              className="btn btn-warning"
            >
              ⚠ Request Corrections
            </button>
            <button
              onClick={() => setShowApproveModal(true)}
              className="btn btn-primary"
            >
              ✓ Approve Application
            </button>
          </div>
        ) : (
          <div>
            <span className={getStatusBadge(application.status)} style={{ padding: "0.4rem 0.85rem" }}>
              Final Determination: {application.status.toUpperCase()}
            </span>
          </div>
        )}
      </div>

      {/* MODAL: APPROVE APPLICATION */}
      {showApproveModal && (
        <div style={{ position: "fixed", top: 0, left: 0, right: 0, bottom: 0, background: "rgba(0,0,0,0.5)", display: "flex", alignItems: "center", justifyContent: "center", zIndex: 1000 }}>
          <div className="card" style={{ maxWidth: "540px", width: "90%", background: "#FFFFFF", padding: "2rem" }}>
            <h3 style={{ fontSize: "1.35rem", color: "var(--primary-navy)", marginBottom: "1rem" }}>
              Approve NGO Application
            </h3>
            <p style={{ fontSize: "0.875rem", color: "var(--text-muted)", marginBottom: "1rem" }}>
              Approving this application will transition the status to <strong>APPROVED</strong>, update organization verification to <strong>VERIFIED</strong>, and activate the draft organization core record.
            </p>
            <div className="form-group">
              <label className="form-label">
                Decision Reason / Audit Justification <span style={{ color: "var(--danger-red)" }}>*</span>
              </label>
              <textarea
                className="form-textarea"
                rows={3}
                value={approveReason}
                onChange={(e) => setApproveReason(e.target.value)}
                placeholder="e.g. All legal credentials, West Bengal registered office, and compliance documents verified against official registries."
              />
            </div>
            <div style={{ display: "flex", justifyContent: "flex-end", gap: "0.75rem", marginTop: "1.5rem" }}>
              <button
                onClick={() => setShowApproveModal(false)}
                className="btn btn-secondary"
                disabled={isApproving}
              >
                Cancel
              </button>
              <button
                onClick={handleApprove}
                className="btn btn-primary"
                disabled={isApproving || !approveReason.trim()}
              >
                {isApproving ? "Processing..." : "Confirm & Approve"}
              </button>
            </div>
          </div>
        </div>
      )}

      {/* MODAL: REJECT APPLICATION */}
      {showRejectModal && (
        <div style={{ position: "fixed", top: 0, left: 0, right: 0, bottom: 0, background: "rgba(0,0,0,0.5)", display: "flex", alignItems: "center", justifyContent: "center", zIndex: 1000 }}>
          <div className="card" style={{ maxWidth: "540px", width: "90%", background: "#FFFFFF", padding: "2rem" }}>
            <h3 style={{ fontSize: "1.35rem", color: "var(--danger-red)", marginBottom: "1rem" }}>
              Reject NGO Application
            </h3>
            <p style={{ fontSize: "0.875rem", color: "var(--text-muted)", marginBottom: "1rem" }}>
              Formally reject this onboarding application. The reason provided will be delivered to the applicant. The applicant account remains active and may submit a linked re-application.
            </p>
            <div className="form-group">
              <label className="form-label">
                Formal Rejection Reason <span style={{ color: "var(--danger-red)" }}>*</span>
              </label>
              <textarea
                className="form-textarea"
                rows={4}
                value={rejectReason}
                onChange={(e) => setRejectReason(e.target.value)}
                placeholder="Specify the clear statutory or compliance basis for rejection..."
              />
            </div>
            <div style={{ display: "flex", justifyContent: "flex-end", gap: "0.75rem", marginTop: "1.5rem" }}>
              <button
                onClick={() => setShowRejectModal(false)}
                className="btn btn-secondary"
                disabled={isRejecting}
              >
                Cancel
              </button>
              <button
                onClick={handleReject}
                className="btn btn-danger"
                disabled={isRejecting || !rejectReason.trim()}
              >
                {isRejecting ? "Processing..." : "Confirm Rejection"}
              </button>
            </div>
          </div>
        </div>
      )}

      {/* MODAL: REQUEST CORRECTIONS */}
      {showCorrectionModal && (
        <div style={{ position: "fixed", top: 0, left: 0, right: 0, bottom: 0, background: "rgba(0,0,0,0.5)", display: "flex", alignItems: "center", justifyContent: "center", zIndex: 1000, overflowY: "auto", padding: "2rem 0" }}>
          <div className="card" style={{ maxWidth: "620px", width: "90%", background: "#FFFFFF", padding: "2rem", maxHeight: "90vh", overflowY: "auto" }}>
            <h3 style={{ fontSize: "1.35rem", color: "var(--primary-navy)", marginBottom: "0.5rem" }}>
              Request Application Corrections
            </h3>
            <p style={{ fontSize: "0.875rem", color: "var(--text-muted)", marginBottom: "1rem" }}>
              Specify the exact fields and documents requiring revision. The applicant will be notified to update their application and resubmit.
            </p>
            <div className="form-group">
              <label className="form-label">
                General Review Comments <span style={{ color: "var(--danger-red)" }}>*</span>
              </label>
              <textarea
                className="form-textarea"
                rows={2}
                value={correctionComments}
                onChange={(e) => setCorrectionComments(e.target.value)}
                placeholder="Overview of corrections requested before verification can proceed..."
              />
            </div>

            <div style={{ marginBottom: "1rem" }}>
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: "0.5rem" }}>
                <label className="form-label" style={{ marginBottom: 0 }}>Itemized Change Requirements</label>
                <button
                  type="button"
                  onClick={handleAddCorrectionItem}
                  className="btn btn-secondary"
                  style={{ fontSize: "0.8rem", padding: "0.25rem 0.6rem" }}
                >
                  + Add Requirement
                </button>
              </div>

              {correctionItems.map((item, idx) => (
                <div key={idx} style={{ border: "1px solid var(--border-color)", borderRadius: "6px", padding: "0.75rem", marginBottom: "0.75rem", background: "#F8FAFC" }}>
                  <div style={{ display: "flex", gap: "0.5rem", marginBottom: "0.5rem" }}>
                    <select
                      className="form-select"
                      value={item.field_or_doc}
                      onChange={(e) => handleCorrectionItemChange(idx, "field_or_doc", e.target.value)}
                      style={{ fontSize: "0.85rem", width: "60%" }}
                    >
                      <option value="registration_certificate">Doc: Registration Certificate</option>
                      <option value="pan_card">Doc: PAN Card</option>
                      <option value="bylaws_trust_deed">Doc: Trust Deed / Memorandum &amp; Bylaws</option>
                      <option value="address_proof">Doc: Registered Office Address Proof</option>
                      <option value="section_12a_80g">Doc: 12A / 80G Certificate</option>
                      <option value="fcra_certificate">Doc: FCRA Certificate</option>
                      <option value="annual_report">Doc: Annual Report / Audited Financials</option>
                      <option value="address_line1">Field: Address Line 1</option>
                      <option value="postal_code">Field: Postal PIN Code</option>
                      <option value="primary_representative_designation">Field: Representative Designation</option>
                      <option value="other">Other Specification</option>
                    </select>
                    {correctionItems.length > 1 && (
                      <button
                        type="button"
                        onClick={() => handleRemoveCorrectionItem(idx)}
                        className="btn btn-secondary"
                        style={{ fontSize: "0.8rem", color: "var(--danger-red)" }}
                      >
                        Remove
                      </button>
                    )}
                  </div>
                  <input
                    type="text"
                    className="form-input"
                    value={item.instructions}
                    onChange={(e) => handleCorrectionItemChange(idx, "instructions", e.target.value)}
                    placeholder="Specific instruction (e.g. Upload a legible PDF scan; PIN code must match district)"
                    style={{ fontSize: "0.85rem" }}
                  />
                </div>
              ))}
            </div>

            <div style={{ display: "flex", justifyContent: "flex-end", gap: "0.75rem", marginTop: "1.5rem" }}>
              <button
                onClick={() => setShowCorrectionModal(false)}
                className="btn btn-secondary"
                disabled={isRequestingCorrection}
              >
                Cancel
              </button>
              <button
                onClick={handleRequestCorrection}
                className="btn btn-warning"
                disabled={isRequestingCorrection || !correctionComments.trim()}
              >
                {isRequestingCorrection ? "Submitting..." : "Send Correction Request"}
              </button>
            </div>
          </div>
        </div>
      )}
      </div>
    </AdminShell>
  );
}
