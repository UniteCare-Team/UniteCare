"""FastAPI dependency wiring for WP7 Needs Officer Workspace."""

from __future__ import annotations

from typing import Annotated

from fastapi import Depends
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.database.session import get_db
from app.needs_officer.service import NeedsOfficerService
from app.onboarding.dependencies import get_file_storage
from app.onboarding.storage import BaseFileStorage


def get_needs_officer_service(
    db: Annotated[Session, Depends(get_db)],
    storage: Annotated[BaseFileStorage, Depends(get_file_storage)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> NeedsOfficerService:
    """Provide NeedsOfficerService wired to the current DB session and private file storage."""
    return NeedsOfficerService(db, storage=storage, settings=settings)
