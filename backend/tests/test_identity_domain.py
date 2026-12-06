"""Unit tests for WP5-A identity vocabularies, normalizers, and principal contracts."""

from datetime import UTC, datetime
from uuid import uuid4

import pytest

from app.identity import (
    ROLE_ALLOWED_SCOPES,
    AccountStatus,
    AuthAssuranceLevel,
    AuthenticatedPrincipal,
    AuthMethod,
    IdentifierType,
    InvalidIdentifierError,
    InvalidRoleGrantError,
    RoleCode,
    RoleGrantDTO,
    ScopeContext,
    ScopeType,
    build_scope_key,
    normalize_email,
    normalize_identifier,
    normalize_jurisdiction_code,
    normalize_phone,
    validate_role_scope,
)


def test_account_status_vocabulary_and_auth_rules() -> None:
    """All five approved account statuses exist with expected auth rules."""
    assert {s.value for s in AccountStatus} == {
        "active",
        "restricted",
        "suspended",
        "deactivated",
        "banned",
    }
    assert AccountStatus.ACTIVE.allows_authentication is True
    assert AccountStatus.RESTRICTED.allows_authentication is True
    assert AccountStatus.RESTRICTED.is_restricted is True
    assert AccountStatus.ACTIVE.is_restricted is False
    assert AccountStatus.SUSPENDED.allows_authentication is False
    assert AccountStatus.DEACTIVATED.allows_authentication is False
    assert AccountStatus.BANNED.allows_authentication is False


def test_role_vocabulary_completeness() -> None:
    """All required role codes (including WP7 Needs Officer and Field Coordinator) exist and define allowed scope types."""
    expected_roles = {
        "platform_admin",
        "ngo_owner",
        "ngo_hq_admin",
        "branch_admin",
        "department_operations_manager",
        "finance_manager",
        "needs_officer",
        "field_coordinator",
        "volunteer",
        "independent_social_worker",
        "field_reporter",
        "donor",
        "government_district",
        "government_state",
        "government_central",
    }
    assert {r.value for r in RoleCode} == expected_roles
    assert set(ROLE_ALLOWED_SCOPES.keys()) == set(RoleCode)


@pytest.mark.parametrize(
    ("raw_email", "expected"),
    [
        ("User@Example.COM", "user@example.com"),
        (
            "  volunteer.kolkata+ops@unitecare.org  ",
            "volunteer.kolkata+ops@unitecare.org",
        ),
        ("admin@sub.domain.co.in", "admin@sub.domain.co.in"),
    ],
)
def test_normalize_email_valid(raw_email: str, expected: str) -> None:
    """Email normalization trims whitespace and lowercases canonically."""
    assert normalize_email(raw_email) == expected
    assert normalize_identifier(IdentifierType.EMAIL, raw_email) == expected


@pytest.mark.parametrize(
    "bad_email",
    [
        "",
        "   ",
        "not-an-email",
        "user@",
        "@example.com",
        "user@localhost",
        "user..name@example.com",
        "user name@example.com",
        "a" * 65 + "@example.com",
        "a" * 245 + "@example.com",
    ],
)
def test_normalize_email_rejects_invalid(bad_email: str) -> None:
    """Invalid email formats must raise InvalidIdentifierError."""
    with pytest.raises(InvalidIdentifierError):
        normalize_email(bad_email)


@pytest.mark.parametrize(
    ("raw_phone", "expected"),
    [
        ("+919876543210", "+919876543210"),
        (" +91 98765-43210 ", "+919876543210"),
        ("+1 (415) 555-2671", "+14155552671"),
        ("+44 20 7946 0958", "+442079460958"),
        ("+81-3-1234-5678", "+81312345678"),
        ("+49 30 123456", "+4930123456"),
        ("+33 1 42 68 53 00", "+33142685300"),
        ("+61 2 9374 4000", "+61293744000"),
    ],
)
def test_normalize_phone_international_e164(raw_phone: str, expected: str) -> None:
    """Phone normalization accepts international E.164 numbers and strips separators."""
    assert normalize_phone(raw_phone) == expected
    assert normalize_identifier(IdentifierType.PHONE, raw_phone) == expected


