"""API v1 centralized router for UniteCare.

Aggregates all API v1 domain routers under the /api/v1 prefix.
"""

from fastapi import APIRouter

from app.api.v1.health import router as health_router

router = APIRouter()

# Register health check endpoints
router.include_router(health_router, prefix="/health", tags=["Health"])

# Alias for explicit import conventions
api_v1_router = router
