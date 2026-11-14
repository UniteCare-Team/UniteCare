"""API v1 centralized router for UniteCare.

Aggregates all API v1 domain routers under the /api/v1 prefix.
"""

from fastapi import APIRouter

from app.api.v1.auth import router as auth_router
from app.api.v1.auth_otp import router as auth_otp_router
from app.api.v1.health import router as health_router

router = APIRouter()

# Register health check endpoints
router.include_router(health_router, prefix="/health", tags=["Health"])

# Register authentication and credential endpoints
router.include_router(auth_router, prefix="/auth", tags=["Auth"])
# Register mobile OTP authentication endpoints (WP5-C)
router.include_router(auth_otp_router, prefix="/auth/otp", tags=["Mobile OTP Auth"])

# Alias for explicit import conventions
api_v1_router = router
