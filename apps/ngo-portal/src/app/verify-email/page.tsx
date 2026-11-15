"use client";

import React, { useState, useEffect } from "react";
import Link from "next/link";
import { useLanguage } from "../../context/LanguageContext";
import { UniteCareApiClient } from "@unitecare/api-client";

export default function VerifyEmailPage() {
  const { t } = useLanguage();

  const [token, setToken] = useState("");
  const [loading, setLoading] = useState(false);
  const [verified, setVerified] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (typeof window !== "undefined") {
      const params = new URLSearchParams(window.location.search);
      const tokenParam = params.get("token");
      if (tokenParam) {
        setToken(tokenParam);
        verifyToken(tokenParam);
      }
    }
  }, []);

  const verifyToken = async (tok: string) => {
    setLoading(true);
    setError(null);
    try {
      const client = new UniteCareApiClient();
      await client.verifyApplicantEmail({ token: tok });
      setVerified(true);
    } catch (err: any) {
      setError(err?.detail || "Email verification failed or token expired.");
    } finally {
      setLoading(false);
    }
  };

  const handleManualSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    if (token) verifyToken(token);
  };

  return (
    <div className="auth-wrapper">
      <div className="auth-card">
        <h2 style={{ fontSize: "1.6rem", color: "var(--primary-navy)", fontWeight: 700, marginBottom: "0.5rem" }}>
          Applicant Email Verification
        </h2>
        <p style={{ color: "var(--text-muted)", fontSize: "0.9rem", marginBottom: "1.5rem" }}>
          Verifying your email address and establishing your canonical applicant account.
        </p>

        {loading && <div className="alert alert-info">{t.loading}</div>}
        {error && <div className="alert alert-error">{error}</div>}
        {verified && (
          <div className="alert alert-success">
            <strong>Verification Complete!</strong> Your applicant account is now active.
            <div style={{ marginTop: "1rem" }}>
              <Link href="/login" className="btn btn-primary" style={{ width: "100%" }}>
                {t.sign_in} to Start NGO Application
              </Link>
            </div>
          </div>
        )}

        {!verified && !loading && (
          <form onSubmit={handleManualSubmit}>
            <div className="form-group">
              <label className="form-label">Verification Token</label>
              <input
                type="text"
                className="form-input"
                value={token}
                onChange={(e) => setToken(e.target.value)}
                placeholder="Enter or paste verification token"
                required
              />
            </div>
            <button type="submit" className="btn btn-primary" style={{ width: "100%" }}>
              Verify Email Address
            </button>
          </form>
        )}
      </div>
    </div>
  );
}
