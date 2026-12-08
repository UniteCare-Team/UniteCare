import type {
  CategorySkillsCatalogResponse,
  NeedCategory,
  NeedUrgency,
  SkillCatalogCategoryItem,
  SkillRequirementInput,
} from '@unitecare/api-client';

export interface UrgencyScaleLevel {
  value: NeedUrgency;
  index: number;
  label: string;
  shortLabel: string;
  description: string;
  badgeClass: string;
  accentBgClass: string;
  accentTextClass: string;
  ringClass: string;
  trackColor: string;
}

/**
 * Ordered urgency scale mapped 1:1 to existing backend NeedUrgency enum values:
 *   low -> Low
 *   medium -> Moderate
 *   high -> High
 *   critical -> Critical
 */
export const URGENCY_SCALE: readonly UrgencyScaleLevel[] = [
  {
    value: 'low',
    index: 0,
    label: 'Low',
    shortLabel: 'Low',
    description: 'Routine community support; can be scheduled within standard NGO operations.',
    badgeClass: 'bg-emerald-50 text-emerald-800 border-emerald-300',
    accentBgClass: 'bg-emerald-600',
    accentTextClass: 'text-emerald-700',
    ringClass: 'ring-emerald-200',
    trackColor: '#059669',
  },
  {
    value: 'medium',
    index: 1,
    label: 'Moderate',
    shortLabel: 'Moderate',
    description: 'Time-sensitive community need requiring planned mobilization within days.',
    badgeClass: 'bg-amber-50 text-amber-900 border-amber-300',
    accentBgClass: 'bg-amber-500',
    accentTextClass: 'text-amber-700',
    ringClass: 'ring-amber-200',
    trackColor: '#d97706',
  },
  {
    value: 'high',
    index: 2,
    label: 'High',
    shortLabel: 'High',
    description: 'Urgent field situation needing rapid NGO deployment within 24–48 hours.',
    badgeClass: 'bg-orange-100 text-orange-900 border-orange-300',
    accentBgClass: 'bg-orange-600',
    accentTextClass: 'text-orange-700',
    ringClass: 'ring-orange-200',
    trackColor: '#ea580c',
  },
  {
    value: 'critical',
    index: 3,
    label: 'Critical',
    shortLabel: 'Critical',
    description: 'Immediate life-safety, medical, or acute crisis response required now.',
    badgeClass: 'bg-rose-100 text-rose-900 border-rose-300',
    accentBgClass: 'bg-rose-600',
    accentTextClass: 'text-rose-700',
    ringClass: 'ring-rose-200',
    trackColor: '#e11d48',
  },
] as const;

export function getUrgencyScaleLevel(urgency: NeedUrgency): UrgencyScaleLevel {
  return URGENCY_SCALE.find((item) => item.value === urgency) || URGENCY_SCALE[1];
}

export function getUrgencyByIndex(index: number): UrgencyScaleLevel {
  const clamped = Math.max(0, Math.min(URGENCY_SCALE.length - 1, Math.round(index)));
  return URGENCY_SCALE[clamped];
}

/**
 * Configuration-driven fallback catalog for Required Categories & Skills.
 * Mirrors the backend catalog in backend/app/needs_officer/catalog.py so the
 * selector renders immediately even while the API catalog is loading and stays
 * extensible whenever the backend returns new categories or skills.
 */
