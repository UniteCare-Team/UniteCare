"""Post-MT-01–MT-16 Stabilization & MT-05 Regression + End-to-End Integration Tests.

Zero live external AI calls; zero API keys; strict zero-billing defaults:
  UNITECARE_AI_ENABLED=false, all task flags false, UNITECARE_AI_ENABLED_PROVIDERS=[].

Verifies:
- BUG-MT05-01: Need description contains strictly operational need content — zero AI fallback
  or review notices in API responses, saved drafts, reopened drafts, or approval records.
- BUG-MT05-02: Original and translated text never contain appended AI availability or review
  notices across repeated save/edit/preview/translate operations.
- BUG-MT05-03: Translation fallback with AI disabled never labels unchanged original text as
  translated or claims translation succeeded (`translated_text is None`, honest unavailable state).
- BUG-MT05-04: Optional `pin_code` field in Need Draft create/update/detail/assist/approval with
  Indian 6-digit validation when supplied, backward-compatible `None`/empty handling, and zero
  fabrication when absent from source reports.
- BUG-MT05-05: Suggested fields metadata (`suggested_fields` vs `human_edited_fields`) preserved
  cleanly across create, edit, reopen, and explicit human submission.
- Full 14-step end-to-end manual workflow integration test (with AI completely disabled).
"""

from __future__ import annotations

import base64
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.config import Settings, get_settings
from app.database.base import Base
from app.database.session import get_db
from app.identity import (
    AuthAssuranceLevel,
    IdentifierType,
    IdentityService,
    RoleCode,
    ScopeType,
)
from app.identity.models import UserAccount
from app.main import create_app
from app.needs.enums import NeedCategory, NeedUrgency, NeedWorkflowStatus
from app.needs.models import CommunityNeed
from app.needs_officer.enums import (
    DuplicateReviewState,
    FieldSubmissionStatus,
    SubmissionVerificationState,
)
from app.needs_officer.models import FieldSubmission
from app.needs_officer.schemas import (
    NeedDraftCreateRequest,
    NeedDraftUpdateRequest,
    validate_optional_pin_code,
)
from app.organizations.models import Organization, OrganizationBranch
from app.sessions.enums import ClientType
from app.sessions.service import SessionService
from app.sessions.transport import MobileMemoryTokenSink

_FORBIDDEN_DESCRIPTION_NOTICES = (
    "[AI-suggested draft summary",
    "requires human verification]",
    "AI summary — review required",
    "AI did not review",
    "External AI disabled",
    "Deterministic synthesis used",
    "[Officer-reviewed Phase 6 extraction notes]",
    "(AI suggested baseline from reported count)",
)


def _make_sqlite_session() -> tuple[Any, Session]:
    engine = create_engine(
        "sqlite+pysqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
        future=True,
    )
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, autoflush=False, autocommit=False, future=True)
    return engine, factory()


def _make_ai_disabled_settings(tmp_path: Path | None = None) -> Settings:
    kwargs: dict[str, Any] = {
        "environment": "development",
        "ai_enabled": False,
        "ai_need_matching_verification_enabled": False,
        "ai_need_clustering_verification_enabled": False,
        "ai_need_draft_assistance_enabled": False,
        "ai_ngo_document_understanding_enabled": False,
        "ai_field_report_understanding_enabled": False,
        "ai_inventory_assistance_enabled": False,
        "ai_multilingual_translation_enabled": False,
        "ai_audio_speech_processing_enabled": False,
        "ai_enabled_providers": [],
        "ai_allow_mock_provider": False,
        "ai_allow_paid_models": False,
        "ai_allow_billing_upgrade": False,
        "ai_allow_automatic_credit_purchase": False,
    }
    if tmp_path is not None:
        kwargs["storage_local_root"] = str(tmp_path / "uploads")
    return Settings(**kwargs)


