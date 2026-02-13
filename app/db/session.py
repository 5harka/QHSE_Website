# app/db/session.py
import os
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker, DeclarativeBase

# Include a short timeout so DB connection failures fail fast (no endless spinning)
DEFAULT_URL = (
    "mssql+pyodbc://sa:dcabu2024%23@KADIR-DEV-11\\SQL2019/"
    "HSC_QUALITY?driver=ODBC+Driver+17+for+SQL+Server&Timeout=5"
)

DATABASE_URL = os.getenv("DATABASE_URL", DEFAULT_URL)

engine = create_engine(
    DATABASE_URL,
    pool_pre_ping=True,
    echo=True,  # uncomment to see SQL logs
)
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)

class Base(DeclarativeBase):
    """SQLAlchemy declarative base."""
    pass

def get_db():
    """FastAPI dependency to get/close a DB session per request."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

def create_all():
    """
    Dev convenience: import models and call create_all().
    For production, use Alembic migrations instead.
    """
    from app.models import wir  # import ensures models are registered
    # NOTE: we do NOT force-create if your table already exists in SQL Server.
    Base.metadata.create_all(bind=engine)
