# app/models/quality_observation.py
from __future__ import annotations
from datetime import datetime, date
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy import Integer, String, Date, DateTime, Text, ForeignKey
from sqlalchemy.sql import func
from app.db.session import Base

class QualityObservation(Base):
    __tablename__ = "quality_observations"
    __table_args__ = {"schema": "dbo"}  # ✅ align schema with users/wir

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    location: Mapped[str] = mapped_column(String(255))
    project: Mapped[str] = mapped_column(String(255))
    consultant: Mapped[str | None] = mapped_column(String(255))
    contractor: Mapped[str] = mapped_column(String(255))
    serial_number: Mapped[str | None] = mapped_column(String(100))
    date: Mapped[date] = mapped_column(Date)

    activity: Mapped[str] = mapped_column(String(50))
    other_activity_specify: Mapped[str | None] = mapped_column(String(255))

    deficiencies: Mapped[str] = mapped_column(Text)
    reference_clauses: Mapped[str | None] = mapped_column(Text)
    corrective_action: Mapped[str | None] = mapped_column(Text)
    preventive_action: Mapped[str | None] = mapped_column(Text)

    # ✅ point to dbo.users.id explicitly
    created_by: Mapped[int | None] = mapped_column(
        ForeignKey("dbo.users.id"),
        nullable=True,  # you made this nullable during dev
        index=True,
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.sysutcdatetime())

    # must match User.observations
    user = relationship("User", back_populates="observations")
