"""FastAPI dependency providers for the Community Needs domain."""

from typing import Annotated

from fastapi import Depends
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.needs.service import NeedsService


def get_needs_service(
    session: Annotated[Session, Depends(get_db)],
) -> NeedsService:
    """Inject a session-bound NeedsService."""
    return NeedsService(session)
