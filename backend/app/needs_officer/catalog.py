"""Centralized, configuration-driven Category & Skill Catalog for Formal Community Needs.

How authorized team members add new categories or skills:
1. Add a `SkillDefinition(code, label, description)` to the desired `SkillCatalogCategory`
   in `SKILL_CATALOG_DEFINITIONS`, OR append a new `SkillCatalogCategory(...)` entry.
2. Keep `code` values stable snake_case identifiers; never reuse a retired code for a
   different skill.
3. The updated catalog is automatically served by
   `GET /api/v1/needs-officer/reference/categories-skills`, enforced by
   `validate_and_normalize_skills`, and rendered dynamically by the NGO Portal
   two-panel "Required Categories & Skills" picker without any UI redesign.
"""

from __future__ import annotations

from dataclasses import dataclass

from app.needs.enums import NeedCategory


@dataclass(frozen=True, slots=True)
class SkillDefinition:
    """Canonical skill entry with stable code, display label, and guidance description."""

    code: str
    label: str
    description: str = ""


@dataclass(frozen=True, slots=True)
class SkillCatalogCategory:
    """Extensible skill category supporting both domain-specific and cross-cutting skills."""

    code: str
    label: str
    description: str
    skills: tuple[SkillDefinition, ...]
    need_category: NeedCategory | None = None
    is_primary: bool = False
    is_cross_cutting: bool = False


@dataclass(frozen=True, slots=True)
class CategorySkillGroup:
    """Backward-compatible NeedCategory-scoped skill group view."""

    category: NeedCategory
    label: str
    skills: tuple[SkillDefinition, ...]


# =============================================================================
# Primary & Extensible Skill Catalog Definitions
# =============================================================================

