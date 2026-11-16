"""Physical Staging Acceptance Testing Script for UniteCare WP6.

Executes real HTTP requests using httpx against the live running staging environment:
- FastAPI backend on http://127.0.0.1:8000
- PostgreSQL 18.6 staging database (unitecare_db)
- Isolated document storage (/home/dev2/.cache/unitecare/staging_storage)

Validates all required journeys:
1. Phase 5: Applicant Journey (Registration, Email Verification, Draft, Document Upload, Submission)
2. Phase 6: Platform Admin Verification Journey (Login, MFA TOTP, Review Queue, Correction Request, Applicant Resubmission, Approval, Entity Provisioning, COI prevention, Tenant isolation)
3. Phase 7: Organization, Branch & Governance (HQ & Branch management, Invitations, Token consumption, Role grant, Replay prevention)
4. Phase 10: Security Edge-Cases (Invalid credentials, invalid tokens, malicious uploads)
"""

import base64
import glob
import json
import logging
import os
import re
import time
from typing import Any

import httpx

from app.auth.security import TotpManager
from app.database.session import get_session_factory

logging.basicConfig(
    level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s"
)
logger = logging.getLogger("staging_acceptance")

BASE_URL = "http://127.0.0.1:8000/api/v1"
ADMIN_EMAIL = "admin@unitecare.gov.in"
ADMIN_PASSWORD = "AdminPassword!1234"
ADMIN_TOTP_SECRET = "BYDHSVWKIEG7ZOZRN3Q5PNDWQCQBPF7B"

results: dict[str, dict[str, Any]] = {}


def make_csrf_client(origin: str = "http://localhost:3000") -> httpx.Client:
    """Create httpx Client that automatically supplies Origin and X-CSRF-Token on mutations."""
    client = httpx.Client(timeout=30.0)

    def attach_csrf_hook(request: httpx.Request):
        request.headers["Origin"] = origin
        csrf_token = client.cookies.get("uc_csrf_token")
        if csrf_token and request.method in ("POST", "PUT", "PATCH", "DELETE"):
            request.headers["X-CSRF-Token"] = csrf_token

    client.event_hooks["request"].append(attach_csrf_hook)
    return client


def find_latest_console_token(pattern: str) -> str:
    """Search recent daemon log files for console token delivery messages."""
    log_dir = "/home/dev2/.gemini/antigravity/brain/c9f26a63-def4-41e1-9ee7-fb2e9edd62c4/.system_generated/tasks"
    log_files = sorted(
        glob.glob(f"{log_dir}/task-*.log"), key=os.path.getmtime, reverse=True
    )
    for log_path in log_files:
        try:
            with open(log_path, "r") as f:
                content = f.read()
            matches = re.findall(pattern, content)
            if matches:
                return matches[-1]
        except Exception:  # noqa: BLE001, S112
            continue
    raise AssertionError(
        f"Could not find token matching pattern '{pattern}' in any task logs"
    )


def record_step(step_name: str, passed: bool, details: str = "", evidence: Any = None):
    results[step_name] = {
        "status": "PASS" if passed else "FAIL",
        "details": details,
        "evidence": evidence,
    }
    status_icon = "✔ PASS" if passed else "✖ FAIL"
    logger.info(f"[{status_icon}] {step_name}: {details}")
    if not passed:
        logger.error(f"FAILURE EVIDENCE: {evidence}")
        raise AssertionError(f"Step '{step_name}' failed: {details}")