def _seed_org_branch_officer(
    db: Session,
    *,
    suffix: str = "mt05",
) -> tuple[Organization, OrganizationBranch, UserAccount]:
    org = Organization(
        name=f"Sundarban Relief {suffix.upper()}",
        display_name=f"Sundarban Relief {suffix.upper()}",
        slug=f"sundarban-{suffix}-{uuid4().hex[:6]}",
        registration_number=f"REG-{suffix.upper()}-{uuid4().hex[:6]}",
        verification_status="verified",
        status="active",
    )
    db.add(org)
    db.flush()

    branch = OrganizationBranch(
        organization_id=org.id,
        name=f"Gosaba Branch {suffix.upper()}",
        branch_code=f"GOS-{uuid4().hex[:4]}",
        is_headquarters=True,
        city="South 24 Parganas",
        state_province="West Bengal",
        country_code="IN",
        postal_code="743370",
        operational_status="active",
    )
    db.add(branch)
    db.flush()

    identity = IdentityService(db)
    user, _ident = identity.create_user_with_identifier(
        identifier_type=IdentifierType.EMAIL,
        raw_identifier=f"officer-{suffix}-{uuid4().hex[:8]}@unitecare.org",
        full_name="Ananya Bose",
        is_verified=True,
        is_primary=True,
    )
    identity.grant_role(
        user_id=user.id,
        role_code=RoleCode.NEEDS_OFFICER,
        scope_type=ScopeType.ORGANIZATION,
        scope_id=org.id,
    )
    identity.grant_role(
        user_id=user.id,
        role_code=RoleCode.NGO_HQ_ADMIN,
        scope_type=ScopeType.ORGANIZATION,
        scope_id=org.id,
    )
    db.flush()
    return org, branch, user


def _issue_bearer_token(db: Session, user: UserAccount, cfg: Settings) -> str:
    identity = IdentityService(db)
    ident = user.identifiers[0]
    principal = identity.build_authenticated_principal(
        user.id,
        verified_identifier=ident,
        assurance_level=AuthAssuranceLevel.AAL1,
        mfa_verified=False,
    )
    sink = MobileMemoryTokenSink()
    SessionService(session=db, settings=cfg).issue_session(
        principal, client_type=ClientType.ANDROID, transport_sink=sink
    )
    db.commit()
    sink.publish_after_commit()
    token = sink.extract_token_for_response()
    assert token is not None
    return token


def _make_client(db: Session, cfg: Settings) -> TestClient:
    app = create_app(settings=cfg)

    def _override_db():
        yield db

    app.dependency_overrides[get_db] = _override_db
    app.dependency_overrides[get_settings] = lambda: cfg
    return TestClient(app)


def _create_submission_record(
    db: Session,
    *,
    org_id: UUID,
    user_id: UUID,
    branch_id: UUID,
    pin_code: str | None = "743370",
    title: str = "Dry Food Rations Needed After Embankment Breach",
    description: str = "35 families in Gosaba Ward 4 need dry rice, lentils, and clean water.",
) -> FieldSubmission:
    sub = FieldSubmission(
        organization_id=org_id,
        branch_id=branch_id,
        submitted_by_user_id=user_id,
        submitter_role="volunteer",
        title=title,
        description=description,
        category=NeedCategory.FOOD_AND_NUTRITION.value,
        urgency=NeedUrgency.HIGH.value,
        locality="Gosaba Ward 4",
        pin_code=pin_code,
        city="South 24 Parganas",
        district="South 24 Parganas",
        state_province="West Bengal",
        country_code="IN",
        status=FieldSubmissionStatus.SUBMITTED.value,
        affected_families_count=35,
        affected_people_count=140,
        verification_state=SubmissionVerificationState.VERIFIED.value,
        duplicate_review_state=DuplicateReviewState.CLEARED.value,
        submitted_at=datetime.now(UTC),
    )
    db.add(sub)
    db.commit()
    return sub


# =============================================================================
# BUG-MT05-04: PIN Code Schema Validation Unit Tests
# =============================================================================


