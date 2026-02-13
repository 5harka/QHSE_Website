# app/models/elevator_safety_checklist.py
from datetime import datetime, date
from typing import Optional

from sqlalchemy import Integer, String, DateTime, Text, Date, ForeignKey, Boolean
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.session import Base


class ElevatorSafetyChecklist(Base):
    __tablename__ = "elevator_safety_checklist"
    __table_args__ = {"schema": "dbo"}

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)

    # General
    sector: Mapped[Optional[str]] = mapped_column(String(150), nullable=True)
    wds_cbu: Mapped[Optional[str]] = mapped_column(String(150), nullable=True)
    site: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    supervision: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    operator: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    address: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    crew_total: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)

    # Use DATE like CMSC/ERTG (not string)
    checklist_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)

    # --- 11 YES/NO/NA questions ---
    q1: Mapped[Optional[str]] = mapped_column(String(10), nullable=True)
    q2: Mapped[Optional[str]] = mapped_column(String(10), nullable=True)
    q3: Mapped[Optional[str]] = mapped_column(String(10), nullable=True)
    q4: Mapped[Optional[str]] = mapped_column(String(10), nullable=True)
    q5: Mapped[Optional[str]] = mapped_column(String(10), nullable=True)
    q6: Mapped[Optional[str]] = mapped_column(String(10), nullable=True)
    q7: Mapped[Optional[str]] = mapped_column(String(10), nullable=True)
    q8: Mapped[Optional[str]] = mapped_column(String(10), nullable=True)
    q9: Mapped[Optional[str]] = mapped_column(String(10), nullable=True)
    q10: Mapped[Optional[str]] = mapped_column(String(10), nullable=True)
    q11: Mapped[Optional[str]] = mapped_column(String(10), nullable=True)

    remarks: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    # Sign-off (keep as you have)
    inspector_name: Mapped[Optional[str]] = mapped_column(String(150), nullable=True)
    inspector_title: Mapped[Optional[str]] = mapped_column(String(150), nullable=True)
    inspector_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)

    site_responsible_name: Mapped[Optional[str]] = mapped_column(String(150), nullable=True)
    site_responsible_title: Mapped[Optional[str]] = mapped_column(String(150), nullable=True)
    site_responsible_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)

    # -------- BSC photo fields --------
    before_photo_path: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    after_photo_path: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    before_photo_comment: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    after_photo_comment: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    # -------- BSC open/close elapsed-day fields --------
    elapsed_days: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    opened_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)


    # -------- Standard workflow fields --------
    approval_status: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    approval_comments: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    approval_name: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    approval_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    approval_signature_data: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    status: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)  # keep legacy status in sync

    access: Mapped[Optional[str]] = mapped_column(String(20), nullable=True)  # PUBLIC / PRIVATE
    record_status: Mapped[Optional[str]] = mapped_column(String(20), nullable=True)  # OPEN / CLOSED
    is_closed: Mapped[Optional[bool]] = mapped_column(Boolean, nullable=True)
    closed_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)

    role: Mapped[Optional[str]] = mapped_column(String(20), nullable=True)  # CONSULTANT / CONTRACTOR
    action_by: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)

    created_by_id: Mapped[Optional[int]] = mapped_column(
        Integer,
        ForeignKey("dbo.users.id"),
        nullable=True,
    )
    created_by = relationship("User", back_populates="elevator_safety_checklists")

    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[Optional[datetime]] = mapped_column(DateTime, default=None, nullable=True)