SKILL_CATALOG_DEFINITIONS: tuple[SkillCatalogCategory, ...] = (
    # --- Primary Featured Categories ---
    SkillCatalogCategory(
        code="healthcare",
        label="Medical & Healthcare",
        description="Emergency medical response, screening, clinical care, pharmacy, and public health.",
        need_category=NeedCategory.HEALTHCARE,
        is_primary=True,
        skills=(
            SkillDefinition(
                "first_aid_emergency_response",
                "First Aid & Emergency Response",
                "CPR, triage, disaster care",
            ),
            SkillDefinition(
                "basic_health_screening",
                "Basic Health Screening",
                "Vitals, BP, sugar, BMI, camp checkups",
            ),
            SkillDefinition(
                "clinical_and_nursing_care",
                "Clinical & Nursing Care",
                "Licensed doctors, nurses, physiotherapy, maternal care",
            ),
            SkillDefinition(
                "pharmacy_and_medicine_handling",
                "Pharmacy & Medicine Handling",
                "Dispensing, inventory, biomedical waste",
            ),
            SkillDefinition(
                "mental_health_support",
                "Mental Health Support",
                "Counseling, psychological first aid",
            ),
            SkillDefinition(
                "health_and_hygiene_awareness",
                "Health & Hygiene Awareness",
                "WASH education, preventive care, sanitation",
            ),
        ),
    ),
    SkillCatalogCategory(
        code="food_and_nutrition",
        label="Food & Nutrition",
        description="Meal preparation, food safety, nutrition counseling, ration inventory, and distribution.",
        need_category=NeedCategory.FOOD_AND_NUTRITION,
        is_primary=True,
        skills=(
            SkillDefinition(
                "cooking_and_meal_prep",
                "Cooking & Meal Prep",
                "Bulk kitchen operations, packaging",
            ),
            SkillDefinition(
                "food_safety_and_quality_check",
                "Food Safety & Quality Check",
                "Hygiene standards, expiry sorting",
            ),
            SkillDefinition(
                "nutrition_and_diet_counseling",
                "Nutrition & Diet Counseling",
                "Malnutrition screening, maternal/infant diet",
            ),
            SkillDefinition(
                "ration_and_inventory_management",
                "Ration & Inventory Management",
                "Kit assembly, cold storage, warehouse tracking",
            ),
            SkillDefinition(
                "food_rescue_and_distribution",
                "Food Rescue & Distribution",
                "Surplus collection, serving",
            ),
        ),
    ),
    SkillCatalogCategory(
        code="field_and_operations",
        label="Field & Operations",
        description="Cross-cutting field skills supporting Medical & Healthcare, Food & Nutrition, and relief operations.",
        need_category=None,
        is_primary=True,
        is_cross_cutting=True,
        skills=(
            SkillDefinition(
                "field_surveying_and_data_entry",
                "Field Surveying & Data Entry",
                "Needs assessment, beneficiary registration, reporting",
            ),
            SkillDefinition(
                "logistics_and_driving",
                "Logistics & Driving",
                "Transport, supply chain, last-mile delivery",
            ),
            SkillDefinition(
                "crowd_and_camp_management",
                "Crowd & Camp Management",
                "Queue handling, event coordination",
            ),
            SkillDefinition(
                "translation_and_local_outreach",
                "Translation & Local Outreach",
                "Community mobilization, local languages",
            ),
        ),
    ),
    # --- Additional / Extensible Community Domains ---
    SkillCatalogCategory(
        code="disaster_relief",
        label="Disaster Relief",
        description="Search & rescue, emergency shelter setup, relief distribution, and safety clearance.",
        need_category=NeedCategory.DISASTER_RELIEF,
        is_primary=False,
        skills=(
            SkillDefinition(
                "search_and_rescue",
                "Search & Rescue",
                "Emergency evacuation and rapid rescue operations",
            ),
            SkillDefinition(
                "emergency_first_aid",
                "Emergency First Aid",
                "Immediate trauma stabilization in disaster zones",
            ),
            SkillDefinition(
                "relief_distribution",
                "Relief Distribution",
                "Organized relief kit handover and tracking",
            ),
            SkillDefinition(
                "shelter_setup",
                "Emergency Shelter Setup",
                "Temporary camps, tarpaulins, and safe spaces",
            ),
            SkillDefinition(
                "logistics_coordination",
                "Relief Logistics Coordination",
                "Routing, staging, and emergency dispatch",
            ),
            SkillDefinition(
                "debris_clearance",
                "Debris Clearance & Safety",
                "Pathway clearance and hazard isolation",
            ),
        ),
    ),
    SkillCatalogCategory(
        code="education",
        label="Education",
        description="Teaching, tutoring, special education, vocational skills, and literacy support.",
        need_category=NeedCategory.EDUCATION,
        is_primary=False,
        skills=(
            SkillDefinition(
                "classroom_teacher",
                "Classroom Teacher",
                "Primary and secondary subject instruction",
            ),
            SkillDefinition(
                "tutor_mentor",
                "Academic Tutor / Mentor",
                "Remedial learning and exam preparation",
            ),
            SkillDefinition(
                "special_educator",
                "Special Educator",
                "Inclusive support for learners with disabilities",
            ),
            SkillDefinition(
                "vocational_trainer",
                "Vocational Trainer",
                "Job-readiness and practical trade training",
            ),
            SkillDefinition(
                "school_counselor",
                "School Counselor",
                "Student guidance and attendance support",
            ),
            SkillDefinition(
                "literacy_facilitator",
                "Literacy Facilitator",
                "Foundational reading and numeracy workshops",
            ),
        ),
    ),
    SkillCatalogCategory(
        code="child_welfare",
        label="Child Welfare",
        description="Child protection, pediatric care, counseling, and child-friendly spaces.",
        need_category=NeedCategory.CHILD_WELFARE,
        is_primary=False,
        skills=(
            SkillDefinition(
                "child_protection_specialist",
                "Child Protection Specialist",
                "Safeguarding, referrals, and welfare monitoring",
            ),
            SkillDefinition(
                "pediatric_caregiver",
                "Pediatric Caregiver",
                "Supervised care for infants and young children",
            ),
            SkillDefinition(
                "child_counselor",
                "Child Counselor",
                "Trauma-informed child psychosocial support",
            ),
            SkillDefinition(
                "nutrition_aide",
                "Child Nutrition Aide",
                "Growth monitoring and supplementary feeding",
            ),
            SkillDefinition(
                "safe_space_coordinator",
                "Child-Friendly Space Coordinator",
                "Structured play and safe camp supervision",
            ),
        ),
    ),
    SkillCatalogCategory(
        code="community_development",
        label="Community Development",
        description="Community mobilization, livelihood training, legal aid, and social work.",
        need_category=NeedCategory.COMMUNITY_DEVELOPMENT,
        is_primary=False,
        skills=(
            SkillDefinition(
                "community_mobilizer",
                "Community Mobilizer",
                "Grassroots engagement and local coordination",
            ),
            SkillDefinition(
                "livelihood_trainer",
                "Livelihood & Skills Trainer",
                "Self-help group and micro-enterprise coaching",
            ),
            SkillDefinition(
                "legal_aid_paralegal",
                "Legal Aid / Paralegal",
                "Documentation assistance and rights awareness",
            ),
            SkillDefinition(
                "social_worker",
                "Social Worker",
                "Case management and welfare scheme linkage",
            ),
            SkillDefinition(
                "project_coordinator",
                "Community Project Coordinator",
                "Local program planning and partner follow-up",
            ),
        ),
    ),
    SkillCatalogCategory(
        code="housing_and_shelter",
        label="Housing & Shelter",
        description="Masonry, carpentry, electrical, plumbing, and temporary shelter engineering.",
        need_category=NeedCategory.HOUSING_AND_SHELTER,
        is_primary=False,
        skills=(
            SkillDefinition(
                "civil_mason", "Civil Mason", "Masonry and structural repair"
            ),
            SkillDefinition(
                "carpenter", "Carpenter", "Framing, doors, and roof repair"
            ),
            SkillDefinition(
                "electrician",
                "Certified Electrician",
                "Safe wiring and power restoration",
            ),
            SkillDefinition(
                "plumber", "Plumber", "Water lines and sanitation fixtures"
            ),
            SkillDefinition(
                "temporary_shelter_engineer",
                "Temporary Shelter Engineer",
                "Safe shelter layout and structural review",
            ),
            SkillDefinition(
                "site_supervisor",
                "Site Safety Supervisor",
                "Worksite safety and material oversight",
            ),
        ),
    ),
    SkillCatalogCategory(
        code="environment",
        label="Environment & WASH",
        description="Clean water, sanitation, waste management, and environmental restoration.",
        need_category=NeedCategory.ENVIRONMENT,
        is_primary=False,
        skills=(
            SkillDefinition(
                "water_sanitation_wash",
                "Water & Sanitation (WASH)",
                "Safe water testing, chlorination, and hygiene setups",
            ),
            SkillDefinition(
                "waste_management_lead",
                "Waste Management Lead",
                "Solid waste clearance and safe disposal",
            ),
            SkillDefinition(
                "reforestation_worker",
                "Reforestation / Ecology Worker",
                "Plantation, embankment greening, and upkeep",
            ),
            SkillDefinition(
                "environmental_assessor",
                "Environmental Risk Assessor",
                "Waterlogging, contamination, and site assessment",
            ),
        ),
    ),
    SkillCatalogCategory(
        code="other",
        label="Other Community Support",
        description="General field support, coordination, translation, and transport.",
        need_category=NeedCategory.OTHER,
        is_primary=False,
        skills=(
            SkillDefinition(
                "general_field_volunteer",
                "General Field Volunteer",
                "On-ground general assistance",
            ),
            SkillDefinition(
                "coordination_assistant",
                "Field Coordination Assistant",
                "Checklists, dispatch logs, and team support",
            ),
            SkillDefinition(
                "translator_interpreter",
                "Local Language Interpreter",
                "Community communication and translation",
            ),
            SkillDefinition(
                "driver_transport",
                "Relief Vehicle Driver",
                "Volunteer and supply vehicle operation",
            ),
        ),
    ),
)

