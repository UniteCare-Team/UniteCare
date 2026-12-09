'use client';

import React, { useState } from 'react';
import Link from 'next/link';
import {
  ShieldCheck,
  Building2,
  Users,
  GitFork,
  ArrowRight,
  CheckCircle2,
  Lock,
  Layers,
  Sparkles,
  HeartHandshake,
  FileCheck,
  ChevronDown,
  ChevronUp,
  AlertTriangle,
  Globe2,
  Activity,
  Award,
  Smartphone,
} from 'lucide-react';
import { useLanguage } from '@/context/LanguageContext';

export default function PublicWelcomePage() {
  const { locale, t } = useLanguage();
  const [openFaq, setOpenFaq] = useState<number | null>(0);

  const toggleFaq = (index: number) => {
    setOpenFaq(openFaq === index ? null : index);
  };

  const steps = [
    {
      num: '01',
      title: 'Statutory NGO Application',
      desc: 'Submit your 6-stage compliance dossier online, including Registration Certificate, PAN Card, Bylaws, 12A/80G, and FCRA documentation.',
      badge: 'Step 1: Self-Service',
    },
    {
      num: '02',
      title: 'Platform Due Diligence',
      desc: 'Platform Administrators review statutory documents against regulatory registries, verify designated primary representatives, and perform background checks.',
      badge: 'Step 2: Verification',
    },
    {
      num: '03',
      title: 'Workspace Activation',
      desc: 'Upon administrative approval, your secure multi-owner NGO workspace is provisioned with primary and branch headquarters ready for field coordination.',
      badge: 'Step 3: Governance',
    },
    {
      num: '04',
      title: 'Unified Relief Mobilization',
      desc: 'Deploy grassroots volunteers, manage branch inventories, monitor verified community needs, and coordinate disaster relief with zero resource duplication.',
      badge: 'Step 4: Live Operations',
    },
  ];

  const benefits = [
    {
      icon: GitFork,
      title: 'Multi-Branch Hierarchy',
      desc: 'Structure field hubs, regional clinics, and state headquarters with fine-grained role scopes and operational state controls.',
    },
    {
      icon: ShieldCheck,
      title: 'Decoupled Multi-Ownership',
      desc: 'Appoint concurrent co-owners and audit representation transfers so organizational governance survives leadership transitions.',
    },
    {
      icon: Layers,
      title: 'Resource Grid Coordination',
      desc: 'Gain cross-NGO visibility into disaster relief coverage and inventory supplies without exposing private donor or beneficiary records.',
    },
    {
      icon: Users,
      title: 'Volunteer Deployment',
      desc: 'Mobilize verified volunteers with digital checklists, geo-coordinated assignments, and real-time field task status tracking.',
    },
    {
      icon: Lock,
      title: 'Strict Multi-Tenant Isolation',
      desc: 'Your organization, administrators, branch records, and sensitive beneficiary data remain strictly tenant-isolated and encrypted.',
    },
    {
      icon: FileCheck,
      title: 'Regulatory & Audit Compliance',
      desc: 'Purpose-built for Indian Societies Registration, Trusts Act, and Companies Act Section 8 compliance with immutable audit logging.',
    },
  ];

  const faqs = [
    {
      q: 'Which non-profit organizations are eligible to join UniteCare?',
      a: 'Any non-profit entity legally registered in India under the Societies Registration Act (1860), Indian Trusts Act (1882), or Companies Act Section 8 is eligible. Organizations must possess a valid PAN and official registration certificate.',
    },
    {
      q: 'Why is Platform Admin verification mandatory before accessing the operational workspace?',
      a: 'UniteCare coordinates critical emergency relief resources and volunteer dispatch during national disasters. Independent verification prevents ghost organizations, fraudulent resource hoarding, and misdirection of humanitarian assistance.',
    },
    {
      q: 'What happens after our organization submits its registration application?',
      a: 'You receive an authenticated applicant tracking portal at /applications/[id]. You can monitor your application status (Pending, Under Review, Correction Requested, Approved, or Rejected) in real time. If corrections are requested, you can amend requested fields directly.',
    },
    {
      q: 'Is there any fee or subscription required for NGOs to participate?',
      a: 'No. UniteCare is an open humanitarian disaster response public grid. There are no fees for registered non-profits, branch administrators, or field volunteers.',
    },
    {
      q: 'How does UniteCare protect our organization’s private data?',
      a: 'UniteCare enforces strict multi-tenant boundary isolation at the database, service, and session layers. One NGO’s administrators, branches, and relief metrics can never be viewed or accessed by unauthorized organizations.',
    },
  ];

  return (
    <div className="space-y-24 pb-20">
      {/* Hero Section */}
      <section
        id="mission"
        className="relative pt-14 pb-20 sm:pt-20 sm:pb-24 bg-gradient-to-b from-slate-900 via-slate-900 to-slate-950 text-white overflow-hidden"
      >
        {/* Subtle Decorative Background Depth (non-interactive, no network assets) */}
        <div
          aria-hidden="true"
          className="pointer-events-none absolute inset-0 overflow-hidden"
        >
          <div className="absolute -top-12 left-1/2 -translate-x-1/2 w-[780px] h-[380px] bg-teal-500/12 blur-[120px] rounded-full" />
          <div className="absolute bottom-0 right-1/4 w-[420px] h-[220px] bg-emerald-500/8 blur-[110px] rounded-full" />
          <svg
            className="absolute inset-0 w-full h-full opacity-[0.07] text-teal-300"
            xmlns="http://www.w3.org/2000/svg"
          >
            <defs>
              <pattern
                id="unitecare-hero-grid"
                width="48"
                height="48"
                patternUnits="userSpaceOnUse"
              >
                <path
                  d="M 48 0 L 0 0 0 48"
                  fill="none"
                  stroke="currentColor"
                  strokeWidth="0.75"
                />
                <circle cx="0" cy="0" r="1.5" fill="currentColor" />
              </pattern>
            </defs>
            <rect width="100%" height="100%" fill="url(#unitecare-hero-grid)" />
          </svg>
        </div>

        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 relative z-10">
          <div className="text-center max-w-4xl mx-auto space-y-6">
            {/* Restrained Category Eyebrow (avoids repeating header logo/slogan) */}
            <div className="inline-flex items-center gap-2 px-3.5 py-1 rounded-full bg-teal-950/75 border border-teal-700/50 text-teal-300 text-xs font-semibold">
              <Sparkles className="w-3.5 h-3.5 text-teal-400" />
              <span>
                {locale === 'en'
                  ? "India's Verified Humanitarian Relief Network"
                  : t.public_home_badge}
              </span>
            </div>

            {/* Balanced Headline */}
            <h1 className="text-3xl sm:text-5xl lg:text-[3.25rem] font-extrabold tracking-tight text-white leading-[1.15]">
              {locale === 'en' ? (
                <>
                  Coordinating Disaster Relief with{' '}
                  <span className="sm:whitespace-nowrap text-transparent bg-clip-text bg-gradient-to-r from-teal-400 to-emerald-300">
                    Speed, Integrity &amp; Trust
                  </span>
                </>
              ) : (
                t.public_home_title
              )}
            </h1>

            {/* Subtitle / Mission */}
            <p className="text-base sm:text-lg text-slate-300 leading-relaxed max-w-2xl mx-auto">
              {locale === 'en'
                ? "UniteCare connects verified non-governmental organizations, branch hubs, and grassroots responders into an authoritative, rapid-response disaster grid across India."
                : t.public_home_subtitle}
            </p>

            {/* Clear Primary / Secondary / Tertiary CTA Hierarchy */}
            <div className="pt-3 flex flex-col items-center gap-3.5">
              <div className="w-full sm:w-auto flex flex-col sm:flex-row items-center justify-center gap-3">
                <Link
                  href="/register"
                  data-testid="hero-primary-ngo-cta"
                  className="w-full sm:w-auto inline-flex items-center justify-center gap-2.5 px-7 py-3.5 rounded-xl bg-teal-600 hover:bg-teal-500 text-white font-bold text-sm sm:text-base shadow-lg shadow-teal-950/50 transition-colors group"
                >
                  <Building2 className="w-4 h-4" />
                  <span>{locale === 'en' ? 'Apply as NGO' : t.public_register_cta}</span>
                  <ArrowRight className="w-4 h-4 group-hover:translate-x-0.5 transition-transform" />
                </Link>
                <Link
                  href="/volunteer/apply"
                  data-testid="hero-secondary-volunteer-cta"
                  className="w-full sm:w-auto inline-flex items-center justify-center gap-2.5 px-7 py-3.5 rounded-xl border border-emerald-400/55 bg-slate-800/60 hover:bg-emerald-950/60 hover:border-emerald-400 text-emerald-200 font-semibold text-sm sm:text-base transition-colors group"
                >
                  <Users className="w-4 h-4 text-emerald-300" />
                  <span>Apply as Volunteer</span>
                </Link>
              </div>
              <div className="flex flex-wrap items-center justify-center gap-x-5 gap-y-2 text-xs sm:text-sm">
                <Link
                  href="/login"
                  data-testid="hero-tertiary-signin-cta"
                  className="inline-flex items-center gap-1 text-slate-300 hover:text-teal-300 font-medium underline underline-offset-4 transition-colors"
                >
                  <span>{locale === 'en' ? 'Existing User Sign In' : t.public_login_cta}</span>
                  <ArrowRight className="w-3.5 h-3.5" />
                </Link>
                <span className="text-slate-600 hidden sm:inline" aria-hidden="true">•</span>
                <Link
                  href="/download"
                  className="inline-flex items-center gap-1.5 text-teal-300/90 hover:text-teal-200 font-medium transition-colors"
                >
                  <Smartphone className="w-3.5 h-3.5" />
                  <span>Download Android App (.apk)</span>
                </Link>
              </div>
            </div>

            {/* Distinct Journey Cards */}
            <div className="pt-8 grid grid-cols-1 md:grid-cols-3 gap-4 text-left">
              <Link
                href="/register"
                className="rounded-2xl bg-slate-800/70 hover:bg-slate-800 border border-slate-700/80 hover:border-teal-500/60 p-5 transition-all"
              >
                <div className="flex items-center gap-2 text-teal-400 text-xs font-bold uppercase tracking-wider mb-1.5">
                  <Building2 className="w-4 h-4" />
                  <span>Organizations</span>
                </div>
                <h2 className="text-base font-bold text-white">Apply as an NGO</h2>
                <p className="text-xs text-slate-300 mt-1.5 leading-relaxed">
                  Register your non-profit organization with statutory documents (PAN, Registration Certificate, 12A/80G) for Platform Admin verification.
                </p>
              </Link>

              <Link
                href="/volunteer/apply"
                className="rounded-2xl bg-slate-800/70 hover:bg-slate-800 border border-slate-700/80 hover:border-emerald-500/60 p-5 transition-all"
              >
                <div className="flex items-center gap-2 text-emerald-400 text-xs font-bold uppercase tracking-wider mb-1.5">
                  <Users className="w-4 h-4" />
                  <span>Volunteers</span>
                </div>
                <h2 className="text-base font-bold text-white">Apply as a Volunteer</h2>
                <p className="text-xs text-slate-300 mt-1.5 leading-relaxed">
                  Select a verified NGO in West Bengal or across India, submit your volunteer profile &amp; ID documents without creating a password, and sign in on Android with OTP once approved.
                </p>
              </Link>

              <div className="rounded-2xl bg-slate-800/70 border border-slate-700/80 p-5 flex flex-col justify-between">
                <div>
                  <div className="flex items-center gap-2 text-sky-400 text-xs font-bold uppercase tracking-wider mb-1.5">
                    <ShieldCheck className="w-4 h-4" />
                    <span>Existing Members &amp; Applicants</span>
                  </div>
                  <h2 className="text-base font-bold text-white">Sign In or Track Status</h2>
                  <p className="text-xs text-slate-300 mt-1.5 leading-relaxed">
                    Access your NGO workspace, track a submitted volunteer application, or accept a volunteer invitation code.
                  </p>
                </div>
                <div className="pt-3 flex flex-wrap gap-2 text-xs font-semibold">
                  <Link href="/login" className="text-sky-300 hover:text-sky-200 underline">
                    Sign In
                  </Link>
                  <span className="text-slate-600">•</span>
                  <Link href="/volunteer/status" className="text-emerald-300 hover:text-emerald-200 underline">
                    Track Volunteer Status
                  </Link>
                  <span className="text-slate-600">•</span>
                  <Link href="/volunteer/invite" className="text-teal-300 hover:text-teal-200 underline">
                    Accept Invite
                  </Link>
                  <span className="text-slate-600">•</span>
                  <Link href="/download" className="text-teal-300 hover:text-teal-200 underline inline-flex items-center gap-1">
                    <Smartphone className="w-3 h-3" />
                    <span>Android App</span>
                  </Link>
                </div>
              </div>
            </div>

            {/* Trust Highlights */}
            <div className="pt-10 grid grid-cols-2 md:grid-cols-4 gap-4 text-xs font-medium text-slate-400 border-t border-slate-800/80 mt-10">
              <div className="flex items-center justify-center gap-1.5">
                <CheckCircle2 className="w-4 h-4 text-teal-400" />
                <span>Statutory Verification</span>
              </div>
              <div className="flex items-center justify-center gap-1.5">
                <Lock className="w-4 h-4 text-teal-400" />
                <span>Multi-Tenant Isolated</span>
              </div>
              <div className="flex items-center justify-center gap-1.5">
                <Building2 className="w-4 h-4 text-teal-400" />
                <span>Branch Lifecycle Core</span>
              </div>
              <div className="flex items-center justify-center gap-1.5">
                <ShieldCheck className="w-4 h-4 text-teal-400" />
                <span>Decoupled Governance</span>
              </div>
            </div>
          </div>
        </div>
      </section>

      {/* How It Works Section */}
      <section id="how-it-works" className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 pt-4">
        <div className="text-center max-w-2xl mx-auto mb-14">
          <span className="text-xs font-bold uppercase tracking-wider text-teal-600 bg-teal-50 border border-teal-200 px-3 py-1 rounded-full">
            Streamlined Journey
          </span>
          <h2 className="text-2xl sm:text-3xl font-extrabold text-slate-900 mt-3">
            How UniteCare Works for Non-Profits
          </h2>
          <p className="text-sm text-slate-600 mt-2">
            From initial registration to operational field mobilization — structured for regulatory due diligence and emergency agility.
          </p>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-6">
          {steps.map((s) => (
            <div
              key={s.num}
              className="bg-white rounded-2xl border border-slate-200 p-6 shadow-sm hover:shadow-md transition-shadow relative flex flex-col justify-between"
            >
              <div>
                <div className="flex items-center justify-between mb-4">
                  <span className="text-3xl font-extrabold text-teal-600/30">{s.num}</span>
                  <span className="text-[11px] font-semibold text-slate-500 bg-slate-100 px-2 py-0.5 rounded-full">
                    {s.badge}
                  </span>
                </div>
                <h3 className="text-base font-bold text-slate-900 mb-2">{s.title}</h3>
                <p className="text-xs sm:text-sm text-slate-600 leading-relaxed">{s.desc}</p>
              </div>
            </div>
          ))}
        </div>
      </section>

      {/* NGO Coordination & Resource Management Benefits */}
      <section id="benefits" className="bg-slate-100/70 py-20 border-y border-slate-200">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8">
          <div className="text-center max-w-2xl mx-auto mb-14">
            <span className="text-xs font-bold uppercase tracking-wider text-teal-600 bg-teal-50 border border-teal-200 px-3 py-1 rounded-full">
              Enterprise Non-Profit Capabilities
            </span>
            <h2 className="text-2xl sm:text-3xl font-extrabold text-slate-900 mt-3">
              Built for Complex Humanitarian Coordination
            </h2>
            <p className="text-sm text-slate-600 mt-2">
              UniteCare solves non-profit scaling challenges by unifying governance, branch management, and emergency response into one resilient architecture.
            </p>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-6">
            {benefits.map((b) => {
              const Icon = b.icon;
              return (
                <div
                  key={b.title}
                  className="bg-white rounded-xl border border-slate-200 p-6 shadow-sm hover:border-teal-300 transition-colors"
                >
                  <div className="w-10 h-10 rounded-lg bg-teal-50 text-teal-600 flex items-center justify-center mb-4">
                    <Icon className="w-5 h-5" />
                  </div>
                  <h3 className="text-base font-bold text-slate-900 mb-2">{b.title}</h3>
                  <p className="text-xs sm:text-sm text-slate-600 leading-relaxed">{b.desc}</p>
                </div>
              );
            })}
          </div>
        </div>
      </section>

      {/* Volunteer & Community Impact Section */}
      <section id="impact" className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8">
        <div className="bg-gradient-to-br from-slate-900 to-slate-800 text-white rounded-3xl p-8 sm:p-14 shadow-xl border border-slate-800">
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-10 items-center">
            <div className="space-y-6">
              <span className="text-xs font-bold uppercase tracking-wider text-teal-400 bg-teal-950/80 border border-teal-800/80 px-3 py-1 rounded-full">
                Grassroots Impact
              </span>
              <h2 className="text-2xl sm:text-4xl font-extrabold text-white leading-tight">
                Empowering Volunteers, Rescuing Communities
              </h2>
              <p className="text-sm sm:text-base text-slate-300 leading-relaxed">
                When disaster strikes, spontaneous relief often leads to overlapping deliveries in accessible areas while remote shelters remain starved of supplies. UniteCare creates live, synchronized situational awareness.
              </p>
              <div className="space-y-3 pt-2 text-sm text-slate-200">
                <div className="flex items-start gap-3">
                  <CheckCircle2 className="w-5 h-5 text-teal-400 shrink-0 mt-0.5" />
                  <span>
                    <strong>Direct Need-to-Kit Matching:</strong> Relief packages dispatched against verified, geo-tagged community needs.
                  </span>
                </div>
                <div className="flex items-start gap-3">
                  <CheckCircle2 className="w-5 h-5 text-teal-400 shrink-0 mt-0.5" />
                  <span>
                    <strong>Verified Volunteer Mobilization:</strong> Volunteers onboarded via mobile OTP and coordinated with safety guidelines.
                  </span>
                </div>
                <div className="flex items-start gap-3">
                  <CheckCircle2 className="w-5 h-5 text-teal-400 shrink-0 mt-0.5" />
                  <span>
                    <strong>Zero-Duplication Assurance:</strong> Real-time visibility prevents aid stockpiling and ensures equitable distribution.
                  </span>
                </div>
              </div>
            </div>

            <div className="bg-slate-800/80 border border-slate-700/80 rounded-2xl p-6 sm:p-8 space-y-5">
              <h3 className="text-lg font-bold text-white flex items-center gap-2">
                <HeartHandshake className="w-5 h-5 text-teal-400" />
                <span>The UniteCare Difference</span>
              </h3>
              <div className="space-y-4 text-xs sm:text-sm text-slate-300">
                <div className="p-4 rounded-xl bg-slate-900/80 border border-slate-700/50">
                  <p className="font-semibold text-white">Traditional Disaster Relief</p>
                  <p className="text-slate-400 mt-1">
                    Uncoordinated independent relief camps, delayed communications, duplicated food packets, and unknown supply deficits in remote areas.
                  </p>
                </div>
                <div className="p-4 rounded-xl bg-teal-950/40 border border-teal-800/60">
                  <p className="font-semibold text-teal-300">UniteCare Coordinated Grid</p>
                  <p className="text-teal-200/90 mt-1">
                    Verified NGO branches, digitized inventory, single pane-of-glass coordination, and audited volunteer task allocations.
                  </p>
                </div>
              </div>
            </div>
          </div>
        </div>
      </section>

      {/* Transparency, Accountability & Trust Section */}
      <section id="trust" className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8">
        <div className="text-center max-w-2xl mx-auto mb-14">
          <span className="text-xs font-bold uppercase tracking-wider text-teal-600 bg-teal-50 border border-teal-200 px-3 py-1 rounded-full">
            Institutional Integrity
          </span>
          <h2 className="text-2xl sm:text-3xl font-extrabold text-slate-900 mt-3">
            Transparency, Accountability & Trust
          </h2>
          <p className="text-sm text-slate-600 mt-2">
            Enterprise-grade governance rules engineered into every API endpoint and organizational entity.
          </p>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-3 gap-6">
          <div className="bg-white rounded-2xl border border-slate-200 p-6 shadow-sm">
            <div className="w-10 h-10 rounded-lg bg-teal-50 text-teal-600 flex items-center justify-center mb-4">
              <Award className="w-5 h-5" />
            </div>
            <h3 className="text-base font-bold text-slate-900 mb-2">Anti-Ghost NGO Protection</h3>
            <p className="text-xs sm:text-sm text-slate-600 leading-relaxed">
              Every applicant undergoes administrative review of statutory certificates (PAN, 12A/80G, FCRA) before receiving platform clearance. Unverified organizations are barred from operational privileges.
            </p>
          </div>

          <div className="bg-white rounded-2xl border border-slate-200 p-6 shadow-sm">
            <div className="w-10 h-10 rounded-lg bg-sky-50 text-sky-600 flex items-center justify-center mb-4">
              <Lock className="w-5 h-5" />
            </div>
            <h3 className="text-base font-bold text-slate-900 mb-2">Cryptographic Token Security</h3>
            <p className="text-xs sm:text-sm text-slate-600 leading-relaxed">
              Invitation and verification tokens are generated using 32-byte cryptographically secure random bytes, hashed with SHA-256 before storage, and automatically rotated on resend.
            </p>
          </div>

          <div className="bg-white rounded-2xl border border-slate-200 p-6 shadow-sm">
            <div className="w-10 h-10 rounded-lg bg-emerald-50 text-emerald-600 flex items-center justify-center mb-4">
              <FileCheck className="w-5 h-5" />
            </div>
            <h3 className="text-base font-bold text-slate-900 mb-2">Immutable Audit Trails</h3>
            <p className="text-xs sm:text-sm text-slate-600 leading-relaxed">
              Every organizational transition, branch operational status change, co-owner appointment, and administrative grant is recorded in tamper-evident security audit logs.
            </p>
          </div>
        </div>
      </section>

      {/* FAQ Accordion Section */}
      <section id="faq" className="max-w-4xl mx-auto px-4 sm:px-6 lg:px-8">
        <div className="text-center mb-12">
          <span className="text-xs font-bold uppercase tracking-wider text-teal-600 bg-teal-50 border border-teal-200 px-3 py-1 rounded-full">
            Frequently Asked Questions
          </span>
          <h2 className="text-2xl sm:text-3xl font-extrabold text-slate-900 mt-3">
            Common Inquiries for Non-Profits
          </h2>
        </div>

        <div className="space-y-4">
          {faqs.map((faq, idx) => (
            <div
              key={idx}
              className="bg-white border border-slate-200 rounded-xl overflow-hidden shadow-sm transition-all"
            >
              <button
                type="button"
                onClick={() => toggleFaq(idx)}
                className="w-full px-6 py-4 text-left font-bold text-slate-900 flex items-center justify-between gap-4 hover:bg-slate-50 transition-colors text-sm sm:text-base"
              >
                <span>{faq.q}</span>
                {openFaq === idx ? (
                  <ChevronUp className="w-4 h-4 text-teal-600 shrink-0" />
                ) : (
                  <ChevronDown className="w-4 h-4 text-slate-400 shrink-0" />
                )}
              </button>
              {openFaq === idx && (
                <div className="px-6 pb-5 pt-1 text-xs sm:text-sm text-slate-600 leading-relaxed border-t border-slate-100">
                  {faq.a}
                </div>
              )}
            </div>
          ))}
        </div>
      </section>

      {/* Final Call to Action Banner */}
      <section className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8">
        <div className="bg-gradient-to-r from-teal-700 via-teal-600 to-emerald-600 rounded-3xl p-8 sm:p-14 text-white text-center shadow-xl space-y-6">
          <h2 className="text-2xl sm:text-4xl font-extrabold tracking-tight">
            Ready to Join the National Humanitarian Grid?
          </h2>
          <p className="text-sm sm:text-base text-teal-100 max-w-xl mx-auto leading-relaxed">
            Begin your non-profit statutory verification today. Connect your team, configure your branches, and ensure your community is prepared when disaster strikes.
          </p>
          <div className="pt-2 flex flex-col sm:flex-row items-center justify-center gap-4">
            <Link
              href="/register"
              className="w-full sm:w-auto inline-flex items-center justify-center gap-2 px-8 py-3.5 rounded-xl bg-slate-900 hover:bg-slate-950 text-white font-bold text-sm sm:text-base shadow-lg transition-colors"
            >
              <span>Start NGO Application</span>
              <ArrowRight className="w-4 h-4" />
            </Link>
            <Link
              href="/login"
              className="w-full sm:w-auto inline-flex items-center justify-center gap-2 px-8 py-3.5 rounded-xl bg-white/10 hover:bg-white/20 text-white border border-white/20 font-semibold text-sm sm:text-base transition-colors"
            >
              <span>Existing NGO Sign In</span>
            </Link>
          </div>
        </div>
      </section>
    </div>
  );
}
