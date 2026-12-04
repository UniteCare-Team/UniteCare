"use client";

import React, { useState } from "react";
import { useRouter } from "next/navigation";
import { useLanguage } from "../../context/LanguageContext";
import { UniteCareApiClient, getSafeUserErrorMessage } from "@unitecare/api-client";

export default function PlatformAdminLoginPage() {
  const { t } = useLanguage();
  const router = useRouter();

  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);

    if (!email || !password) {
      setError(t.validation_error);
      return;
    }

    setLoading(true);
    try {
      const client = new UniteCareApiClient({
        baseUrl: typeof window !== "undefined" ? "" : undefined,
      });
      const res = await client.login({
        email,
        password,
        scope: { scope_type: "platform" },
      });

      if ((res.status === "mfa_required" || res.mfa_required) && res.challenge_token) {
        // Platform Admin mandatory MFA challenge handoff
        router.push(`/mfa?token=${encodeURIComponent(res.challenge_token)}`);
      } else if (res.status === "authenticated" || !res.mfa_required) {
        router.push("/applications");
      }
    } catch (err: any) {
      setError(getSafeUserErrorMessage(err, t.error_state));
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="auth-wrapper">
      <div className="auth-card">
        <div style={{ display: "flex", alignItems: "center", gap: "0.5rem", marginBottom: "0.5rem" }}>
          <div style={{ width: "12px", height: "12px", background: "var(--accent-amber)", borderRadius: "50%" }}></div>
          <span style={{ fontSize: "0.8rem", fontWeight: 700, color: "var(--text-muted)", textTransform: "uppercase" }}>
            Secure Platform Gateway
          </span>
        </div>
        <h2 style={{ fontSize: "1.6rem", color: "var(--primary-navy)", fontWeight: 700, marginBottom: "0.5rem" }}>
          {t.admin_login}
        </h2>
        <p style={{ color: "var(--text-muted)", fontSize: "0.9rem", marginBottom: "1.5rem" }}>
          Two-Factor Authentication is enforced for all Platform Administrator roles.
        </p>

        {error && <div className="alert alert-error">{error}</div>}

        <form onSubmit={handleSubmit}>
          <div className="form-group">
            <label className="form-label">{t.email}</label>
            <input
              type="email"
              className="form-input"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              placeholder="admin@unitecare.gov.in"
              required
            />
          </div>

          <div className="form-group">
            <label className="form-label">{t.password}</label>
            <input
              type="password"
              className="form-input"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              placeholder="••••••••••••"
              required
            />
          </div>

          <button
            type="submit"
            className="btn btn-warning"
            style={{ width: "100%", marginTop: "0.5rem", fontWeight: 700 }}
            disabled={loading}
          >
            {loading ? t.loading : t.sign_in}
          </button>
        </form>
      </div>
    </div>
  );
}
