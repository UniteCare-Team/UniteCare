"use client";

import React, { useState } from "react";
import { useRouter } from "next/navigation";
import { useLanguage } from "../../context/LanguageContext";
import {
  UniteCareApiClient,
  ApplicationDraftCreateRequest,
} from "@unitecare/api-client";

export default function RegisterWizardPage() {
  const { t } = useLanguage();
  const router = useRouter();

  const [step, setStep] = useState(1);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [success, setSuccess] = useState<string | null>(null);
  const [applicationId, setApplicationId] = useState<string | null>(null);

  // Form Fields
  // Step 1: Legal Entity
  const [legalName, setLegalName] = useState("");
  const [displayName, setDisplayName] = useState("");
  const [ngoCategory, setNgoCategory] = useState("society");
  const [registrationNumber, setRegistrationNumber] = useState("");
  const [registrationDate, setRegistrationDate] = useState("");

  // Step 2: Contact & Address (West Bengal / Kolkata defaults)
  const [officialEmail, setOfficialEmail] = useState("");
  const [officialPhone, setOfficialPhone] = useState("+91");
  const [websiteUrl, setWebsiteUrl] = useState("");
  const [addressLine1, setAddressLine1] = useState("");
  const [addressLine2, setAddressLine2] = useState("");
  const [city, setCity] = useState("Kolkata");
  const [district, setDistrict] = useState("Kolkata");
  const [state, setState] = useState("West Bengal");
  const [postalCode, setPostalCode] = useState("700001");
  const [country, setCountry] = useState("India");

  // Step 3: Operational Information
  const [missionStatement, setMissionStatement] = useState("");
  const [assistanceCategories, setAssistanceCategories] = useState<string[]>([
    "disaster_relief",
    "healthcare",
  ]);
  const [areasOfOperation, setAreasOfOperation] = useState<string[]>([
    "Kolkata",
    "Howrah",
  ]);

  // Step 4: Primary Representative
  const [representativeName, setRepresentativeName] = useState("");
  const [representativeDesignation, setRepresentativeDesignation] = useState("Secretary");
  const [representativeEmail, setRepresentativeEmail] = useState("");
  const [representativePhone, setRepresentativePhone] = useState("+91");

  // Step 5: Documents
  const [documents, setDocuments] = useState<
    Array<{ id: string; name: string; type: string; size: number }>
  >([]);
  const [uploadDocType, setUploadDocType] = useState("registration_certificate");
  const [uploading, setUploading] = useState(false);

  // Step 6: Submission notes
  const [submissionNotes, setSubmissionNotes] = useState("");

  const handleAssistanceToggle = (cat: string) => {
    setAssistanceCategories((prev) =>
      prev.includes(cat) ? prev.filter((c) => c !== cat) : [...prev, cat]
    );
  };

  const handleAreaToggle = (area: string) => {
    setAreasOfOperation((prev) =>
      prev.includes(area) ? prev.filter((a) => a !== area) : [...prev, area]
    );
  };

  const handleSaveDraft = async () => {
    setLoading(true);
    setError(null);
    try {
      const client = new UniteCareApiClient();
      const payload: ApplicationDraftCreateRequest = {
        legal_name: legalName || "Draft Legal Name",
        display_name: displayName || legalName || "Draft Display Name",
        ngo_category: ngoCategory,
        registration_number: registrationNumber || "PENDING",
        registration_date: registrationDate || undefined,
        official_email: officialEmail || "draft@example.org",
        official_phone: officialPhone,
        website_url: websiteUrl || undefined,
        address_line1: addressLine1 || "Draft Address",
        address_line2: addressLine2 || undefined,
        city,
        district,
        state,
        postal_code: postalCode,
        country,
        mission_statement: missionStatement,
        assistance_categories: assistanceCategories,
        areas_of_operation: areasOfOperation,
        primary_representative_name: representativeName || "Representative",
        primary_representative_designation: representativeDesignation,
        primary_representative_email: representativeEmail || officialEmail || "rep@example.org",
        primary_representative_phone: representativePhone,
      };

      if (!applicationId) {
        const res = await client.createDraftApplication(payload);
        setApplicationId(res.id);
        setSuccess("Draft application saved successfully!");
      } else {
        await client.updateDraftApplication(applicationId, payload);
        setSuccess("Draft updated successfully!");
      }
    } catch (err: any) {
      setError(err?.detail || "Failed to save draft. Please ensure you are logged in.");
    } finally {
      setLoading(false);
    }
  };

  const handleFileUpload = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;

    if (!applicationId) {
      setError("Please save draft (or proceed to create draft) before uploading documents.");
      return;
    }

    if (file.size > 10 * 1024 * 1024) {
      setError("File exceeds maximum permitted limit of 10MB.");
      return;
    }

    setUploading(true);
    setError(null);

    const reader = new FileReader();
    reader.onload = async () => {
      try {
        const base64Content = (reader.result as string).split(",")[1];
        const client = new UniteCareApiClient();
        const doc = await client.uploadDocument(applicationId, {
          document_type: uploadDocType,
          file_name: file.name,
          file_content_base64: base64Content,
          mime_type: file.type,
        });

        setDocuments((prev) => [
          ...prev,
          {
            id: doc.id,
            name: doc.file_name,
            type: doc.document_type,
            size: doc.file_size_bytes,
          },
        ]);
        setSuccess("Document uploaded successfully.");
      } catch (err: any) {
        setError(err?.detail || "Failed to upload document.");
      } finally {
        setUploading(false);
      }
    };
    reader.readAsDataURL(file);
  };

  const handleDeleteDocument = async (docId: string) => {
    if (!applicationId) return;
    try {
      const client = new UniteCareApiClient();
      await client.deleteDocument(applicationId, docId);
      setDocuments((prev) => prev.filter((d) => d.id !== docId));
    } catch (err: any) {
      setError(err?.detail || "Failed to delete document.");
    }
  };

  const handleSubmitFinal = async () => {
    if (!applicationId) {
      setError("Please save draft before submitting.");
      return;
    }

    setLoading(true);
    setError(null);
    try {
      const client = new UniteCareApiClient();
      await client.submitApplication(applicationId, submissionNotes);
      router.push(`/applications/${applicationId}`);
    } catch (err: any) {
      setError(err?.detail || "Submission failed. Ensure all required fields and documents are provided.");
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="container" style={{ padding: "2.5rem 1rem", maxWidth: "900px" }}>
      <div style={{ marginBottom: "2rem", textAlign: "center" }}>
        <h1 style={{ fontSize: "2rem", color: "var(--primary-navy)", fontWeight: 800 }}>
          {t.register_title}
        </h1>
        <p style={{ color: "var(--text-muted)", fontSize: "1rem" }}>
          {t.register_subtitle}
        </p>
      </div>

      {/* Stepper */}
      <div className="wizard-steps">
        {[
          { n: 1, label: t.step1_title },
          { n: 2, label: t.step2_title },
          { n: 3, label: t.step3_title },
          { n: 4, label: t.step4_title },
          { n: 5, label: t.step5_title },
          { n: 6, label: t.step6_title },
        ].map((s) => (
          <div
            key={s.n}
            className={`wizard-step ${step === s.n ? "active" : ""} ${step > s.n ? "completed" : ""}`}
            onClick={() => s.n < step && setStep(s.n)}
            style={{ cursor: s.n < step ? "pointer" : "default" }}
          >
            <div className="step-number">{step > s.n ? "✓" : s.n}</div>
            <div className="step-label">{s.label}</div>
          </div>
        ))}
      </div>

      {error && <div className="alert alert-error">{error}</div>}
      {success && <div className="alert alert-success">{success}</div>}

      <div className="card">
        {/* Step 1: Legal Entity Info */}
        {step === 1 && (
          <div>
            <h3 className="card-title">1. {t.step1_title}</h3>
            <div className="form-group">
              <label className="form-label">{t.legal_name} *</label>
              <input
                type="text"
                className="form-input"
                value={legalName}
                onChange={(e) => setLegalName(e.target.value)}
                placeholder="e.g. Kolkata Humanitarian Relief Society"
                required
              />
            </div>
            <div className="form-group">
              <label className="form-label">{t.display_name} *</label>
              <input
                type="text"
                className="form-input"
                value={displayName}
                onChange={(e) => setDisplayName(e.target.value)}
                placeholder="e.g. Kolkata Relief"
                required
              />
            </div>
            <div className="form-group">
              <label className="form-label">{t.ngo_category} *</label>
              <select
                className="form-select"
                value={ngoCategory}
                onChange={(e) => setNgoCategory(e.target.value)}
              >
                <option value="society">Society (West Bengal Societies Registration Act)</option>
                <option value="trust">Public Charitable Trust</option>
                <option value="section_8">Section 8 Company</option>
                <option value="cooperative">Cooperative Society</option>
                <option value="other">Other Registered Non-Profit</option>
              </select>
            </div>
            <div className="two-panel-grid">
              <div className="form-group">
                <label className="form-label">{t.registration_number} *</label>
                <input
                  type="text"
                  className="form-input"
                  value={registrationNumber}
                  onChange={(e) => setRegistrationNumber(e.target.value)}
                  placeholder="e.g. S/2L/12345 of 2020-2021"
                  required
                />
              </div>
              <div className="form-group">
                <label className="form-label">{t.registration_date}</label>
                <input
                  type="date"
                  className="form-input"
                  value={registrationDate}
                  onChange={(e) => setRegistrationDate(e.target.value)}
                />
              </div>
            </div>
          </div>
        )}

        {/* Step 2: Address & Contact */}
        {step === 2 && (
          <div>
            <h3 className="card-title">2. {t.step2_title}</h3>
            <div className="two-panel-grid">
              <div className="form-group">
                <label className="form-label">{t.official_email} *</label>
                <input
                  type="email"
                  className="form-input"
                  value={officialEmail}
                  onChange={(e) => setOfficialEmail(e.target.value)}
                  placeholder="contact@example-ngo.org"
                  required
                />
              </div>
              <div className="form-group">
                <label className="form-label">{t.official_phone} *</label>
                <input
                  type="text"
                  className="form-input"
                  value={officialPhone}
                  onChange={(e) => setOfficialPhone(e.target.value)}
                  placeholder="+91 98300 00000"
                  required
                />
              </div>
            </div>

            <div className="form-group">
              <label className="form-label">{t.website_url}</label>
              <input
                type="url"
                className="form-input"
                value={websiteUrl}
                onChange={(e) => setWebsiteUrl(e.target.value)}
                placeholder="https://www.example-ngo.org"
              />
            </div>

            <div className="form-group">
              <label className="form-label">{t.address_line1} *</label>
              <input
                type="text"
                className="form-input"
                value={addressLine1}
                onChange={(e) => setAddressLine1(e.target.value)}
                placeholder="Building name, Street, Locality"
                required
              />
            </div>
            <div className="form-group">
              <label className="form-label">{t.address_line2}</label>
              <input
                type="text"
                className="form-input"
                value={addressLine2}
                onChange={(e) => setAddressLine2(e.target.value)}
                placeholder="Apartment, suite, landmark"
              />
            </div>

            <div className="two-panel-grid">
              <div className="form-group">
                <label className="form-label">{t.city} *</label>
                <input
                  type="text"
                  className="form-input"
                  value={city}
                  onChange={(e) => setCity(e.target.value)}
                  required
                />
              </div>
              <div className="form-group">
                <label className="form-label">{t.district} *</label>
                <select
                  className="form-select"
                  value={district}
                  onChange={(e) => setDistrict(e.target.value)}
                >
                  <option value="Kolkata">Kolkata</option>
                  <option value="Howrah">Howrah</option>
                  <option value="North 24 Parganas">North 24 Parganas</option>
                  <option value="South 24 Parganas">South 24 Parganas</option>
                  <option value="Hooghly">Hooghly</option>
                  <option value="Nadia">Nadia</option>
                </select>
              </div>
            </div>

            <div className="two-panel-grid">
              <div className="form-group">
                <label className="form-label">{t.state} *</label>
                <input
                  type="text"
                  className="form-input"
                  value={state}
                  onChange={(e) => setState(e.target.value)}
                  required
                />
              </div>
              <div className="form-group">
                <label className="form-label">{t.postal_code} *</label>
                <input
                  type="text"
                  className="form-input"
                  value={postalCode}
                  onChange={(e) => setPostalCode(e.target.value)}
                  placeholder="700001"
                  required
                />
              </div>
            </div>
          </div>
        )}

        {/* Step 3: Operational Overview */}
        {step === 3 && (
          <div>
            <h3 className="card-title">3. {t.step3_title}</h3>
            <div className="form-group">
              <label className="form-label">{t.mission_statement}</label>
              <textarea
                className="form-textarea"
                rows={4}
                value={missionStatement}
                onChange={(e) => setMissionStatement(e.target.value)}
                placeholder="Briefly describe your organization's mission, community goals, and key programs..."
              />
            </div>

            <div className="form-group">
              <label className="form-label">{t.assistance_categories}</label>
              <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: "0.5rem" }}>
                {[
                  { id: "disaster_relief", label: "Disaster & Emergency Relief" },
                  { id: "healthcare", label: "Healthcare & Medical Camps" },
                  { id: "food_nutrition", label: "Food & Nutrition Distribution" },
                  { id: "education", label: "Child Education & Literacy" },
                  { id: "shelter", label: "Temporary Shelter & Housing" },
                  { id: "women_empowerment", label: "Women & Child Welfare" },
                ].map((item) => (
                  <label
                    key={item.id}
                    style={{
                      display: "flex",
                      alignItems: "center",
                      gap: "0.5rem",
                      fontSize: "0.9rem",
                      cursor: "pointer",
                      padding: "0.4rem",
                      background: assistanceCategories.includes(item.id) ? "rgba(15, 159, 143, 0.08)" : "transparent",
                      borderRadius: "6px",
                    }}
                  >
                    <input
                      type="checkbox"
                      checked={assistanceCategories.includes(item.id)}
                      onChange={() => handleAssistanceToggle(item.id)}
                    />
                    <span>{item.label}</span>
                  </label>
                ))}
              </div>
            </div>

            <div className="form-group">
              <label className="form-label">{t.areas_of_operation}</label>
              <div style={{ display: "flex", flexWrap: "wrap", gap: "0.5rem" }}>
                {[
                  "Kolkata",
                  "Howrah",
                  "North 24 Parganas",
                  "South 24 Parganas",
                  "Hooghly",
                  "Sundarbans",
                ].map((area) => (
                  <button
                    key={area}
                    type="button"
                    onClick={() => handleAreaToggle(area)}
                    style={{
                      padding: "0.35rem 0.75rem",
                      borderRadius: "9999px",
                      border: "1px solid",
                      borderColor: areasOfOperation.includes(area) ? "var(--primary-teal)" : "var(--border-color)",
                      background: areasOfOperation.includes(area) ? "var(--primary-teal)" : "#FFFFFF",
                      color: areasOfOperation.includes(area) ? "#FFFFFF" : "var(--text-dark)",
                      fontSize: "0.85rem",
                      fontWeight: 600,
                      cursor: "pointer",
                    }}
                  >
                    {area} {areasOfOperation.includes(area) ? "✓" : "+"}
                  </button>
                ))}
              </div>
            </div>
          </div>
        )}

        {/* Step 4: Primary Representative */}
        {step === 4 && (
          <div>
            <h3 className="card-title">4. {t.step4_title}</h3>
            <div className="two-panel-grid">
              <div className="form-group">
                <label className="form-label">{t.representative_name} *</label>
                <input
                  type="text"
                  className="form-input"
                  value={representativeName}
                  onChange={(e) => setRepresentativeName(e.target.value)}
                  placeholder="Full name of authorized person"
                  required
                />
              </div>
              <div className="form-group">
                <label className="form-label">{t.representative_designation} *</label>
                <input
                  type="text"
                  className="form-input"
                  value={representativeDesignation}
                  onChange={(e) => setRepresentativeDesignation(e.target.value)}
                  placeholder="e.g. Secretary / President / Managing Trustee"
                  required
                />
              </div>
            </div>

            <div className="two-panel-grid">
              <div className="form-group">
                <label className="form-label">{t.representative_email} *</label>
                <input
                  type="email"
                  className="form-input"
                  value={representativeEmail}
                  onChange={(e) => setRepresentativeEmail(e.target.value)}
                  placeholder="rep@example-ngo.org"
                  required
                />
              </div>
              <div className="form-group">
                <label className="form-label">{t.representative_phone} *</label>
                <input
                  type="text"
                  className="form-input"
                  value={representativePhone}
                  onChange={(e) => setRepresentativePhone(e.target.value)}
                  placeholder="+91 98300 00000"
                  required
                />
              </div>
            </div>
          </div>
        )}

        {/* Step 5: Required Compliance Documents */}
        {step === 5 && (
          <div>
            <h3 className="card-title">5. {t.step5_title}</h3>
            <p style={{ color: "var(--text-muted)", fontSize: "0.9rem", marginBottom: "1.25rem" }}>
              {t.required_documents_notice}
            </p>

            <div style={{ background: "#F8FAFC", border: "1px dashed var(--border-color)", padding: "1.5rem", borderRadius: "8px", marginBottom: "1.5rem" }}>
              <div className="two-panel-grid" style={{ alignItems: "flex-end" }}>
                <div className="form-group" style={{ marginBottom: 0 }}>
                  <label className="form-label">{t.select_document_type}</label>
                  <select
                    className="form-select"
                    value={uploadDocType}
                    onChange={(e) => setUploadDocType(e.target.value)}
                  >
                    <option value="registration_certificate">Society / Trust Registration Certificate</option>
                    <option value="pan_card">NGO Entity PAN Card</option>
                    <option value="section_12a_80g">12A / 80G Tax Exemption Certificate</option>
                    <option value="fcra_certificate">FCRA Registration Certificate</option>
                    <option value="bylaws_trust_deed">Memorandum / Bylaws / Trust Deed</option>
                    <option value="address_proof">Registered Office Address Proof (Utility / Lease)</option>
                    <option value="annual_report">Annual Activity Report</option>
                    <option value="other">Other Compliance Proof</option>
                  </select>
                </div>
                <div>
                  <label className="btn btn-primary" style={{ cursor: "pointer", width: "100%" }}>
                    {uploading ? t.loading : t.upload_file}
                    <input
                      type="file"
                      accept=".pdf,.png,.jpg,.jpeg"
                      style={{ display: "none" }}
                      onChange={handleFileUpload}
                      disabled={uploading}
                    />
                  </label>
                </div>
              </div>
            </div>

            {/* Uploaded Documents List */}
            <div>
              <h4 style={{ fontSize: "0.95rem", fontWeight: 700, marginBottom: "0.75rem", color: "var(--primary-navy)" }}>
                Uploaded Documents ({documents.length})
              </h4>
              {documents.length === 0 ? (
                <div style={{ padding: "1rem", color: "var(--text-muted)", fontSize: "0.9rem", textAlign: "center", border: "1px solid var(--border-color)", borderRadius: "6px" }}>
                  No documents uploaded yet. At least one legal registration document is mandatory.
                </div>
              ) : (
                <div style={{ display: "flex", flexDirection: "column", gap: "0.5rem" }}>
                  {documents.map((d) => (
                    <div
                      key={d.id}
                      style={{
                        display: "flex",
                        alignItems: "center",
                        justifyContent: "space-between",
                        padding: "0.75rem 1rem",
                        background: "#FFFFFF",
                        border: "1px solid var(--border-color)",
                        borderRadius: "6px",
                      }}
                    >
                      <div>
                        <div style={{ fontWeight: 600, fontSize: "0.9rem" }}>{d.name}</div>
                        <div style={{ fontSize: "0.75rem", color: "var(--text-muted)" }}>
                          Type: {d.type} • {(d.size / 1024).toFixed(1)} KB
                        </div>
                      </div>
                      <button
                        type="button"
                        className="btn btn-danger"
                        style={{ padding: "0.3rem 0.65rem", fontSize: "0.75rem" }}
                        onClick={() => handleDeleteDocument(d.id)}
                      >
                        {t.delete}
                      </button>
                    </div>
                  ))}
                </div>
              )}
            </div>
          </div>
        )}

        {/* Step 6: Review & Submit */}
        {step === 6 && (
          <div>
            <h3 className="card-title">6. {t.step6_title}</h3>
            <p style={{ color: "var(--text-muted)", fontSize: "0.9rem", marginBottom: "1.25rem" }}>
              Please review all entered details before formal submission to the Platform Admin verification board.
            </p>

            <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: "1rem", marginBottom: "1.5rem" }}>
              <div style={{ background: "#F8FAFC", padding: "1rem", borderRadius: "8px" }}>
                <h4 style={{ fontSize: "0.85rem", color: "var(--text-muted)", textTransform: "uppercase", marginBottom: "0.5rem" }}>
                  Organization Summary
                </h4>
                <div><strong>{legalName}</strong> ({displayName})</div>
                <div style={{ fontSize: "0.85rem", color: "var(--text-muted)" }}>
                  {ngoCategory} • Reg #{registrationNumber}
                </div>
                <div style={{ fontSize: "0.85rem", marginTop: "0.25rem" }}>
                  {addressLine1}, {city}, {state} - {postalCode}
                </div>
              </div>

              <div style={{ background: "#F8FAFC", padding: "1rem", borderRadius: "8px" }}>
                <h4 style={{ fontSize: "0.85rem", color: "var(--text-muted)", textTransform: "uppercase", marginBottom: "0.5rem" }}>
                  Primary Representative
                </h4>
                <div><strong>{representativeName}</strong></div>
                <div style={{ fontSize: "0.85rem", color: "var(--text-muted)" }}>{representativeDesignation}</div>
                <div style={{ fontSize: "0.85rem", marginTop: "0.25rem" }}>
                  {representativeEmail} • {representativePhone}
                </div>
              </div>
            </div>

            <div className="form-group">
              <label className="form-label">Submission Notes (Optional)</label>
              <textarea
                className="form-textarea"
                rows={3}
                value={submissionNotes}
                onChange={(e) => setSubmissionNotes(e.target.value)}
                placeholder="Any additional notes or statutory explanations for the platform reviewer..."
              />
            </div>
          </div>
        )}

        {/* Wizard Controls */}
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginTop: "2rem", borderTop: "1px solid var(--border-color)", paddingTop: "1.25rem" }}>
          <div>
            {step > 1 && (
              <button
                type="button"
                className="btn btn-secondary"
                onClick={() => setStep(step - 1)}
              >
                ← {t.back}
              </button>
            )}
          </div>

          <div style={{ display: "flex", gap: "0.75rem" }}>
            <button
              type="button"
              className="btn btn-secondary"
              onClick={handleSaveDraft}
              disabled={loading}
            >
              {loading ? t.loading : t.save_draft}
            </button>

            {step < 6 ? (
              <button
                type="button"
                className="btn btn-primary"
                onClick={async () => {
                  await handleSaveDraft();
                  setStep(step + 1);
                }}
              >
                {t.next} →
              </button>
            ) : (
              <button
                type="button"
                className="btn btn-primary"
                onClick={handleSubmitFinal}
                disabled={loading}
              >
                {loading ? t.loading : t.submit}
              </button>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
