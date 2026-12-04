"use client";

import React, { useState, useEffect, useCallback, useRef } from "react";
import Link from "next/link";
import { useParams } from "next/navigation";
import { AdminShell } from "@/components/layout/AdminShell";
import { useLanguage } from "../../../context/LanguageContext";
import {
  UniteCareApiClient,
  ApplicationDetail,
  CorrectionItem,
  DocumentResponse,
  getSafeUserErrorMessage,
} from "@unitecare/api-client";
import {
  getDocumentPreviewKind,
  extractFilenameFromDisposition,
  type PreviewKind,
} from "../../../lib/document-preview";

function createAdminClient() {
  return new UniteCareApiClient({
    baseUrl: typeof window !== "undefined" ? "" : undefined,
  });
}

async function extractFetchErrorMessage(response: Response, fallback: string): Promise<string> {
  if (response.status === 401 || response.status === 403) {
    return "Unauthorized: Platform Admin MFA-verified session is required to access private documents.";
  }
  if (response.status === 404) {
    return "The requested compliance document could not be found.";
  }
  try {
    const contentType = response.headers.get("content-type") || "";
    if (contentType.includes("application/json")) {
      const body = await response.json();
      if (typeof body?.detail === "string" && body.detail.trim()) {
        return body.detail.trim();
      }
    }
  } catch {
    // Ignore parse failures and use fallback
  }
  return fallback;
}

const DEFAULT_CORRECTION_ITEMS: CorrectionItem[] = [
  { field_or_doc: "registration_certificate", instructions: "" },
];

