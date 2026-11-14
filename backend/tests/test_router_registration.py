"""Regression test verifying API router registration uniqueness and structure."""

from collections import Counter

from app.api.v1.router import api_v1_router
from app.main import create_app


def test_api_v1_router_has_no_duplicate_included_routers() -> None:
    """Ensure no sub-router is registered more than once in the central API v1 router.

    Catches defects like the OTP router being included multiple times.
    """
    routers = [id(getattr(r, "original_router", r)) for r in api_v1_router.routes]
    counts = Counter(routers)
    duplicates = [r_id for r_id, count in counts.items() if count > 1]
    assert not duplicates, f"Duplicate routers included in api_v1_router: {duplicates}"


def test_openapi_schema_operations_have_no_duplicates() -> None:
    """Inspect the generated OpenAPI schema and verify operation uniqueness."""
    app = create_app()
    openapi = app.openapi()

    assert "paths" in openapi
    paths = openapi["paths"]

    # Collect all (method, path) pairs and operation IDs
    operations: list[tuple[str, str]] = []
    operation_ids: list[str] = []

    for path, methods_dict in paths.items():
        for method, details in methods_dict.items():
            if method.lower() in (
                "get",
                "post",
                "put",
                "patch",
                "delete",
                "options",
                "head",
            ):
                operations.append((method.upper(), path))
                op_id = details.get("operationId")
                if op_id:
                    operation_ids.append(op_id)

    # Check for duplicate (method, path) operations
    op_counts = Counter(operations)
    duplicate_ops = {op: count for op, count in op_counts.items() if count > 1}
    assert not duplicate_ops, f"Duplicate OpenAPI operations detected: {duplicate_ops}"

    # Check for duplicate operationIds
    id_counts = Counter(operation_ids)
    duplicate_ids = {op_id: count for op_id, count in id_counts.items() if count > 1}
    assert not duplicate_ids, (
        f"Duplicate OpenAPI operationIds detected: {duplicate_ids}"
    )


def test_expected_auth_and_health_routes_registered() -> None:
    """Verify that health, auth, OTP, and session endpoints exist in the OpenAPI schema."""
    app = create_app()
    openapi = app.openapi()
    registered_paths = set(openapi["paths"].keys())

    # Health endpoints
    assert "/api/v1/health/live" in registered_paths
    assert "/api/v1/health/ready" in registered_paths

    # Password / MFA Auth routes (WP5-B)
    assert "/api/v1/auth/login" in registered_paths
    assert "/api/v1/auth/mfa/enroll/confirm" in registered_paths
    assert "/api/v1/auth/mfa/login/verify" in registered_paths
    assert "/api/v1/auth/mfa/recovery/verify" in registered_paths
    assert "/api/v1/auth/password-reset/request" in registered_paths
    assert "/api/v1/auth/password-reset/confirm" in registered_paths
    assert "/api/v1/auth/password-change" in registered_paths
    assert "/api/v1/auth/invitation/setup-password" in registered_paths

    # OTP routes (WP5-C)
    assert "/api/v1/auth/otp/request" in registered_paths
    assert "/api/v1/auth/otp/login" in registered_paths
    assert "/api/v1/auth/otp/register" in registered_paths
    assert "/api/v1/auth/otp/phone-change/request" in registered_paths
    assert "/api/v1/auth/otp/phone-change/verify" in registered_paths
    assert "/api/v1/auth/otp/recovery/request" in registered_paths
    assert "/api/v1/auth/otp/recovery/verify" in registered_paths

    # Session routes (WP5-D)
    assert "/api/v1/auth/session" in registered_paths
    assert "/api/v1/auth/logout" in registered_paths
    assert "/api/v1/auth/logout-all" in registered_paths
