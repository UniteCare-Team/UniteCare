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

import hashlib
import json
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


# =============================================================================
# Verified Resource Item & Kit Catalog (Phase 7 Grounding Source of Truth)
# =============================================================================

RESOURCE_CATALOG_VERSION = "2026.12.v1"


@dataclass(frozen=True, slots=True)
class ResourceItemDefinition:
    """Canonical verified resource item entry for inventory assistance grounding."""

    code: str
    label: str
    category: NeedCategory
    default_unit: str
    allowed_units: tuple[str, ...]
    description: str
    is_verified: bool = True
    is_active: bool = True
    requires_cold_chain: bool = False
    requires_clinical_oversight: bool = False
    incompatible_with: tuple[str, ...] = ()
    compatibility_notes: str = ""


@dataclass(frozen=True, slots=True)
class ResourceKitDefinition:
    """Canonical verified multi-item kit composition grounded in verified items."""

    code: str
    label: str
    category: NeedCategory
    default_unit: str
    description: str
    component_items: tuple[tuple[str, float, str], ...]
    is_verified: bool = True
    is_active: bool = True
    compatibility_notes: str = ""


RESOURCE_ITEM_CATALOG_DEFINITIONS: tuple[ResourceItemDefinition, ...] = (
    # Food & Nutrition
    ResourceItemDefinition(
        code="food_dry_ration_pack",
        label="Dry Ration Staple Pack (Rice, Dal, Cooking Oil)",
        category=NeedCategory.FOOD_AND_NUTRITION,
        default_unit="kits",
        allowed_units=("kits", "packs", "bags"),
        description="Shelf-stable household dry food ration pack for emergency nutrition support.",
        compatibility_notes="Suitable for households with basic cooking access.",
    ),
    ResourceItemDefinition(
        code="food_cooked_meal_box",
        label="Cooked Community Meal Box",
        category=NeedCategory.FOOD_AND_NUTRITION,
        default_unit="meals",
        allowed_units=("meals", "boxes", "packs"),
        description="Ready-to-serve hygienic cooked meals for displaced or non-cooking households.",
        incompatible_with=("food_dry_ration_pack",),
        compatibility_notes="Perishable; distribute immediately rather than pairing with long-term dry ration kits for the same meal window.",
    ),
    ResourceItemDefinition(
        code="food_infant_formula_pack",
        label="Infant Nutrition & Formula Support Pack",
        category=NeedCategory.FOOD_AND_NUTRITION,
        default_unit="packs",
        allowed_units=("packs", "tins", "units"),
        description="Age-appropriate infant nutrition supply requiring safe water preparation.",
        requires_clinical_oversight=True,
        compatibility_notes="Requires clean drinking water and caregiver/health-worker guidance.",
    ),
    ResourceItemDefinition(
        code="food_ors_hydration_sachets",
        label="Oral Rehydration Salts (ORS) Box",
        category=NeedCategory.FOOD_AND_NUTRITION,
        default_unit="boxes",
        allowed_units=("boxes", "sachets", "packs"),
        description="WHO-standard oral rehydration salt sachets for dehydration prevention.",
        compatibility_notes="Pair with clean drinking water for safe administration.",
    ),
    # Medical & Healthcare
    ResourceItemDefinition(
        code="med_first_aid_trauma_kit",
        label="First Aid & Wound Care Kit",
        category=NeedCategory.HEALTHCARE,
        default_unit="kits",
        allowed_units=("kits", "packs"),
        description="Sterile bandages, antiseptic, gauze, and basic trauma stabilization supplies.",
    ),
    ResourceItemDefinition(
        code="med_insulin_cold_chain_pack",
        label="Insulin & Diabetes Care Pack",
        category=NeedCategory.HEALTHCARE,
        default_unit="packs",
        allowed_units=("packs", "vials", "kits"),
        description="Temperature-sensitive insulin and blood glucose monitoring supplies.",
        requires_cold_chain=True,
        requires_clinical_oversight=True,
        incompatible_with=("disaster_solar_lantern",),
        compatibility_notes="Strict 2C-8C cold-chain storage and licensed clinician prescription verification required.",
    ),
    ResourceItemDefinition(
        code="med_essential_otc_fever_pack",
        label="Essential Primary Care & Fever Relief Pack",
        category=NeedCategory.HEALTHCARE,
        default_unit="packs",
        allowed_units=("packs", "boxes"),
        description="Basic antipyretics and primary camp clinic consumables under health worker oversight.",
        requires_clinical_oversight=True,
    ),
    ResourceItemDefinition(
        code="med_maternal_hygiene_kit",
        label="Maternal & Menstrual Hygiene Kit",
        category=NeedCategory.HEALTHCARE,
        default_unit="kits",
        allowed_units=("kits", "packs"),
        description="Sanitary pads, soap, clean cloth, and maternal hygiene essentials.",
    ),
    # Disaster Relief & Shelter
    ResourceItemDefinition(
        code="disaster_tarpaulin_sheet",
        label="Heavy-Duty Waterproof Tarpaulin Sheet",
        category=NeedCategory.DISASTER_RELIEF,
        default_unit="sheets",
        allowed_units=("sheets", "units", "tarps"),
        description="Reinforced waterproof tarpaulin for emergency roof cover and temporary shelter.",
    ),
    ResourceItemDefinition(
        code="disaster_solar_lantern",
        label="Rechargeable Solar Emergency Lantern",
        category=NeedCategory.DISASTER_RELIEF,
        default_unit="units",
        allowed_units=("units", "kits"),
        description="Off-grid solar lighting unit for power-outage relief camps.",
    ),
    ResourceItemDefinition(
        code="shelter_thermal_blanket",
        label="Emergency Thermal Blanket",
        category=NeedCategory.HOUSING_AND_SHELTER,
        default_unit="units",
        allowed_units=("units", "pieces", "packs"),
        description="Warm woven or thermal emergency blanket for cold or flood-displaced households.",
    ),
    ResourceItemDefinition(
        code="shelter_mosquito_net",
        label="Treated Family Mosquito Net",
        category=NeedCategory.HOUSING_AND_SHELTER,
        default_unit="units",
        allowed_units=("units", "nets", "packs"),
        description="Insecticide-treated mosquito net for post-flood vector protection.",
    ),
    # Environment & WASH
    ResourceItemDefinition(
        code="wash_drinking_water_jerrycan",
        label="Clean Drinking Water & Collapsible Jerrycan Set",
        category=NeedCategory.ENVIRONMENT,
        default_unit="sets",
        allowed_units=("sets", "units", "liters"),
        description="Safe water storage jerrycans paired with potable water supply.",
    ),
    ResourceItemDefinition(
        code="wash_water_purification_tablets",
        label="Chlorine Water Purification Tablet Strip",
        category=NeedCategory.ENVIRONMENT,
        default_unit="strips",
        allowed_units=("strips", "boxes", "packs"),
        description="Point-of-use water disinfection tablets with dosing instructions.",
        compatibility_notes="Requires clear dosing guidance per water container volume.",
    ),
    # Education & Child Welfare
    ResourceItemDefinition(
        code="edu_student_learning_kit",
        label="Student School & Stationery Kit",
        category=NeedCategory.EDUCATION,
        default_unit="kits",
        allowed_units=("kits", "sets"),
        description="Notebooks, pens, geometry tools, and school bag for displaced students.",
    ),
    ResourceItemDefinition(
        code="child_safe_space_activity_kit",
        label="Child-Friendly Space & Early Learning Kit",
        category=NeedCategory.CHILD_WELFARE,
        default_unit="kits",
        allowed_units=("kits", "boxes"),
        description="Age-appropriate books, art supplies, and structured play items for relief camps.",
    ),
    # Community & General Operations
    ResourceItemDefinition(
        code="ops_volunteer_ppe_safety_kit",
        label="Field Volunteer PPE & Safety Vest Kit",
        category=NeedCategory.OTHER,
        default_unit="kits",
        allowed_units=("kits", "sets"),
        description="Reflective vest, gloves, masks, and basic safety gear for field teams.",
    ),
    # Retired / Unverified entries explicitly excluded by deterministic catalog filters
    ResourceItemDefinition(
        code="legacy_unverified_supplement_pack",
        label="Legacy Unverified Nutrition Supplement",
        category=NeedCategory.FOOD_AND_NUTRITION,
        default_unit="packs",
        allowed_units=("packs",),
        description="Deprecated unverified draft catalog placeholder.",
        is_verified=False,
        is_active=False,
    ),
)

