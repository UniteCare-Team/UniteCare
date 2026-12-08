"""FastAPI dependency providers for the Community Needs domain."""

from typing import Annotated

from fastapi import Depends
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.needs.service import NeedsService
from app.onboarding.dependencies import get_file_storage
from app.onboarding.storage import BaseFileStorage


def get_needs_service(
    session: Annotated[Session, Depends(get_db)],
    storage: Annotated[BaseFileStorage, Depends(get_file_storage)],
) -> NeedsService:
    """Inject a session-bound NeedsService with private file storage."""
    return NeedsService(session, storage=storage)
