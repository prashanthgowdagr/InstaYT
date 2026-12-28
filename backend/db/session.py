"""SQLAlchemy database session factory.

Provides a FastAPI dependency ``get_db()`` that yields a per-request
Session connected to the DATABASE_URL from the environment.
"""

from __future__ import annotations

import os

from sqlalchemy import create_engine
from sqlalchemy.orm import Session


def get_db():
    """FastAPI dependency: yield a SQLAlchemy Session, close on exit."""
    engine = create_engine(os.environ["DATABASE_URL"])
    with Session(engine) as session:
        yield session