RESOURCE_KIT_CATALOG_DEFINITIONS: tuple[ResourceKitDefinition, ...] = (
    ResourceKitDefinition(
        code="kit_flood_family_relief",
        label="Flood-Affected Family Relief Kit",
        category=NeedCategory.DISASTER_RELIEF,
        default_unit="kits",
        description="Combined emergency shelter, safe water, and dry nutrition starter kit for one household.",
        component_items=(
            ("disaster_tarpaulin_sheet", 1.0, "sheets"),
            ("food_dry_ration_pack", 1.0, "kits"),
            ("wash_water_purification_tablets", 2.0, "strips"),
            ("shelter_mosquito_net", 1.0, "units"),
        ),
        compatibility_notes="Verify household cooking access before substituting dry rations for cooked meals.",
    ),
    ResourceKitDefinition(
        code="kit_primary_health_camp_pack",
        label="Primary Health & Hydration Camp Kit",
        category=NeedCategory.HEALTHCARE,
        default_unit="kits",
        description="Non-cold-chain first aid, hydration, and hygiene supplies for mobile camps.",
        component_items=(
            ("med_first_aid_trauma_kit", 2.0, "kits"),
            ("food_ors_hydration_sachets", 4.0, "boxes"),
            ("med_maternal_hygiene_kit", 5.0, "kits"),
        ),
        compatibility_notes="Does not include cold-chain medicines such as insulin.",
    ),
    ResourceKitDefinition(
        code="kit_wash_clean_water_bundle",
        label="WASH Clean Drinking Water & Sanitation Bundle",
        category=NeedCategory.ENVIRONMENT,
        default_unit="kits",
        description="Safe water storage and point-of-use purification bundle for affected wards.",
        component_items=(
            ("wash_drinking_water_jerrycan", 2.0, "sets"),
            ("wash_water_purification_tablets", 4.0, "strips"),
            ("food_ors_hydration_sachets", 2.0, "boxes"),
        ),
    ),
)


