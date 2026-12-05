"""Centralized Category-to-Skills reference catalog for Formal Community Needs.

Enforces Section 11:
- Selected category determines which skills are available.
- Changing category cannot silently preserve invalid skills from another category.
- Each selected skill validates skill code membership and non-negative integer count.
"""

from __future__ import annotations

from dataclasses import dataclass

from app.needs.enums import NeedCategory


@dataclass(frozen=True, slots=True)
class SkillDefinition:
    """Canonical skill entry scoped to a NeedCategory."""

    code: str
    label: str


@dataclass(frozen=True, slots=True)
class CategorySkillGroup:
    """Category definition with its allowed skills."""

    category: NeedCategory
    label: str
    skills: tuple[SkillDefinition, ...]


CATEGORY_SKILL_GROUPS: tuple[CategorySkillGroup, ...] = (
    CategorySkillGroup(
        category=NeedCategory.DISASTER_RELIEF,
        label="Disaster Relief",
        skills=(
            SkillDefinition("search_and_rescue", "Search & Rescue"),
            SkillDefinition("emergency_first_aid", "Emergency First Aid"),
            SkillDefinition("relief_distribution", "Relief Distribution"),
            SkillDefinition("shelter_setup", "Emergency Shelter Setup"),
            SkillDefinition("logistics_coordination", "Relief Logistics Coordination"),
            SkillDefinition("debris_clearance", "Debris Clearance & Safety"),
        ),
    ),
    CategorySkillGroup(
        category=NeedCategory.HEALTHCARE,
        label="Healthcare",
        skills=(
            SkillDefinition("medical_doctor", "Medical Doctor"),
            SkillDefinition("registered_nurse", "Registered Nurse"),
            SkillDefinition("paramedic_emt", "Paramedic / EMT"),
            SkillDefinition("pharmacist", "Pharmacist"),
            SkillDefinition("mental_health_counselor", "Mental Health Counselor"),
            SkillDefinition("community_health_worker", "Community Health Worker"),
        ),
    ),
    CategorySkillGroup(
        category=NeedCategory.EDUCATION,
        label="Education",
        skills=(
            SkillDefinition("classroom_teacher", "Classroom Teacher"),
            SkillDefinition("tutor_mentor", "Academic Tutor / Mentor"),
            SkillDefinition("special_educator", "Special Educator"),
            SkillDefinition("vocational_trainer", "Vocational Trainer"),
            SkillDefinition("school_counselor", "School Counselor"),
            SkillDefinition("literacy_facilitator", "Literacy Facilitator"),
        ),
    ),
    CategorySkillGroup(
        category=NeedCategory.CHILD_WELFARE,
        label="Child Welfare",
        skills=(
            SkillDefinition(
                "child_protection_specialist", "Child Protection Specialist"
            ),
            SkillDefinition("pediatric_caregiver", "Pediatric Caregiver"),
            SkillDefinition("child_counselor", "Child Counselor"),
            SkillDefinition("nutrition_aide", "Child Nutrition Aide"),
            SkillDefinition(
                "safe_space_coordinator", "Child-Friendly Space Coordinator"
            ),
        ),
    ),
    CategorySkillGroup(
        category=NeedCategory.COMMUNITY_DEVELOPMENT,
        label="Community Development",
        skills=(
            SkillDefinition("community_mobilizer", "Community Mobilizer"),
            SkillDefinition("livelihood_trainer", "Livelihood & Skills Trainer"),
            SkillDefinition("legal_aid_paralegal", "Legal Aid / Paralegal"),
            SkillDefinition("social_worker", "Social Worker"),
            SkillDefinition("project_coordinator", "Community Project Coordinator"),
        ),
    ),
    CategorySkillGroup(
        category=NeedCategory.FOOD_AND_NUTRITION,
        label="Food & Nutrition",
        skills=(
            SkillDefinition("community_kitchen_cook", "Community Kitchen Cook"),
            SkillDefinition("nutritionist", "Nutritionist / Dietitian"),
            SkillDefinition("ration_distribution_lead", "Ration Distribution Lead"),
            SkillDefinition("food_safety_inspector", "Food Safety & Hygiene Lead"),
            SkillDefinition("supply_logistics", "Food Supply Logistics"),
        ),
    ),
    CategorySkillGroup(
        category=NeedCategory.HOUSING_AND_SHELTER,
        label="Housing & Shelter",
        skills=(
            SkillDefinition("civil_mason", "Civil Mason"),
            SkillDefinition("carpenter", "Carpenter"),
            SkillDefinition("electrician", "Certified Electrician"),
            SkillDefinition("plumber", "Plumber"),
            SkillDefinition("temporary_shelter_engineer", "Temporary Shelter Engineer"),
            SkillDefinition("site_supervisor", "Site Safety Supervisor"),
        ),
    ),
    CategorySkillGroup(
        category=NeedCategory.ENVIRONMENT,
        label="Environment & WASH",
        skills=(
            SkillDefinition("water_sanitation_wash", "Water & Sanitation (WASH)"),
            SkillDefinition("waste_management_lead", "Waste Management Lead"),
            SkillDefinition("reforestation_worker", "Reforestation / Ecology Worker"),
            SkillDefinition("environmental_assessor", "Environmental Risk Assessor"),
        ),
    ),
    CategorySkillGroup(
        category=NeedCategory.OTHER,
        label="Other Community Support",
        skills=(
            SkillDefinition("general_field_volunteer", "General Field Volunteer"),
            SkillDefinition("coordination_assistant", "Field Coordination Assistant"),
            SkillDefinition("translator_interpreter", "Local Language Interpreter"),
            SkillDefinition("driver_transport", "Relief Vehicle Driver"),
        ),
    ),
)

