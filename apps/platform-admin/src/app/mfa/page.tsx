"use client";

import React, { useState, useEffect } from "react";
import { useRouter } from "next/navigation";
import { useLanguage } from "../../context/LanguageContext";
import { UniteCareApiClient } from "@unitecare/api-client";

export default function PlatformAdminMfaPage() {
  const { t } = useLanguage();
  const router = useRouter();

  const [challengeToken, setChallengeToken] = useState("");
  const [totpCode, setTotpCode] = useState("");
  const [useRecovery, setUseRecovery] = useState(false);
  const [recoveryCode, setRecoveryCode] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (typeof window !== "undefined") {
      const params = new URLSearchParams(window.location.search);
      const token = params.get("token");
      if (token) setChallengeToken(token);
    }
  }, []);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);

    if (!challengeToken) {
      setError("MFA challenge session expired. Please log in again.");
      return;
    }

    setLoading(true);
    try {
      const client = new UniteCareApiClient({
        baseUrl: typeof window !== "undefined" ? "" : undefined,
      });
      if (!useRecovery) {
        if (totpCode.trim().length !== 6) {
          setError("Please enter a valid 6-digit TOTP code.");
          setLoading(false);
          return;
        }
        const mfaRes = await client.verifyMfa({
          challenge_token: challengeToken,
          totp_code: totpCode.trim(),
        });
        if (mfaRes && mfaRes.success === false) {
          setError(mfaRes.message || "MFA verification failed. Please check your code.");
          setLoading(false);
          return;
        }
      } else {
        if (!recoveryCode.trim()) {
          setError("Please enter an emergency recovery code.");
          setLoading(false);
          return;
        }
        await client.verifyMfaRecovery({
          challenge_token: challengeToken,
          recovery_code: recoveryCode.trim(),
        });
      }

      // MFA successful -> redirect to verification workspace
      router.push("/applications");
    } catch (err: any) {
      setError(err?.detail || "MFA verification failed. Please check your code.");
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="auth-wrapper">
      <div className="auth-card">
        <h2 style={{ fontSize: "1.6rem", color: "var(--primary-navy)", fontWeight: 700, marginBottom: "0.5rem" }}>
          {t.mfa_verification}
        </h2>
        <p style={{ color: "var(--text-muted)", fontSize: "0.9rem", marginBottom: "1.5rem" }}>
          {useRecovery ? "Enter an unused backup recovery code to bypass TOTP." : t.mfa_instructions}
        </p>

        {error && <div className="alert alert-error">{error}</div>}

        <form onSubmit={handleSubmit}>
          {!useRecovery ? (
            <div className="form-group">
              <label className="form-label">{t.totp_code}</label>
              <input
                type="text"
                className="form-input"
                style={{ fontSize: "1.5rem", letterSpacing: "0.3em", textAlign: "center" }}
                maxLength={6}
                value={totpCode}
                onChange={(e) => setTotpCode(e.target.value.replace(/\D/g, ""))}
                placeholder="000000"
                autoFocus
                required
              />
            </div>
          ) : (
            <div className="form-group">
              <label className="form-label">{t.recovery_code}</label>
              <input
                type="text"
                className="form-input"
                style={{ letterSpacing: "0.1em" }}
                value={recoveryCode}
                onChange={(e) => setRecoveryCode(e.target.value.toUpperCase())}
                placeholder="XXXXX-XXXXX"
                autoFocus
                required
              />
            </div>
          )}

          <button
            type="submit"
            className="btn btn-primary"
            style={{ width: "100%", marginTop: "0.5rem" }}
            disabled={loading}
          >
            {loading ? t.loading : t.verify_and_continue}
          </button>
        </form>

        <div style={{ marginTop: "1.5rem", textAlign: "center", borderTop: "1px solid var(--border-color)", paddingTop: "1rem" }}>
          <button
            type="button"
            onClick={() => {
              setUseRecovery(!useRecovery);
              setError(null);
            }}
            style={{ background: "none", border: "none", color: "var(--primary-teal)", fontSize: "0.875rem", cursor: "pointer", fontWeight: 600 }}
          >
            {useRecovery ? "← Use authenticator app instead" : t.use_recovery_code}
          </button>
        </div>
      </div>
    </div>
  );
}