def get_verified_resource_catalog(
    category: NeedCategory | str | None = None,
    *,
    items_source: tuple[
        ResourceItemDefinition, ...
    ] = RESOURCE_ITEM_CATALOG_DEFINITIONS,
    kits_source: tuple[ResourceKitDefinition, ...] = RESOURCE_KIT_CATALOG_DEFINITIONS,
) -> tuple[list[ResourceItemDefinition], list[ResourceKitDefinition]]:
    """Return strictly active and verified catalog items and kits."""
    target_cat: NeedCategory | None = None
    if category is not None:
        try:
            target_cat = (
                category
                if isinstance(category, NeedCategory)
                else NeedCategory(str(category).strip().lower())
            )
        except ValueError:
            target_cat = None

    verified_items = [
        item
        for item in items_source
        if item.is_active
        and item.is_verified
        and (target_cat is None or item.category == target_cat)
    ]
    all_active_codes = {
        item.code for item in items_source if item.is_active and item.is_verified
    }
    verified_kits = [
        kit
        for kit in kits_source
        if kit.is_active
        and kit.is_verified
        and (target_cat is None or kit.category == target_cat)
        and all(
            comp_code in all_active_codes for comp_code, _, _ in kit.component_items
        )
    ]
    return verified_items, verified_kits


