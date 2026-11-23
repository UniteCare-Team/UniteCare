"use client";

import React from "react";
import { useParams } from "next/navigation";
import {
  Users,
  UserCheck,
  HeartHandshake,
  Package,
  DollarSign,
  MessageSquareWarning,
  Landmark,
  BarChart3,
  KeyRound,
  Construction,
  Shield,
  ArrowRight,
  Clock,
  Layers,
} from "lucide-react";
import { AdminShell } from "@/components/layout/AdminShell";
import Link from "next/link";

interface ModuleConfig {
  title: string;
  category: string;
  icon: any;
  workPackage: string;
  description: string;
  plannedFeatures: string[];
  status: "In Roadmap" | "Architecture Complete" | "Specification Draft";
}

const MODULE_REGISTRY: Record<string, ModuleConfig> = {
  volunteers: {
    title: "Volunteer Management",
    category: "Field Operations",
    icon: Users,
    workPackage: "WP7 — Mobile Field Operations & Volunteer Coordination",
    description: "Centralized oversight, vetting, badges, and assignment coordination for grassroots and disaster-response volunteers.",
    plannedFeatures: [
      "Real-time volunteer availability and skill matching",
      "Field check-in and task tracking",
      "Aadhaar-verified field worker credentials",
      "Incident logging and emergency standby activation",
    ],
    status: "In Roadmap",
  },
  "field-reporters": {
    title: "Independent Social Workers & Field Reporters",
    category: "Field Operations",
    icon: UserCheck,
    workPackage: "WP7 — Field Operations & Community Verification",
    description: "Verification, onboarding, and jurisdiction mapping for independent certified social workers and ground reporters.",
    plannedFeatures: [
      "Independent reporter accreditation and verification",
      "Geotagged ground report auditing",
      "Confidential whistleblower and grievance handling",
    ],
    status: "In Roadmap",
  },
  needs: {
    title: "Needs & Community Reports",
    category: "Impact Coordination",
    icon: HeartHandshake,
    workPackage: "WP8 — Community Needs & Demands Pipeline",
    description: "Aggregated triage and prioritization of community aid requests, disaster relief calls, and urgent grassroots needs.",
    plannedFeatures: [
      "Community distress signal aggregation",
      "AI-assisted prioritization and duplicate detection",
      "District and ward-level urgency heatmaps",
    ],
    status: "In Roadmap",
  },
  assistance: {
    title: "Assistance & Delivery Monitoring",
    category: "Impact Coordination",
    icon: HeartHandshake,
    workPackage: "WP8 — Delivery Verification & Proof of Impact",
    description: "Proof-of-delivery tracking, beneficiary confirmation, and real-time logistical tracking across non-profit branches.",
    plannedFeatures: [
      "QR-code delivery confirmation at beneficiary doorstep",
      "Offline-first mobile distribution audit trails",
      "Ration, kit, and medical equipment delivery reconciliation",
    ],
    status: "In Roadmap",
  },
  inventory: {
    title: "Inventory Oversight",
    category: "Resource Management",
    icon: Package,
    workPackage: "WP9 — Cross-NGO Inventory & Warehouse Coordination",
    description: "Multi-branch warehouse supply visibility, medical surplus sharing, and disaster asset allocation.",
    plannedFeatures: [
      "Live cross-organizational stock exchange",
      "Perishable relief good expiry alerts",
      "Emergency prepositioning in high-risk flood/cyclone zones",
    ],
    status: "In Roadmap",
  },
  donations: {
    title: "Donations & Financial Oversight",
    category: "Fiscal Governance",
    icon: DollarSign,
    workPackage: "WP10 — Transparent Financial Governance & FCRA Audits",
    description: "80G and FCRA compliance monitoring, public financial disclosures, and grant allocation transparency.",
    plannedFeatures: [
      "Automated 80G tax certificate generation oversight",
      "FCRA utilization account tracking",
      "Escrow milestones for disaster grant disbursals",
    ],
    status: "In Roadmap",
  },
  complaints: {
    title: "Complaints & Dispute Resolution",
    category: "Public Trust",
    icon: MessageSquareWarning,
    workPackage: "WP11 — Ethics, Grievances & Arbitration",
    description: "Formal adjudication portal for public grievances, NGO disputes, and code-of-conduct violations.",
    plannedFeatures: [
      "Multi-party arbitration workflows",
      "Anti-fraud investigation cases",
      "Platform sanctions and temporary suspension tracking",
    ],
    status: "In Roadmap",
  },
  government: {
    title: "Government Coordination",
    category: "Civil Administration",
    icon: Landmark,
    workPackage: "WP12 — District Magistrate & State Disaster Portals",
    description: "Inter-agency data sharing, NDRF/SDRF coordination, and government resource requisitions.",
    plannedFeatures: [
      "District Magistrate read-only situational awareness feeds",
      "Official disaster declaration triggers",
      "Statutory compliance reporting for NITI Aayog Darpan",
    ],
    status: "In Roadmap",
  },
  reports: {
    title: "Platform Reports & Analytics",
    category: "Intelligence",
    icon: BarChart3,
    workPackage: "WP13 — Platform Analytics & Impact Measurement",
    description: "Macro ecosystem metrics, sustainable development goal (SDG) mapping, and annual impact reports.",
    plannedFeatures: [
      "Verified social return on investment (SROI) models",
      "Geographic disparity and coverage gap analytics",
      "Exportable CSV/PDF executive summaries",
    ],
    status: "In Roadmap",
  },
  administrators: {
    title: "Platform Administrators & Permissions",
    category: "Security Governance",
    icon: KeyRound,
    workPackage: "WP14 — Granular RBAC & Multi-Signer Governance",
    description: "Management of Platform Administrator identities, multi-signature authorizations, and AAL2 credentials.",
    plannedFeatures: [
      "Dual-custody approval for irreversible organization deletions",
      "MFA credential revocation and emergency rotation",
      "Hardware security key (WebAuthn/FIDO2) support",
    ],
    status: "In Roadmap",
  },
};

