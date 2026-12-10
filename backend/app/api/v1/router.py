"""API v1 centralized router for UniteCare.

Aggregates all API v1 domain routers under the /api/v1 prefix.
"""

from fastapi import APIRouter

from app.api.v1.ai import router as ai_router
from app.api.v1.auth import router as auth_router
from app.api.v1.auth_otp import router as auth_otp_router
from app.api.v1.auth_session import router as auth_session_router
from app.api.v1.branches import router as branches_router
from app.api.v1.deliveries import router as deliveries_router
from app.api.v1.governance import router as governance_router
from app.api.v1.health import router as health_router
from app.api.v1.lifecycle import router as lifecycle_router
from app.api.v1.members import router as members_router
from app.api.v1.needs import router as needs_router
from app.api.v1.needs_officer import router as needs_officer_router
from app.api.v1.ngo_onboarding import router as onboarding_router
from app.api.v1.organizations import router as organizations_router
from app.api.v1.volunteers import router as volunteers_router

router = APIRouter()

router.include_router(health_router, prefix="/health", tags=["Health"])
router.include_router(auth_router, prefix="/auth", tags=["Auth"])

# WP5: Authentication, OTP and sessions
router.include_router(auth_otp_router, prefix="/auth/otp", tags=["Mobile OTP Auth"])
router.include_router(auth_session_router, prefix="/auth", tags=["Sessions"])

# WP6-A: Organization and branch management
router.include_router(
    organizations_router, prefix="/organizations", tags=["Organizations"]
)
router.include_router(branches_router, prefix="/branches", tags=["Branches"])

# WP6-B: NGO Onboarding and Verification
router.include_router(
    onboarding_router, prefix="/onboarding", tags=["NGO Onboarding & Verification"]
)

# WP6-C: NGO Governance, Ownership, and Invitations
router.include_router(governance_router, tags=["NGO Governance"])

# WP6-D: Organization lifecycle management
router.include_router(lifecycle_router, prefix="/lifecycle", tags=["Lifecycle"])

# Mobile OTP Members, Volunteer Invitations, Government ID KYC & Independent Field Reports
router.include_router(members_router, tags=["Members & Volunteers"])

# Complete Volunteer Onboarding, Applications, Direct Registration & Consents
router.include_router(volunteers_router, tags=["Volunteer Onboarding"])

# Needs & Multi-NGO Collaboration Workflow
router.include_router(needs_router, prefix="/needs", tags=["Community Needs"])

# MT-07 Increment 3: Assistance Delivery, Evidence, Verification & Impact Records
router.include_router(deliveries_router, tags=["Assistance Deliveries & Impact"])

# WP7: Needs Officer Workspace
router.include_router(
    needs_officer_router, prefix="/needs-officer", tags=["Needs Officer Workspace"]
)

# Unified AI Gateway (Phase 1 Foundation)
router.include_router(ai_router, prefix="/ai", tags=["AI Gateway"])

# Alias for explicit import conventions
api_v1_router = router