# Legacy skill definitions kept for backward compatibility with previously saved drafts/tests
_LEGACY_SKILLS_BY_CATEGORY: dict[str, dict[str, SkillDefinition]] = {
    "healthcare": {
        "medical_doctor": SkillDefinition("medical_doctor", "Medical Doctor"),
        "registered_nurse": SkillDefinition("registered_nurse", "Registered Nurse"),
        "paramedic_emt": SkillDefinition("paramedic_emt", "Paramedic / EMT"),
        "pharmacist": SkillDefinition("pharmacist", "Pharmacist"),
        "mental_health_counselor": SkillDefinition(
            "mental_health_counselor", "Mental Health Counselor"
        ),
        "community_health_worker": SkillDefinition(
            "community_health_worker", "Community Health Worker"
        ),
    },
    "food_and_nutrition": {
        "community_kitchen_cook": SkillDefinition(
            "community_kitchen_cook", "Community Kitchen Cook"
        ),
        "nutritionist": SkillDefinition("nutritionist", "Nutritionist / Dietitian"),
        "ration_distribution_lead": SkillDefinition(
            "ration_distribution_lead", "Ration Distribution Lead"
        ),
        "food_safety_inspector": SkillDefinition(
            "food_safety_inspector", "Food Safety & Hygiene Lead"
        ),
        "supply_logistics": SkillDefinition(
            "supply_logistics", "Food Supply Logistics"
        ),
    },
}

