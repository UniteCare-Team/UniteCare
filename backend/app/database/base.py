"""SQLAlchemy declarative base for the UniteCare application.

Provides the central DeclarativeBase class inherited by all future
SQLAlchemy models across the project.
"""

from sqlalchemy.orm import DeclarativeBase


class Base(DeclarativeBase):
    """Declarative base class for all UniteCare database models."""
