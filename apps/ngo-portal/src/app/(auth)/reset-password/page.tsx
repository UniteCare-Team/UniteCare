"use client";

import React, { useState, useEffect } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useLanguage } from "@/context/LanguageContext";
import { UniteCareApiClient, getSafeUserErrorMessage } from "@unitecare/api-client";

export default function ResetPasswordPage() {
  const { t } = useLanguage();
  const router = useRouter();

  const [token, setToken] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [loading, setLoading] = useState(false);
  const [success, setSuccess] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (typeof window !== "undefined") {
      const params = new URLSearchParams(window.location.search);
      const tokenParam = params.get("token");
      if (tokenParam) setToken(tokenParam);
    }
  }, []);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);

    if (!token) {
      setError("Password reset token is missing.");
      return;
    }

    if (newPassword !== confirmPassword) {
      setError("New passwords do not match.");
      return;
    }

    if (newPassword.length < 8) {
      setError("Password must be at least 8 characters long.");
      return;
    }

    if (newPassword.length > 128) {
      setError("Password cannot exceed 128 characters.");
      return;
    }

    setLoading(true);
    try {
      const client = new UniteCareApiClient();
      await client.confirmPasswordReset({ token, new_password: newPassword });
      setSuccess(true);
    } catch (err: any) {
      setError(getSafeUserErrorMessage(err, t.error_state));
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="auth-wrapper">
      <div className="auth-card">
        <h2 style={{ fontSize: "1.6rem", color: "var(--primary-navy)", fontWeight: 700, marginBottom: "0.5rem" }}>
          {t.new_password}
        </h2>

        {error && <div className="alert alert-error">{error}</div>}
        {success && (
          <div className="alert alert-success">
            Password has been successfully reset! You can now{" "}
            <Link href="/login" style={{ fontWeight: 700, textDecoration: "underline" }}>
              sign in
            </Link>{" "}
            with your new password.
          </div>
        )}

        {!success && (
          <form onSubmit={handleSubmit}>
            {!token && (
              <div className="form-group">
                <label className="form-label">Reset Token</label>
                <input
                  type="text"
                  className="form-input"
                  value={token}
                  onChange={(e) => setToken(e.target.value)}
                  placeholder="Paste your reset token here"
                  required
                />
              </div>
            )}

            <div className="form-group">
              <label className="form-label">{t.new_password}</label>
              <input
                type="password"
                className="form-input"
                value={newPassword}
                onChange={(e) => setNewPassword(e.target.value)}
                placeholder="At least 8 characters"
                minLength={8}
                maxLength={128}
                required
              />
            </div>

            <div className="form-group">
              <label className="form-label">{t.confirm_password}</label>
              <input
                type="password"
                className="form-input"
                value={confirmPassword}
                onChange={(e) => setConfirmPassword(e.target.value)}
                placeholder="Re-enter new password"
                minLength={8}
                maxLength={128}
                required
              />
            </div>

            <button
              type="submit"
              className="btn btn-primary"
              style={{ width: "100%", marginTop: "0.5rem" }}
              disabled={loading}
            >
              {loading ? t.loading : t.set_password}
            </button>
          </form>
        )}
      </div>
    </div>
  );
}