def compute_resource_catalog_fingerprint(
    *,
    items_source: tuple[
        ResourceItemDefinition, ...
    ] = RESOURCE_ITEM_CATALOG_DEFINITIONS,
    kits_source: tuple[ResourceKitDefinition, ...] = RESOURCE_KIT_CATALOG_DEFINITIONS,
) -> str:
    """Compute canonical SHA-256 prefix over all verified active catalog items and kits."""
    verified_items, verified_kits = get_verified_resource_catalog(
        items_source=items_source, kits_source=kits_source
    )
    payload = {
        "version": RESOURCE_CATALOG_VERSION,
        "items": [
            {
                "code": i.code,
                "label": i.label,
                "category": i.category.value,
                "default_unit": i.default_unit,
                "allowed_units": list(i.allowed_units),
                "requires_cold_chain": i.requires_cold_chain,
                "requires_clinical_oversight": i.requires_clinical_oversight,
                "incompatible_with": list(i.incompatible_with),
            }
            for i in sorted(verified_items, key=lambda x: x.code)
        ],
        "kits": [
            {
                "code": k.code,
                "label": k.label,
                "category": k.category.value,
                "default_unit": k.default_unit,
                "components": [list(c) for c in k.component_items],
            }
            for k in sorted(verified_kits, key=lambda x: x.code)
        ],
    }
    raw = json.dumps(payload, sort_keys=True, ensure_ascii=False).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()[:24]


def lookup_verified_catalog_entry(
    code: str,
    *,
    items_source: tuple[
        ResourceItemDefinition, ...
    ] = RESOURCE_ITEM_CATALOG_DEFINITIONS,
    kits_source: tuple[ResourceKitDefinition, ...] = RESOURCE_KIT_CATALOG_DEFINITIONS,
) -> tuple[str, ResourceItemDefinition | ResourceKitDefinition] | None:
    """Look up an active, verified item or kit by exact catalog code."""
    clean = (code or "").strip()
    if not clean:
        return None
    verified_items, verified_kits = get_verified_resource_catalog(
        items_source=items_source, kits_source=kits_source
    )
    for item in verified_items:
        if item.code == clean:
            return "item", item
    for kit in verified_kits:
        if kit.code == clean:
            return "kit", kit
    return None


def filter_candidate_catalog_for_context(
    *,
    category: NeedCategory | str,
    query_text: str = "",
    max_items: int = 12,
    max_kits: int = 4,
    items_source: tuple[
        ResourceItemDefinition, ...
    ] = RESOURCE_ITEM_CATALOG_DEFINITIONS,
    kits_source: tuple[ResourceKitDefinition, ...] = RESOURCE_KIT_CATALOG_DEFINITIONS,
) -> tuple[list[ResourceItemDefinition], list[ResourceKitDefinition]]:
    """Deterministically rank and bound verified catalog items/kits relevant to context."""
    all_items, all_kits = get_verified_resource_catalog(
        items_source=items_source, kits_source=kits_source
    )
    try:
        target_cat = (
            category
            if isinstance(category, NeedCategory)
            else NeedCategory(str(category).strip().lower())
        )
    except ValueError:
        target_cat = NeedCategory.OTHER

    query_tokens = {
        tok
        for tok in (query_text or "")
        .lower()
        .replace("/", " ")
        .replace("-", " ")
        .split()
        if len(tok) >= 3
    }

    def _score_item(item: ResourceItemDefinition) -> tuple[int, int, str]:
        cat_score = 10 if item.category == target_cat else 0
        text = f"{item.label} {item.description} {item.code}".lower()
        kw_score = sum(2 for tok in query_tokens if tok in text)
        return (
            cat_score + kw_score,
            1 if item.category == target_cat else 0,
            item.code,
        )

    def _score_kit(kit: ResourceKitDefinition) -> tuple[int, int, str]:
        cat_score = 10 if kit.category == target_cat else 0
        text = f"{kit.label} {kit.description} {kit.code}".lower()
        kw_score = sum(2 for tok in query_tokens if tok in text)
        return (cat_score + kw_score, 1 if kit.category == target_cat else 0, kit.code)

    # Prefer domain matches and keyword matches; include up to 2 cross-domain hits only if keyword matched
    scored_items = sorted(all_items, key=_score_item, reverse=True)
    selected_items: list[ResourceItemDefinition] = []
    for item in scored_items:
        score, same_cat, _ = _score_item(item)
        if same_cat or score >= 2:
            selected_items.append(item)
        if len(selected_items) >= max_items:
            break

    scored_kits = sorted(all_kits, key=_score_kit, reverse=True)
    selected_kits: list[ResourceKitDefinition] = []
    for kit in scored_kits:
        score, same_cat, _ = _score_kit(kit)
        if same_cat or score >= 2:
            selected_kits.append(kit)
        if len(selected_kits) >= max_kits:
            break

    return selected_items, selected_kits