@pytest.mark.parametrize(
    "bad_phone",
    [
        "",
        "   ",
        "9876543210",  # Missing country code (must NOT silently assume +91)
        "4155552671",  # Missing US country code (must NOT assume +1)
        "09876543210",
        "+0123456789",  # Leading zero after + invalid in E.164
        "+12345",  # Too short
        "+1234567890123456",  # > 15 digits
        "+91abc43210",
        "+999123456789",  # Unassigned country calling code (+999)
        "+1 (555) 010",  # Invalid number length for US NANP
    ],
)
def test_normalize_phone_rejects_non_e164(bad_phone: str) -> None:
    """Non-E.164 phone numbers (including bare local numbers) must be rejected."""
    with pytest.raises(InvalidIdentifierError):
        normalize_phone(bad_phone)


def test_scope_key_and_role_scope_validation() -> None:
    """build_scope_key and validate_role_scope enforce valid combinations."""
    org_id = uuid4()
    branch_id = uuid4()

    assert build_scope_key(ScopeType.PLATFORM) == (
        ScopeType.PLATFORM,
        None,
        None,
        "platform",
    )
    assert build_scope_key(ScopeType.ORGANIZATION, scope_id=org_id) == (
        ScopeType.ORGANIZATION,
        org_id,
        None,
        f"org:{org_id}",
    )
    assert build_scope_key(ScopeType.BRANCH, scope_id=branch_id) == (
        ScopeType.BRANCH,
        branch_id,
        None,
        f"branch:{branch_id}",
    )
    assert build_scope_key(
        ScopeType.GOVERNMENT_JURISDICTION,
        jurisdiction_code=" in_wb_kol ",
    ) == (
        ScopeType.GOVERNMENT_JURISDICTION,
        None,
        "IN-WB-KOL",
        "gov:IN-WB-KOL",
    )

    gov_id = uuid4()
    # When both jurisdiction_code and scope_id are supplied, canonical key is deterministic
    assert build_scope_key(
        ScopeType.GOVERNMENT_JURISDICTION,
        scope_id=gov_id,
        jurisdiction_code=" in_wb_kol ",
    ) == (
        ScopeType.GOVERNMENT_JURISDICTION,
        gov_id,
        "IN-WB-KOL",
        "gov:IN-WB-KOL",
    )
    # When only scope_id is supplied
    assert build_scope_key(
        ScopeType.GOVERNMENT_JURISDICTION,
        scope_id=gov_id,
        jurisdiction_code=None,
    ) == (
        ScopeType.GOVERNMENT_JURISDICTION,
        gov_id,
        None,
        f"gov:id:{gov_id}",
    )

    assert validate_role_scope(RoleCode.PLATFORM_ADMIN, ScopeType.PLATFORM) == (
        RoleCode.PLATFORM_ADMIN,
        ScopeType.PLATFORM,
    )
    assert validate_role_scope(RoleCode.NGO_OWNER, ScopeType.ORGANIZATION) == (
        RoleCode.NGO_OWNER,
        ScopeType.ORGANIZATION,
    )

    with pytest.raises(InvalidRoleGrantError):
        validate_role_scope(RoleCode.NGO_OWNER, ScopeType.PLATFORM)

    with pytest.raises(InvalidRoleGrantError):
        validate_role_scope(RoleCode.GOVERNMENT_DISTRICT, ScopeType.ORGANIZATION)

    # Government roles cannot be assigned to platform, organization, or branch
    with pytest.raises(InvalidRoleGrantError):
        validate_role_scope(RoleCode.GOVERNMENT_DISTRICT, ScopeType.PLATFORM)
    with pytest.raises(InvalidRoleGrantError):
        validate_role_scope(RoleCode.GOVERNMENT_STATE, ScopeType.BRANCH)
    with pytest.raises(InvalidRoleGrantError):
        validate_role_scope(RoleCode.GOVERNMENT_CENTRAL, ScopeType.ORGANIZATION)

    # Non-government roles cannot be assigned to government_jurisdiction
    with pytest.raises(InvalidRoleGrantError):
        validate_role_scope(RoleCode.PLATFORM_ADMIN, ScopeType.GOVERNMENT_JURISDICTION)
    with pytest.raises(InvalidRoleGrantError):
        validate_role_scope(RoleCode.NGO_OWNER, ScopeType.GOVERNMENT_JURISDICTION)
    with pytest.raises(InvalidRoleGrantError):
        validate_role_scope(RoleCode.BRANCH_ADMIN, ScopeType.GOVERNMENT_JURISDICTION)
    with pytest.raises(InvalidRoleGrantError):
        validate_role_scope(RoleCode.VOLUNTEER, ScopeType.GOVERNMENT_JURISDICTION)

    # Platform roles in org/branch
    with pytest.raises(InvalidRoleGrantError):
        validate_role_scope(RoleCode.PLATFORM_ADMIN, ScopeType.BRANCH)
    with pytest.raises(InvalidRoleGrantError):
        validate_role_scope(RoleCode.INDEPENDENT_SOCIAL_WORKER, ScopeType.ORGANIZATION)

    with pytest.raises(InvalidRoleGrantError):
        build_scope_key(ScopeType.PLATFORM, scope_id=org_id)

    with pytest.raises(InvalidRoleGrantError):
        build_scope_key(ScopeType.ORGANIZATION, scope_id=None)

    # Government jurisdiction requires scope_id and/or jurisdiction_code
    with pytest.raises(InvalidRoleGrantError):
        build_scope_key(
            ScopeType.GOVERNMENT_JURISDICTION,
            scope_id=None,
            jurisdiction_code=None,
        )

    # Malformed jurisdiction codes
    for bad_code in ("", "   ", "bad code!", "-IN", "IN-", "IN--WB"):
        with pytest.raises(InvalidRoleGrantError):
            normalize_jurisdiction_code(bad_code)