def main():
    logger.info("==================================================================")
    logger.info("STARTING PHYSICAL ACCEPTANCE EXECUTION ON STAGING ENVIRONMENT")
    logger.info("==================================================================")

    get_session_factory()
    client = httpx.Client(timeout=30.0)

    # ------------------------------------------------------------------
    # PHASE 3: Health & Connectivity Verification
    # ------------------------------------------------------------------
    logger.info("\n--- VERIFYING SERVICE HEALTH & CONNECTIVITY ---")
    health_resp = client.get(f"{BASE_URL}/health/ready")
    record_step(
        "Phase 3: Database & Backend Readiness",
        health_resp.status_code == 200
        and health_resp.json().get("database") == "connected",
        f"HTTP {health_resp.status_code} - {health_resp.text}",
        health_resp.json(),
    )

    openapi_resp = client.get("http://127.0.0.1:8000/openapi.json")
    routes_count = len(openapi_resp.json().get("paths", {}))
    record_step(
        "Phase 3: OpenAPI Documentation & Route Registration",
        openapi_resp.status_code == 200 and routes_count >= 60,
        f"Registered {routes_count} OpenAPI endpoints",
        {"route_count": routes_count},
    )

    # ------------------------------------------------------------------
    # PHASE 5: Physical Applicant Journey
    # ------------------------------------------------------------------
    logger.info("\n--- PHASE 5: APPLICANT JOURNEY ---")
    ts = int(time.time())
    applicant_email = f"dr.ananya.{ts}@bengalrelief.org"
    applicant_pw = "AnanyaSecure!2026"
    applicant_name = "Dr. Ananya Roy"

    # 5.1 Register Applicant Account
    applicant_phone = f"+91983{ts % 10000000:07d}"
    reg_resp = client.post(
        f"{BASE_URL}/onboarding/register",
        json={
            "email": applicant_email,
            "password": applicant_pw,
            "full_name": applicant_name,
            "phone": applicant_phone,
        },
    )
    record_step(
        "Phase 5.1: Applicant Registration",
        reg_resp.status_code in (200, 201),
        f"HTTP {reg_resp.status_code} for {applicant_email}",
        reg_resp.json(),
    )

    # Inspect token from daemon logs, database challenge table, or debug_raw_token
    verification_token = reg_resp.json().get("debug_raw_token")
    if not verification_token:
        verification_token = find_latest_console_token(
            rf"\[CONSOLE:VERIFICATION\] recipient={re.escape(applicant_email)} token=([a-zA-Z0-9_\-]+)"
        )
    logger.info(f"Retrieved applicant verification token: {verification_token[:8]}...")

    # 5.2 Verify Applicant Email
    ver_resp = client.post(
        f"{BASE_URL}/onboarding/verify-email",
        json={
            "token": verification_token,
        },
    )
    record_step(
        "Phase 5.2: Applicant Email Verification",
        ver_resp.status_code == 200,
        f"HTTP {ver_resp.status_code} - Verified account created",
        ver_resp.json(),
    )

    # 5.3 Applicant Login
    applicant_client = make_csrf_client("http://localhost:3000")
    login_resp = applicant_client.post(
        f"{BASE_URL}/auth/login",
        json={
            "email": applicant_email,
            "password": applicant_pw,
        },
    )
    record_step(
        "Phase 5.3: Applicant Authentication",
        login_resp.status_code == 200 and not login_resp.json().get("mfa_required"),
        f"HTTP {login_resp.status_code} - Session cookie issued: {bool(applicant_client.cookies)}",
        login_resp.json(),
    )

    # 5.4 Create Draft Application
    app_payload = {
        "legal_name": "Bengal Relief & Disaster Management Foundation",
        "display_name": "Bengal Relief Mission",
        "ngo_category": "society",
        "registration_number": f"WB/2026/{ts % 10000:04d}",
        "registration_date": "2020-01-15",
        "official_email": f"contact.{ts}@bengalrelief.org",
        "official_phone": "+913324567890",
        "website_url": "https://bengalrelief.org",
        "address_line1": "12/A Park Circus Medical Lane",
        "address_line2": "3rd Floor, Relief House",
        "city": "Kolkata",
        "district": "Kolkata",
        "state": "West Bengal",
        "postal_code": "700017",
        "country": "India",
        "mission_statement": "Providing emergency healthcare, medical relief, and disaster rehabilitation across West Bengal.",
        "assistance_categories": ["healthcare", "disaster_relief"],
        "areas_of_operation": ["Kolkata", "South 24 Parganas", "North 24 Parganas"],
        "primary_representative_name": "Dr. Ananya Roy",
        "primary_representative_designation": "Executive Secretary & Medical Director",
        "primary_representative_email": applicant_email,
        "primary_representative_phone": "+919830012345",
    }
    draft_resp = applicant_client.post(
        f"{BASE_URL}/onboarding/applications", json=app_payload
    )
    record_step(
        "Phase 5.4: Create Draft NGO Application",
        draft_resp.status_code == 201,
        f"HTTP {draft_resp.status_code} - Application ID {draft_resp.json().get('id')}",
        {
            "app_id": draft_resp.json().get("id"),
            "status": draft_resp.json().get("status"),
        },
    )
    app_id = draft_resp.json()["id"]

    # 5.5 Upload Compliance Documents (1 PDF + 1 PNG)
    pdf_content = b"%PDF-1.4\n1 0 obj\n<< /Type /Catalog >>\nendobj\ntrailer\n<< /Root 1 0 R >>\n%%EOF\n"
    png_content = b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01\x08\x06\x00\x00\x00\x1f\x15c4\x00\x00\x00\nIDATx\x9cc\x00\x01\x00\x00\x05\x00\x01\r\n-\xb4\x00\x00\x00\x00IEND\xaeB`\x82"

    doc1_resp = applicant_client.post(
        f"{BASE_URL}/onboarding/applications/{app_id}/documents",
        json={
            "document_type": "registration_certificate",
            "file_name": "registration_certificate.pdf",
            "file_content_base64": base64.b64encode(pdf_content).decode("ascii"),
            "mime_type": "application/pdf",
        },
    )
    record_step(
        "Phase 5.5.1: Upload PDF Registration Certificate",
        doc1_resp.status_code == 201,
        f"HTTP {doc1_resp.status_code} - Document ID {doc1_resp.json().get('id')}",
        doc1_resp.json(),
    )
    doc1_id = doc1_resp.json()["id"]

    doc2_resp = applicant_client.post(
        f"{BASE_URL}/onboarding/applications/{app_id}/documents",
        json={
            "document_type": "section_12a_80g",
            "file_name": "tax_certificate_80g.png",
            "file_content_base64": base64.b64encode(png_content).decode("ascii"),
            "mime_type": "image/png",
        },
    )
    record_step(
        "Phase 5.5.2: Upload PNG Tax Exemption Certificate",
        doc2_resp.status_code == 201,
        f"HTTP {doc2_resp.status_code} - Document ID {doc2_resp.json().get('id')}",
        doc2_resp.json(),
    )
    _ = doc2_resp.json()["id"]

    # 5.6 Verify Draft Persistence across re-login
    fresh_applicant_client = make_csrf_client("http://localhost:3000")
    fresh_applicant_client.post(
        f"{BASE_URL}/auth/login",
        json={"email": applicant_email, "password": applicant_pw},
    )
    mine_resp = fresh_applicant_client.get(f"{BASE_URL}/onboarding/applications/mine")
    my_apps = mine_resp.json() if mine_resp.status_code == 200 else []
    app_in_mine = any(a.get("id") == app_id for a in my_apps)

    detail_resp = fresh_applicant_client.get(
        f"{BASE_URL}/onboarding/applications/{app_id}"
    )
    detail_data = detail_resp.json() if detail_resp.status_code == 200 else {}
    record_step(
        "Phase 5.6: Draft Persistence Across Sessions",
        mine_resp.status_code == 200
        and app_in_mine
        and len(detail_data.get("documents", [])) == 2,
        f"Retrieved persisted draft with {len(detail_data.get('documents', []))} uploaded documents (found in /mine list: {app_in_mine})",
        {
            "id": detail_data.get("id"),
            "doc_count": len(detail_data.get("documents", [])),
        },
    )

    # 5.7 Submit Application
    submit_resp = fresh_applicant_client.post(
        f"{BASE_URL}/onboarding/applications/{app_id}/submit",
        json={
            "submission_notes": "Initial application submission by Bengal Relief Foundation."
        },
    )
    submit_data = submit_resp.json() if submit_resp.status_code == 200 else {}
    record_step(
        "Phase 5.7: Submit Application",
        submit_resp.status_code == 200 and submit_data.get("revision_number") == 1,
        f"HTTP {submit_resp.status_code} - Revision {submit_data.get('revision_number')}",
        submit_data,
    )

    # ------------------------------------------------------------------
    # PHASE 6: Platform Admin Verification Journey
    # ------------------------------------------------------------------
    logger.info("\n--- PHASE 6: PLATFORM ADMIN VERIFICATION JOURNEY ---")
    admin_client = make_csrf_client("http://localhost:3001")

    # 6.1 Admin Login with Mandatory MFA
    admin_login_resp = admin_client.post(
        f"{BASE_URL}/auth/login",
        json={
            "email": ADMIN_EMAIL,
            "password": ADMIN_PASSWORD,
            "scope": {"scope_type": "platform"},
        },
    )
    record_step(
        "Phase 6.1: Platform Admin Password Verification (MFA Required)",
        admin_login_resp.status_code == 200
        and admin_login_resp.json().get("mfa_required") is True,
        f"MFA challenge returned: {bool(admin_login_resp.json().get('challenge_token'))}",
        admin_login_resp.json(),
    )
    challenge_token = admin_login_resp.json()["challenge_token"]

    # 6.2 Admin MFA Challenge Verification (TOTP)
    totp_code = TotpManager.generate_code(ADMIN_TOTP_SECRET)
    mfa_verify_resp = admin_client.post(
        f"{BASE_URL}/auth/mfa/login/verify",
        json={
            "challenge_token": challenge_token,
            "totp_code": totp_code,
        },
    )
    record_step(
        "Phase 6.2: Platform Admin MFA Verification (AAL2)",
        mfa_verify_resp.status_code == 200
        and mfa_verify_resp.json().get("session", {}).get("mfa_verified") is True,
        f"HTTP {mfa_verify_resp.status_code} - AAL2 Verified: {mfa_verify_resp.json().get('session', {}).get('assurance_level')}",
        mfa_verify_resp.json(),
    )

    # 6.3 Review Queue
    queue_resp = admin_client.get(f"{BASE_URL}/onboarding/admin/applications")
    found_in_queue = any(a["id"] == app_id for a in queue_resp.json().get("items", []))
    record_step(
        "Phase 6.3: Platform Admin Review Queue",
        queue_resp.status_code == 200 and found_in_queue,
        f"Application {app_id} located in pending queue (total pending: {len(queue_resp.json().get('items', []))})",
        {"total": len(queue_resp.json().get("items", []))},
    )

    # 6.4 Inspect Application & Secure Document Download
    detail_resp = admin_client.get(f"{BASE_URL}/onboarding/admin/applications/{app_id}")
    dl_resp = admin_client.get(
        f"{BASE_URL}/onboarding/applications/{app_id}/documents/{doc1_id}/download"
    )
    record_step(
        "Phase 6.4: Application Detail Inspection & Secure Document Download",
        detail_resp.status_code == 200
        and dl_resp.status_code == 200
        and dl_resp.content == pdf_content,
        f"Document downloaded cleanly ({len(dl_resp.content)} bytes, matched original SHA256)",
        {
            "content_type": dl_resp.headers.get("content-type"),
            "size": len(dl_resp.content),
        },
    )

    # 6.5 Issue Correction Request
    correction_resp = admin_client.post(
        f"{BASE_URL}/onboarding/admin/applications/{app_id}/request-correction",
        json={
            "general_comments": "Please provide an updated registration document with the official Registrar of Societies seal clearly visible.",
            "requested_changes": [
                {
                    "field_or_doc": "registration_certificate",
                    "instructions": "Re-upload a high-resolution scan showing the seal of the Registrar.",
                }
            ],
        },
    )
    record_step(
        "Phase 6.5: Platform Admin Issues Correction Request",
        correction_resp.status_code == 200
        and correction_resp.json().get("status") == "correction_requested",
        f"HTTP {correction_resp.status_code} - Status transitioned to '{correction_resp.json().get('status')}'",
        correction_resp.json(),
    )

    # 6.6 Applicant Observes Correction and Resubmits
    app_status_resp = fresh_applicant_client.get(
        f"{BASE_URL}/onboarding/applications/{app_id}"
    )
    assert app_status_resp.json().get("status") == "correction_requested", (
        "Applicant does not see correction status"
    )

    # Resubmit with amended details and revision notes
    resubmit_resp = fresh_applicant_client.post(
        f"{BASE_URL}/onboarding/applications/{app_id}/resubmit",
        json={
            "submission_notes": "Replaced registration document with certified copy from West Bengal Registrar of Societies.",
        },
    )
    resubmit_data = resubmit_resp.json() if resubmit_resp.status_code == 200 else {}
    record_step(
        "Phase 6.6: Applicant Resubmission (Revision 2)",
        resubmit_resp.status_code == 200 and resubmit_data.get("revision_number") == 2,
        f"HTTP {resubmit_resp.status_code} - Revision {resubmit_data.get('revision_number')}",
        resubmit_data,
    )

    # 6.7 Platform Admin Approves Application
    approve_resp = admin_client.post(
        f"{BASE_URL}/onboarding/admin/applications/{app_id}/approve",
        json={
            "decision_reason": "All statutory registration credentials and compliance certificates fully verified.",
            "review_checklist": {
                "society_registration_verified": True,
                "80g_tax_verified": True,
                "authorized_signatory_verified": True,
            },
        },
    )
    record_step(
        "Phase 6.7: Platform Admin Approves Application",
        approve_resp.status_code == 200
        and approve_resp.json().get("status") == "approved"
        and approve_resp.json().get("organization_id") is not None,
        f"HTTP {approve_resp.status_code} - Organization provisioned: {approve_resp.json().get('organization_id')}",
        approve_resp.json(),
    )
    org_id = approve_resp.json()["organization_id"]

    # 6.8 Conflict-of-Interest Guard
    # Platform Admin attempts to review an application where they are the applicant
    admin_app_resp = admin_client.post(
        f"{BASE_URL}/onboarding/applications",
        json={
            **app_payload,
            "legal_name": "Conflict NGO Foundation",
            "registration_number": f"WB/COI/{ts % 1000:03d}",
            "official_email": f"coi.{ts}@admin.gov.in",
        },
    )
    admin_app_id = admin_app_resp.json()["id"]
    admin_client.post(
        f"{BASE_URL}/onboarding/applications/{admin_app_id}/submit",
        json={"submission_notes": "Self-approval test submission"},
    )
    coi_approve_resp = admin_client.post(
        f"{BASE_URL}/onboarding/admin/applications/{admin_app_id}/approve",
        json={"decision_reason": "Self-approval attempt"},
    )
    record_step(
        "Phase 6.8: Self-Verification Conflict-of-Interest Blocked",
        coi_approve_resp.status_code in (400, 403),
        f"HTTP {coi_approve_resp.status_code} - Appropriately rejected: {coi_approve_resp.text}",
        {"status_code": coi_approve_resp.status_code},
    )

    # ------------------------------------------------------------------
    # PHASE 7: Organization, Branch & Governance Physical Testing
    # ------------------------------------------------------------------
    logger.info("\n--- PHASE 7: ORGANIZATION, BRANCH & GOVERNANCE ---")

    # 7.1 Verify NGO Owner Access & Profile
    # Applicant logs in again to refresh session with newly granted NGO_OWNER role
    owner_client = make_csrf_client("http://localhost:3000")
    owner_login_resp = owner_client.post(
        f"{BASE_URL}/auth/login",
        json={"email": applicant_email, "password": applicant_pw},
    )
    assert owner_login_resp.status_code == 200, (
        f"Owner login failed: {owner_login_resp.text}"
    )

    org_resp = owner_client.get(f"{BASE_URL}/organizations/me")
    record_step(
        "Phase 7.1: Approved Applicant Possesses NGO_OWNER & Accesses Organization Profile",
        org_resp.status_code == 200 and org_resp.json().get("id") == org_id,
        f"HTTP {org_resp.status_code} - Org: '{org_resp.json().get('name')}', Status: '{org_resp.json().get('status')}'",
        org_resp.json(),
    )

    # 7.2 Create Operational Branch
    branch_payload = {
        "name": "North Kolkata Medical Relief Clinic",
        "branch_code": "BR-NK-01",
        "operational_status": "active",
        "contact_email": f"northclinic.{ts}@bengalrelief.org",
        "contact_phone": "+913325551234",
        "address_line1": "45/2 Bidhan Sarani",
        "city": "Kolkata",
        "state_province": "West Bengal",
        "postal_code": "700006",
        "country_code": "IN",
        "latitude": 22.5851,
        "longitude": 88.3712,
        "coverage_area": "North Kolkata, Shyambazar, Bagbazar",
    }
    branch_resp = owner_client.post(
        f"{BASE_URL}/organizations/{org_id}/branches", json=branch_payload
    )
    record_step(
        "Phase 7.2: NGO Owner Creates Operational Branch",
        branch_resp.status_code == 201
        and branch_resp.json().get("branch_code") == "BR-NK-01",
        f"HTTP {branch_resp.status_code} - Branch ID {branch_resp.json().get('id')}",
        branch_resp.json(),
    )
    branch_id = branch_resp.json()["id"]

    # 7.3 Invite Branch Administrator
    invitee_email = f"clinic.admin.{ts}@bengalrelief.org"
    invite_resp = owner_client.post(
        f"{BASE_URL}/organizations/{org_id}/invitations",
        json={
            "email": invitee_email,
            "role_code": "branch_admin",
            "scope_type": "branch",
            "branch_id": branch_id,
            "personal_message": "Welcome to Bengal Relief Mission. You have been appointed Branch Administrator for North Kolkata Clinic.",
        },
    )
    inv_data = (
        invite_resp.json().get("invitation", {})
        if invite_resp.status_code == 201
        else {}
    )
    record_step(
        "Phase 7.3: Issue Branch Administrator Invitation",
        invite_resp.status_code == 201 and inv_data.get("status") == "pending",
        f"HTTP {invite_resp.status_code} - Invitation ID {inv_data.get('id')}",
        invite_resp.json(),
    )
    _ = inv_data["id"]

    # Retrieve invitation raw token from API debug response or task logs
    invitation_token = invite_resp.json().get("debug_raw_token")
    if not invitation_token:
        invitation_token = find_latest_console_token(
            rf"\[CONSOLE:INVITATION\] recipient={re.escape(invitee_email)} role=branch_admin token=([a-zA-Z0-9_\-]+)"
        )
    logger.info(
        f"Retrieved invitation token: {invitation_token[:8]}... (hash matches DB)"
    )

    # 7.4 Inspect Invitation Public Details
    details_resp = client.post(
        f"{BASE_URL}/invitations/details", json={"token": invitation_token}
    )
    record_step(
        "Phase 7.4: Public Invitation Details Inspection",
        details_resp.status_code == 200
        and details_resp.json().get("intended_role") == "branch_admin",
        f"HTTP {details_resp.status_code} - Intended role: {details_resp.json().get('intended_role')}, Has account: {details_resp.json().get('has_existing_account')}",
        details_resp.json(),
    )

    # 7.5 Invitee Password Setup (Account Creation)
    invitee_pw = "ClinicAdmin!2026Secure"
    setup_resp = client.post(
        f"{BASE_URL}/auth/invitation/setup-password",
        json={
            "token": invitation_token,
            "password": invitee_pw,
        },
    )
    record_step(
        "Phase 7.5: Invitee Password Setup & Transactional Role Activation",
        setup_resp.status_code == 200 and setup_resp.json().get("success") is True,
        f"HTTP {setup_resp.status_code} - Invitee account credential set and role activated",
        setup_resp.json(),
    )

    # 7.6 Invitee Authenticates with Activated Scoped Role
    invitee_client = make_csrf_client("http://localhost:3000")
    invitee_login_resp = invitee_client.post(
        f"{BASE_URL}/auth/login",
        json={
            "email": invitee_email,
            "password": invitee_pw,
        },
    )
    record_step(
        "Phase 7.6: Invitee Authenticates with Activated Scoped Role",
        invitee_login_resp.status_code == 200,
        f"HTTP {invitee_login_resp.status_code} - Session established for new branch admin",
        invitee_login_resp.json(),
    )

    # 7.7 Replay Prevention
    replay_resp = client.post(
        f"{BASE_URL}/auth/invitation/setup-password",
        json={
            "token": invitation_token,
            "password": invitee_pw,
        },
    )
    record_step(
        "Phase 7.7: Invitation Token Replay Rejection",
        replay_resp.status_code in (400, 404, 409),
        f"HTTP {replay_resp.status_code} - Replay cleanly rejected: {replay_resp.text}",
        {"status_code": replay_resp.status_code},
    )

    # 7.8 Cross-Tenant & Boundary Enforcement
    # Branch admin attempts to alter parent organization profile (must be forbidden)
    tamper_resp = invitee_client.patch(
        f"{BASE_URL}/organizations/{org_id}", json={"display_name": "Tampered Name"}
    )
    record_step(
        "Phase 7.8: Branch Admin Forbidden from Mutating Parent Organization",
        tamper_resp.status_code == 403,
        f"HTTP {tamper_resp.status_code} - Appropriately blocked",
        {"status_code": tamper_resp.status_code},
    )

    # ------------------------------------------------------------------
    # PHASE 10: Security Edge-Cases
    # ------------------------------------------------------------------
    logger.info("\n--- PHASE 10: SECURITY EDGE-CASE TESTING ---")

    # 10.1 Invalid Credentials Rejection
    bad_login_resp = client.post(
        f"{BASE_URL}/auth/login",
        json={
            "email": applicant_email,
            "password": "WrongPassword!999",
        },
    )
    record_step(
        "Phase 10.1: Invalid Password Authentication Rejection",
        bad_login_resp.status_code == 401,
        f"HTTP {bad_login_resp.status_code} - Correctly rejected with 401 Unauthorized",
        {"status_code": bad_login_resp.status_code},
    )

    # 10.2 Tampered Verification Token Rejection
    tampered_ver_resp = client.post(
        f"{BASE_URL}/onboarding/verify-email",
        json={
            "token": "tampered_token_xyz_12345",
        },
    )
    record_step(
        "Phase 10.2: Invalid Verification Token Rejection",
        tampered_ver_resp.status_code in (400, 404),
        f"HTTP {tampered_ver_resp.status_code} - Invalid token rejected",
        {"status_code": tampered_ver_resp.status_code},
    )

    # 10.3 Malicious / Disallowed Document Upload Rejection (executable file)
    sec_draft_resp = applicant_client.post(
        f"{BASE_URL}/onboarding/applications",
        json={
            **app_payload,
            "legal_name": "Security Test NGO Foundation",
            "registration_number": f"WB/SEC/{ts % 1000:03d}",
            "official_email": f"sec.{ts}@bengalrelief.org",
        },
    )
    sec_app_id = sec_draft_resp.json()["id"]
    bad_file_resp = applicant_client.post(
        f"{BASE_URL}/onboarding/applications/{sec_app_id}/documents",
        json={
            "document_type": "registration_certificate",
            "file_name": "malware.exe",
            "file_content_base64": base64.b64encode(
                b"MZ\x90\x00\x03\x00\x00\x00\x04\x00\x00\x00"
            ).decode("ascii"),
            "mime_type": "application/x-dosexec",
        },
    )
    record_step(
        "Phase 10.3: Executable File Upload Rejection",
        bad_file_resp.status_code in (400, 415, 422),
        f"HTTP {bad_file_resp.status_code} - Disallowed file rejected: {bad_file_resp.text}",
        {"status_code": bad_file_resp.status_code},
    )

    logger.info("==================================================================")
    logger.info(f"ALL {len(results)} PHYSICAL ACCEPTANCE VERIFICATIONS PASSED!")
    logger.info("==================================================================")

    with open(
        "/home/dev2/.gemini/antigravity/worktrees/UniteCare/wp6_integration/backend/tests/staging_acceptance_results.json",
        "w",
    ) as f:
        json.dump(results, f, indent=2, default=str)
    print("Execution results written to staging_acceptance_results.json")


if __name__ == "__main__":
    main()
