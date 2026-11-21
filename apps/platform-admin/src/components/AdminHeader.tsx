"use client";

import React from "react";
import Link from "next/link";
import { useLanguage } from "../context/LanguageContext";
import { useAdminAuth } from "@/lib/admin-auth-context";

export function AdminHeader() {
  const { locale, setLocale, t } = useLanguage();
  const { session, logout } = useAdminAuth();

  return (
    <header className="admin-header">
      <div className="container header-inner">
        <Link href="/applications" className="logo-badge">
          <div className="logo-icon">PA</div>
          <span>UniteCare Platform Administration</span>
        </Link>

        <nav style={{ display: "flex", alignItems: "center", gap: "1.5rem" }}>
          <Link href="/applications" style={{ color: "#FFFFFF", fontWeight: 600, fontSize: "0.9rem" }}>
            Verification Workspace
          </Link>
          <Link href="/admin/lifecycle/overview" style={{ color: "#FFFFFF", fontWeight: 600, fontSize: "0.9rem" }}>
            Lifecycle Governance
          </Link>
          {session ? (
            <button
              type="button"
              onClick={() => logout()}
              style={{
                background: "rgba(255,255,255,0.12)",
                color: "var(--accent-amber)",
                border: "1px solid rgba(255,255,255,0.2)",
                padding: "4px 10px",
                borderRadius: "6px",
                fontWeight: 600,
                fontSize: "0.85rem",
                cursor: "pointer",
              }}
            >
              Sign Out
            </button>
          ) : (
            <Link href="/login" style={{ color: "var(--accent-amber)", fontWeight: 600, fontSize: "0.9rem" }}>
              Admin Login
            </Link>
          )}

          {/* Language Selector */}
          <div style={{ display: "flex", gap: "0.25rem", background: "rgba(255,255,255,0.1)", borderRadius: "6px", padding: "2px" }}>
            <button
              onClick={() => setLocale("en")}
              style={{
                background: locale === "en" ? "var(--primary-teal)" : "transparent",
                color: "#FFFFFF",
                border: "none",
                padding: "3px 8px",
                borderRadius: "4px",
                fontSize: "0.75rem",
                cursor: "pointer",
                fontWeight: 600,
              }}
            >
              EN
            </button>
            <button
              onClick={() => setLocale("hi")}
              style={{
                background: locale === "hi" ? "var(--primary-teal)" : "transparent",
                color: "#FFFFFF",
                border: "none",
                padding: "3px 8px",
                borderRadius: "4px",
                fontSize: "0.75rem",
                cursor: "pointer",
                fontWeight: 600,
              }}
            >
              HI
            </button>
            <button
              onClick={() => setLocale("bn")}
              style={{
                background: locale === "bn" ? "var(--primary-teal)" : "transparent",
                color: "#FFFFFF",
                border: "none",
                padding: "3px 8px",
                borderRadius: "4px",
                fontSize: "0.75rem",
                cursor: "pointer",
                fontWeight: 600,
              }}
            >
              BN
            </button>
          </div>
        </nav>
      </div>
    </header>
  );
}
