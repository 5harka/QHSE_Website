# app/models/fire_alarm_equipment_checklist.py

from __future__ import annotations

from datetime import datetime, date
from typing import Optional

from sqlalchemy import Integer, String, Date, DateTime, Text, Boolean, ForeignKey, Column
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.session import Base


class FireAlarmEquipmentChecklist(Base):
    __tablename__ = "con_hse_fire_alarm_equipment"
    __table_args__ = {"schema": "dbo"}  # ✅ IMPORTANT (matches dbo.users)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)

    # -------------------------
    # General / Header
    # -------------------------
    sector: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    wds_cbu: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    site: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    supervision: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    operator: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    address: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    crew_total: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    checklist_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)

    # -------------------------
    # Checklist items (YES/NO/NA)
    # Fire Extinguishers (fe1–fe7)
    # -------------------------
    fe1: Mapped[Optional[str]] = mapped_column(String(3), nullable=True)
    fe2: Mapped[Optional[str]] = mapped_column(String(3), nullable=True)
    fe3: Mapped[Optional[str]] = mapped_column(String(3), nullable=True)
    fe4: Mapped[Optional[str]] = mapped_column(String(3), nullable=True)
    fe5: Mapped[Optional[str]] = mapped_column(String(3), nullable=True)
    fe6: Mapped[Optional[str]] = mapped_column(String(3), nullable=True)
    fe7: Mapped[Optional[str]] = mapped_column(String(3), nullable=True)

    # Fire Blankets (fb1–fb3)
    fb1: Mapped[Optional[str]] = mapped_column(String(3), nullable=True)
    fb2: Mapped[Optional[str]] = mapped_column(String(3), nullable=True)
    fb3: Mapped[Optional[str]] = mapped_column(String(3), nullable=True)

    # Fire Hydrants (fh1–fh5)
    fh1: Mapped[Optional[str]] = mapped_column(String(3), nullable=True)
    fh2: Mapped[Optional[str]] = mapped_column(String(3), nullable=True)
    fh3: Mapped[Optional[str]] = mapped_column(String(3), nullable=True)
    fh4: Mapped[Optional[str]] = mapped_column(String(3), nullable=True)
    fh5: Mapped[Optional[str]] = mapped_column(String(3), nullable=True)

    # Fire Cabinets (fc1–fc5)
    fc1: Mapped[Optional[str]] = mapped_column(String(3), nullable=True)
    fc2: Mapped[Optional[str]] = mapped_column(String(3), nullable=True)
    fc3: Mapped[Optional[str]] = mapped_column(String(3), nullable=True)
    fc4: Mapped[Optional[str]] = mapped_column(String(3), nullable=True)
    fc5: Mapped[Optional[str]] = mapped_column(String(3), nullable=True)

    # Sprinklers Systems (ss1–ss6)
    ss1: Mapped[Optional[str]] = mapped_column(String(3), nullable=True)
    ss2: Mapped[Optional[str]] = mapped_column(String(3), nullable=True)
    ss3: Mapped[Optional[str]] = mapped_column(String(3), nullable=True)
    ss4: Mapped[Optional[str]] = mapped_column(String(3), nullable=True)
    ss5: Mapped[Optional[str]] = mapped_column(String(3), nullable=True)
    ss6: Mapped[Optional[str]] = mapped_column(String(3), nullable=True)

    # Fire Alarm Systems (fa1–fa4)
    fa1: Mapped[Optional[str]] = mapped_column(String(3), nullable=True)
    fa2: Mapped[Optional[str]] = mapped_column(String(3), nullable=True)
    fa3: Mapped[Optional[str]] = mapped_column(String(3), nullable=True)
    fa4: Mapped[Optional[str]] = mapped_column(String(3), nullable=True)

    # -------------------------
    # Sign-off (Inspector / Site Responsible)
    # -------------------------
    inspector_name: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    inspector_title: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    inspector_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    inspector_signature_data: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    site_resp_name: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    site_resp_title: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    site_resp_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    site_resp_signature_data: Mapped[Optional[str]] = mapped_column(Text, nullable=True)


    # ✅ BSC Days Passed fields (open/close aware)
    elapsed_days = Column(Integer, nullable=True)
    opened_at = Column(DateTime, nullable=True)

    # ✅ BSC Photo fields
    before_photo_path = Column(String(500), nullable=True)
    after_photo_path = Column(String(500), nullable=True)
    before_photo_comment = Column(String, nullable=True)
    after_photo_comment = Column(String, nullable=True)

    # -------------------------
    # Consultant / HSSE Approval (CMSC-style)
    # -------------------------
    approval_status: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    approval_comments: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    approval_name: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    approval_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    approval_signature_data: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    # -------------------------
    # Access / Record Freeze / Role
    # -------------------------
    access: Mapped[Optional[str]] = mapped_column(String(20), default="PUBLIC")  # PUBLIC/PRIVATE
    record_status: Mapped[Optional[str]] = mapped_column(String(20), default="OPEN")  # OPEN/CLOSED
    role: Mapped[Optional[str]] = mapped_column(String(20), default="CONSULTANT")  # CONSULTANT/CONTRACTOR
    is_closed: Mapped[bool] = mapped_column(Boolean, default=False)
    closed_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)

    # -------------------------
    # Audit
    # -------------------------
    status: Mapped[Optional[str]] = mapped_column(String(50), default="UNDER_REVIEW")
    action_by: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)

    # -------------------------
    # Ownership (your preferred pattern)
    # -------------------------
    user_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("dbo.users.id"),  # ✅ FIX: schema-qualified FK
        nullable=True,
    )

    user: Mapped["User"] = relationship(
        "User",
        back_populates="fire_alarm_equipment_checklists",
    )

    def __repr__(self) -> str:
        return f"<FireAlarmEquipmentChecklist id={self.id} site={self.site!r}>"
