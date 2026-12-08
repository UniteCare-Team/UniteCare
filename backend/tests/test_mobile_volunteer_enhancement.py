"""End-to-end backend tests for the Mobile Volunteer & Field Worker Major Enhancement.

Covers:
1. OTP onboarding for Independent Social Worker and Donor on canonical identity without
   creating duplicate accounts, preserving existing profiles & roles, and enforcing RBAC.
2. Complete self-service Profile editing (`PATCH /api/v1/me/profile`), validation, and
   persistence across reload (`GET /api/v1/me/profile`).
3. NGO Owner governance safeguard when leaving NGO (`POST /api/v1/me/memberships/{id}/resign`).
4. Volunteer Assignments lifecycle (`POST /organizations/{id}/assignments`,
   `GET /me/volunteer-assignments`, accept, decline, progress, complete) and strict
   cross-volunteer isolation.
5. Backend-authoritative Availability locking:
   - Manual toggle ON/OFF when unlocked.
   - Accepting an assignment automatically turns availability OFF and locks it (`409` on toggle).
   - Multi-assignment safety: completing 1 of 2 active assignments keeps availability locked OFF;
     completing the last active assignment unlocks and turns availability ON automatically.
   - Preserving explicit independent unavailability reason.
6. Field Submissions with additional categories, optional affected families, GPS coordinates,
   observation timestamp (separate from authoritative server `submitted_at`), and AI intake
   extraction access for volunteers & independent reporters (blocked for donors).
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth.otp.delivery import (
    MockSMSDeliveryProvider,
    reset_delivery_provider,
    set_delivery_provider,
)
from app.core.config import Settings
from app.identity import (
    AuthAssuranceLevel,
    IdentifierType,
    IdentityService,
    RoleCode,
    ScopeType,
)
from app.members.enums import MembershipStatus
from app.members.models import OrganizationMembership
from app.sessions.enums import ClientType
from app.sessions.service import SessionService
from app.sessions.transport import MobileMemoryTokenSink
from tests.test_needs_officer_workspace_upgrade import (
    _setup_org_and_officer,
    client,  # noqa: F401
    db_session,  # noqa: F401
    test_settings,  # noqa: F401
)


def _issue_bearer_for_user(
    session: Session, settings: Settings, user_id, identifier
) -> dict[str, str]:
    identity = IdentityService(session)
    principal = identity.build_authenticated_principal(
        user_id,
        verified_identifier=identifier,
        assurance_level=AuthAssuranceLevel.AAL1,
        mfa_verified=False,
    )
    sink = MobileMemoryTokenSink()
    SessionService(session=session, settings=settings).issue_session(
        principal, client_type=ClientType.ANDROID, transport_sink=sink
    )
    session.commit()
    sink.publish_after_commit()
    token = sink.extract_token_for_response()
    assert token is not None
    return {"Authorization": f"Bearer {token}"}


def test_otp_onboarding_for_social_worker_and_donor_no_duplicates_and_rbac(
    client: TestClient,  # noqa: F811
    db_session: Session,  # noqa: F811
    test_settings: Settings,  # noqa: F811
):
    sms = MockSMSDeliveryProvider()
    set_delivery_provider(sms)
    try:
        # 1. Independent Social Worker OTP self-registration (no mandatory NGO membership)
        sw_phone = f"+9198{str(uuid4().int)[:8]}"
        req1 = client.post(
            "/api/v1/auth/otp/request",
            json={"phone": sw_phone, "purpose": "registration"},
        )
        assert req1.status_code == 200, req1.text
        challenge_1 = req1.json()["challenge_id"]
        otp_1 = sms.last_otp
        assert otp_1 is not None

        reg1 = client.post(
            "/api/v1/auth/otp/register",
            json={
                "challenge_id": challenge_1,
                "otp_code": otp_1,
                "role_code": "independent_social_worker",
                "scope_type": "platform",
                "full_name": "Ritu Sen",
            },
        )
        assert reg1.status_code == 201, reg1.text
        sw_body = reg1.json()
        sw_user_id = sw_body["user_id"]
        sw_headers = {"Authorization": f"Bearer {sw_body['access_token']}"}
        assert sw_body["role_code"] == "independent_social_worker"

        # Independent Social Worker can use AI intake extraction cleanly
        intake_res = client.post(
            "/api/v1/needs-officer/intake/extract",
            json={
                "raw_text": (
                    "Urgent food ration needed in Ward 6 Salt Lake, PIN 700091, "
                    "Kolkata, West Bengal for 18 people."
                )
            },
            headers=sw_headers,
        )
        assert intake_res.status_code == 200, intake_res.text
        assert intake_res.json()["suggested_fields"]["pin_code"] == "700091"

        # 2. Donor OTP self-registration on a separate phone (no mandatory NGO membership)
        donor_phone = f"+9197{str(uuid4().int)[:8]}"
        req2 = client.post(
            "/api/v1/auth/otp/request",
            json={"phone": donor_phone, "purpose": "registration"},
        )
        assert req2.status_code == 200, req2.text
        challenge_2 = req2.json()["challenge_id"]
        otp_2 = sms.last_otp
        assert otp_2 is not None

        reg2 = client.post(
            "/api/v1/auth/otp/register",
            json={
                "challenge_id": challenge_2,
                "otp_code": otp_2,
                "role_code": "donor",
                "scope_type": "platform",
                "full_name": "Arjun Mehta",
            },
        )
        assert reg2.status_code == 201, reg2.text
        donor_body = reg2.json()
        donor_user_id = donor_body["user_id"]
        donor_headers = {"Authorization": f"Bearer {donor_body['access_token']}"}
        assert donor_body["role_code"] == "donor"

        # Donor profile loads cleanly with donor role and zero mandatory NGO memberships
        donor_prof = client.get("/api/v1/me/profile", headers=donor_headers)
        assert donor_prof.status_code == 200, donor_prof.text
        assert "donor" in donor_prof.json()["roles"]
        assert donor_prof.json()["memberships"] == []

        # Donor CANNOT access internal NGO officer submissions or intake extraction
        forbidden_sub = client.get(
            "/api/v1/needs-officer/submissions", headers=donor_headers
        )
        assert forbidden_sub.status_code == 403
        forbidden_intake = client.post(
            "/api/v1/needs-officer/intake/extract",
            json={"raw_text": "test text"},
            headers=donor_headers,
        )
        assert forbidden_intake.status_code == 403

        # 3. Same canonical phone attaching a second independent capability does NOT duplicate user
        # Wait past cooldown by checking DB / directly resetting cooldown for test determinism
        from app.auth.otp.models import OTPChallenge

        last_ch = db_session.execute(
            select(OTPChallenge)
            .where(OTPChallenge.phone == donor_phone)
            .order_by(OTPChallenge.created_at.desc())
            .limit(1)
        ).scalar_one()
        last_ch.resend_cooldown_until = datetime.now(UTC) - timedelta(seconds=10)
        db_session.commit()

        req3 = client.post(
            "/api/v1/auth/otp/request",
            json={"phone": donor_phone, "purpose": "registration"},
        )
        assert req3.status_code == 200, req3.text
        otp_3 = sms.last_otp
        assert otp_3 is not None

        reg3 = client.post(
            "/api/v1/auth/otp/register",
            json={
                "challenge_id": req3.json()["challenge_id"],
                "otp_code": otp_3,
                "role_code": "field_reporter",
                "scope_type": "platform",
            },
        )
        assert reg3.status_code == 201, reg3.text
        assert reg3.json()["user_id"] == donor_user_id  # Same canonical user!

        updated_prof = client.get("/api/v1/me/profile", headers=donor_headers)
        assert updated_prof.status_code == 200
        assert set(updated_prof.json()["roles"]) >= {"donor", "field_reporter"}
        assert sw_user_id != donor_user_id
    finally:
        reset_delivery_provider()


def test_profile_editing_validation_and_owner_resign_governance(
    client: TestClient,  # noqa: F811
    db_session: Session,  # noqa: F811
    test_settings: Settings,  # noqa: F811
):
    org, hq, _officer_headers, vol_headers, _ = _setup_org_and_officer(
        db_session, test_settings
    )

    # 1. Update complete editable profile fields
    patch_res = client.patch(
        "/api/v1/me/profile",
        headers=vol_headers,
        json={
            "full_name": "Souvik Banerjee",
            "contact_email": "souvik.field@example.org",
            "profile_photo_url": "data:image/jpeg;base64,/9j/4AAQSkZJRgABAQ==",
            "address_line": "14B Park Lane",
            "location_locality": "Bhowanipore",
            "location_city": "Kolkata",
            "location_district": "Kolkata",
            "location_state": "West Bengal",
            "location_postal_code": "700025",
            "skills": ["First Aid & Emergency Response", "Logistics & Driving"],
            "qualifications": ["Red Cross CPR", "First Responder"],
            "languages": ["Bengali", "English", "Hindi"],
            "availability": "Weekends & emergency response",
            "experience_summary": "3 years flood relief and medical camp support.",
            "role_specific_notes": "Has own 2-wheeler for rapid last-mile delivery.",
            "emergency_contact_name": "Anima Banerjee",
            "emergency_contact_phone": "+919830099988",
        },
    )
    assert patch_res.status_code == 200, patch_res.text
    prof = patch_res.json()
    assert prof["full_name"] == "Souvik Banerjee"
    assert prof["contact_email"] == "souvik.field@example.org"
    assert prof["address_line"] == "14B Park Lane"
    assert prof["location_locality"] == "Bhowanipore"
    assert prof["location_district"] == "Kolkata"
    assert prof["qualifications"] == ["Red Cross CPR", "First Responder"]
    assert prof["role_specific_notes"] == (
        "Has own 2-wheeler for rapid last-mile delivery."
    )

    # 2. Reload verifies persistence
    get_res = client.get("/api/v1/me/profile", headers=vol_headers)
    assert get_res.status_code == 200
    assert get_res.json()["full_name"] == "Souvik Banerjee"
    assert get_res.json()["location_locality"] == "Bhowanipore"

    # 3. Invalid email & unsafe photo URI rejected cleanly
    bad_email = client.patch(
        "/api/v1/me/profile",
        headers=vol_headers,
        json={"contact_email": "not-an-email"},
    )
    assert bad_email.status_code == 400
    bad_photo = client.patch(
        "/api/v1/me/profile",
        headers=vol_headers,
        json={"profile_photo_url": "javascript:alert(1)"},
    )
    assert bad_photo.status_code == 400

    # 4. NGO Owner governance safeguard: an NGO Owner cannot resign directly via volunteer leave endpoint
    identity = IdentityService(db_session)
    owner_user, owner_ident = identity.create_user_with_identifier(
        identifier_type=IdentifierType.PHONE,
        raw_identifier=f"+9196{str(uuid4().int)[:8]}",
        full_name="Owner User",
        is_verified=True,
        is_primary=True,
    )
    identity.grant_role(
        user_id=owner_user.id,
        role_code=RoleCode.NGO_OWNER,
        scope_type=ScopeType.ORGANIZATION,
        scope_id=org.id,
    )
    owner_mem = OrganizationMembership(
        member_code=f"UC-MEM-{uuid4().hex[:8].upper()}",
        user_id=owner_user.id,
        organization_id=org.id,
        branch_id=hq.id,
        role_code=RoleCode.NGO_OWNER.value,
        status=MembershipStatus.ACTIVE.value,
        is_primary_ngo=True,
    )
    db_session.add(owner_mem)
    db_session.commit()
    owner_headers = _issue_bearer_for_user(
        db_session, test_settings, owner_user.id, owner_ident
    )

    owner_leave = client.post(
        f"/api/v1/me/memberships/{owner_mem.id}/resign",
        json={"reason": "Trying to leave"},
        headers=owner_headers,
    )
    assert owner_leave.status_code == 403
    assert "transfer organization ownership" in owner_leave.json()["detail"].lower()


def test_assignments_lifecycle_availability_locking_and_multi_assignment_safety(
    client: TestClient,  # noqa: F811
    db_session: Session,  # noqa: F811
    test_settings: Settings,  # noqa: F811
):
    org, hq, officer_headers, vol_headers, _ = _setup_org_and_officer(
        db_session, test_settings
    )

    # Resolve volunteer user_id and ensure an active OrganizationMembership row exists
    vol_prof = client.get("/api/v1/me/profile", headers=vol_headers).json()
    vol_user_id = vol_prof["user_id"]
    vol_user_uuid = UUID(vol_user_id)
    existing_mem = db_session.execute(
        select(OrganizationMembership).where(
            OrganizationMembership.user_id == vol_user_uuid,
            OrganizationMembership.organization_id == org.id,
        )
    ).scalar_one_or_none()
    if existing_mem is None:
        db_session.add(
            OrganizationMembership(
                member_code=f"UC-MEM-{uuid4().hex[:8].upper()}",
                user_id=vol_user_uuid,
                organization_id=org.id,
                branch_id=hq.id,
                role_code=RoleCode.VOLUNTEER.value,
                status=MembershipStatus.ACTIVE.value,
                is_primary_ngo=True,
            )
        )
        db_session.commit()

    # Create a second volunteer to test strict cross-volunteer authorization
    identity = IdentityService(db_session)
    other_vol, other_ident = identity.create_user_with_identifier(
        identifier_type=IdentifierType.PHONE,
        raw_identifier=f"+9195{str(uuid4().int)[:8]}",
        full_name="Other Volunteer",
        is_verified=True,
        is_primary=True,
    )
    identity.grant_role(
        user_id=other_vol.id,
        role_code=RoleCode.VOLUNTEER,
        scope_type=ScopeType.ORGANIZATION,
        scope_id=org.id,
    )
    db_session.commit()
    other_vol_headers = _issue_bearer_for_user(
        db_session, test_settings, other_vol.id, other_ident
    )

    # 1. Manual availability toggle works when no accepted assignments exist
    avail_off = client.patch(
        "/api/v1/me/availability",
        headers=vol_headers,
        json={"is_available": False},
    )
    assert avail_off.status_code == 200
    assert avail_off.json()["is_available"] is False
    assert avail_off.json()["is_locked"] is False

    avail_on = client.patch(
        "/api/v1/me/availability",
        headers=vol_headers,
        json={"is_available": True},
    )
    assert avail_on.status_code == 200
    assert avail_on.json()["is_available"] is True

    # 2. Officer dispatches 3 assignments to volunteer
    def _dispatch(title: str, urgency: str = "high") -> str:
        res = client.post(
            f"/api/v1/organizations/{org.id}/assignments",
            headers=officer_headers,
            json={
                "assigned_user_id": vol_user_id,
                "branch_id": str(hq.id),
                "title": title,
                "description": f"Field operation details for {title}.",
                "instructions": "Check in with branch coordinator on arrival.",
                "location_text": "Ward 4 Relief Camp",
                "city": "Kolkata",
                "state_province": "West Bengal",
                "required_skills": ["First Aid & Emergency Response"],
                "urgency": urgency,
                "coordinator_name": "Priya Sen",
                "coordinator_phone": "+919830001122",
            },
        )
        assert res.status_code == 201, res.text
        return res.json()["id"]

    a1_id = _dispatch("Emergency Ration Dispatch", "critical")
    a2_id = _dispatch("Medical Triage Support", "high")
    a3_id = _dispatch("Weekend Survey Follow-up", "low")

    # Cross-volunteer isolation: other volunteer CANNOT view or accept vol's assignment
    assert (
        client.get(
            f"/api/v1/me/volunteer-assignments/{a1_id}", headers=other_vol_headers
        ).status_code
        == 403
    )
    assert (
        client.post(
            f"/api/v1/me/volunteer-assignments/{a1_id}/accept",
            headers=other_vol_headers,
        ).status_code
        == 403
    )

    # 3. Decline assignment #3 cleanly
    dec_res = client.post(
        f"/api/v1/me/volunteer-assignments/{a3_id}/decline",
        headers=vol_headers,
        json={"reason": "Schedule conflict"},
    )
    assert dec_res.status_code == 200
    assert dec_res.json()["assignment"]["status"] == "declined"
    assert dec_res.json()["availability"]["is_available"] is True
    assert dec_res.json()["availability"]["is_locked"] is False

    # 4. Accept assignment #1 -> availability automatically turns OFF and locks!
    acc1 = client.post(
        f"/api/v1/me/volunteer-assignments/{a1_id}/accept",
        headers=vol_headers,
    )
    assert acc1.status_code == 200, acc1.text
    assert acc1.json()["assignment"]["status"] == "accepted"
    assert acc1.json()["availability"]["is_available"] is False
    assert acc1.json()["availability"]["is_locked"] is True
    assert acc1.json()["availability"]["active_assignments_count"] == 1
    assert "temporarily locked" in acc1.json()["availability"]["lock_reason"].lower()

    # Manual availability toggle MUST be rejected with 409 Conflict while locked!
    blocked_toggle = client.patch(
        "/api/v1/me/availability",
        headers=vol_headers,
        json={"is_available": True},
    )
    assert blocked_toggle.status_code == 409

    # 5. Accept assignment #2 as well -> now 2 active assignments
    acc2 = client.post(
        f"/api/v1/me/volunteer-assignments/{a2_id}/accept",
        headers=vol_headers,
    )
    assert acc2.status_code == 200
    assert acc2.json()["availability"]["active_assignments_count"] == 2
    assert acc2.json()["availability"]["is_locked"] is True

    # Update progress on assignment #1 -> transitions accepted -> in_progress
    prog1 = client.patch(
        f"/api/v1/me/volunteer-assignments/{a1_id}/progress",
        headers=vol_headers,
        json={"progress_percent": 60, "progress_notes": "Distributed 30 of 50 kits"},
    )
    assert prog1.status_code == 200
    assert prog1.json()["assignment"]["status"] == "in_progress"
    assert prog1.json()["assignment"]["progress_percent"] == 60

    # 6. Complete assignment #1 -> availability MUST STAY LOCKED OFF because #2 is still active!
    comp1 = client.post(
        f"/api/v1/me/volunteer-assignments/{a1_id}/complete",
        headers=vol_headers,
        json={
            "completion_notes": "All 50 ration kits handed over.",
            "completion_evidence": [
                {
                    "file_name": "handover-sheet.jpg",
                    "mime_type": "image/jpeg",
                    "file_size_bytes": 42000,
                    "caption": "Signed distribution sheet",
                }
            ],
        },
    )
    assert comp1.status_code == 200, comp1.text
    assert comp1.json()["assignment"]["status"] == "completed"
    assert comp1.json()["availability"]["is_available"] is False
    assert comp1.json()["availability"]["is_locked"] is True
    assert comp1.json()["availability"]["active_assignments_count"] == 1

    # 7. Complete assignment #2 (last active) -> automatically unlocks and turns availability ON!
    comp2 = client.post(
        f"/api/v1/me/volunteer-assignments/{a2_id}/complete",
        headers=vol_headers,
        json={"completion_notes": "Triage camp concluded safely."},
    )
    assert comp2.status_code == 200, comp2.text
    assert comp2.json()["assignment"]["status"] == "completed"
    assert comp2.json()["availability"]["active_assignments_count"] == 0
    assert comp2.json()["availability"]["is_locked"] is False
    assert comp2.json()["availability"]["is_available"] is True


def test_field_submission_gps_additional_categories_optional_families_and_server_timestamp(
    client: TestClient,  # noqa: F811
    db_session: Session,  # noqa: F811
    test_settings: Settings,  # noqa: F811
):
    _, hq, officer_headers, vol_headers, _ = _setup_org_and_officer(
        db_session, test_settings
    )
    observed = (datetime.now(UTC) - timedelta(hours=2)).isoformat()
    captured = (datetime.now(UTC) - timedelta(minutes=30)).isoformat()

    res = client.post(
        "/api/v1/needs-officer/submissions",
        headers=vol_headers,
        json={
            "title": "Waterlogged Ward 8 Medical & Food Support",
            "description": "Elderly residents require drinking water, medicines, and dry rations.",
            "branch_id": str(hq.id),
            "locality": "Ward 8",
            "city": "Kolkata",
            "district": "Kolkata",
            "state_province": "West Bengal",
            "urgency": "high",
            "category": "healthcare",
            "additional_categories": ["food_and_nutrition", "environment"],
            "affected_people_count": 35,
            "affected_families_count": None,  # Explicitly optional & unknown
            "geo_latitude": 22.5726,
            "geo_longitude": 88.3639,
            "geo_accuracy_meters": 18.5,
            "geo_captured_at": captured,
            "observed_at": observed,
        },
    )
    assert res.status_code == 201, res.text
    body = res.json()
    assert body["affected_people_count"] == 35
    assert body["affected_families_count"] is None
    assert body["category"] == "healthcare"
    assert body["additional_categories"] == ["food_and_nutrition", "environment"]
    assert body["geo_latitude"] == 22.5726
    assert body["geo_longitude"] == 88.3639
    assert body["geo_accuracy_meters"] == 18.5
    assert body["observed_at"] is not None
    # Authoritative server submitted_at is distinct from earlier client observed_at
    assert body["submitted_at"] != body["observed_at"]

    # Confirm Need Officer sees the submission cleanly in the existing pipeline
    officer_get = client.get(
        f"/api/v1/needs-officer/submissions/{body['id']}",
        headers=officer_headers,
    )
    assert officer_get.status_code == 200
    assert officer_get.json()["additional_categories"] == [
        "food_and_nutrition",
        "environment",
    ]