class TestPinCodeValidation:
    @pytest.mark.parametrize("raw_pin", ["743370", " 700019 ", "110001"])
    def test_accepts_valid_indian_six_digit_pin_codes(self, raw_pin: str) -> None:
        assert validate_optional_pin_code(raw_pin, "IN") == raw_pin.strip()

    @pytest.mark.parametrize("raw_pin", [None, "", "   "])
    def test_optional_blank_or_none_pin_normalizes_to_none(
        self, raw_pin: str | None
    ) -> None:
        assert validate_optional_pin_code(raw_pin, "IN") is None

    @pytest.mark.parametrize(
        "bad_pin",
        ["123", "12345", "1234567", "012345", "74337A", "abcdef", "743-370"],
    )
    def test_rejects_invalid_indian_pin_codes(self, bad_pin: str) -> None:
        with pytest.raises(ValueError, match="6-digit"):
            validate_optional_pin_code(bad_pin, "IN")
        with pytest.raises(ValueError):
            NeedDraftCreateRequest(title="Valid Title", pin_code=bad_pin)
        with pytest.raises(ValueError):
            NeedDraftUpdateRequest(pin_code=bad_pin)

    def test_create_draft_request_without_pin_code_is_backward_compatible(self) -> None:
        req = NeedDraftCreateRequest(
            title="Clean Drinking Water Supply",
            description="Water needed for 20 households.",
            city="Kolkata",
            state_province="West Bengal",
        )
        assert req.pin_code is None


# =============================================================================
# BUG-MT05-01, BUG-MT05-02, BUG-MT05-03, BUG-MT05-04, BUG-MT05-05 API Tests
# =============================================================================


