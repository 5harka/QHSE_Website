# app/models/welding_cutting_checklist.py

from __future__ import annotations

from datetime import datetime, date
from typing import Optional

from sqlalchemy import Integer, String, Date, DateTime, Text, ForeignKey, Boolean
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.session import Base


class WeldingCuttingChecklist(Base):
    __tablename__ = "welding_cutting_checklist"
    __table_args__ = {"schema": "dbo"}

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)

    # Header / general info
    sector: Mapped[Optional[str]] = mapped_column(String(255))
    wds_cbu: Mapped[Optional[str]] = mapped_column(String(255))
    site: Mapped[Optional[str]] = mapped_column(String(255))
    supervision: Mapped[Optional[str]] = mapped_column(String(255))
    operator: Mapped[Optional[str]] = mapped_column(String(255))
    address: Mapped[Optional[str]] = mapped_column(String(500))
    crew_total: Mapped[Optional[str]] = mapped_column(String(50))

    # This is the “checklist date” equivalent for Welding & Cutting
    inspection_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)

    # Prior working (18)
    pw1:  Mapped[Optional[str]] = mapped_column(String(10))
    pw2:  Mapped[Optional[str]] = mapped_column(String(10))
    pw3:  Mapped[Optional[str]] = mapped_column(String(10))
    pw4:  Mapped[Optional[str]] = mapped_column(String(10))
    pw5:  Mapped[Optional[str]] = mapped_column(String(10))
    pw6:  Mapped[Optional[str]] = mapped_column(String(10))
    pw7:  Mapped[Optional[str]] = mapped_column(String(10))
    pw8:  Mapped[Optional[str]] = mapped_column(String(10))
    pw9:  Mapped[Optional[str]] = mapped_column(String(10))
    pw10: Mapped[Optional[str]] = mapped_column(String(10))
    pw11: Mapped[Optional[str]] = mapped_column(String(10))
    pw12: Mapped[Optional[str]] = mapped_column(String(10))
    pw13: Mapped[Optional[str]] = mapped_column(String(10))
    pw14: Mapped[Optional[str]] = mapped_column(String(10))
    pw15: Mapped[Optional[str]] = mapped_column(String(10))
    pw16: Mapped[Optional[str]] = mapped_column(String(10))
    pw17: Mapped[Optional[str]] = mapped_column(String(10))
    pw18: Mapped[Optional[str]] = mapped_column(String(10))

    # During working (3)
    dw1:  Mapped[Optional[str]] = mapped_column(String(10))
    dw2:  Mapped[Optional[str]] = mapped_column(String(10))
    dw3:  Mapped[Optional[str]] = mapped_column(String(10))

    # At working end (3)
    end1: Mapped[Optional[str]] = mapped_column(String(10))
    end2: Mapped[Optional[str]] = mapped_column(String(10))
    end3: Mapped[Optional[str]] = mapped_column(String(10))

    # Inspector sign-off
    inspector_name: Mapped[Optional[str]] = mapped_column(String(255))
    inspector_title: Mapped[Optional[str]] = mapped_column(String(255))
    inspector_signature_data: Mapped[Optional[str]] = mapped_column(Text)
    inspector_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)

    # Site responsible sign-off
    site_resp_name: Mapped[Optional[str]] = mapped_column(String(255))
    site_resp_title: Mapped[Optional[str]] = mapped_column(String(255))
    site_resp_signature_data: Mapped[Optional[str]] = mapped_column(Text)
    site_resp_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)


    # ✅ BSC open/close aware days tracking
    elapsed_days: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    opened_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)

    # ✅ Photos comments + file paths (BSC pattern)
    before_photo_comment: Mapped[Optional[str]] = mapped_column(Text)
    after_photo_comment: Mapped[Optional[str]] = mapped_column(Text)
    before_photo_path: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    after_photo_path: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)

    # ===== FAE standard workflow =====
    approval_status: Mapped[Optional[str]] = mapped_column(String(50), default="UNDER_REVIEW")
    approval_comments: Mapped[Optional[str]] = mapped_column(Text)
    approval_name: Mapped[Optional[str]] = mapped_column(String(255))
    approval_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    approval_signature_data: Mapped[Optional[str]] = mapped_column(Text)

    access: Mapped[Optional[str]] = mapped_column(String(20), default="PUBLIC")  # PUBLIC/PRIVATE
    status: Mapped[Optional[str]] = mapped_column(String(50), default="UNDER_REVIEW")  # derived from approval_status

    record_status: Mapped[Optional[str]] = mapped_column(String(20), default="OPEN")  # OPEN/CLOSED
    is_closed: Mapped[bool] = mapped_column(Boolean, default=False)
    closed_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)

    action_by: Mapped[Optional[str]] = mapped_column(String(255))

    role: Mapped[Optional[str]] = mapped_column(String(20), default="CONSULTANT")  # CONSULTANT/CONTRACTOR

    # Ownership + FK to dbo.users(id)
    created_by_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("dbo.users.id"), nullable=True
    )
    created_by = relationship("User")

    # Audit
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[Optional[datetime]] = mapped_column(DateTime, default=None)