export const DEFAULT_SKILL_CATALOG: readonly SkillCatalogCategoryItem[] = [
  {
    code: 'healthcare',
    label: 'Medical & Healthcare',
    description: 'Emergency care, clinical support, screening, pharmacy, and public health.',
    need_category: 'healthcare',
    is_primary: true,
    is_cross_cutting: false,
    skills: [
      {
        code: 'first_aid_emergency_response',
        label: 'First Aid & Emergency Response',
        description: 'CPR, triage, disaster care',
      },
      {
        code: 'basic_health_screening',
        label: 'Basic Health Screening',
        description: 'Vitals, BP, sugar, BMI, camp checkups',
      },
      {
        code: 'clinical_and_nursing_care',
        label: 'Clinical & Nursing Care',
        description: 'Licensed doctors, nurses, physiotherapy, maternal care',
      },
      {
        code: 'pharmacy_and_medicine_handling',
        label: 'Pharmacy & Medicine Handling',
        description: 'Dispensing, inventory, biomedical waste',
      },
      {
        code: 'mental_health_support',
        label: 'Mental Health Support',
        description: 'Counseling, psychological first aid',
      },
      {
        code: 'health_and_hygiene_awareness',
        label: 'Health & Hygiene Awareness',
        description: 'WASH education, preventive care, sanitation',
      },
    ],
  },
  {
    code: 'food_and_nutrition',
    label: 'Food & Nutrition',
    description: 'Meal preparation, food safety, nutrition counseling, and ration distribution.',
    need_category: 'food_and_nutrition',
    is_primary: true,
    is_cross_cutting: false,
    skills: [
      {
        code: 'cooking_and_meal_prep',
        label: 'Cooking & Meal Prep',
        description: 'Bulk kitchen operations, packaging',
      },
      {
        code: 'food_safety_and_quality_check',
        label: 'Food Safety & Quality Check',
        description: 'Hygiene standards, expiry sorting',
      },
      {
        code: 'nutrition_and_diet_counseling',
        label: 'Nutrition & Diet Counseling',
        description: 'Malnutrition screening, maternal/infant diet',
      },
      {
        code: 'ration_and_inventory_management',
        label: 'Ration & Inventory Management',
        description: 'Kit assembly, cold storage, warehouse tracking',
      },
      {
        code: 'food_rescue_and_distribution',
        label: 'Food Rescue & Distribution',
        description: 'Surplus collection, serving',
      },
    ],
  },
  {
    code: 'field_and_operations',
    label: 'Field & Operations',
    description: 'Cross-cutting field coordination supporting Medical & Food operations.',
    need_category: null,
    is_primary: true,
    is_cross_cutting: true,
    skills: [
      {
        code: 'field_surveying_and_data_entry',
        label: 'Field Surveying & Data Entry',
        description: 'Needs assessment, beneficiary registration, reporting',
      },
      {
        code: 'logistics_and_driving',
        label: 'Logistics & Driving',
        description: 'Transport, supply chain, last-mile delivery',
      },
      {
        code: 'crowd_and_camp_management',
        label: 'Crowd & Camp Management',
        description: 'Queue handling, event coordination',
      },
      {
        code: 'translation_and_local_outreach',
        label: 'Translation & Local Outreach',
        description: 'Community mobilization, local languages',
      },
    ],
  },
];

export interface SelectedSkillDraftItem {
  category_code: string;
  category_label: string;
  skill_code: string;
  skill_label: string;
  description?: string;
  /**
   * Raw user-entered string for required skilled people count.
   * Starts empty ('') on newly selected skills so no arbitrary default is silently assigned.
   */
  countInput: string;
}

export function resolveSkillCatalog(
  response?: CategorySkillsCatalogResponse | null
): SkillCatalogCategoryItem[] {
  if (response?.skill_catalog && response.skill_catalog.length > 0) {
    return response.skill_catalog;
  }

  // Backward-compatible adaptation if a caller or older mock only provides `categories`
  if (response?.categories && response.categories.length > 0) {
    const primaryByCode = new Map(DEFAULT_SKILL_CATALOG.map((cat) => [cat.code, cat]));
    const adapted: SkillCatalogCategoryItem[] = response.categories.map((cat) => {
      const preset = primaryByCode.get(cat.category);
      return {
        code: cat.category,
        label: cat.label,
        description: preset?.description || `Skills for ${cat.label}`,
        need_category: cat.category,
        is_primary: Boolean(preset?.is_primary),
        is_cross_cutting: Boolean(preset?.is_cross_cutting),
        skills: cat.skills.map((s) => ({
          code: s.code,
          label: s.label,
          description: s.description || '',
        })),
      };
    });

    // Ensure primary categories remain surfaced in order if missing from legacy mock
    const seenCodes = new Set(adapted.map((c) => c.code));
    for (const preset of DEFAULT_SKILL_CATALOG) {
      if (!seenCodes.has(preset.code)) {
        adapted.push(preset);
      }
    }

    // Order primary categories first, preserving backend order within each group
    return [
      ...adapted.filter((c) => c.is_primary),
      ...adapted.filter((c) => !c.is_primary),
    ];
  }

  return [...DEFAULT_SKILL_CATALOG];
}