class TestMt05DefectRegressions:
    def test_bug_mt05_01_deterministic_assist_never_injects_ai_notices_into_description_or_resources(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        _, db = _make_sqlite_session()
        cfg = _make_ai_disabled_settings()
        monkeypatch.setattr("app.needs_officer.service.get_settings", lambda: cfg)
        org, branch, user = _seed_org_branch_officer(db)
        sub = _create_submission_record(
            db, org_id=org.id, user_id=user.id, branch_id=branch.id, pin_code="743370"
        )
        token = _issue_bearer_token(db, user, cfg)
        client = _make_client(db, cfg)

        resp = client.post(
            "/api/v1/needs-officer/drafts/assist",
            headers={"Authorization": f"Bearer {token}"},
            json={"source_submission_ids": [str(sub.id)]},
        )
        assert resp.status_code == 200, resp.text
        data = resp.json()

        # Operational status stays in metadata fields, NEVER inside problem_summary or resources
        assert data["external_ai_used"] is False
        assert data["ai_availability_state"] == "ai_disabled"
        summary = data["problem_summary"]
        for forbidden in _FORBIDDEN_DESCRIPTION_NOTICES:
            assert forbidden not in summary, f"Forbidden notice leaked: {forbidden}"
        assert "35 families in Gosaba Ward 4" in summary

        for item in data["recommended_resources"]:
            for forbidden in _FORBIDDEN_DESCRIPTION_NOTICES:
                assert forbidden not in item["name"]

        # BUG-MT05-04 & BUG-MT05-05: pin_code propagated when present and tracked in suggested_fields
        assert data["pin_code"] == "743370"
        assert "pin_code" in data["ai_provenance"]["suggested_fields"]
        assert "description" in data["ai_provenance"]["suggested_fields"]

    def test_bug_mt05_04_pin_code_never_fabricated_when_missing_from_source(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        _, db = _make_sqlite_session()
        cfg = _make_ai_disabled_settings()
        monkeypatch.setattr("app.needs_officer.service.get_settings", lambda: cfg)
        org, branch, user = _seed_org_branch_officer(db, suffix="nopin")
        sub = _create_submission_record(
            db, org_id=org.id, user_id=user.id, branch_id=branch.id, pin_code=None
        )
        token = _issue_bearer_token(db, user, cfg)
        client = _make_client(db, cfg)

        resp = client.post(
            "/api/v1/needs-officer/drafts/assist",
            headers={"Authorization": f"Bearer {token}"},
            json={"source_submission_ids": [str(sub.id)]},
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["pin_code"] is None
        assert "pin_code" not in data["ai_provenance"]["suggested_fields"]

    def test_bug_mt05_02_and_03_translation_disabled_preserves_original_and_never_fakes_translation(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        _, db = _make_sqlite_session()
        cfg = _make_ai_disabled_settings()
        monkeypatch.setattr("app.needs_officer.service.get_settings", lambda: cfg)
        monkeypatch.setattr("app.needs_officer.multilingual.get_settings", lambda: cfg)
        _org, _branch, user = _seed_org_branch_officer(db, suffix="tr")
        token = _issue_bearer_token(db, user, cfg)
        client = _make_client(db, cfg)

        original = "35 families in Gosaba Ward 4 need dry rice and clean water."
        resp = client.post(
            "/api/v1/needs-officer/translate",
            headers={"Authorization": f"Bearer {token}"},
            json={
                "source_text": original,
                "source_language": "en",
                "target_language": "bn",
                "content_kind": "need_draft_description",
            },
        )
        assert resp.status_code == 200, resp.text
        body = resp.json()

        # BUG-MT05-02: original text is preserved verbatim with zero appended notices
        assert body["original_text"] == original
        for forbidden in _FORBIDDEN_DESCRIPTION_NOTICES:
            assert forbidden not in body["original_text"]

        # BUG-MT05-03: no fake translation, no unchanged text labeled as translated
        assert body["translated_text"] is None
        assert body["translation_state"] == "ai_unavailable"
        assert body["ai_availability_state"] == "disabled"
        assert body["external_ai_used"] is False
        assert body["auto_applied"] is False


# =============================================================================
# Section 11: End-to-End 14-Step Manual Workflow Integration Test (AI Disabled)
# =============================================================================


class TestManualWorkflowEndToEndAiDisabled:
    def test_full_manual_field_report_to_approval_queue_flow(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Executes the complete manual operational workflow with all AI flags OFF."""
        _, db = _make_sqlite_session()
        cfg = _make_ai_disabled_settings(tmp_path)
        monkeypatch.setattr("app.needs_officer.service.get_settings", lambda: cfg)
        monkeypatch.setattr("app.needs_officer.multilingual.get_settings", lambda: cfg)
        monkeypatch.setattr(
            "app.needs_officer.document_understanding.get_settings", lambda: cfg
        )
        monkeypatch.setattr("app.core.config.get_settings", lambda: cfg)

        _org, branch, user = _seed_org_branch_officer(db, suffix="e2e")
        token = _issue_bearer_token(db, user, cfg)
        client = _make_client(db, cfg)
        headers = {"Authorization": f"Bearer {token}"}

        # Step 1: Submit a field report manually with AI disabled
        original_report_desc = (
            "45 flood-affected households in Gosaba Ward 2 require dry ration kits "
            "and oral rehydration packets within 48 hours."
        )
        create_sub = client.post(
            "/api/v1/needs-officer/submissions",
            headers=headers,
            json={
                "title": "Gosaba Ward 2 Flood Ration Request",
                "description": original_report_desc,
                "category": "food_and_nutrition",
                "urgency": "high",
                "branch_id": str(branch.id),
                "locality": "Gosaba Ward 2",
                "pin_code": "743370",
                "city": "South 24 Parganas",
                "district": "South 24 Parganas",
                "state_province": "West Bengal",
                "country_code": "IN",
                "affected_families_count": 45,
                "affected_people_count": 180,
            },
        )
        assert create_sub.status_code == 201, create_sub.text
        sub_data = create_sub.json()
        sub_id = sub_data["id"]
        assert sub_id
        assert sub_data["description"] == original_report_desc

        # Step 2: Confirm submission appears in Need Officer workspace list & detail
        list_resp = client.get("/api/v1/needs-officer/submissions", headers=headers)
        assert list_resp.status_code == 200
        assert any(item["id"] == sub_id for item in list_resp.json()["items"])

        # Step 3: Upload a supporting PDF document attachment and verify download/preview
        sample_pdf = b"%PDF-1.4\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF\n"
        upload_resp = client.post(
            f"/api/v1/needs-officer/submissions/{sub_id}/attachments",
            headers=headers,
            json={
                "file_name": "ward2_field_notes.pdf",
                "mime_type": "application/pdf",
                "file_content_base64": base64.b64encode(sample_pdf).decode("ascii"),
                "attachment_kind": "supporting_document",
            },
        )
        assert upload_resp.status_code == 201, upload_resp.text
        att_id = upload_resp.json()["id"]

        preview_resp = client.get(
            f"/api/v1/needs-officer/submissions/{sub_id}/attachments/{att_id}/download?inline=true",
            headers=headers,
        )
        assert preview_resp.status_code == 200
        assert preview_resp.content.startswith(b"%PDF-1.4")

        # Step 4: Preview / inspect submission detail and transition to under_review + edit
        sub_detail = client.get(
            f"/api/v1/needs-officer/submissions/{sub_id}", headers=headers
        )
        assert sub_detail.status_code == 200
        assert any(a["id"] == att_id for a in sub_detail.json()["attachments"])

        status_resp = client.post(
            f"/api/v1/needs-officer/submissions/{sub_id}/actions/start-review",
            headers=headers,
            json={},
        )
        assert status_resp.status_code == 200, status_resp.text
        assert status_resp.json()["status"] == "under_review"

        edit_sub = client.patch(
            f"/api/v1/needs-officer/submissions/{sub_id}/correct",
            headers=headers,
            json={
                "locality": "Gosaba Ward 2 (Verified)",
                "correction_reason": "Officer verified locality with field volunteer.",
            },
        )
        assert edit_sub.status_code == 200, edit_sub.text
        assert edit_sub.json()["locality"] == "Gosaba Ward 2 (Verified)"
        assert edit_sub.json()["description"] == original_report_desc

        # Step 5: Phase 6 document understanding shows AI unavailable without altering source text
        understand_resp = client.post(
            f"/api/v1/needs-officer/submissions/{sub_id}/understand",
            headers=headers,
            json={"attachment_id": att_id, "document_kind": "field_report"},
        )
        assert understand_resp.status_code == 200, understand_resp.text
        understand_body = understand_resp.json()
        assert understand_body["ai_understanding_state"] == "ai_unavailable"
        assert (
            understand_body["ai_understanding_provenance"]["external_ai_used"] is False
        )
        assert (
            understand_body["ai_understanding_provenance"]["ai_availability_state"]
            == "ai_disabled"
        )
        assert understand_body["description"] == original_report_desc

        # Step 6: Request draft assistance (deterministic fallback) — verify clean content
        assist_resp = client.post(
            "/api/v1/needs-officer/drafts/assist",
            headers=headers,
            json={"source_submission_ids": [sub_id]},
        )
        assert assist_resp.status_code == 200, assist_resp.text
        assist_data = assist_resp.json()
        assert assist_data["external_ai_used"] is False
        assert assist_data["pin_code"] == "743370"
        for forbidden in _FORBIDDEN_DESCRIPTION_NOTICES:
            assert forbidden not in assist_data["problem_summary"]

        # Step 7: Translation check with AI disabled preserves original text & returns null translation
        tr_resp = client.post(
            "/api/v1/needs-officer/translate",
            headers=headers,
            json={
                "source_text": assist_data["problem_summary"],
                "target_language": "bn",
                "content_kind": "need_draft_description",
            },
        )
        assert tr_resp.status_code == 200
        assert tr_resp.json()["original_text"] == assist_data["problem_summary"]
        assert tr_resp.json()["translated_text"] is None
        assert tr_resp.json()["translation_state"] == "ai_unavailable"

        # Step 8: Invalid PIN code rejected before save
        bad_draft = client.post(
            "/api/v1/needs-officer/drafts",
            headers=headers,
            json={
                "title": assist_data["suggested_title"],
                "description": assist_data["problem_summary"],
                "city": "South 24 Parganas",
                "state_province": "West Bengal",
                "pin_code": "123",
                "country_code": "IN",
            },
        )
        assert bad_draft.status_code == 422

        # Step 9: Create & save Need Draft with clean description & valid Indian PIN code
        create_draft = client.post(
            "/api/v1/needs-officer/drafts",
            headers=headers,
            json={
                "title": assist_data["suggested_title"],
                "description": assist_data["problem_summary"],
                "branch_id": str(branch.id),
                "source_submission_ids": [sub_id],
                "address_line": "Near Gosaba Ferry Ghat, Ward 2",
                "locality": "Gosaba Ward 2 (Verified)",
                "city": "South 24 Parganas",
                "district": "South 24 Parganas",
                "state_province": "West Bengal",
                "pin_code": "743370",
                "country_code": "IN",
                "urgency": "high",
                "category": "food_and_nutrition",
                "required_resources": assist_data["recommended_resources"],
                "contact_name": "Ananya Bose",
                "contact_phone": "+919800001122",
                "ai_provenance": assist_data["ai_provenance"],
            },
        )
        assert create_draft.status_code == 201, create_draft.text
        draft_id = create_draft.json()["id"]
        assert create_draft.json()["pin_code"] == "743370"
        for forbidden in _FORBIDDEN_DESCRIPTION_NOTICES:
            assert forbidden not in create_draft.json()["description"]

        # Verify persisted DB row directly
        persisted_need = db.scalar(
            select(CommunityNeed).where(CommunityNeed.id == UUID(draft_id))
        )
        assert persisted_need is not None
        assert persisted_need.pin_code == "743370"
        for forbidden in _FORBIDDEN_DESCRIPTION_NOTICES:
            assert forbidden not in persisted_need.description

        # Step 10 & 11: Reopen, edit repeatedly, and confirm no duplicated notices & PIN update works
        edited_desc = (
            "45 flood-affected households in Gosaba Ward 2 urgently require 45 dry "
            "ration kits and ORS packets verified by field officer."
        )
        for updated_pin in ("743370", "743371"):
            patch_resp = client.patch(
                f"/api/v1/needs-officer/drafts/{draft_id}",
                headers=headers,
                json={"description": edited_desc, "pin_code": updated_pin},
            )
            assert patch_resp.status_code == 200, patch_resp.text
            reopened = client.get(
                f"/api/v1/needs-officer/drafts/{draft_id}", headers=headers
            )
            assert reopened.status_code == 200
            reopened_body = reopened.json()
            assert reopened_body["description"] == edited_desc
            assert reopened_body["pin_code"] == updated_pin
            assert (
                "description" in reopened_body["ai_provenance"]["human_edited_fields"]
            )
            assert "pin_code" in reopened_body["ai_provenance"]["human_edited_fields"]

        # Step 12 & 13: Explicitly submit draft to Approval Queue & verify Approval Detail
        submit_resp = client.post(
            f"/api/v1/needs-officer/drafts/{draft_id}/submit", headers=headers
        )
        assert submit_resp.status_code == 200, submit_resp.text
        assert (
            submit_resp.json()["workflow_status"]
            == NeedWorkflowStatus.PENDING_APPROVAL.value
        )

        approval_detail = client.get(
            f"/api/v1/needs-officer/approvals/{draft_id}", headers=headers
        )
        assert approval_detail.status_code == 200, approval_detail.text
        approval_body = approval_detail.json()
        assert approval_body["description"] == edited_desc
        assert approval_body["pin_code"] == "743371"
        for forbidden in _FORBIDDEN_DESCRIPTION_NOTICES:
            assert forbidden not in approval_body["description"]

        # Step 14: Original source field report description remains untouched
        final_sub = client.get(
            f"/api/v1/needs-officer/submissions/{sub_id}", headers=headers
        )
        assert final_sub.status_code == 200
        assert final_sub.json()["description"] == original_report_desc
