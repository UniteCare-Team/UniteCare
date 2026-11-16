'use client';

import React from 'react';
import {
  Target,
  HeartHandshake,
  Stethoscope,
  Utensils,
  GraduationCap,
  Home,
  Users,
  Trees,
  Briefcase,
  Check,
  Plus,
} from 'lucide-react';
import { useLanguage } from '@/context/LanguageContext';

export interface Step3Data {
  missionStatement: string;
  assistanceCategories: string[];
  areasOfOperation: string[];
}

interface Step3OperationalOverviewProps {
  data: Step3Data;
  onChange: (field: keyof Step3Data, value: any) => void;
  errors: Partial<Record<keyof Step3Data, string>>;
}

const SECTOR_OPTIONS = [
  {
    id: 'disaster_relief',
    name: 'Disaster & Emergency Relief',
    desc: 'Rapid flood, cyclone, and emergency field crisis response.',
    icon: HeartHandshake,
  },
  {
    id: 'healthcare',
    name: 'Healthcare & Medical Relief',
    desc: 'Mobile medical camps, medicines, and first-aid missions.',
    icon: Stethoscope,
  },
  {
    id: 'food_nutrition',
    name: 'Food Security & Nutrition',
    desc: 'Dry ration kits, community kitchens, and nutrition drives.',
    icon: Utensils,
  },
  {
    id: 'education',
    name: 'Child Education & Literacy',
    desc: 'Non-formal learning centers, books, and scholarship aid.',
    icon: GraduationCap,
  },
  {
    id: 'shelter',
    name: 'Emergency Shelter & Housing',
    desc: 'Temporary tarpaulins, reconstruction, and safe havens.',
    icon: Home,
  },
  {
    id: 'women_empowerment',
    name: 'Women & Child Welfare',
    desc: 'Protection shelters, maternal nutrition, and self-help groups.',
    icon: Users,
  },
  {
    id: 'environment',
    name: 'Environment & Climate Resilience',
    desc: 'Afforestation, mangrove preservation, and eco-restoration.',
    icon: Trees,
  },
  {
    id: 'livelihood',
    name: 'Livelihood & Skill Training',
    desc: 'Vocational training, micro-grants, and artisan support.',
    icon: Briefcase,
  },
];

const AVAILABLE_DISTRICTS = [
  'Kolkata',
  'Howrah',
  'North 24 Parganas',
  'South 24 Parganas',
  'Hooghly',
  'Nadia',
  'Sundarbans',
  'Purba Medinipur',
  'Paschim Medinipur',
  'Murshidabad',
  'Malda',
  'Darjeeling',
  'Jalpaiguri',
  'Birbhum',
  'Bankura',
  'Purulia',
];

