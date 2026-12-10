"""FastAPI dependencies for Stage F/G delivery and impact services."""

from __future__ import annotations

from typing import Annotated

from fastapi import Depends
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.database.session import get_db
from app.deliveries.impact_ai import ImpactSummarizationService
from app.deliveries.service import DeliveryService
from app.onboarding.dependencies import get_file_storage
from app.onboarding.storage import BaseFileStorage


def get_delivery_service(
    db: Annotated[Session, Depends(get_db)],
    storage: Annotated[BaseFileStorage, Depends(get_file_storage)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> DeliveryService:
    """Inject transactional DeliveryService with configured private file storage."""
    return DeliveryService(db, storage=storage, settings=settings)


def get_impact_summarization_service(
    db: Annotated[Session, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> ImpactSummarizationService:
    """Inject ImpactSummarizationService (disabled by default)."""
    return ImpactSummarizationService(db, settings=settings)