export default function AdminApplicationReviewWorkspace() {
  const { t } = useLanguage();
  const params = useParams();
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

  // Document Preview & Download State
  const [previewDoc, setPreviewDoc] = useState<DocumentResponse | null>(null);
  const [previewKind, setPreviewKind] = useState<PreviewKind>("unsupported");
  const [previewBlobUrl, setPreviewBlobUrl] = useState<string | null>(null);
  const [previewLoading, setPreviewLoading] = useState(false);
  const [previewError, setPreviewError] = useState<string | null>(null);
  const [downloadingDocId, setDownloadingDocId] = useState<string | null>(null);
  const previewAbortRef = useRef<AbortController | null>(null);
  const previewBlobUrlRef = useRef<string | null>(null);

  // Action Modals State
  const [showApproveModal, setShowApproveModal] = useState(false);
  const [approveReason, setApproveReason] = useState("");
  const [approveModalError, setApproveModalError] = useState<string | null>(null);
  const [isApproving, setIsApproving] = useState(false);
  const [isStartingReview, setIsStartingReview] = useState(false);

  const [showRejectModal, setShowRejectModal] = useState(false);
  const [rejectReason, setRejectReason] = useState("");
  const [rejectModalError, setRejectModalError] = useState<string | null>(null);
  const [isRejecting, setIsRejecting] = useState(false);

  const [showCorrectionModal, setShowCorrectionModal] = useState(false);
  const [correctionComments, setCorrectionComments] = useState("");
  const [correctionItems, setCorrectionItems] = useState<CorrectionItem[]>(DEFAULT_CORRECTION_ITEMS);
  const [correctionModalError, setCorrectionModalError] = useState<string | null>(null);
  const [isRequestingCorrection, setIsRequestingCorrection] = useState(false);

  const revokePreviewBlobUrl = useCallback(() => {
    if (previewBlobUrlRef.current) {
      URL.revokeObjectURL(previewBlobUrlRef.current);
      previewBlobUrlRef.current = null;
    }
    setPreviewBlobUrl(null);
  }, []);

  const closePreviewModal = useCallback(() => {
    if (previewAbortRef.current) {
      previewAbortRef.current.abort();
      previewAbortRef.current = null;
    }
    revokePreviewBlobUrl();
    setPreviewDoc(null);
    setPreviewError(null);
    setPreviewLoading(false);
  }, [revokePreviewBlobUrl]);

  useEffect(() => {
    return () => {
      if (previewAbortRef.current) {
        previewAbortRef.current.abort();
      }
      if (previewBlobUrlRef.current) {
        URL.revokeObjectURL(previewBlobUrlRef.current);
      }
    };
  }, []);

  useEffect(() => {
    if (!previewDoc) return;
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        closePreviewModal();
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [previewDoc, closePreviewModal]);

  const fetchApplication = useCallback(async () => {
    if (!applicationId) return;
    setLoading(true);
    setError(null);
    try {
      const client = createAdminClient();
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
  }, [applicationId, t.error_state]);

  useEffect(() => {
    if (applicationId) {
      fetchApplication();
    }
  }, [applicationId, fetchApplication]);

  const loadDocumentPreview = useCallback(
    async (doc: DocumentResponse) => {
      if (!application) return;
      if (previewAbortRef.current) {
        previewAbortRef.current.abort();
      }
      revokePreviewBlobUrl();
      setPreviewDoc(doc);
      setPreviewError(null);

      const kind = getDocumentPreviewKind(doc);
      setPreviewKind(kind);
      if (kind === "unsupported") {
        setPreviewLoading(false);
        return;
      }

      const controller = new AbortController();
      previewAbortRef.current = controller;
      setPreviewLoading(true);

      try {
        const client = createAdminClient();
        const previewUrl = client.getAdminDocumentPreviewUrl(application.id, doc.id);
        const response = await fetch(previewUrl, {
          method: "GET",
          credentials: "include",
          signal: controller.signal,
        });

        if (!response.ok) {
          const msg = await extractFetchErrorMessage(response, t.admin_doc_preview_error);
          setPreviewError(msg);
          return;
        }

        const contentType = (response.headers.get("content-type") || "").toLowerCase();
        if (contentType.includes("text/html")) {
          setPreviewError(t.admin_doc_preview_error);
          return;
        }

        const rawBlob = await response.blob();
        const resolvedType =
          contentType && !contentType.includes("octet-stream")
            ? contentType.split(";")[0].trim()
            : doc.mime_type || (kind === "pdf" ? "application/pdf" : "image/png");
        const typedBlob = rawBlob.type === resolvedType ? rawBlob : new Blob([rawBlob], { type: resolvedType });
        const objectUrl = URL.createObjectURL(typedBlob);
        previewBlobUrlRef.current = objectUrl;
        setPreviewBlobUrl(objectUrl);
      } catch (err: any) {
        if (err?.name === "AbortError") {
          return;
        }
        setPreviewError(getSafeUserErrorMessage(err, t.admin_doc_preview_error));
      } finally {
        if (previewAbortRef.current === controller) {
          setPreviewLoading(false);
        }
      }
    },
    [application, revokePreviewBlobUrl, t.admin_doc_preview_error]
  );

  const handleDownloadDocument = async (doc: DocumentResponse) => {
    if (!application) return;
    setDownloadingDocId(doc.id);
    setError(null);
    try {
      const client = createAdminClient();
      const downloadUrl = client.getAdminDocumentDownloadUrl(application.id, doc.id);
      const response = await fetch(downloadUrl, {
        method: "GET",
        credentials: "include",
      });
      if (!response.ok) {
        const msg = await extractFetchErrorMessage(
          response,
          "Failed to download compliance document."
        );
        setError(msg);
        return;
      }
      const contentType = (response.headers.get("content-type") || "").toLowerCase();
      if (contentType.includes("text/html")) {
        setError("Unable to download document right now. Please refresh your session and retry.");
        return;
      }

      const blob = await response.blob();
      const filename = extractFilenameFromDisposition(
        response.headers.get("content-disposition"),
        doc.file_name || "document"
      );
      const blobUrl = URL.createObjectURL(blob);
      const anchor = document.createElement("a");
      anchor.href = blobUrl;
      anchor.download = filename;
      anchor.rel = "noopener noreferrer";
      document.body.appendChild(anchor);
      anchor.click();
      anchor.remove();
      setTimeout(() => URL.revokeObjectURL(blobUrl), 1000);
    } catch (err: any) {
      setError(getSafeUserErrorMessage(err, "Failed to download compliance document."));
    } finally {
      setDownloadingDocId(null);
    }
  };

  const handleChecklistToggle = (key: keyof typeof checklist) => {
    setChecklist((prev) => ({ ...prev, [key]: !prev[key] }));
  };

  const handleStartReview = async () => {
    setIsStartingReview(true);
    setError(null);
    setActionSuccess(null);
    try {
      const client = createAdminClient();
      const updated = await client.startApplicationReview(applicationId);
      setApplication(updated);
      setActionSuccess("Application marked as Under Review.");
    } catch (err: any) {
      setError(getSafeUserErrorMessage(err, "Failed to start verification review."));
    } finally {
      setIsStartingReview(false);
    }
  };

  const handleApprove = async () => {
    const trimmed = approveReason.trim();
    if (trimmed.length < 3) {
      setApproveModalError(t.admin_approve_reason_min_error);
      return;
    }
    setIsApproving(true);
    setApproveModalError(null);
    setError(null);
    setActionSuccess(null);
    try {
      const client = createAdminClient();
      const updated = await client.approveApplication(applicationId, {
        decision_reason: trimmed,
        review_checklist: checklist,
      });
      setApplication(updated);
      setApproveReason("");
      setShowApproveModal(false);
      setActionSuccess("Application approved successfully! Draft organization activated.");
      await fetchApplication();
    } catch (err: any) {
      setApproveModalError(getSafeUserErrorMessage(err, "Failed to approve application."));
    } finally {
      setIsApproving(false);
    }
  };

  const handleReject = async () => {
    const trimmed = rejectReason.trim();
    if (trimmed.length < 5) {
      setRejectModalError(t.admin_reject_reason_min_error);
      return;
    }
    setIsRejecting(true);
    setRejectModalError(null);
    setError(null);
    setActionSuccess(null);
    try {
      const client = createAdminClient();
      const updated = await client.rejectApplication(applicationId, {
        rejection_reason: trimmed,
      });
      setApplication(updated);
      setRejectReason("");
      setShowRejectModal(false);
      setActionSuccess("Application has been formally rejected.");
      await fetchApplication();
    } catch (err: any) {
      setRejectModalError(getSafeUserErrorMessage(err, "Failed to reject application."));
    } finally {
      setIsRejecting(false);
    }
  };

  const handleAddCorrectionItem = () => {
    setCorrectionModalError(null);
    setCorrectionItems((prev) => [...prev, { field_or_doc: "address_line1", instructions: "" }]);
  };

  const handleRemoveCorrectionItem = (index: number) => {
    setCorrectionModalError(null);
    setCorrectionItems((prev) => prev.filter((_, i) => i !== index));
  };

  const handleCorrectionItemChange = (index: number, field: keyof CorrectionItem, value: string) => {
    setCorrectionModalError(null);
    setCorrectionItems((prev) => {
      const updated = [...prev];
      updated[index] = { ...updated[index], [field]: value };
      return updated;
    });
  };

  const openCorrectionModal = () => {
    setCorrectionModalError(null);
    setShowCorrectionModal(true);
  };

  const handleRequestCorrection = async () => {
    const trimmedComments = correctionComments.trim();
    if (trimmedComments.length < 5) {
      setCorrectionModalError(t.admin_correction_comments_min_error);
      return;
    }
    if (correctionItems.length === 0) {
      setCorrectionModalError(t.admin_correction_items_required_error);
      return;
    }
    const invalidItem = correctionItems.find(
      (it) => !it.field_or_doc.trim() || !it.instructions.trim()
    );
    if (invalidItem) {
      setCorrectionModalError(t.admin_correction_items_required_error);
      return;
    }

    setIsRequestingCorrection(true);
    setCorrectionModalError(null);
    setError(null);
    setActionSuccess(null);
    try {
      const client = createAdminClient();
      const sanitizedItems = correctionItems.map((it) => ({
        field_or_doc: it.field_or_doc.trim(),
        instructions: it.instructions.trim(),
      }));
      const updated = await client.requestApplicationCorrection(applicationId, {
        general_comments: trimmedComments,
        requested_changes: sanitizedItems,
      });
      setApplication(updated);
      setCorrectionComments("");
      setCorrectionItems([{ field_or_doc: "registration_certificate", instructions: "" }]);
      setShowCorrectionModal(false);
      setActionSuccess(t.admin_correction_sent_success);
      await fetchApplication();
    } catch (err: any) {
      setCorrectionModalError(getSafeUserErrorMessage(err, "Failed to request corrections."));
    } finally {
      setIsRequestingCorrection(false);
    }
  };

  const getStatusBadge = (status: string) => `badge badge-${status.toLowerCase()}`;

  const formatDocTypeLabel = (docType: string) => {
    const labelMap: Record<string, string> = {
      registration_certificate: t.doc_registration_certificate,
      pan_card: t.doc_pan_card,
      bylaws_trust_deed: t.doc_trust_deed,
      address_proof: t.doc_address_proof,
      section_12a_80g: t.doc_tax_exemption_12a_80g,
      fcra_certificate: t.doc_fcra_certificate,
      annual_report: t.doc_annual_report,
      other: t.doc_other,
    };
    return labelMap[docType] || docType.replace(/_/g, " ").toUpperCase();
  };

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
            {t.admin_back_to_queue}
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
          {t.admin_back_to_queue}
        </Link>
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start", marginTop: "0.75rem", flexWrap: "wrap", gap: "1rem" }}>
          <div>
            <h1 style={{ fontSize: "1.85rem", color: "var(--primary-navy)", fontWeight: 800 }}>
              {application.legal_name}
            </h1>
            <p style={{ color: "var(--text-muted)", fontSize: "0.95rem" }}>
              {t.display_name}: <strong style={{ color: "var(--text-dark)" }}>{application.display_name}</strong> • {t.admin_col_reg_number}: <code>{application.registration_number}</code>
            </p>
          </div>
          <div style={{ display: "flex", gap: "0.75rem", alignItems: "center", flexWrap: "wrap" }}>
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
        <div className="alert alert-success" role="status" style={{ marginBottom: "1.5rem" }}>
          ✓ {actionSuccess}
        </div>
      )}

      {error && (
        <div className="alert alert-error" role="alert" style={{ marginBottom: "1.5rem" }}>
          ⚠ {error}
        </div>
      )}

      {/* Two-Panel Review Workspace */}
      <div className="two-panel-grid">
        {/* LEFT PANEL: Organization Profile & Operational Profile */}
        <div>
          {/* Card: Legal & Registration Information */}
          <div className="card">
            <h2 className="card-title">{t.admin_section_legal}</h2>
            <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: "1rem", fontSize: "0.92rem" }}>
              <div>
                <span style={{ color: "var(--text-muted)", display: "block" }}>{t.legal_name}</span>
                <strong>{application.legal_name}</strong>
              </div>
              <div>
                <span style={{ color: "var(--text-muted)", display: "block" }}>{t.ngo_category}</span>
                <strong>{application.ngo_category.toUpperCase()}</strong>
              </div>
              <div>
                <span style={{ color: "var(--text-muted)", display: "block" }}>{t.registration_number}</span>
                <code>{application.registration_number}</code>
              </div>
              <div>
                <span style={{ color: "var(--text-muted)", display: "block" }}>{t.registration_date}</span>
                <strong>{application.registration_date ? new Date(application.registration_date).toLocaleDateString() : "Not specified"}</strong>
              </div>
              <div>
                <span style={{ color: "var(--text-muted)", display: "block" }}>{t.official_email}</span>
                <a href={`mailto:${application.official_email}`}>{application.official_email}</a>
              </div>
              <div>
                <span style={{ color: "var(--text-muted)", display: "block" }}>{t.official_phone}</span>
                <strong>{application.official_phone}</strong>
              </div>
              {application.website_url && (
                <div style={{ gridColumn: "span 2" }}>
                  <span style={{ color: "var(--text-muted)", display: "block" }}>{t.website_url}</span>
                  <a href={application.website_url} target="_blank" rel="noopener noreferrer">
                    {application.website_url}
                  </a>
                </div>
              )}
            </div>
          </div>

          {/* Card: Registered Office Address */}
          <div className="card">
            <h2 className="card-title">{t.admin_section_address}</h2>
            <p style={{ fontSize: "0.95rem", marginBottom: "0.5rem" }}>
              <strong>{application.address_line1}</strong>
              {application.address_line2 && <span>, {application.address_line2}</span>}
            </p>
            <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: "0.75rem", fontSize: "0.9rem", color: "var(--text-muted)" }}>
              <div>{t.city}: <strong style={{ color: "var(--text-dark)" }}>{application.city}</strong></div>
              <div>{t.district}: <strong style={{ color: "var(--text-dark)" }}>{application.district}</strong></div>
              <div>{t.state}: <strong style={{ color: "var(--text-dark)" }}>{application.state}</strong></div>
              <div>{t.postal_code}: <strong style={{ color: "var(--text-dark)" }}>{application.postal_code}</strong></div>
              <div>{t.country}: <strong style={{ color: "var(--text-dark)" }}>{application.country}</strong></div>
            </div>
          </div>

          {/* Card: Authorized Representative */}
          <div className="card">
            <h2 className="card-title">{t.admin_section_rep}</h2>
            <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: "1rem", fontSize: "0.92rem" }}>
              <div>
                <span style={{ color: "var(--text-muted)", display: "block" }}>{t.representative_name}</span>
                <strong>{application.primary_representative_name}</strong>
              </div>
              <div>
                <span style={{ color: "var(--text-muted)", display: "block" }}>{t.representative_designation}</span>
                <strong>{application.primary_representative_designation}</strong>
              </div>
              <div>
                <span style={{ color: "var(--text-muted)", display: "block" }}>{t.representative_email}</span>
                <a href={`mailto:${application.primary_representative_email}`}>{application.primary_representative_email}</a>
              </div>
              <div>
                <span style={{ color: "var(--text-muted)", display: "block" }}>{t.representative_phone}</span>
                <strong>{application.primary_representative_phone}</strong>
              </div>
              <div style={{ gridColumn: "span 2", background: "#F8FAFC", padding: "0.6rem 0.85rem", borderRadius: "6px" }}>
                <span style={{ fontSize: "0.8rem", color: "var(--text-muted)" }}>
                  Applicant Account ID: <code>{application.applicant_user_id}</code>
                </span>
              </div>
            </div>
          </div>

          {/* Card: Operations & Mission */}
          <div className="card">
            <h2 className="card-title">{t.admin_section_operations}</h2>
            <div style={{ marginBottom: "1rem" }}>
              <span style={{ color: "var(--text-muted)", display: "block", fontSize: "0.85rem", marginBottom: "0.25rem" }}>
                {t.mission_statement}
              </span>
              <p style={{ fontSize: "0.92rem", fontStyle: "italic", background: "#F8FAFC", padding: "0.75rem", borderRadius: "6px" }}>
                &ldquo;{application.mission_statement || "No statement provided."}&rdquo;
              </p>
            </div>
            <div style={{ marginBottom: "1rem" }}>
              <span style={{ color: "var(--text-muted)", display: "block", fontSize: "0.85rem", marginBottom: "0.35rem" }}>
                {t.assistance_categories}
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
                {t.areas_of_operation}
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
            <h2 className="card-title">{t.admin_section_revisions}</h2>
            <div style={{ display: "flex", flexDirection: "column", gap: "0.75rem" }}>
              {application.revisions.length === 0 ? (
                <p style={{ color: "var(--text-muted)", fontSize: "0.875rem" }}>{t.app_detail_no_revisions}</p>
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
                        Notes: &ldquo;{rev.submission_notes}&rdquo;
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
            <h2 className="card-title">{t.admin_section_duplicates}</h2>
            {application.duplicate_candidates && application.duplicate_candidates.length > 0 ? (
              <div className="alert alert-warning" style={{ marginBottom: "1rem" }}>
                <strong>⚠ {t.duplicate_warning}</strong>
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

          {/* Card: Compliance Documents Verification (Separate Inspect & Download) */}
          <div className="card" data-testid="admin-documents-card">
            <h2 className="card-title">{t.admin_section_documents}</h2>
            <div style={{ display: "flex", flexDirection: "column", gap: "0.75rem" }}>
              {application.documents.length === 0 ? (
                <p style={{ color: "var(--text-muted)", fontSize: "0.875rem" }}>{t.app_detail_no_docs}</p>
              ) : (
                application.documents.map((doc) => {
                  const isDownloading = downloadingDocId === doc.id;
                  return (
                    <div
                      key={doc.id}
                      data-testid={`admin-doc-row-${doc.id}`}
                      style={{ border: "1px solid var(--border-color)", borderRadius: "6px", padding: "0.85rem", background: "#F8FAFC" }}
                    >
                      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start", gap: "0.75rem", flexWrap: "wrap" }}>
                        <div style={{ minWidth: 0, flex: 1 }}>
                          <strong style={{ fontSize: "0.95rem", color: "var(--primary-navy)", display: "block" }}>
                            {formatDocTypeLabel(doc.document_type)}
                          </strong>
                          <span style={{ fontSize: "0.85rem", color: "var(--text-muted)", wordBreak: "break-word" }}>
                            {doc.file_name} • {(doc.file_size_bytes / 1024).toFixed(1)} KB • {doc.mime_type}
                          </span>
                        </div>
                        <div style={{ display: "flex", gap: "0.5rem", flexShrink: 0 }}>
                          <button
                            type="button"
                            data-testid={`inspect-doc-${doc.id}`}
                            onClick={() => loadDocumentPreview(doc)}
                            className="btn btn-primary"
                            style={{ fontSize: "0.8rem", padding: "0.35rem 0.75rem" }}
                          >
                            👁 {t.admin_doc_inspect_btn}
                          </button>
                          <button
                            type="button"
                            data-testid={`download-doc-${doc.id}`}
                            onClick={() => handleDownloadDocument(doc)}
                            disabled={isDownloading}
                            className="btn btn-secondary"
                            style={{ fontSize: "0.8rem", padding: "0.35rem 0.75rem" }}
                          >
                            ⬇ {isDownloading ? t.admin_doc_downloading : t.admin_doc_download_btn}
                          </button>
                        </div>
                      </div>
                      <div style={{ display: "flex", gap: "0.75rem", marginTop: "0.5rem", fontSize: "0.75rem", flexWrap: "wrap" }}>
                        <span style={{ color: doc.scan_status === "clean" ? "var(--success-green)" : "var(--accent-amber)" }}>
                          {t.admin_doc_virus_scan}: <strong>{doc.scan_status.toUpperCase()}</strong>
                        </span>
                        <span>•</span>
                        <span style={{ color: "var(--text-muted)" }}>
                          SHA-256: <code>{doc.checksum_sha256.substring(0, 12)}...</code>
                        </span>
                        <span>•</span>
                        <span>
                          {t.status}: <strong>{doc.verification_status.toUpperCase()}</strong>
                        </span>
                      </div>
                    </div>
                  );
                })
              )}
            </div>
          </div>

          {/* Card: Verification Checklist */}
          <div className="card">
            <h2 className="card-title">{t.admin_section_checklist}</h2>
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
                12A &amp; 80G tax exemption certificates active and valid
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
                Physical registered address verified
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

          {/* Card: Correction Requests History */}
          <div className="card" data-testid="correction-requests-history">
            <h2 className="card-title">{t.admin_section_corrections_history}</h2>
            <div style={{ display: "flex", flexDirection: "column", gap: "0.75rem" }}>
              {!application.correction_requests || application.correction_requests.length === 0 ? (
                <p style={{ color: "var(--text-muted)", fontSize: "0.875rem" }}>{t.admin_correction_history_empty}</p>
              ) : (
                application.correction_requests.map((corr) => (
                  <div
                    key={corr.id}
                    style={{
                      border: "1px solid var(--border-color)",
                      borderLeft: corr.status === "pending" ? "4px solid var(--accent-amber)" : "4px solid var(--success-green)",
                      borderRadius: "6px",
                      padding: "0.75rem",
                      fontSize: "0.85rem",
                      background: "#F8FAFC",
                    }}
                  >
                    <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: "0.35rem" }}>
                      <span
                        className="badge"
                        style={{
                          background: corr.status === "pending" ? "#FEF3C7" : "#DCFCE7",
                          color: corr.status === "pending" ? "#92400E" : "#166534",
                          fontSize: "0.75rem",
                        }}
                      >
                        {corr.status.toUpperCase()}
                      </span>
                      <span style={{ color: "var(--text-muted)", fontSize: "0.78rem" }}>
                        {new Date(corr.created_at).toLocaleString()}
                      </span>
                    </div>
                    <p style={{ color: "var(--text-dark)", fontWeight: 600, marginBottom: "0.5rem" }}>
                      &ldquo;{corr.general_comments}&rdquo;
                    </p>
                    <ul style={{ margin: "0 0 0 1.1rem", color: "var(--text-dark)", display: "flex", flexDirection: "column", gap: "0.25rem" }}>
                      {corr.requested_changes.map((item, idx) => (
                        <li key={idx}>
                          <strong>{item.field_or_doc}</strong>: {item.instructions}
                        </li>
                      ))}
                    </ul>
                  </div>
                ))
              )}
            </div>
          </div>

          {/* Card: Verification History & Audit Records */}
          <div className="card">
            <h2 className="card-title">{t.admin_section_reviews_history}</h2>
            <div style={{ display: "flex", flexDirection: "column", gap: "0.75rem" }}>
              {application.reviews.length === 0 ? (
                <p style={{ color: "var(--text-muted)", fontSize: "0.875rem" }}>{t.app_detail_no_reviews}</p>
              ) : (
                application.reviews.map((rev) => (
                  <div key={rev.id} style={{ border: "1px solid var(--border-color)", borderRadius: "6px", padding: "0.75rem", fontSize: "0.85rem" }}>
                    <div style={{ display: "flex", justifyContent: "space-between" }}>
                      <strong
                        style={{
                          color:
                            rev.decision === "approve"
                              ? "var(--success-green)"
                              : rev.decision === "request_correction"
                                ? "var(--accent-amber)"
                                : "var(--danger-red)",
                        }}
                      >
                        Decision: {rev.decision.toUpperCase()}
                      </strong>
                      <span style={{ color: "var(--text-muted)" }}>{new Date(rev.created_at).toLocaleString()}</span>
                    </div>
                    <p style={{ marginTop: "0.35rem", color: "var(--text-dark)" }}>&ldquo;{rev.decision_reason}&rdquo;</p>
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
            {t.admin_authority_title}
          </span>
          <span style={{ fontSize: "0.8rem", color: "var(--text-muted)" }}>
            {t.admin_authority_desc}
          </span>
        </div>

        {canReview ? (
          <div style={{ display: "flex", gap: "0.75rem", flexWrap: "wrap" }}>
            {application.status === "submitted" && (
              <button
                type="button"
                onClick={handleStartReview}
                disabled={isStartingReview}
                className="btn btn-secondary"
              >
                {isStartingReview ? t.admin_starting_review : t.admin_start_review_btn}
              </button>
            )}
            <button
              type="button"
              onClick={() => {
                setRejectModalError(null);
                setShowRejectModal(true);
              }}
              className="btn btn-danger"
            >
              ✗ {t.reject_application}
            </button>
            <button
              type="button"
              onClick={openCorrectionModal}
              className="btn btn-warning"
            >
              ⚠ {t.request_correction}
            </button>
            <button
              type="button"
              onClick={() => {
                setApproveModalError(null);
                setShowApproveModal(true);
              }}
              className="btn btn-primary"
            >
              ✓ {t.approve_application}
            </button>
          </div>
        ) : (
          <div>
            <span className={getStatusBadge(application.status)} style={{ padding: "0.4rem 0.85rem" }}>
              {t.admin_final_determination}: {application.status.toUpperCase()}
            </span>
          </div>
        )}
      </div>

      {/* MODAL: DOCUMENT PREVIEW / INSPECT */}
      {previewDoc && (
        <div
          role="dialog"
          aria-modal="true"
          aria-labelledby="document-preview-modal-title"
          data-testid="document-preview-modal"
          style={{
            position: "fixed",
            inset: 0,
            background: "rgba(15, 23, 42, 0.7)",
            display: "flex",
            alignItems: "center",
            justifyContent: "center",
            zIndex: 1100,
            padding: "1rem",
          }}
        >
          <div
            className="card"
            style={{
              maxWidth: "960px",
              width: "100%",
              maxHeight: "92vh",
              background: "#FFFFFF",
              padding: "1.25rem 1.5rem",
              display: "flex",
              flexDirection: "column",
              gap: "1rem",
              marginBottom: 0,
            }}
          >
            {/* Preview Header */}
            <div
              style={{
                display: "flex",
                justifyContent: "space-between",
                alignItems: "flex-start",
                gap: "1rem",
                borderBottom: "1px solid var(--border-color)",
                paddingBottom: "0.85rem",
                flexWrap: "wrap",
              }}
            >
              <div style={{ minWidth: 0, flex: 1 }}>
                <span style={{ fontSize: "0.75rem", fontWeight: 700, textTransform: "uppercase", color: "var(--primary-teal)", display: "block" }}>
                  {t.admin_doc_preview_title} • {formatDocTypeLabel(previewDoc.document_type)}
                </span>
                <h3
                  id="document-preview-modal-title"
                  style={{ fontSize: "1.15rem", color: "var(--primary-navy)", fontWeight: 700, marginTop: "0.15rem", wordBreak: "break-word" }}
                >
                  {previewDoc.file_name}
                </h3>
                <span style={{ fontSize: "0.8rem", color: "var(--text-muted)" }}>
                  {(previewDoc.file_size_bytes / 1024).toFixed(1)} KB • {previewDoc.mime_type} • {t.admin_doc_virus_scan}: {previewDoc.scan_status.toUpperCase()}
                </span>
              </div>
              <div style={{ display: "flex", gap: "0.5rem", flexShrink: 0 }}>
                <button
                  type="button"
                  data-testid="preview-modal-download-btn"
                  onClick={() => handleDownloadDocument(previewDoc)}
                  disabled={downloadingDocId === previewDoc.id}
                  className="btn btn-secondary"
                  style={{ fontSize: "0.8rem", padding: "0.4rem 0.8rem" }}
                >
                  ⬇ {downloadingDocId === previewDoc.id ? t.admin_doc_downloading : t.admin_doc_download_original}
                </button>
                <button
                  type="button"
                  data-testid="preview-modal-close-btn"
                  onClick={closePreviewModal}
                  className="btn btn-primary"
                  style={{ fontSize: "0.8rem", padding: "0.4rem 0.85rem" }}
                >
                  ✕ {t.close}
                </button>
              </div>
            </div>

            {/* Preview Content Body */}
            <div
              style={{
                flex: 1,
                minHeight: "340px",
                maxHeight: "74vh",
                overflow: "auto",
                background: "#F8FAFC",
                borderRadius: "8px",
                border: "1px solid var(--border-color)",
                display: "flex",
                alignItems: "center",
                justifyContent: "center",
                padding: previewKind === "pdf" && previewBlobUrl ? "0" : "1.5rem",
              }}
            >
              {previewLoading ? (
                <div data-testid="preview-loading-state" style={{ textAlign: "center", color: "var(--text-muted)" }}>
                  <p style={{ fontWeight: 600 }}>{t.admin_doc_preview_loading}</p>
                </div>
              ) : previewError ? (
                <div data-testid="preview-error-state" style={{ textAlign: "center", maxWidth: "460px" }}>
                  <div className="alert alert-error" role="alert" style={{ marginBottom: "1rem" }}>
                    ⚠ {previewError}
                  </div>
                  <div style={{ display: "flex", justifyContent: "center", gap: "0.75rem", flexWrap: "wrap" }}>
                    <button
                      type="button"
                      onClick={() => loadDocumentPreview(previewDoc)}
                      className="btn btn-secondary"
                    >
                      ↻ {t.retry}
                    </button>
                    <button
                      type="button"
                      onClick={() => handleDownloadDocument(previewDoc)}
                      className="btn btn-primary"
                    >
                      ⬇ {t.admin_doc_download_original}
                    </button>
                  </div>
                </div>
              ) : previewKind === "unsupported" ? (
                <div data-testid="preview-unsupported-state" style={{ textAlign: "center", maxWidth: "460px" }}>
                  <p style={{ fontSize: "1.05rem", fontWeight: 700, color: "var(--primary-navy)", marginBottom: "0.5rem" }}>
                    {t.admin_doc_preview_unsupported_title}
                  </p>
                  <p style={{ fontSize: "0.875rem", color: "var(--text-muted)", marginBottom: "1.25rem" }}>
                    {t.admin_doc_preview_unsupported_desc}
                  </p>
                  <button
                    type="button"
                    onClick={() => handleDownloadDocument(previewDoc)}
                    className="btn btn-primary"
                  >
                    ⬇ {t.admin_doc_download_original}
                  </button>
                </div>
              ) : previewKind === "pdf" && previewBlobUrl ? (
                <iframe
                  data-testid="preview-pdf-frame"
                  src={previewBlobUrl}
                  title={`${t.admin_doc_preview_title}: ${previewDoc.file_name}`}
                  style={{ width: "100%", height: "72vh", border: "none", background: "#FFFFFF" }}
                />
              ) : previewKind === "image" && previewBlobUrl ? (
                <img
                  data-testid="preview-image-element"
                  src={previewBlobUrl}
                  alt={previewDoc.file_name}
                  style={{ maxWidth: "100%", maxHeight: "70vh", objectFit: "contain", borderRadius: "6px" }}
                />
              ) : null}
            </div>
          </div>
        </div>
      )}

      {/* MODAL: APPROVE APPLICATION */}
      {showApproveModal && (
        <div role="dialog" aria-modal="true" style={{ position: "fixed", inset: 0, background: "rgba(0,0,0,0.5)", display: "flex", alignItems: "center", justifyContent: "center", zIndex: 1000 }}>
          <div className="card" style={{ maxWidth: "540px", width: "90%", background: "#FFFFFF", padding: "2rem" }}>
            <h3 style={{ fontSize: "1.35rem", color: "var(--primary-navy)", marginBottom: "1rem" }}>
              {t.admin_approve_modal_title}
            </h3>
            <p style={{ fontSize: "0.875rem", color: "var(--text-muted)", marginBottom: "1rem" }}>
              {t.admin_approve_modal_desc}
            </p>
            {approveModalError && (
              <div className="alert alert-error" role="alert" style={{ marginBottom: "1rem", fontSize: "0.85rem" }}>
                ⚠ {approveModalError}
              </div>
            )}
            <div className="form-group">
              <label className="form-label">
                {t.decision_reason} <span style={{ color: "var(--danger-red)" }}>*</span>
              </label>
              <textarea
                className="form-textarea"
                rows={3}
                value={approveReason}
                onChange={(e) => {
                  setApproveModalError(null);
                  setApproveReason(e.target.value);
                }}
                placeholder="e.g. All legal credentials, registered office, and compliance documents verified against official registries."
              />
            </div>
            <div style={{ display: "flex", justifyContent: "flex-end", gap: "0.75rem", marginTop: "1.5rem" }}>
              <button
                type="button"
                onClick={() => {
                  setApproveModalError(null);
                  setShowApproveModal(false);
                }}
                className="btn btn-secondary"
                disabled={isApproving}
              >
                {t.cancel}
              </button>
              <button
                type="button"
                onClick={handleApprove}
                className="btn btn-primary"
                disabled={isApproving}
              >
                {isApproving ? t.saving : t.admin_approve_confirm}
              </button>
            </div>
          </div>
        </div>
      )}

      {/* MODAL: REJECT APPLICATION */}
      {showRejectModal && (
        <div role="dialog" aria-modal="true" style={{ position: "fixed", inset: 0, background: "rgba(0,0,0,0.5)", display: "flex", alignItems: "center", justifyContent: "center", zIndex: 1000 }}>
          <div className="card" style={{ maxWidth: "540px", width: "90%", background: "#FFFFFF", padding: "2rem" }}>
            <h3 style={{ fontSize: "1.35rem", color: "var(--danger-red)", marginBottom: "1rem" }}>
              {t.admin_reject_modal_title}
            </h3>
            <p style={{ fontSize: "0.875rem", color: "var(--text-muted)", marginBottom: "1rem" }}>
              {t.admin_reject_modal_desc}
            </p>
            {rejectModalError && (
              <div className="alert alert-error" role="alert" style={{ marginBottom: "1rem", fontSize: "0.85rem" }}>
                ⚠ {rejectModalError}
              </div>
            )}
            <div className="form-group">
              <label className="form-label">
                {t.rejection_reason} <span style={{ color: "var(--danger-red)" }}>*</span>
              </label>
              <textarea
                className="form-textarea"
                rows={4}
                value={rejectReason}
                onChange={(e) => {
                  setRejectModalError(null);
                  setRejectReason(e.target.value);
                }}
                placeholder="Specify the clear statutory or compliance basis for rejection..."
              />
            </div>
            <div style={{ display: "flex", justifyContent: "flex-end", gap: "0.75rem", marginTop: "1.5rem" }}>
              <button
                type="button"
                onClick={() => {
                  setRejectModalError(null);
                  setShowRejectModal(false);
                }}
                className="btn btn-secondary"
                disabled={isRejecting}
              >
                {t.cancel}
              </button>
              <button
                type="button"
                onClick={handleReject}
                className="btn btn-danger"
                disabled={isRejecting}
              >
                {isRejecting ? t.saving : t.admin_reject_confirm}
              </button>
            </div>
          </div>
        </div>
      )}

      {/* MODAL: REQUEST CORRECTIONS */}
      {showCorrectionModal && (
        <div
          role="dialog"
          aria-modal="true"
          data-testid="correction-request-modal"
          style={{ position: "fixed", inset: 0, background: "rgba(0,0,0,0.5)", display: "flex", alignItems: "center", justifyContent: "center", zIndex: 1000, overflowY: "auto", padding: "2rem 0" }}
        >
          <div className="card" style={{ maxWidth: "640px", width: "92%", background: "#FFFFFF", padding: "2rem", maxHeight: "90vh", overflowY: "auto" }}>
            <h3 style={{ fontSize: "1.35rem", color: "var(--primary-navy)", marginBottom: "0.5rem" }}>
              {t.admin_correction_modal_title}
            </h3>
            <p style={{ fontSize: "0.875rem", color: "var(--text-muted)", marginBottom: "1rem" }}>
              {t.admin_correction_modal_desc}
            </p>

            {correctionModalError && (
              <div
                className="alert alert-error"
                role="alert"
                data-testid="correction-modal-error"
                style={{ marginBottom: "1rem", fontSize: "0.85rem" }}
              >
                ⚠ {correctionModalError}
              </div>
            )}

            <div className="form-group">
              <label className="form-label" htmlFor="correction-general-comments">
                {t.admin_correction_comments_label} <span style={{ color: "var(--danger-red)" }}>*</span>
              </label>
              <textarea
                id="correction-general-comments"
                className="form-textarea"
                rows={3}
                value={correctionComments}
                onChange={(e) => {
                  setCorrectionModalError(null);
                  setCorrectionComments(e.target.value);
                }}
                placeholder={t.admin_correction_comments_placeholder}
              />
            </div>

            <div style={{ marginBottom: "1rem" }}>
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: "0.5rem" }}>
                <label className="form-label" style={{ marginBottom: 0 }}>
                  {t.admin_correction_items_label} <span style={{ color: "var(--danger-red)" }}>*</span>
                </label>
                <button
                  type="button"
                  onClick={handleAddCorrectionItem}
                  className="btn btn-secondary"
                  style={{ fontSize: "0.8rem", padding: "0.25rem 0.6rem" }}
                >
                  {t.admin_correction_add_item}
                </button>
              </div>

              {correctionItems.map((item, idx) => (
                <div key={idx} style={{ border: "1px solid var(--border-color)", borderRadius: "6px", padding: "0.75rem", marginBottom: "0.75rem", background: "#F8FAFC" }}>
                  <div style={{ display: "flex", gap: "0.5rem", marginBottom: "0.5rem" }}>
                    <select
                      className="form-select"
                      aria-label={`Correction target ${idx + 1}`}
                      value={item.field_or_doc}
                      onChange={(e) => handleCorrectionItemChange(idx, "field_or_doc", e.target.value)}
                      style={{ fontSize: "0.85rem", flex: 1 }}
                    >
                      <optgroup label="Compliance Documents">
                        <option value="registration_certificate">Doc: Registration Certificate</option>
                        <option value="pan_card">Doc: PAN Card</option>
                        <option value="bylaws_trust_deed">Doc: Trust Deed / Memorandum &amp; Bylaws</option>
                        <option value="address_proof">Doc: Registered Office Address Proof</option>
                        <option value="section_12a_80g">Doc: 12A / 80G Certificate</option>
                        <option value="fcra_certificate">Doc: FCRA Certificate</option>
                        <option value="annual_report">Doc: Annual Report / Audited Financials</option>
                        <option value="other">Doc: Supporting Compliance Document</option>
                      </optgroup>
                      <optgroup label="Application Fields">
                        <option value="legal_name">Field: Registered Legal Name</option>
                        <option value="display_name">Field: Public Display Name</option>
                        <option value="registration_number">Field: Registration Number</option>
                        <option value="registration_date">Field: Registration Date</option>
                        <option value="official_email">Field: Official Email</option>
                        <option value="official_phone">Field: Official Phone</option>
                        <option value="address_line1">Field: Address Line 1</option>
                        <option value="address_line2">Field: Address Line 2</option>
                        <option value="city">Field: City / Locality</option>
                        <option value="district">Field: District</option>
                        <option value="state">Field: State</option>
                        <option value="postal_code">Field: Postal PIN Code</option>
                        <option value="mission_statement">Field: Mission Statement</option>
                        <option value="primary_representative_name">Field: Representative Name</option>
                        <option value="primary_representative_designation">Field: Representative Designation</option>
                        <option value="primary_representative_email">Field: Representative Email</option>
                        <option value="primary_representative_phone">Field: Representative Phone</option>
                      </optgroup>
                    </select>
                    {correctionItems.length > 1 && (
                      <button
                        type="button"
                        onClick={() => handleRemoveCorrectionItem(idx)}
                        className="btn btn-secondary"
                        style={{ fontSize: "0.8rem", color: "var(--danger-red)" }}
                      >
                        {t.admin_correction_remove_item}
                      </button>
                    )}
                  </div>
                  <input
                    type="text"
                    className="form-input"
                    aria-label={`Correction instructions ${idx + 1}`}
                    value={item.instructions}
                    onChange={(e) => handleCorrectionItemChange(idx, "instructions", e.target.value)}
                    placeholder={t.admin_correction_item_placeholder}
                    style={{ fontSize: "0.85rem" }}
                  />
                </div>
              ))}
            </div>

            <div style={{ display: "flex", justifyContent: "flex-end", gap: "0.75rem", marginTop: "1.5rem" }}>
              <button
                type="button"
                onClick={() => {
                  setCorrectionModalError(null);
                  setShowCorrectionModal(false);
                }}
                className="btn btn-secondary"
                disabled={isRequestingCorrection}
              >
                {t.cancel}
              </button>
              <button
                type="button"
                data-testid="submit-correction-request-btn"
                onClick={handleRequestCorrection}
                className="btn btn-warning"
                disabled={isRequestingCorrection}
              >
                {isRequestingCorrection ? t.admin_correction_sending : t.admin_correction_submit_btn}
              </button>
            </div>
          </div>
        </div>
      )}
      </div>
    </AdminShell>
  );
}
