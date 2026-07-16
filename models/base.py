"""SQLAlchemy declarative base for GoldAI models.

Provide a single Base class that all ORM models should inherit from.
"""
from sqlalchemy.orm import DeclarativeBase


class Base(DeclarativeBase):
    """Base class for ORM models.

    All SQLAlchemy ORM models for the application should subclass this
    class to ensure consistent metadata collection for schema generation.
    """
    pass
