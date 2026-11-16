"""API v1 centralized router for UniteCare.

Aggregates all API v1 domain routers under the /api/v1 prefix.
"""

from fastapi import APIRouter

from app.api.v1.auth import router as auth_router
from app.api.v1.auth_otp import router as auth_otp_router
from app.api.v1.auth_session import router as auth_session_router
from app.api.v1.branches import router as branches_router
from app.api.v1.governance import router as governance_router
from app.api.v1.health import router as health_router
from app.api.v1.lifecycle import router as lifecycle_router
from app.api.v1.ngo_onboarding import router as onboarding_router
from app.api.v1.organizations import router as organizations_router

router = APIRouter()

router.include_router(health_router, prefix="/health", tags=["Health"])
router.include_router(auth_router, prefix="/auth", tags=["Auth"])

# WP5: Authentication, OTP and sessions
router.include_router(auth_otp_router, prefix="/auth/otp", tags=["Mobile OTP Auth"])
router.include_router(auth_session_router, prefix="/auth", tags=["Sessions"])

# WP6-A: Organization and branch management
# Register Organization Core & Branch endpoints (WP6-A)
router.include_router(
    organizations_router, prefix="/organizations", tags=["Organizations"]
)
router.include_router(branches_router, prefix="/branches", tags=["Branches"])

# WP6-D: Organization lifecycle management
router.include_router(lifecycle_router, prefix="/lifecycle", tags=["Lifecycle"])
# Register NGO Onboarding & Verification endpoints (WP6-B)
router.include_router(
    onboarding_router, prefix="/onboarding", tags=["NGO Onboarding & Verification"]
)

# Register NGO Governance, Ownership, and Invitations endpoints (WP6-C)
router.include_router(governance_router, tags=["NGO Governance"])

# Alias for explicit import conventions
api_v1_router = router
