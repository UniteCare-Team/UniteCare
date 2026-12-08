'use client';

import React, { useMemo, useState } from 'react';
import {
  AlertCircle,
  Check,
  ChevronDown,
  ChevronUp,
  Layers,
  Trash2,
  Users,
} from 'lucide-react';
import type { NeedCategory, SkillCatalogCategoryItem } from '@unitecare/api-client';
import {
  type SelectedSkillDraftItem,
  computeTotalSkilledPeople,
  getSelectedCategoriesSummary,
  validateSkillCountInput,
} from '@/components/officer/skill-catalog-config';

export interface CategorySkillSelectorProps {
  catalog: SkillCatalogCategoryItem[];
  primaryCategory: NeedCategory;
  onPrimaryCategoryChange: (next: NeedCategory) => void;
  selectedSkills: SelectedSkillDraftItem[];
  onToggleSkill: (category: SkillCatalogCategoryItem, skillCode: string) => void;
  onChangeSkillCount: (skillCode: string, rawValue: string) => void;
  onRemoveSkill: (skillCode: string) => void;
  showValidationErrors?: boolean;
  sectionError?: string | null;
}

export function CategorySkillSelector({
  catalog,
  primaryCategory,
  onPrimaryCategoryChange,
  selectedSkills,
  onToggleSkill,
  onChangeSkillCount,
  onRemoveSkill,
  showValidationErrors = false,
  sectionError = null,
}: CategorySkillSelectorProps) {
  const primaryCategories = useMemo(
    () => catalog.filter((cat) => cat.is_primary),
    [catalog]
  );
  const additionalCategories = useMemo(
    () => catalog.filter((cat) => !cat.is_primary),
    [catalog]
  );

  // Auto-expand additional categories if any selected skill belongs to one of them
  const hasSelectedAdditional = useMemo(() => {
    const additionalSet = new Set(additionalCategories.map((c) => c.code));
    return selectedSkills.some((s) => additionalSet.has(s.category_code));
  }, [additionalCategories, selectedSkills]);

  const [showAdditional, setShowAdditional] = useState(false);
  const effectiveShowAdditional = showAdditional || hasSelectedAdditional;

  const visibleCategories = useMemo(
    () => (effectiveShowAdditional ? catalog : primaryCategories.length > 0 ? primaryCategories : catalog),
    [catalog, effectiveShowAdditional, primaryCategories]
  );

  const [activeCategoryCode, setActiveCategoryCode] = useState<string>(
    () => primaryCategories[0]?.code || catalog[0]?.code || 'healthcare'
  );

  const activeCategory = useMemo(
    () =>
      visibleCategories.find((c) => c.code === activeCategoryCode) ||
      visibleCategories[0] ||
      catalog[0] ||
      null,
    [activeCategoryCode, catalog, visibleCategories]
  );

  const selectedBySkillCode = useMemo(() => {
    const map = new Map<string, SelectedSkillDraftItem>();
    for (const item of selectedSkills) {
      map.set(item.skill_code, item);
    }
    return map;
  }, [selectedSkills]);

  const selectedCountByCategory = useMemo(() => {
    const counts = new Map<string, number>();
    for (const item of selectedSkills) {
      counts.set(item.category_code, (counts.get(item.category_code) || 0) + 1);
    }
    return counts;
  }, [selectedSkills]);

  const domainCategories = useMemo(
    () => catalog.filter((cat) => Boolean(cat.need_category)),
    [catalog]
  );

  const totalSkilledPeople = useMemo(
    () => computeTotalSkilledPeople(selectedSkills),
    [selectedSkills]
  );

  const selectedCategorySummaries = useMemo(
    () => getSelectedCategoriesSummary(selectedSkills),
    [selectedSkills]
  );

  const missingCountSkills = useMemo(
    () =>
      selectedSkills.filter(
        (s) => validateSkillCountInput(s.countInput).status !== 'valid'
      ),
    [selectedSkills]
  );

  const renderCategoryTab = (cat: SkillCatalogCategoryItem, isCompactMobile = false) => {
    const isActive = activeCategory?.code === cat.code;
    const selectedCount = selectedCountByCategory.get(cat.code) || 0;

    if (isCompactMobile) {
      return (
        <button
          key={cat.code}
          type="button"
          data-testid={`mobile-skill-category-tab-${cat.code}`}
          aria-pressed={isActive}
          onClick={() => setActiveCategoryCode(cat.code)}
          className={`inline-flex items-center gap-1.5 px-3 py-2 rounded-lg border text-xs font-semibold transition-all whitespace-nowrap ${
            isActive
              ? 'bg-teal-700 text-white border-teal-700 shadow-2xs'
              : 'bg-white text-slate-700 border-slate-200 hover:border-slate-300'
          }`}
        >
          <span>{cat.label}</span>
          {selectedCount > 0 && (
            <span
              className={`px-1.5 py-0.5 rounded-full text-[10px] font-bold ${
                isActive ? 'bg-teal-900/60 text-white' : 'bg-teal-50 text-teal-800'
              }`}
            >
              {selectedCount}
            </span>
          )}
        </button>
      );
    }

    return (
      <button
        key={cat.code}
        type="button"
        data-testid={`skill-category-tab-${cat.code}`}
        aria-pressed={isActive}
        onClick={() => setActiveCategoryCode(cat.code)}
        className={`w-full text-left p-3 rounded-xl border transition-all focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-teal-600 ${
          isActive
            ? 'bg-teal-50/90 border-teal-500 ring-1 ring-teal-500/30 shadow-2xs'
            : 'bg-white border-slate-200 hover:border-slate-300 hover:bg-slate-50/70'
        }`}
      >
        <div className="flex items-start justify-between gap-2">
          <div className="min-w-0">
            <div className="flex flex-wrap items-center gap-1.5">
              <span
                className={`text-xs font-bold ${
                  isActive ? 'text-teal-950' : 'text-slate-900'
                }`}
              >
                {cat.label}
              </span>
              {cat.is_cross_cutting && (
                <span className="px-1.5 py-0.5 rounded bg-indigo-50 border border-indigo-200 text-indigo-800 text-[9px] font-semibold uppercase tracking-wide">
                  Cross-Cutting
                </span>
              )}
            </div>
            {cat.description && (
              <p className="text-[11px] text-slate-500 mt-0.5 leading-snug">
                {cat.description}
              </p>
            )}
          </div>
          {selectedCount > 0 && (
            <span
              data-testid={`category-selected-badge-${cat.code}`}
              className="shrink-0 px-2 py-0.5 rounded-full bg-teal-700 text-white text-[10px] font-bold"
            >
              {selectedCount}
            </span>
          )}
        </div>
      </button>
    );
  };

  return (
    <section
      data-testid="required-categories-skills-section"
      className="bg-white rounded-xl border border-slate-200 p-5 shadow-xs space-y-4 text-xs"
    >
      {/* Section Header & Primary Need Classification */}
      <div className="flex flex-col sm:flex-row sm:items-start justify-between gap-3 pb-3 border-b border-slate-100">
        <div>
          <h2 className="text-sm font-bold text-slate-900 flex items-center gap-1.5">
            <Layers className="w-4 h-4 text-teal-700" />
            <span>5. Required Categories &amp; Skills</span>
          </h2>
          <p className="text-[11px] text-slate-500 mt-0.5">
            Select a category to browse skills. You can combine multiple skills across Medical &amp;
            Healthcare, Food &amp; Nutrition, Field &amp; Operations, and additional domains.
          </p>
        </div>

        <div className="sm:w-56 shrink-0">
          <label
            htmlFor="need-primary-category"
            className="block text-[11px] font-semibold text-slate-600 mb-1"
          >
            Primary Need Category <span className="text-rose-600">*</span>
          </label>
          <select
            id="need-primary-category"
            data-testid="draft-category-select"
            value={primaryCategory}
            onChange={(e) => onPrimaryCategoryChange(e.target.value as NeedCategory)}
            className="w-full px-2.5 py-1.5 rounded-lg border border-slate-300 bg-white text-xs font-medium text-slate-800"
          >
            {domainCategories.length > 0 ? (
              domainCategories.map((c) => (
                <option key={c.code} value={c.need_category || c.code}>
                  {c.label}
                </option>
              ))
            ) : (
              <>
                <option value="healthcare">Medical &amp; Healthcare</option>
                <option value="food_and_nutrition">Food &amp; Nutrition</option>
                <option value="disaster_relief">Disaster Relief</option>
                <option value="education">Education</option>
                <option value="child_welfare">Child Welfare</option>
                <option value="community_development">Community Development</option>
                <option value="housing_and_shelter">Housing &amp; Shelter</option>
                <option value="environment">Environment &amp; WASH</option>
                <option value="other">Other</option>
              </>
            )}
          </select>
        </div>
      </div>

      {/* Mobile Compact Category Selector (< lg) */}
      <div className="lg:hidden space-y-2">
        <p className="text-[11px] font-semibold text-slate-600 uppercase tracking-wide">
          Categories
        </p>
        <div className="flex flex-wrap gap-2">
          {visibleCategories.map((cat) => renderCategoryTab(cat, true))}
        </div>
        {additionalCategories.length > 0 && (
          <button
            type="button"
            onClick={() => setShowAdditional((prev) => !prev)}
            className="inline-flex items-center gap-1 text-[11px] font-semibold text-teal-700 hover:underline"
          >
            {effectiveShowAdditional ? (
              <>
                <ChevronUp className="w-3.5 h-3.5" /> Hide additional categories
              </>
            ) : (
              <>
                <ChevronDown className="w-3.5 h-3.5" /> Show {additionalCategories.length} more
                domain categories
              </>
            )}
          </button>
        )}
      </div>

      {/* Two-Panel Desktop Layout (Left: Categories, Right: Skills under Selected Category) */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-4 items-start">
        {/* Left Panel: Category Selection (Desktop) */}
        <div
          data-testid="skill-categories-panel"
          className="hidden lg:flex lg:col-span-4 flex-col gap-2"
        >
          <p className="text-[11px] font-semibold text-slate-500 uppercase tracking-wide px-1">
            Categories
          </p>
          <div className="space-y-2">
            {primaryCategories.map((cat) => renderCategoryTab(cat, false))}
          </div>

          {additionalCategories.length > 0 && (
            <div className="pt-1">
              <button
                type="button"
                data-testid="toggle-additional-categories-btn"
                onClick={() => setShowAdditional((prev) => !prev)}
                className="w-full flex items-center justify-between px-3 py-2 rounded-lg border border-dashed border-slate-300 text-[11px] font-semibold text-slate-600 hover:border-teal-400 hover:text-teal-800 transition-colors"
              >
                <span>
                  {effectiveShowAdditional
                    ? 'Hide additional categories'
                    : `More categories (${additionalCategories.length})`}
                </span>
                {effectiveShowAdditional ? (
                  <ChevronUp className="w-3.5 h-3.5" />
                ) : (
                  <ChevronDown className="w-3.5 h-3.5" />
                )}
              </button>

              {effectiveShowAdditional && (
                <div className="space-y-2 mt-2">
                  {additionalCategories.map((cat) => renderCategoryTab(cat, false))}
                </div>
              )}
            </div>
          )}
        </div>

        {/* Right Panel: Skills for Active Category */}
        <div
          data-testid="skill-panel-active-category"
          className="lg:col-span-8 rounded-xl border border-slate-200 bg-slate-50/50 p-3.5 space-y-3"
        >
          {activeCategory ? (
            <>
              <div className="flex flex-wrap items-center justify-between gap-2 pb-2 border-b border-slate-200/80">
                <div>
                  <h3 className="text-xs font-bold text-slate-900">
                    {activeCategory.label} Skills
                  </h3>
                  {activeCategory.description && (
                    <p className="text-[11px] text-slate-500 mt-0.5">
                      {activeCategory.description}
                    </p>
                  )}
                </div>
                <span className="text-[11px] font-medium text-slate-500">
                  {selectedCountByCategory.get(activeCategory.code) || 0} of{' '}
                  {activeCategory.skills.length} selected
                </span>
              </div>

              <div className="space-y-2">
                {activeCategory.skills.map((skill) => {
                  const selected = selectedBySkillCode.get(skill.code);
                  const isSelected = Boolean(selected);
                  const validation = selected
                    ? validateSkillCountInput(selected.countInput)
                    : null;
                  const showCountError =
                    isSelected &&
                    validation &&
                    (validation.status === 'invalid' ||
                      (showValidationErrors && validation.status === 'empty'));

                  return (
                    <div
                      key={skill.code}
                      data-testid={`skill-card-${skill.code}`}
                      className={`rounded-lg border p-3 transition-all ${
                        isSelected
                          ? showCountError
                            ? 'bg-rose-50/40 border-rose-300'
                            : 'bg-white border-teal-400 ring-1 ring-teal-500/20 shadow-2xs'
                          : 'bg-white border-slate-200 hover:border-slate-300'
                      }`}
                    >
                      <div className="flex items-start justify-between gap-3">
                        <label className="flex items-start gap-2.5 cursor-pointer flex-1 min-w-0">
                          <input
                            type="checkbox"
                            data-testid={`skill-toggle-${skill.code}`}
                            checked={isSelected}
                            onChange={() => onToggleSkill(activeCategory, skill.code)}
                            className="mt-0.5 rounded border-slate-300 text-teal-600 focus:ring-teal-500"
                          />
                          <span className="min-w-0">
                            <span className="block font-semibold text-slate-900 leading-snug">
                              {skill.label}
                            </span>
                            {skill.description && (
                              <span className="block text-[11px] text-slate-500 mt-0.5 leading-snug">
                                {skill.description}
                              </span>
                            )}
                          </span>
                        </label>

                        {isSelected && (
                          <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full bg-teal-50 border border-teal-200 text-teal-800 text-[10px] font-semibold shrink-0">
                            <Check className="w-3 h-3" /> Selected
                          </span>
                        )}
                      </div>

                      {isSelected && selected && (
                        <div className="mt-2.5 pt-2.5 border-t border-slate-100 flex flex-wrap items-center justify-between gap-2 pl-6">
                          <div className="flex flex-wrap items-center gap-2">
                            <label
                              htmlFor={`skill-count-${skill.code}`}
                              className="text-[11px] font-semibold text-slate-700"
                            >
                              Required skilled people <span className="text-rose-600">*</span>
                            </label>
                            <input
                              id={`skill-count-${skill.code}`}
                              data-testid={`skill-count-input-${skill.code}`}
                              type="number"
                              inputMode="numeric"
                              min={1}
                              step={1}
                              value={selected.countInput}
                              onChange={(e) => onChangeSkillCount(skill.code, e.target.value)}
                              placeholder="Enter count"
                              aria-invalid={Boolean(showCountError)}
                              className={`w-28 px-2.5 py-1 rounded-lg border text-xs font-semibold ${
                                showCountError
                                  ? 'border-rose-400 bg-rose-50/50 text-rose-900'
                                  : 'border-slate-300 bg-white text-slate-900'
                              }`}
                            />
                          </div>

                          <button
                            type="button"
                            data-testid={`skill-remove-${skill.code}`}
                            onClick={() => onRemoveSkill(skill.code)}
                            aria-label={`Remove ${skill.label}`}
                            className="inline-flex items-center gap-1 text-[11px] font-medium text-slate-500 hover:text-rose-600"
                          >
                            <Trash2 className="w-3.5 h-3.5" /> Remove
                          </button>

                          {showCountError && validation && (
                            <p
                              data-testid={`skill-count-error-${skill.code}`}
                              className="w-full text-[11px] text-rose-600 flex items-center gap-1"
                            >
                              <AlertCircle className="w-3.5 h-3.5 shrink-0" />
                              <span>{validation.message}</span>
                            </p>
                          )}
                          {!showCountError && validation?.status === 'empty' && (
                            <p className="w-full text-[11px] text-amber-700">
                              Specify how many skilled people are needed for this skill before
                              submitting.
                            </p>
                          )}
                        </div>
                      )}
                    </div>
                  );
                })}
              </div>
            </>
          ) : (
            <p className="text-slate-500">No skill categories available.</p>
          )}
        </div>
      </div>

      {sectionError && (
        <div
          data-testid="skills-section-error"
          className="p-2.5 rounded-lg bg-rose-50 border border-rose-200 text-rose-700 text-[11px] flex items-center gap-1.5"
        >
          <AlertCircle className="w-4 h-4 shrink-0" />
          <span>{sectionError}</span>
        </div>
      )}

      {/* Selected Skills Compact Summary & Total Skilled People Required */}
      <div
        data-testid="selected-skills-summary"
        className="rounded-xl border border-slate-200 bg-slate-50/70 p-4 space-y-3"
      >
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <h3 className="text-xs font-bold text-slate-900 flex items-center gap-1.5">
              <Users className="w-3.5 h-3.5 text-teal-700" />
              <span>Selected Skills Summary ({selectedSkills.length})</span>
            </h3>
            <p className="text-[11px] text-slate-500">
              Skilled personnel required across all selected categories (separate from beneficiary
              headcount and supply quantities).
            </p>
          </div>

          <div className="flex items-center gap-2">
            {missingCountSkills.length > 0 && (
              <span
                data-testid="skills-missing-count-badge"
                className="px-2 py-1 rounded-full bg-amber-50 border border-amber-200 text-amber-900 text-[11px] font-semibold"
              >
                {missingCountSkills.length} skill{missingCountSkills.length === 1 ? '' : 's'} need
                count
              </span>
            )}
            <div className="px-3 py-1.5 rounded-lg bg-white border border-teal-200 text-right">
              <span className="block text-[10px] uppercase tracking-wide font-semibold text-slate-500">
                Total Skilled People Required
              </span>
              <span
                data-testid="total-skilled-people-count"
                className="text-sm font-bold text-teal-800"
              >
                {totalSkilledPeople}
              </span>
            </div>
          </div>
        </div>

        {selectedSkills.length === 0 ? (
          <p className="text-[11px] text-slate-500">
            No specialized skills selected yet. Choose a category above and check the skills
            required for this need.
          </p>
        ) : (
          <>
            {selectedCategorySummaries.length > 0 && (
              <div className="flex flex-wrap items-center gap-1.5">
                <span className="text-[11px] font-semibold text-slate-500">
                  Selected categories:
                </span>
                {selectedCategorySummaries.map((catSum) => (
                  <span
                    key={catSum.code}
                    data-testid={`selected-category-chip-${catSum.code}`}
                    className="px-2 py-0.5 rounded-full bg-white border border-slate-200 text-[11px] font-semibold text-slate-700"
                  >
                    {catSum.label} ({catSum.skillCount})
                  </span>
                ))}
              </div>
            )}

            <ul className="divide-y divide-slate-200/70 border border-slate-200 rounded-lg bg-white overflow-hidden">
              {selectedSkills.map((item) => {
                const check = validateSkillCountInput(item.countInput);
                const hasError =
                  check.status === 'invalid' ||
                  (showValidationErrors && check.status === 'empty');
                return (
                  <li
                    key={item.skill_code}
                    data-testid={`selected-skill-${item.skill_code}`}
                    className="px-3 py-2.5 flex flex-wrap items-center justify-between gap-2"
                  >
                    <div className="min-w-0">
                      <span className="font-semibold text-slate-900">{item.skill_label}</span>
                      <span className="ml-2 px-1.5 py-0.5 rounded bg-slate-100 text-slate-600 text-[10px] font-medium">
                        {item.category_label}
                      </span>
                    </div>

                    <div className="flex items-center gap-2">
                      <label
                        htmlFor={`summary-skill-count-${item.skill_code}`}
                        className="text-[11px] text-slate-500"
                      >
                        Skilled people:
                      </label>
                      <input
                        id={`summary-skill-count-${item.skill_code}`}
                        data-testid={`summary-skill-count-${item.skill_code}`}
                        type="number"
                        inputMode="numeric"
                        min={1}
                        step={1}
                        value={item.countInput}
                        onChange={(e) => onChangeSkillCount(item.skill_code, e.target.value)}
                        placeholder="Count"
                        aria-invalid={hasError}
                        className={`w-20 px-2 py-1 rounded border text-xs font-semibold ${
                          hasError
                            ? 'border-rose-400 bg-rose-50/50 text-rose-900'
                            : 'border-slate-300 bg-white text-slate-900'
                        }`}
                      />
                      <button
                        type="button"
                        data-testid={`summary-skill-remove-${item.skill_code}`}
                        onClick={() => onRemoveSkill(item.skill_code)}
                        aria-label={`Remove ${item.skill_label} from summary`}
                        className="p-1 text-slate-400 hover:text-rose-600"
                      >
                        <Trash2 className="w-3.5 h-3.5" />
                      </button>
                    </div>
                  </li>
                );
              })}
            </ul>
          </>
        )}
      </div>
    </section>
  );
}
