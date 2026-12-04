'use client';

import React, { useEffect, useState, useCallback, useMemo } from 'react';
import Link from 'next/link';
import { Award, RefreshCw, ShieldCheck, ArrowLeft, CheckCircle2 } from 'lucide-react';
import type { NgoDashboardResponse } from '@unitecare/api-client';
import { useAuth } from '@/lib/auth-context';
import { useLanguage } from '@/context/LanguageContext';
import { apiClient } from '@/lib/api';

function formatDisplayDate(iso?: string | null): string {
  if (!iso) return '—';
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return '—';
  return d.toLocaleDateString('en-IN', {
    day: 'numeric',
    month: 'short',
    year: 'numeric',
  });
}

type CategoryFilter = 'all' | 'verification' | 'compliance' | 'infrastructure' | 'team' | 'activity';

export default function AchievementsPage() {
  const { organization, dashboard: contextDashboard } = useAuth();
  const { t } = useLanguage();
  const [dashboard, setDashboard] = useState<NgoDashboardResponse | null>(
    contextDashboard ?? null
  );
  const [loading, setLoading] = useState(false);
  const [selectedCategory, setSelectedCategory] = useState<CategoryFilter>('all');

  const fetchDashboard = useCallback(async () => {
    if (!organization?.id) return;
    if (typeof apiClient.getOrganizationDashboard !== 'function') return;
    setLoading(true);
    try {
      const data = await apiClient.getOrganizationDashboard(organization.id);
      if (data) {
        setDashboard(data);
      }
    } catch {
      // Keep fallback from auth context
    } finally {
      setLoading(false);
    }
  }, [organization?.id]);

  useEffect(() => {
    if (contextDashboard) {
      setDashboard(contextDashboard);
    }
  }, [contextDashboard]);

  useEffect(() => {
    fetchDashboard();
  }, [fetchDashboard]);

  const achievements = useMemo(() => dashboard?.achievements ?? [], [dashboard]);

  const filteredAchievements = useMemo(() => {
    if (selectedCategory === 'all') return achievements;
    return achievements.filter((item) => item.category === selectedCategory);
  }, [achievements, selectedCategory]);

  const categoryLabels: Record<CategoryFilter, string> = {
    all: t.achievements_filter_all || 'All Milestones',
    verification: t.achievements_cat_verification || 'Verification',
    compliance: t.achievements_cat_compliance || 'Compliance',
    infrastructure: t.achievements_cat_infrastructure || 'Infrastructure',
    team: t.achievements_cat_team || 'Team & Governance',
    activity: t.achievements_cat_activity || 'Operational Activity',
  };

  const categories: CategoryFilter[] = [
    'all',
    'verification',
    'compliance',
    'infrastructure',
    'team',
    'activity',
  ];

  const orgName =
    dashboard?.organization?.display_name ||
    dashboard?.organization?.name ||
    organization?.display_name ||
    organization?.name ||
    '';

  return (
    <div className="space-y-6 max-w-7xl mx-auto" data-testid="achievements-page">
      {/* Header */}
      <div className="bg-white rounded-2xl border border-slate-200 p-6 shadow-sm flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
        <div className="space-y-1.5">
          <Link
            href="/overview"
            className="inline-flex items-center gap-1 text-xs font-semibold text-teal-700 hover:text-teal-800"
          >
            <ArrowLeft className="w-3.5 h-3.5" />
            <span>{t.nav_overview || 'Overview'}</span>
          </Link>
          <div className="flex items-center gap-2.5">
            <div className="w-10 h-10 rounded-xl bg-amber-50 border border-amber-200 text-amber-600 flex items-center justify-center shrink-0">
              <Award className="w-5 h-5" />
            </div>
            <div>
              <h1 className="text-2xl font-bold text-slate-900">
                {t.achievements_title || 'Verified Achievements & Milestones'}
              </h1>
              <p className="text-sm text-slate-500">
                {t.achievements_subtitle ||
                  'Strictly data-backed organizational milestones derived from verified UniteCare records.'}
                {orgName ? ` • ${orgName}` : ''}
              </p>
            </div>
          </div>
        </div>

        <div className="flex items-center gap-3 shrink-0">
          <div className="px-4 py-2 rounded-xl bg-emerald-50 border border-emerald-200 text-right">
            <span className="block text-[10px] font-bold uppercase tracking-wider text-emerald-700">
              {t.achievements_total_earned || 'Verified Milestones Earned'}
            </span>
            <span className="text-lg font-extrabold text-emerald-900" data-testid="achievements-count">
              {achievements.length}
            </span>
          </div>
          <button
            type="button"
            onClick={fetchDashboard}
            disabled={loading}
            className="inline-flex items-center gap-1.5 px-3.5 py-2.5 rounded-lg border border-slate-300 bg-white hover:bg-slate-50 text-xs font-semibold text-slate-700 shadow-sm disabled:opacity-50"
          >
            <RefreshCw className={`w-3.5 h-3.5 ${loading ? 'animate-spin' : ''}`} />
            <span>{t.refresh || 'Refresh'}</span>
          </button>
        </div>
      </div>

      {/* Provenance / Integrity Notice */}
      <div className="p-4 rounded-xl bg-teal-50/70 border border-teal-200 text-xs text-teal-900 flex items-start gap-2.5">
        <ShieldCheck className="w-4 h-4 text-teal-700 shrink-0 mt-0.5" />
        <p>
          {t.achievements_integrity_note ||
            'Every milestone shown here is computed directly from persisted verification, branch, membership, and activity records.'}
        </p>
      </div>

      {/* Category Filter Pills */}
      <div className="flex flex-wrap items-center gap-2" role="tablist" aria-label="Achievement categories">
        {categories.map((cat) => {
          const count =
            cat === 'all'
              ? achievements.length
              : achievements.filter((item) => item.category === cat).length;
          return (
            <button
              key={cat}
              type="button"
              role="tab"
              aria-selected={selectedCategory === cat}
              onClick={() => setSelectedCategory(cat)}
              className={`inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded-full text-xs font-semibold border transition-colors ${
                selectedCategory === cat
                  ? 'bg-teal-600 text-white border-teal-600 shadow-sm'
                  : 'bg-white text-slate-700 border-slate-200 hover:bg-slate-50'
              }`}
            >
              <span>{categoryLabels[cat]}</span>
              <span
                className={`px-1.5 py-0.5 rounded-full text-[10px] font-bold ${
                  selectedCategory === cat
                    ? 'bg-teal-700 text-white'
                    : 'bg-slate-100 text-slate-600'
                }`}
              >
                {count}
              </span>
            </button>
          );
        })}
      </div>

      {/* Achievements Grid */}
      <section
        data-testid="verified-achievements-section"
        className="bg-white rounded-2xl border border-slate-200 p-6 shadow-sm"
      >
        {filteredAchievements.length === 0 ? (
          <div
            data-testid="achievements-empty-state"
            className="p-8 rounded-xl bg-slate-50 border border-dashed border-slate-300 text-center space-y-2"
          >
            <Award className="w-8 h-8 text-slate-400 mx-auto" />
            <h2 className="text-sm font-bold text-slate-800">
              {t.achievements_empty_title || 'No Verified Achievements Yet'}
            </h2>
            <p className="text-xs text-slate-600 max-w-xl mx-auto">
              {dashboard?.achievements_empty_message ||
                t.achievements_empty_desc ||
                'Verified milestones unlock automatically as your organization completes verification, activates branches, and grows its authorized team.'}
            </p>
          </div>
        ) : (
          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
            {filteredAchievements.map((item) => (
              <article
                key={item.key}
                data-testid={`achievement-card-${item.key}`}
                className="p-5 rounded-xl border border-slate-200 bg-slate-50/60 hover:border-teal-300 transition-colors flex flex-col justify-between gap-4"
              >
                <div className="space-y-2">
                  <div className="flex items-center justify-between gap-2">
                    <span className="inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full text-[10px] font-bold uppercase tracking-wider bg-teal-50 text-teal-800 border border-teal-200">
                      <CheckCircle2 className="w-3 h-3 text-teal-600" />
                      <span>{categoryLabels[item.category as CategoryFilter] || item.category}</span>
                    </span>
                    {item.metric_value && (
                      <span className="text-xs font-bold text-emerald-700">{item.metric_value}</span>
                    )}
                  </div>
                  <h2 className="text-sm font-bold text-slate-900">{item.title}</h2>
                  <p className="text-xs text-slate-600 leading-relaxed">{item.description}</p>
                </div>

                <div className="pt-3 border-t border-slate-200/80 flex items-center justify-between text-[11px] text-slate-500">
                  <span>
                    {t.achievements_achieved_on || 'Achieved'} {formatDisplayDate(item.achieved_at)}
                  </span>
                  <span className="font-mono text-[10px] text-slate-400" title={t.achievements_source_label || 'Verified Record'}>
                    {item.source_record_type}
                  </span>
                </div>
              </article>
            ))}
          </div>
        )}
      </section>
    </div>
  );
}
