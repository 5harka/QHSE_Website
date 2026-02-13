# app/models/fixed_crane_checklist.py

from __future__ import annotations

from datetime import datetime, date
from typing import Optional

from sqlalchemy import Boolean, Date, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.session import Base


class FixedCraneChecklist(Base):
    __tablename__ = "fixed_crane_checklist"
    __table_args__ = {"schema": "dbo"}

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)

    # -------------------------
    # General information
    # -------------------------
    sector: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    wds_cbu: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    site: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    supervision: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    operator: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    address: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)

    crew_total: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    inspection_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)

    # -------------------------
    # Checklist items (YES/NO/NA)
    # -------------------------
    q1: Mapped[Optional[str]] = mapped_column(String(10), nullable=True)
    q2: Mapped[Optional[str]] = mapped_column(String(10), nullable=True)
    q3: Mapped[Optional[str]] = mapped_column(String(10), nullable=True)
    q4: Mapped[Optional[str]] = mapped_column(String(10), nullable=True)
    q5: Mapped[Optional[str]] = mapped_column(String(10), nullable=True)
    q6: Mapped[Optional[str]] = mapped_column(String(10), nullable=True)
    q7: Mapped[Optional[str]] = mapped_column(String(10), nullable=True)
    q8: Mapped[Optional[str]] = mapped_column(String(10), nullable=True)

    # -------------------------
    # Inspector
    # -------------------------
    inspector_name: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    inspector_title: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    inspector_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    inspector_signature_data: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    # -------------------------
    # Site responsible
    # -------------------------
    site_resp_name: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    site_resp_title: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    site_resp_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    site_resp_signature_data: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    # -------------------------
    # Consultant Approval (standard workflow)
    # -------------------------
    approval_status: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    approval_comments: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    approval_name: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    approval_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    approval_signature_data: Mapped[Optional[str]] = mapped_column(Text, nullable=True)


    # -------------------------
    # Photos (BSC standard)
    # -------------------------
    before_photo_path: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    after_photo_path: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    before_photo_comment: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    after_photo_comment: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    # -------------------------
    # Open/Close elapsed-days (BSC standard)
    # -------------------------
    elapsed_days: Mapped[Optional[int]] = mapped_column(Integer, nullable=True, default=0)
    opened_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)

    is_closed: Mapped[Optional[bool]] = mapped_column(Boolean, nullable=True, default=False)
    closed_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)


    # -------------------------
    # Standard meta fields
    # -------------------------
    access: Mapped[Optional[str]] = mapped_column(String(20), nullable=True)  # PUBLIC/PRIVATE
    record_status: Mapped[Optional[str]] = mapped_column(String(20), nullable=True)  # OPEN/CLOSED
    role: Mapped[Optional[str]] = mapped_column(String(20), nullable=True)  # CONSULTANT/CONTRACTOR
    status: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)  # derived from approval

    is_closed: Mapped[Optional[bool]] = mapped_column(Boolean, nullable=True, default=False)
    closed_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)

    action_by: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)

    # -------------------------
    # Ownership (STANDARD)
    # -------------------------
    created_by_id: Mapped[Optional[int]] = mapped_column(
        Integer,
        ForeignKey("dbo.users.id"),
        nullable=True,
    )

    # Relationship to User (no back_populates to avoid needing to change user.py)
    created_by: Mapped[Optional["User"]] = relationship("User", lazy="joined")

    # -------------------------
    # Audit
    # -------------------------
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True, default=None)

    def __repr__(self) -> str:
        return f"<FixedCraneChecklist id={self.id} site={self.site!r} operator={self.operator!r} inspection_date={self.inspection_date}>"
