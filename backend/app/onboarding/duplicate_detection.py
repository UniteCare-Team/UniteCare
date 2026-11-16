"""Deterministic Duplicate NGO Detection Engine (WP6-B).

Provides review-support matching signals to detect suspected duplicate registrations
without automatically rejecting applications.
"""

import re
from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.onboarding.contracts import DuplicateCandidateDTO
from app.onboarding.models import (
    DuplicateOrganizationCandidate,
    OrganizationApplication,
)


def normalize_reg_number(val: str) -> str:
    """Normalize registration number by removing punctuation, spaces, and lowercasing."""
    if not val:
        return ""
    return re.sub(r"[^a-zA-Z0-9]", "", val).lower()


def normalize_legal_name(val: str) -> str:
    """Normalize legal name by removing common entity suffixes and punctuation."""
    if not val:
        return ""
    cleaned = val.strip().lower()
    cleaned = re.sub(r"[^a-zA-Z0-9\s]", "", cleaned)
    tokens = [
        t
        for t in cleaned.split()
        if t
        not in {
            "society",
            "trust",
            "foundation",
            "organization",
            "ngo",
            "association",
            "committee",
            "india",
            "kalyan",
            "samity",
            "samiti",
        }
    ]
    return " ".join(tokens) or cleaned


def normalize_phone_digits(val: str) -> str:
    """Extract standard trailing 10 digits for national comparison."""
    if not val:
        return ""
    digits = re.sub(r"\D", "", val)
    return digits[-10:] if len(digits) >= 10 else digits


class DuplicateDetectionEngine:
    """Deterministic duplicate matching engine for NGO onboarding."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def scan_for_duplicates(
        self,
        application: OrganizationApplication,
    ) -> list[DuplicateCandidateDTO]:
        """Scan existing applications for duplicate signals matching this application."""
        candidates: dict[UUID, list[dict[str, Any]]] = {}

        target_reg = normalize_reg_number(application.registration_number)
        target_name = normalize_legal_name(application.legal_name)
        target_email = application.official_email.strip().lower()
        target_phone = normalize_phone_digits(application.official_phone)

        # Query existing submitted/approved/under-review applications (excluding self)
        stmt = (
            select(OrganizationApplication)
            .where(OrganizationApplication.id != application.id)
            .where(
                OrganizationApplication.status.in_(
                    ["submitted", "under_review", "approved", "correction_requested"]
                )
            )
        )
        existing_apps = self._session.execute(stmt).scalars().all()

        for candidate in existing_apps:
            signals: list[dict[str, Any]] = []

            # 1. Registration number match (highest confidence)
            cand_reg = normalize_reg_number(candidate.registration_number)
            if target_reg and cand_reg and target_reg == cand_reg:
                signals.append(
                    {
                        "signal": "registration_number",
                        "target_value": application.registration_number,
                        "matched_value": candidate.registration_number,
                        "weight": 1.0,
                        "description": "Exact registration number match",
                    }
                )

            # 2. Email match
            cand_email = candidate.official_email.strip().lower()
            if target_email and cand_email and target_email == cand_email:
                signals.append(
                    {
                        "signal": "official_email",
                        "target_value": application.official_email,
                        "matched_value": candidate.official_email,
                        "weight": 0.9,
                        "description": "Exact official email match",
                    }
                )

            # 3. Legal Name match
            cand_name = normalize_legal_name(candidate.legal_name)
            if target_name and cand_name:
                if target_name == cand_name:
                    signals.append(
                        {
                            "signal": "legal_name",
                            "target_value": application.legal_name,
                            "matched_value": candidate.legal_name,
                            "weight": 0.85,
                            "description": "Normalized legal name exact match",
                        }
                    )
                elif (
                    len(target_name) > 5
                    and len(cand_name) > 5
                    and (target_name in cand_name or cand_name in target_name)
                ):
                    signals.append(
                        {
                            "signal": "legal_name_fuzzy",
                            "target_value": application.legal_name,
                            "matched_value": candidate.legal_name,
                            "weight": 0.65,
                            "description": "Legal name substring overlap",
                        }
                    )

            # 4. Telephone match
            cand_phone = normalize_phone_digits(candidate.official_phone)
            if target_phone and cand_phone and target_phone == cand_phone:
                signals.append(
                    {
                        "signal": "official_phone",
                        "target_value": application.official_phone,
                        "matched_value": candidate.official_phone,
                        "weight": 0.75,
                        "description": "Official contact telephone match",
                    }
                )

            if signals:
                candidates[candidate.id] = signals

        results: list[DuplicateCandidateDTO] = []
        for cand_id, sigs in candidates.items():
            max_confidence = max(s["weight"] for s in sigs)
            results.append(
                DuplicateCandidateDTO(
                    matched_application_id=cand_id,
                    matched_organization_id=None,
                    match_signals=sigs,
                    confidence_score=max_confidence,
                )
            )

        return results

    def record_duplicate_candidates(
        self,
        application_id: UUID,
        candidates: list[DuplicateCandidateDTO],
    ) -> None:
        """Persist duplicate candidates for human reviewer inspection."""
        for dto in candidates:
            record = DuplicateOrganizationCandidate(
                application_id=application_id,
                matched_application_id=dto.matched_application_id,
                matched_organization_id=dto.matched_organization_id,
                match_signals=dto.match_signals,
                confidence_score=dto.confidence_score,
                is_reviewed=False,
            )
            self._session.add(record)