CATEGORY_SKILL_GROUPS: tuple[CategorySkillGroup, ...] = tuple(
    CategorySkillGroup(
        category=cat.need_category,
        label=cat.label,
        skills=cat.skills,
    )
    for cat in SKILL_CATALOG_DEFINITIONS
    if cat.need_category is not None
)

SKILL_CATALOG_BY_CODE: dict[str, SkillCatalogCategory] = {
    cat.code: cat for cat in SKILL_CATALOG_DEFINITIONS
}

_SKILLS_BY_CATEGORY_CODE: dict[str, dict[str, SkillDefinition]] = {}
for _cat in SKILL_CATALOG_DEFINITIONS:
    _merged = dict(_LEGACY_SKILLS_BY_CATEGORY.get(_cat.code, {}))
    for _skill in _cat.skills:
        _merged[_skill.code] = _skill
    _SKILLS_BY_CATEGORY_CODE[_cat.code] = _merged


def get_allowed_skills_for_category(
    category: NeedCategory | str,
) -> dict[str, SkillDefinition]:
    """Return allowed skill definitions keyed by skill_code for a NeedCategory or catalog code."""
    code = (
        category.value if isinstance(category, NeedCategory) else str(category).strip()
    )
    return _SKILLS_BY_CATEGORY_CODE.get(code, {})


def validate_and_normalize_skills(
    category: NeedCategory | str,
    raw_skills: list[dict[str, object]],
    *,
    require_positive_counts: bool = False,
) -> list[dict[str, object]]:
    """Validate selected skills against the centralized catalog and normalize metadata.

    Supports both:
    - Multi-category skill selections where each entry provides `category_code`
      (e.g., Medical & Healthcare + Food & Nutrition + Field & Operations simultaneously).
    - Legacy single-category entries without `category_code`, validated strictly against
      the Need's primary `category`.
    """
    primary_cat_code = (
        category.value if isinstance(category, NeedCategory) else str(category).strip()
    )
    seen: set[str] = set()
    normalized: list[dict[str, object]] = []

    for entry in raw_skills:
        code = str(entry.get("skill_code", "")).strip()
        explicit_cat_raw = entry.get("category_code")
        explicit_cat = (
            str(explicit_cat_raw).strip()
            if explicit_cat_raw is not None and str(explicit_cat_raw).strip()
            else None
        )

        target_cat_code = explicit_cat or primary_cat_code
        cat_meta = SKILL_CATALOG_BY_CODE.get(target_cat_code)
        if cat_meta is None:
            raise ValueError(f"Skill category '{target_cat_code}' is not valid.")

        allowed = _SKILLS_BY_CATEGORY_CODE.get(target_cat_code, {})
        if not code or code not in allowed:
            raise ValueError(
                f"Skill '{code}' is not valid for category '{target_cat_code}'."
            )
        if code in seen:
            raise ValueError(f"Duplicate skill '{code}' is not permitted.")
        seen.add(code)

        raw_min = entry.get("min_people")
        if isinstance(raw_min, bool) or not isinstance(raw_min, int):
            raise TypeError(
                f"Required skilled people for skill '{code}' must be a whole number."
            )
        if raw_min < 0:
            raise ValueError(
                f"Required skilled people for skill '{code}' cannot be negative."
            )
        if require_positive_counts and raw_min < 1:
            raise ValueError(
                f"Required skilled people for skill '{code}' must be at least 1 before submitting for approval."
            )

        item: dict[str, object] = {
            "skill_code": code,
            "skill_label": allowed[code].label,
            "min_people": raw_min,
            "category_code": cat_meta.code,
            "category_label": cat_meta.label,
        }
        normalized.append(item)

    return normalized