export function Step3OperationalOverview({
  data,
  onChange,
  errors,
}: Step3OperationalOverviewProps) {
  const { t: rawT } = useLanguage();
  const t = rawT as any;

  const toggleCategory = (id: string) => {
    const current = [...data.assistanceCategories];
    const index = current.indexOf(id);
    if (index > -1) {
      current.splice(index, 1);
    } else {
      current.push(id);
    }
    onChange('assistanceCategories', current);
  };

  const toggleDistrict = (district: string) => {
    const current = [...data.areasOfOperation];
    const index = current.indexOf(district);
    if (index > -1) {
      current.splice(index, 1);
    } else {
      current.push(district);
    }
    onChange('areasOfOperation', current);
  };

  return (
    <div className="space-y-6 animate-fade-in">
      {/* Header */}
      <div className="border-b border-slate-200 pb-4">
        <div className="flex items-center gap-2.5">
          <div className="w-8 h-8 rounded-lg bg-teal-50 border border-teal-200 flex items-center justify-center text-teal-700">
            <Target className="w-4 h-4" />
          </div>
          <div>
            <h2 className="text-lg font-bold text-slate-900">
              {t.step3_title || 'Operational Overview & Sectoral Scope'}
            </h2>
            <p className="text-xs text-slate-500">
              {t.step3_desc || 'Humanitarian assistance focus, target populations, and operational districts.'}
            </p>
          </div>
        </div>
      </div>

      {/* Mission Statement */}
      <div>
        <div className="flex items-center justify-between mb-1">
          <label className="block text-xs font-semibold text-slate-800">
            {t.mission_statement || 'Mission & Humanitarian Charter'}
          </label>
          <span className="text-[11px] text-slate-400">
            {data.missionStatement.length} / 1000 characters
          </span>
        </div>
        <textarea
          rows={4}
          maxLength={1000}
          value={data.missionStatement}
          onChange={(e) => onChange('missionStatement', e.target.value)}
          placeholder="Summarize your NGO's founding mission, core humanitarian principles, target beneficiaries, and programmatic capabilities..."
          className="w-full px-3.5 py-2.5 text-sm bg-white border border-slate-300 rounded-lg text-slate-900 focus:outline-none focus:ring-2 focus:ring-teal-500/20 focus:border-teal-500 transition-colors leading-relaxed"
        />
        <p className="mt-1 text-[11px] text-slate-500">
          {t.mission_statement_helper || 'This charter helps emergency coordinators dispatch appropriate disaster response tasks to your team.'}
        </p>
      </div>

      {/* Assistance Categories */}
      <div className="space-y-2">
        <div className="flex items-center justify-between">
          <label className="block text-xs font-semibold text-slate-800">
            {t.assistance_categories || 'Humanitarian Assistance Sectors'} <span className="text-rose-500">*</span>
          </label>
          <span className="text-xs text-teal-700 font-medium">
            {data.assistanceCategories.length} selected
          </span>
        </div>
        <p className="text-[11px] text-slate-500 mb-2">
          Select all humanitarian sectors in which your organization actively deploys personnel or distributes aid.
        </p>

        {errors.assistanceCategories && (
          <p className="text-xs text-rose-600 font-medium">{errors.assistanceCategories}</p>
        )}

        <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 pt-1">
          {SECTOR_OPTIONS.map((cat) => {
            const isSelected = data.assistanceCategories.includes(cat.id);
            const IconComponent = cat.icon;
            return (
              <div
                key={cat.id}
                onClick={() => toggleCategory(cat.id)}
                className={`p-3 rounded-xl border cursor-pointer transition-all flex items-start gap-3 select-none ${
                  isSelected
                    ? 'border-teal-600 bg-teal-50/60 shadow-sm ring-1 ring-teal-500'
                    : 'border-slate-200 bg-white hover:border-slate-300 hover:bg-slate-50/50'
                }`}
              >
                <div
                  className={`w-9 h-9 rounded-lg flex items-center justify-center shrink-0 transition-colors ${
                    isSelected
                      ? 'bg-teal-600 text-white'
                      : 'bg-slate-100 text-slate-500'
                  }`}
                >
                  <IconComponent className="w-5 h-5" />
                </div>
                <div className="flex-1 min-w-0">
                  <div className="flex items-center justify-between gap-1">
                    <span
                      className={`text-xs font-bold leading-snug ${
                        isSelected ? 'text-teal-950' : 'text-slate-800'
                      }`}
                    >
                      {cat.name}
                    </span>
                    <div
                      className={`w-4 h-4 rounded-full flex items-center justify-center shrink-0 ${
                        isSelected
                          ? 'bg-teal-600 text-white'
                          : 'border border-slate-300'
                      }`}
                    >
                      {isSelected && <Check className="w-3 h-3 stroke-[3]" />}
                    </div>
                  </div>
                  <p className="text-[11px] text-slate-500 mt-0.5 line-clamp-2">
                    {cat.desc}
                  </p>
                </div>
              </div>
            );
          })}
        </div>
      </div>

      {/* Operational Districts */}
      <div className="space-y-2 pt-2 border-t border-slate-200/80">
        <div className="flex items-center justify-between">
          <label className="block text-xs font-semibold text-slate-800">
            {t.areas_of_operation || 'Operational Districts & Territory'} <span className="text-rose-500">*</span>
          </label>
          <span className="text-xs text-teal-700 font-medium">
            {data.areasOfOperation.length} districts active
          </span>
        </div>
        <p className="text-[11px] text-slate-500 mb-2">
          Toggle the geographic administrative districts where your organization maintains field operations, branches, or active volunteer units.
        </p>

        {errors.areasOfOperation && (
          <p className="text-xs text-rose-600 font-medium">{errors.areasOfOperation}</p>
        )}

        <div className="flex flex-wrap gap-2 pt-1">
          {AVAILABLE_DISTRICTS.map((district) => {
            const isSelected = data.areasOfOperation.includes(district);
            return (
              <button
                type="button"
                key={district}
                onClick={() => toggleDistrict(district)}
                className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-full text-xs font-semibold transition-all select-none ${
                  isSelected
                    ? 'bg-teal-600 text-white shadow-sm hover:bg-teal-700'
                    : 'bg-white border border-slate-300 text-slate-700 hover:border-slate-400 hover:bg-slate-50'
                }`}
              >
                <span>{district}</span>
                {isSelected ? (
                  <Check className="w-3.5 h-3.5 stroke-[2.5]" />
                ) : (
                  <Plus className="w-3.5 h-3.5 text-slate-400" />
                )}
              </button>
            );
          })}
        </div>
      </div>
    </div>
  );
}
