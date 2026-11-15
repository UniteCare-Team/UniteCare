"use client";

import React, { useState, useEffect } from "react";
import Link from "next/link";
import { AppShell } from "@/components/layout/AppShell";
import { useLanguage } from "../../context/LanguageContext";
import {
  UniteCareApiClient,
  OnboardingApplicationSummary as ApplicationSummary,
} from "@unitecare/api-client";

export default function ApplicationsListPage() {
  const { t } = useLanguage();

  const [applications, setApplications] = useState<ApplicationSummary[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    fetchApplications();
  }, []);

  const fetchApplications = async () => {
    setLoading(true);
    setError(null);
    try {
      const client = new UniteCareApiClient();
      const list = await client.listMyApplications();
      setApplications(list);
    } catch (err: any) {
      if (err?.status === 401) {
        setError(t.unauthorized);
      } else {
        setError(err?.detail || t.error_state);
      }
    } finally {
      setLoading(false);
    }
  };

  const getStatusBadgeClass = (status: string) => {
    return `badge badge-${status.toLowerCase()}`;
  };

  return (
    <AppShell breadcrumbs={[{ label: 'Onboarding Applications' }]}>
      <div className="container" style={{ padding: "2rem 0" }}>
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: "2rem" }}>
        <div>
          <h1 style={{ fontSize: "2rem", color: "var(--primary-navy)", fontWeight: 800 }}>
            {t.application_tracking}
          </h1>
          <p style={{ color: "var(--text-muted)", fontSize: "0.95rem" }}>
            Track your organization's verification review lifecycle and status.
          </p>
        </div>
        <Link href="/register" className="btn btn-primary">
          + New Registration Application
        </Link>
      </div>

      {loading && <div className="alert alert-info">{t.loading}</div>}
      {error && <div className="alert alert-error">{error}</div>}

      {!loading && !error && applications.length === 0 && (
        <div className="card" style={{ textAlign: "center", padding: "3rem" }}>
          <p style={{ color: "var(--text-muted)", fontSize: "1.1rem", marginBottom: "1.5rem" }}>
            {t.empty_state} You have not initiated any NGO onboarding applications yet.
          </p>
          <Link href="/register" className="btn btn-primary">
            Start NGO Registration
          </Link>
        </div>
      )}

      {!loading && applications.length > 0 && (
        <div style={{ display: "flex", flexDirection: "column", gap: "1rem" }}>
          {applications.map((app) => (
            <div key={app.id} className="card" style={{ display: "flex", justifyContent: "space-between", alignItems: "center", margin: 0 }}>
              <div>
                <div style={{ display: "flex", alignItems: "center", gap: "0.75rem", marginBottom: "0.35rem" }}>
                  <h3 style={{ fontSize: "1.2rem", fontWeight: 700, color: "var(--primary-navy)" }}>
                    {app.legal_name}
                  </h3>
                  <span className={getStatusBadgeClass(app.status)}>
                    {app.status.replace("_", " ")}
                  </span>
                  <span className="badge" style={{ background: "#EEF2F6", color: "#334155" }}>
                    Revision #{app.current_revision_number}
                  </span>
                </div>
                <div style={{ fontSize: "0.875rem", color: "var(--text-muted)" }}>
                  {app.city}, {app.state} • Reg #{app.registration_number} • Submitted:{" "}
                  {app.submitted_at ? new Date(app.submitted_at).toLocaleDateString() : "Draft"}
                </div>
              </div>

              <div>
                <Link href={`/applications/${app.id}`} className="btn btn-secondary">
                  View Application Details →
                </Link>
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  </AppShell>
  );
}
