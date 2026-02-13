# app/models/machinery_equipment_checklist.py
from __future__ import annotations

from datetime import datetime, date
from typing import Optional

from sqlalchemy import Integer, String, Date, DateTime, Text, ForeignKey, Boolean
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.session import Base

class MachineryEquipmentChecklist(Base):
    __tablename__ = "machinery_equipment_checklist"
    __table_args__ = {"schema": "dbo"}

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)

    # -------- General --------
    sector: Mapped[Optional[str]] = mapped_column(String(255))
    wds_cbu: Mapped[Optional[str]] = mapped_column(String(255))
    site: Mapped[Optional[str]] = mapped_column(String(255))
    supervision: Mapped[Optional[str]] = mapped_column(String(255))
    operator: Mapped[Optional[str]] = mapped_column(String(255))
    address: Mapped[Optional[str]] = mapped_column(String(500))
    crew_total: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)

    # Keep original field (already exists)
    inspection_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)

    # FAE-aligned naming (new column)
    checklist_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)

    # -------- 16 requirements (YES/NO/NA) --------
    req1:  Mapped[Optional[str]] = mapped_column(String(10))
    req2:  Mapped[Optional[str]] = mapped_column(String(10))
    req3:  Mapped[Optional[str]] = mapped_column(String(10))
    req4:  Mapped[Optional[str]] = mapped_column(String(10))
    req5:  Mapped[Optional[str]] = mapped_column(String(10))
    req6:  Mapped[Optional[str]] = mapped_column(String(10))
    req7:  Mapped[Optional[str]] = mapped_column(String(10))
    req8:  Mapped[Optional[str]] = mapped_column(String(10))
    req9:  Mapped[Optional[str]] = mapped_column(String(10))
    req10: Mapped[Optional[str]] = mapped_column(String(10))
    req11: Mapped[Optional[str]] = mapped_column(String(10))
    req12: Mapped[Optional[str]] = mapped_column(String(10))
    req13: Mapped[Optional[str]] = mapped_column(String(10))
    req14: Mapped[Optional[str]] = mapped_column(String(10))
    req15: Mapped[Optional[str]] = mapped_column(String(10))
    req16: Mapped[Optional[str]] = mapped_column(String(10))

    # -------- Inspector --------
    inspector_name: Mapped[Optional[str]] = mapped_column(String(255))
    inspector_title: Mapped[Optional[str]] = mapped_column(String(255))
    inspector_signature_data: Mapped[Optional[str]] = mapped_column(Text)
    inspector_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)

    # -------- Site responsible --------
    site_resp_name: Mapped[Optional[str]] = mapped_column(String(255))
    site_resp_title: Mapped[Optional[str]] = mapped_column(String(255))
    site_resp_signature_data: Mapped[Optional[str]] = mapped_column(Text)
    site_resp_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)

    # -------- Photos (BSC standard) --------
    before_photo_path: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    after_photo_path: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    before_photo_comment: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    after_photo_comment: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    # -------- Open/Close aware days (BSC standard) --------
    elapsed_days: Mapped[Optional[int]] = mapped_column(Integer, nullable=True, default=0)
    opened_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)



    # -------- Approval (consultant side) --------
    approval_status: Mapped[Optional[str]] = mapped_column(String(50))
    approval_comments: Mapped[Optional[str]] = mapped_column(Text)
    approval_name: Mapped[Optional[str]] = mapped_column(String(255))
    approval_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    approval_signature_data: Mapped[Optional[str]] = mapped_column(Text)

    # -------- Meta/workflow --------
    access: Mapped[Optional[str]] = mapped_column(String(20))           # PUBLIC/PRIVATE
    status: Mapped[Optional[str]] = mapped_column(String(50))           # derived from approval_status
    record_status: Mapped[Optional[str]] = mapped_column(String(20))    # OPEN/CLOSED
    is_closed: Mapped[Optional[bool]] = mapped_column(Boolean, default=False)
    closed_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    role: Mapped[Optional[str]] = mapped_column(String(50))             # CONSULTANT/CONTRACTOR

    # Ownership + audit
    created_by_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("dbo.users.id"), nullable=True
    )
    created_by = relationship("User", back_populates="machinery_equipment_checklists")

    action_by: Mapped[Optional[str]] = mapped_column(String(255))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[Optional[datetime]] = mapped_column(DateTime, default=None)

    def __repr__(self) -> str:
        return f"<MachineryEquipmentChecklist id={self.id} site={self.site!r}>"