def test_authenticated_principal_helpers() -> None:
    """AuthenticatedPrincipal exposes unified role and status helpers."""
    user_id = uuid4()
    org_id = uuid4()
    now = datetime.now(UTC)
    org_scope = ScopeContext(scope_type=ScopeType.ORGANIZATION, scope_id=org_id)
    grant = RoleGrantDTO(
        grant_id=uuid4(),
        role_code=RoleCode.NGO_HQ_ADMIN,
        scope=org_scope,
        granted_at=now,
    )
    principal = AuthenticatedPrincipal(
        user_id=user_id,
        status=AccountStatus.RESTRICTED,
        auth_method=AuthMethod.PASSWORD,
        assurance_level=AuthAssuranceLevel.AAL2,
        mfa_verified=True,
        verified_identifier_id=uuid4(),
        verified_identifier_type=IdentifierType.EMAIL,
        grants=(grant,),
        active_scope=org_scope,
        authenticated_at=now,
    )

    assert principal.is_active is False
    assert principal.is_restricted is True
    assert principal.role_codes == frozenset({RoleCode.NGO_HQ_ADMIN})
    assert principal.has_role(RoleCode.NGO_HQ_ADMIN) is True
    assert principal.has_role(RoleCode.NGO_HQ_ADMIN, scope=org_scope) is True
    assert principal.has_role(RoleCode.PLATFORM_ADMIN) is False


def test_authenticated_principal_session_assurance_preservation() -> None:
    """Session-backed principal preserves original auth factor and assurance level."""
    user_id = uuid4()
    now = datetime.now(UTC)
    principal = AuthenticatedPrincipal(
        user_id=user_id,
        status=AccountStatus.ACTIVE,
        auth_method=AuthMethod.SESSION,
        assurance_level=AuthAssuranceLevel.AAL2,
        mfa_verified=True,
        verified_identifier_id=uuid4(),
        verified_identifier_type=IdentifierType.EMAIL,
        grants=(),
        active_scope=None,
        authenticated_at=now,
        original_auth_method=AuthMethod.PASSWORD,
    )

    assert principal.auth_method == AuthMethod.SESSION
    assert principal.original_auth_method == AuthMethod.PASSWORD
    assert principal.assurance_level == AuthAssuranceLevel.AAL2
    assert principal.mfa_verified is True
    assert principal.is_active is True
    assert principal.is_restricted is False
