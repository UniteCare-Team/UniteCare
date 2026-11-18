"use client";

import React, { useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useLanguage } from "../../context/LanguageContext";
import { UniteCareApiClient } from "@unitecare/api-client";

export default function LoginPage() {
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
      const client = new UniteCareApiClient();
      const res = await client.login({ email, password });
      if (res.status === "authenticated" || (!res.mfa_required && res.session)) {
        router.push("/applications");
      } else {
        setError("MFA challenge is required. Please use the administrative portal.");
      }
    } catch (err: any) {
      setError(err?.detail || t.error_state);
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="auth-wrapper">
      <div className="auth-card">
        <h2 style={{ fontSize: "1.6rem", color: "var(--primary-navy)", fontWeight: 700, marginBottom: "0.5rem" }}>
          {t.ngo_login}
        </h2>
        <p style={{ color: "var(--text-muted)", fontSize: "0.9rem", marginBottom: "1.5rem" }}>
          {t.login_title}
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
              placeholder="admin@example-ngo.org"
              required
            />
          </div>

          <div className="form-group">
            <div style={{ display: "flex", justifyContent: "space-between", marginBottom: "0.35rem" }}>
              <label className="form-label" style={{ marginBottom: 0 }}>{t.password}</label>
              <Link href="/forgot-password" style={{ fontSize: "0.825rem" }}>
                {t.forgot_password}
              </Link>
            </div>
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
            className="btn btn-primary"
            style={{ width: "100%", marginTop: "0.5rem" }}
            disabled={loading}
          >
            {loading ? t.loading : t.sign_in}
          </button>
        </form>

        <div style={{ marginTop: "1.5rem", textAlign: "center", fontSize: "0.9rem", borderTop: "1px solid var(--border-color)", paddingTop: "1rem" }}>
          <span style={{ color: "var(--text-muted)" }}>New organization applicant? </span>
          <Link href="/register" style={{ fontWeight: 600 }}>
            {t.register_title}
          </Link>
        </div>
      </div>
    </div>
  );
}
