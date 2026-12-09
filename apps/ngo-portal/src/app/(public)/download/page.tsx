'use client';

import React, { useEffect, useState } from 'react';
import Link from 'next/link';
import {
  CheckCircle2,
  Download,
  ExternalLink,
  Globe,
  Info,
  ShieldCheck,
  Smartphone,
  AlertTriangle,
  ArrowRight,
  RefreshCw,
} from 'lucide-react';
import {
  ANDROID_APPLICATION_ID,
  fetchLatestAndroidRelease,
  GITHUB_RELEASES_PAGE_URL,
  type AndroidReleaseResolution,
} from '@/lib/android-release';
import { BrandIconBadge, UNITECARE_SLOGAN } from '@/components/BrandLogo';

export default function AndroidDownloadPage() {
  const [release, setRelease] = useState<AndroidReleaseResolution | null>(null);
  const [loading, setLoading] = useState(true);

  const loadRelease = async () => {
    setLoading(true);
    const resolved = await fetchLatestAndroidRelease();
    setRelease(resolved);
    setLoading(false);
  };

  useEffect(() => {
    void loadRelease();
  }, []);

  return (
    <div className="bg-gradient-to-b from-slate-900 via-slate-900 to-slate-50">
      {/* Hero Section */}
      <section className="max-w-4xl mx-auto px-4 sm:px-6 lg:px-8 pt-12 pb-16 text-white">
        <div className="flex flex-wrap items-center gap-3 mb-6">
          <BrandIconBadge size="lg" onDark />
          <div>
            <div className="inline-flex items-center gap-2 px-3 py-1 rounded-full bg-teal-500/15 border border-teal-400/30 text-teal-300 text-xs font-semibold">
              <Smartphone className="w-3.5 h-3.5" />
              <span>Official Android Release · {ANDROID_APPLICATION_ID}</span>
            </div>
            <p className="text-xs text-teal-200/90 font-medium mt-1.5">
              {UNITECARE_SLOGAN}
            </p>
          </div>
        </div>

        <h1 className="text-3xl sm:text-5xl font-extrabold tracking-tight leading-tight">
          UniteCare Field for Android
        </h1>
        <p className="mt-4 text-slate-300 text-base sm:text-lg max-w-2xl leading-relaxed">
          The official mobile app for NGO Volunteers, Field Workers, Independent Social Workers,
          and Field Reporters. Capture community needs offline, attach private field evidence,
          and coordinate verified humanitarian relief securely.
        </p>

        {/* Download Card */}
        <div className="mt-8 bg-white text-slate-900 rounded-2xl shadow-xl border border-slate-200 p-6 sm:p-8">
          {loading ? (
            <div className="flex items-center gap-3 text-slate-600 py-4">
              <RefreshCw className="w-5 h-5 animate-spin text-teal-600" />
              <span className="text-sm font-medium">Checking latest signed Android release…</span>
            </div>
          ) : release?.status === 'available' ? (
            <div>
              <div className="flex flex-wrap items-center justify-between gap-4 pb-5 border-b border-slate-100">
                <div>
                  <div className="inline-flex items-center gap-1.5 text-emerald-700 bg-emerald-50 border border-emerald-200 px-2.5 py-0.5 rounded-full text-xs font-semibold mb-2">
                    <CheckCircle2 className="w-3.5 h-3.5" />
                    <span>Signed Release Available</span>
                  </div>
                  <h2 className="text-xl font-bold text-slate-900">
                    UniteCare Field v{release.version}
                  </h2>
                  <p className="text-sm text-slate-500 mt-0.5">
                    File: <span className="font-mono text-slate-700">{release.fileName}</span> · Size:{' '}
                    <span className="font-semibold text-slate-700">{release.fileSizeFormatted}</span>
                    {release.publishedAt
                      ? ` · Released ${new Date(release.publishedAt).toLocaleDateString()}`
                      : ''}
                  </p>
                </div>

                <a
                  href={release.stableDownloadUrl}
                  download={release.fileName}
                  data-testid="apk-download-cta"
                  className="w-full sm:w-auto inline-flex items-center justify-center gap-2.5 px-6 py-4 rounded-xl bg-teal-600 hover:bg-teal-700 text-white font-bold text-base shadow-lg shadow-teal-600/20 transition-colors"
                >
                  <Download className="w-5 h-5" />
                  <span>Download for Android (.apk)</span>
                </a>
              </div>

              <div className="mt-4 flex flex-wrap items-center gap-3 text-xs text-slate-500">
                <span>Requires Android 8.0+ (API 26+)</span>
                <span>•</span>
                <span>Tag: <code className="font-mono text-slate-700">{release.tagName}</code></span>
                <span>•</span>
                <span>Package: {ANDROID_APPLICATION_ID}</span>
                {release.checksumUrl ? (
                  <>
                    <span>•</span>
                    <a
                      href={release.checksumUrl}
                      target="_blank"
                      rel="noopener noreferrer"
                      className="text-teal-700 hover:underline inline-flex items-center gap-1 font-medium"
                    >
                      SHA-256 Checksum <ExternalLink className="w-3 h-3" />
                    </a>
                  </>
                ) : null}
                <span>•</span>
                <a
                  href={release.releasePageUrl}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="text-teal-700 hover:underline inline-flex items-center gap-1 font-medium"
                >
                  Release Notes <ExternalLink className="w-3 h-3" />
                </a>
                <button
                  type="button"
                  onClick={() => void loadRelease()}
                  className="ml-auto inline-flex items-center gap-1 text-slate-600 hover:text-teal-700 font-medium"
                >
                  <RefreshCw className="w-3 h-3" />
                  <span>Refresh</span>
                </button>
              </div>
            </div>
          ) : (
            <div className="space-y-4">
              <div className="flex items-start gap-3 p-4 rounded-xl bg-amber-50 border border-amber-200 text-amber-900">
                <AlertTriangle className="w-5 h-5 text-amber-600 shrink-0 mt-0.5" />
                <div className="text-sm">
                  <p className="font-bold">Signed Android APK release is pending publication</p>
                  <p className="mt-1 text-amber-800">
                    {release?.reason ||
                      'A signed release APK will appear here automatically as soon as the release workflow publishes it.'}
                  </p>
                </div>
              </div>

              <div className="flex flex-wrap gap-3">
                <button
                  type="button"
                  onClick={() => void loadRelease()}
                  className="inline-flex items-center gap-2 px-4 py-2.5 rounded-xl border border-slate-300 text-slate-700 hover:bg-slate-50 text-sm font-semibold"
                >
                  <RefreshCw className="w-4 h-4" />
                  <span>Check again</span>
                </button>
                <a
                  href={GITHUB_RELEASES_PAGE_URL}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="inline-flex items-center gap-2 px-4 py-2.5 rounded-xl border border-teal-200 bg-teal-50 text-teal-800 hover:bg-teal-100 text-sm font-semibold"
                >
                  <span>View GitHub Releases</span>
                  <ExternalLink className="w-4 h-4" />
                </a>
              </div>
            </div>
          )}
        </div>
      </section>

      {/* Installation Steps & Web Fallback */}
      <section className="max-w-4xl mx-auto px-4 sm:px-6 lg:px-8 pb-16 space-y-6">
        <div className="bg-white rounded-2xl border border-slate-200 p-6 sm:p-8 shadow-sm">
          <h2 className="text-xl font-bold text-slate-900 flex items-center gap-2">
            <Info className="w-5 h-5 text-teal-600" />
            <span>How to install on Android</span>
          </h2>

          <ol className="mt-5 space-y-4 text-sm text-slate-700">
            <li className="flex gap-3">
              <span className="w-6 h-6 rounded-full bg-teal-100 text-teal-800 font-bold flex items-center justify-center shrink-0">
                1
              </span>
              <div>
                <p className="font-semibold text-slate-900">Download the APK file</p>
                <p className="text-slate-600 mt-0.5">
                  Tap <strong>Download for Android (.apk)</strong> above in Chrome or your Android
                  browser. If Android warns that the file might be harmful because it is outside
                  Google Play, tap <strong>Download anyway</strong>.
                </p>
              </div>
            </li>
            <li className="flex gap-3">
              <span className="w-6 h-6 rounded-full bg-teal-100 text-teal-800 font-bold flex items-center justify-center shrink-0">
                2
              </span>
              <div>
                <p className="font-semibold text-slate-900">
                  Allow installation from your browser (one-time Android permission)
                </p>
                <p className="text-slate-600 mt-0.5">
                  Open the downloaded <code className="px-1.5 py-0.5 bg-slate-100 rounded text-xs">unitecare-android.apk</code> file.
                  If prompted, tap <strong>Settings → Allow from this source</strong> for your
                  browser, then go back and tap <strong>Install</strong>.
                </p>
              </div>
            </li>
            <li className="flex gap-3">
              <span className="w-6 h-6 rounded-full bg-teal-100 text-teal-800 font-bold flex items-center justify-center shrink-0">
                3
              </span>
              <div>
                <p className="font-semibold text-slate-900">Open UniteCare Field and sign in</p>
                <p className="text-slate-600 mt-0.5">
                  Launch <strong>UniteCare Field</strong> from your home screen and sign in with
                  your registered phone number. No Expo Go, QR code, or developer setup is needed.
                </p>
              </div>
            </li>
          </ol>

          <div className="mt-6 p-4 rounded-xl bg-slate-50 border border-slate-200 flex items-start gap-3 text-xs text-slate-600">
            <ShieldCheck className="w-4 h-4 text-teal-600 shrink-0 mt-0.5" />
            <p>
              <strong>Privacy &amp; security:</strong> UniteCare Field stores your session in
              Android encrypted keystore storage, never runs continuous background GPS tracking,
              and uploads private field evidence only after you explicitly confirm submission.
            </p>
          </div>
        </div>

        {/* Web Fallback Card */}
        <div className="bg-white rounded-2xl border border-slate-200 p-6 sm:p-8 shadow-sm">
          <h2 className="text-xl font-bold text-slate-900 flex items-center gap-2">
            <Globe className="w-5 h-5 text-teal-600" />
            <span>Using iOS or can&apos;t install an APK?</span>
          </h2>
          <p className="mt-2 text-sm text-slate-600 leading-relaxed">
            You can access UniteCare directly in your browser using the live UniteCare Web Portal
            for NGO onboarding, membership requests, Needs Officer review, and coordination.
          </p>
          <div className="mt-5 flex flex-wrap gap-3">
            <Link
              href="/login"
              className="inline-flex items-center gap-2 px-5 py-3 rounded-xl bg-slate-900 hover:bg-slate-800 text-white text-sm font-semibold transition-colors"
            >
              <span>Open UniteCare Web Portal</span>
              <ArrowRight className="w-4 h-4" />
            </Link>
            <Link
              href="/register"
              className="inline-flex items-center gap-2 px-5 py-3 rounded-xl border border-slate-300 hover:bg-slate-50 text-slate-800 text-sm font-semibold transition-colors"
            >
              <span>Join an NGO / Register</span>
            </Link>
          </div>
        </div>
      </section>
    </div>
  );
}