export function findCategoryForSkill(
  skillCode: string,
  catalog: SkillCatalogCategoryItem[],
  fallbackCategoryCode?: string | null
): { category_code: string; category_label: string; description?: string; skill_label?: string } {
  if (fallbackCategoryCode) {
    const exactCat = catalog.find((c) => c.code === fallbackCategoryCode);
    if (exactCat) {
      const exactSkill = exactCat.skills.find((s) => s.code === skillCode);
      return {
        category_code: exactCat.code,
        category_label: exactCat.label,
        description: exactSkill?.description,
        skill_label: exactSkill?.label,
      };
    }
  }

  for (const cat of catalog) {
    const match = cat.skills.find((s) => s.code === skillCode);
    if (match) {
      return {
        category_code: cat.code,
        category_label: cat.label,
        description: match.description,
        skill_label: match.label,
      };
    }
  }

  const code = fallbackCategoryCode || 'other';
  const catByCode = catalog.find((c) => c.code === code);
  return {
    category_code: code,
    category_label:
      catByCode?.label ||
      code.replace(/_/g, ' ').replace(/\b\w/g, (ch) => ch.toUpperCase()),
  };
}

export function hydrateSelectedSkills(
  initialSkills: SkillRequirementInput[] | undefined,
  draftCategory: NeedCategory,
  catalog: SkillCatalogCategoryItem[]
): SelectedSkillDraftItem[] {
  if (!initialSkills || initialSkills.length === 0) return [];
  const seen = new Set<string>();
  const items: SelectedSkillDraftItem[] = [];
  for (const raw of initialSkills) {
    if (!raw.skill_code || seen.has(raw.skill_code)) continue;
    seen.add(raw.skill_code);
    const resolved = findCategoryForSkill(
      raw.skill_code,
      catalog,
      raw.category_code || draftCategory
    );
    items.push({
      category_code: raw.category_code || resolved.category_code,
      category_label: raw.category_label || resolved.category_label,
      skill_code: raw.skill_code,
      skill_label: raw.skill_label || resolved.skill_label || raw.skill_code,
      description: resolved.description,
      // Treat persisted 0 (incomplete draft) as blank so officer is explicitly prompted before final submit
      countInput:
        typeof raw.min_people === 'number' && Number.isInteger(raw.min_people) && raw.min_people > 0
          ? String(raw.min_people)
          : '',
    });
  }
  return items;
}

export type SkillCountValidationResult =
  | { status: 'valid'; value: number }
  | { status: 'empty'; message: string }
  | { status: 'invalid'; message: string };

export function validateSkillCountInput(raw: string): SkillCountValidationResult {
  const trimmed = raw.trim();
  if (trimmed === '') {
    return {
      status: 'empty',
      message: 'Enter required skilled people count (1 or more).',
    };
  }
  if (!/^\d+$/.test(trimmed)) {
    return {
      status: 'invalid',
      message: 'Enter a positive whole number (no negatives or decimals).',
    };
  }
  const parsed = Number(trimmed);
  if (!Number.isSafeInteger(parsed) || parsed < 1) {
    return {
      status: 'invalid',
      message: 'Required skilled people must be at least 1.',
    };
  }
  if (parsed > 10000) {
    return {
      status: 'invalid',
      message: 'Count cannot exceed 10,000 per skill.',
    };
  }
  return { status: 'valid', value: parsed };
}

export function computeTotalSkilledPeople(items: SelectedSkillDraftItem[]): number {
  return items.reduce((sum, item) => {
    const check = validateSkillCountInput(item.countInput);
    return check.status === 'valid' ? sum + check.value : sum;
  }, 0);
}

export function getSelectedCategoriesSummary(
  items: SelectedSkillDraftItem[]
): Array<{ code: string; label: string; skillCount: number; skilledPeople: number }> {
  const map = new Map<
    string,
    { code: string; label: string; skillCount: number; skilledPeople: number }
  >();
  for (const item of items) {
    const existing = map.get(item.category_code) || {
      code: item.category_code,
      label: item.category_label,
      skillCount: 0,
      skilledPeople: 0,
    };
    existing.skillCount += 1;
    const check = validateSkillCountInput(item.countInput);
    if (check.status === 'valid') {
      existing.skilledPeople += check.value;
    }
    map.set(item.category_code, existing);
  }
  return Array.from(map.values());
}