export default function PlatformModulePlaceholderPage() {
  const params = useParams();
  const slug = String(params?.slug || "volunteers");
  const moduleConfig = MODULE_REGISTRY[slug] || {
    title: "Platform Administration Domain",
    category: "Technical Roadmap",
    icon: Construction,
    workPackage: "UniteCare Technical Specifications",
    description: "This domain module is scheduled for implementation in a future work package.",
    plannedFeatures: ["Backend domain service architecture", "API routes & dependencies", "Authenticated administration UI"],
    status: "In Roadmap",
  };

  const Icon = moduleConfig.icon;

  return (
    <AdminShell
      breadcrumbs={[
        { label: "Platform Roadmap" },
        { label: moduleConfig.title },
      ]}
    >
      <div className="max-w-4xl mx-auto space-y-6">
        {/* Module Header Card */}
        <div className="bg-white rounded-2xl border border-slate-200 p-6 sm:p-8 shadow-sm">
          <div className="flex flex-col sm:flex-row sm:items-start justify-between gap-4">
            <div className="flex items-start gap-4">
              <div className="w-12 h-12 rounded-2xl bg-violet-100 border border-violet-200 flex items-center justify-center flex-shrink-0">
                <Icon className="w-6 h-6 text-violet-700" />
              </div>
              <div>
                <span className="text-[11px] font-bold text-violet-700 uppercase tracking-widest bg-violet-50 border border-violet-200/80 px-2 py-0.5 rounded-full">
                  {moduleConfig.category}
                </span>
                <h1 className="text-xl font-bold text-slate-900 mt-2">
                  {moduleConfig.title}
                </h1>
                <p className="text-xs text-slate-600 mt-1 max-w-xl leading-relaxed">
                  {moduleConfig.description}
                </p>
              </div>
            </div>

            <div className="flex sm:flex-col items-center sm:items-end gap-2 flex-shrink-0">
              <span className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full text-xs font-semibold bg-amber-50 text-amber-700 border border-amber-200">
                <Clock className="w-3.5 h-3.5 text-amber-600" />
                <span>{moduleConfig.status}</span>
              </span>
              <span className="text-[10px] text-slate-400 font-mono">
                Planned Phase
              </span>
            </div>
          </div>
        </div>

        {/* Development Status Notice */}
        <div className="p-4 rounded-xl bg-slate-100 border border-slate-200 flex items-start gap-3 text-slate-700 text-xs">
          <Construction className="w-5 h-5 flex-shrink-0 text-amber-600 mt-0.5" />
          <div className="leading-relaxed">
            <p className="font-semibold text-slate-900">
              Honest Architecture Notice: Scheduled Module
            </p>
            <p className="mt-0.5 text-slate-600">
              In accordance with UniteCare architectural integrity standards, simulated or fabricated data is never rendered. This module is part of <strong className="text-slate-900 font-medium">{moduleConfig.workPackage}</strong> and will connect to live backend endpoints once that work package is delivered.
            </p>
          </div>
        </div>

        {/* Planned Capabilities */}
        <div className="bg-white rounded-xl border border-slate-200 p-6 shadow-sm">
          <div className="flex items-center gap-2 mb-4">
            <Layers className="w-4 h-4 text-violet-600" />
            <h2 className="text-xs font-bold text-slate-800 uppercase tracking-wider">
              Planned Functional Specifications
            </h2>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            {moduleConfig.plannedFeatures.map((feat, idx) => (
              <div
                key={idx}
                className="p-3.5 rounded-lg bg-slate-50 border border-slate-200/80 flex items-start gap-2.5"
              >
                <div className="w-5 h-5 rounded-full bg-violet-100 text-violet-700 text-[10px] font-bold flex items-center justify-center flex-shrink-0 mt-0.5">
                  {idx + 1}
                </div>
                <span className="text-xs text-slate-700 font-medium leading-relaxed">
                  {feat}
                </span>
              </div>
            ))}
          </div>
        </div>

        {/* Navigation Quick Links */}
        <div className="flex flex-col sm:flex-row gap-3 pt-2">
          <Link
            href="/admin/lifecycle/overview"
            className="inline-flex items-center justify-center gap-2 px-4 py-2 rounded-xl bg-violet-600 hover:bg-violet-500 text-white text-xs font-semibold transition-colors shadow-sm"
          >
            <span>Return to Live Overview Dashboard</span>
            <ArrowRight className="w-3.5 h-3.5" />
          </Link>
          <Link
            href="/applications"
            className="inline-flex items-center justify-center gap-2 px-4 py-2 rounded-xl bg-white hover:bg-slate-50 border border-slate-200 text-slate-700 text-xs font-semibold transition-colors"
          >
            <span>Verification Workspace</span>
          </Link>
        </div>
      </div>
    </AdminShell>
  );
}