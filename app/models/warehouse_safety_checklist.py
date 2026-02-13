from __future__ import annotations

from datetime import datetime, date
from typing import Optional

from sqlalchemy import (
    Integer, String, Date, DateTime, Text, ForeignKey, Boolean
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.session import Base


class WarehouseSafetyChecklist(Base):
    """One inspection record for the Warehouse Safety checklist."""
    __tablename__ = "warehouse_safety_checklist"
    __table_args__ = {"schema": "dbo"}

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)

    # -------------------------
    # Header / general info
    # -------------------------
    sector: Mapped[Optional[str]] = mapped_column(String(255))
    wds_cbu: Mapped[Optional[str]] = mapped_column(String(255))
    site: Mapped[Optional[str]] = mapped_column(String(255))
    supervision: Mapped[Optional[str]] = mapped_column(String(255))
    operator: Mapped[Optional[str]] = mapped_column(String(255))
    address: Mapped[Optional[str]] = mapped_column(String(500))
    crew_total: Mapped[Optional[str]] = mapped_column(String(50))
    inspection_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)

    # -------------------------
    # Requirements wh1..wh26 (YES/NO/NA)
    # -------------------------
    wh1:  Mapped[Optional[str]] = mapped_column(String(10))
    wh2:  Mapped[Optional[str]] = mapped_column(String(10))
    wh3:  Mapped[Optional[str]] = mapped_column(String(10))
    wh4:  Mapped[Optional[str]] = mapped_column(String(10))
    wh5:  Mapped[Optional[str]] = mapped_column(String(10))
    wh6:  Mapped[Optional[str]] = mapped_column(String(10))
    wh7:  Mapped[Optional[str]] = mapped_column(String(10))
    wh8:  Mapped[Optional[str]] = mapped_column(String(10))
    wh9:  Mapped[Optional[str]] = mapped_column(String(10))
    wh10: Mapped[Optional[str]] = mapped_column(String(10))
    wh11: Mapped[Optional[str]] = mapped_column(String(10))
    wh12: Mapped[Optional[str]] = mapped_column(String(10))
    wh13: Mapped[Optional[str]] = mapped_column(String(10))
    wh14: Mapped[Optional[str]] = mapped_column(String(10))
    wh15: Mapped[Optional[str]] = mapped_column(String(10))
    wh16: Mapped[Optional[str]] = mapped_column(String(10))
    wh17: Mapped[Optional[str]] = mapped_column(String(10))
    wh18: Mapped[Optional[str]] = mapped_column(String(10))
    wh19: Mapped[Optional[str]] = mapped_column(String(10))
    wh20: Mapped[Optional[str]] = mapped_column(String(10))
    wh21: Mapped[Optional[str]] = mapped_column(String(10))
    wh22: Mapped[Optional[str]] = mapped_column(String(10))
    wh23: Mapped[Optional[str]] = mapped_column(String(10))
    wh24: Mapped[Optional[str]] = mapped_column(String(10))
    wh25: Mapped[Optional[str]] = mapped_column(String(10))
    wh26: Mapped[Optional[str]] = mapped_column(String(10))

    # -------------------------
    # Sign-off
    # -------------------------
    inspector_name: Mapped[Optional[str]] = mapped_column(String(255))
    inspector_title: Mapped[Optional[str]] = mapped_column(String(255))
    inspector_signature_data: Mapped[Optional[str]] = mapped_column(Text)
    inspector_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)

    site_resp_name: Mapped[Optional[str]] = mapped_column(String(255))
    site_resp_title: Mapped[Optional[str]] = mapped_column(String(255))
    site_resp_signature_data: Mapped[Optional[str]] = mapped_column(Text)
    site_resp_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)



    # -------------------------
    # Photos (BSC pattern)
    # -------------------------
    before_photo_path: Mapped[Optional[str]] = mapped_column(String(500))
    after_photo_path: Mapped[Optional[str]] = mapped_column(String(500))
    before_photo_comment: Mapped[Optional[str]] = mapped_column(Text)
    after_photo_comment: Mapped[Optional[str]] = mapped_column(Text)

    # ✅ BSC open/close accumulator fields
    elapsed_days: Mapped[Optional[int]] = mapped_column(Integer, default=0, nullable=True)
    opened_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)


    # -------------------------
    # FAE workflow standard
    # -------------------------
    approval_status: Mapped[Optional[str]] = mapped_column(String(50), default="UNDER_REVIEW")
    approval_comments: Mapped[Optional[str]] = mapped_column(Text)
    approval_name: Mapped[Optional[str]] = mapped_column(String(255))
    approval_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    approval_signature_data: Mapped[Optional[str]] = mapped_column(Text)

    access: Mapped[Optional[str]] = mapped_column(String(10), default="PUBLIC")  # PUBLIC / PRIVATE
    status: Mapped[Optional[str]] = mapped_column(String(50), default="UNDER_REVIEW")  # derived from approval_status
    record_status: Mapped[Optional[str]] = mapped_column(String(10), default="OPEN")  # OPEN / CLOSED
    is_closed: Mapped[bool] = mapped_column(Boolean, default=False)
    closed_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)

    action_by: Mapped[Optional[str]] = mapped_column(String(255))  # last actor display name
    role: Mapped[Optional[str]] = mapped_column(String(20), default="CONSULTANT")  # CONSULTANT / CONTRACTOR

    created_by_id: Mapped[Optional[int]] = mapped_column(
        Integer,
        ForeignKey("dbo.users.id"),
        nullable=True,
    )

    # Relationship to User model
    created_by = relationship("User", foreign_keys=[created_by_id])

    # -------------------------
    # Audit timestamps
    # -------------------------
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[Optional[datetime]] = mapped_column(DateTime, default=None)

    def __repr__(self) -> str:
        return f"<WarehouseSafetyChecklist id={self.id} site={self.site!r} date={self.inspection_date}>"