_SKILLS_BY_CATEGORY: dict[NeedCategory, dict[str, SkillDefinition]] = {
    group.category: {skill.code: skill for skill in group.skills}
    for group in CATEGORY_SKILL_GROUPS
}


def get_allowed_skills_for_category(
    category: NeedCategory | str,
) -> dict[str, SkillDefinition]:
    """Return allowed skill definitions keyed by skill_code for the given category."""
    cat_enum = (
        category if isinstance(category, NeedCategory) else NeedCategory(category)
    )
    return _SKILLS_BY_CATEGORY.get(cat_enum, {})


def validate_and_normalize_skills(
    category: NeedCategory | str,
    raw_skills: list[dict[str, object]],
    *,
    require_positive_counts: bool = False,
) -> list[dict[str, object]]:
    """Validate selected skills against the category catalog and normalize labels.

    Raises ValueError if any skill does not belong to the selected category,
    is duplicated, or has an invalid minimum people count.
    """
    allowed = get_allowed_skills_for_category(category)
    seen: set[str] = set()
    normalized: list[dict[str, object]] = []

    for entry in raw_skills:
        code = str(entry.get("skill_code", "")).strip()
        if not code or code not in allowed:
            cat_val = category.value if isinstance(category, NeedCategory) else category
            raise ValueError(f"Skill '{code}' is not valid for category '{cat_val}'.")
        if code in seen:
            raise ValueError(f"Duplicate skill '{code}' is not permitted.")
        seen.add(code)

        raw_min = entry.get("min_people")
        if isinstance(raw_min, bool) or not isinstance(raw_min, int):
            raise TypeError(
                f"Minimum people required for skill '{code}' must be a whole number."
            )
        if raw_min < 0:
            raise ValueError(
                f"Minimum people required for skill '{code}' cannot be negative."
            )
        if require_positive_counts and raw_min < 1:
            raise ValueError(
                f"Minimum people required for skill '{code}' must be at least 1 before submitting for approval."
            )

        normalized.append(
            {
                "skill_code": code,
                "skill_label": allowed[code].label,
                "min_people": raw_min,
            }
        )

    return normalized
