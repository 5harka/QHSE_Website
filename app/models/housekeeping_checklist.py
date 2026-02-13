# app/models/housekeeping_checklist.py

from __future__ import annotations

from datetime import datetime, date
from typing import Optional, TYPE_CHECKING

from sqlalchemy import (
    Boolean,
    Date,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.session import Base

if TYPE_CHECKING:
    from app.models.user import User


class HousekeepingChecklist(Base):
    """
    One row = one Housekeeping inspection checklist record.
    CMSC-style fields included (approval/access/status/ownership/signatures).
    """

    __tablename__ = "housekeeping_checklist"
    __table_args__ = {"schema": "dbo", "extend_existing": True}

    # -------------------------
    # Primary key
    # -------------------------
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
    # Checklist items (YES/NO/NA) - q1..q11
    # -------------------------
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

    # -------------------------
    # Inspector sign-off
    # -------------------------
    inspector_name: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    inspector_title: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    inspector_signature_data: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    inspector_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)

    # ✅ BSC-style open-days accumulator
    elapsed_days: Mapped[int | None] = mapped_column(Integer, nullable=True)
    opened_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    # ✅ Photo comments
    before_photo_comment: Mapped[str | None] = mapped_column(Text, nullable=True)
    after_photo_comment: Mapped[str | None] = mapped_column(Text, nullable=True)

    # ✅ Photo file paths (relative to app/static)
    before_photo_path: Mapped[str | None] = mapped_column(String(500), nullable=True)
    after_photo_path: Mapped[str | None] = mapped_column(String(500), nullable=True)



    # -------------------------
    # Site responsible sign-off
    # -------------------------
    site_resp_name: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    site_resp_title: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    site_resp_signature_data: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    site_resp_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)

    # -------------------------
    # Consultant / HSSE Approval (CMSC-style)
    # -------------------------
    approval_status: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    approval_comments: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    approval_name: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    approval_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    approval_signature_data: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    # -------------------------
    # CMSC-style meta fields
    # -------------------------
    access: Mapped[Optional[str]] = mapped_column(String(20), nullable=True)  # PUBLIC/PRIVATE
    record_status: Mapped[Optional[str]] = mapped_column(String(20), nullable=True)  # OPEN/CLOSED
    role: Mapped[Optional[str]] = mapped_column(String(20), nullable=True)  # CONSULTANT/CONTRACTOR
    status: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)  # UNDER_REVIEW/APPROVED/REJECTED/etc.

    is_closed: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    closed_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)

    action_by: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)

    # -------------------------
    # Ownership (user_id/user)
    # -------------------------
    user_id: Mapped[Optional[int]] = mapped_column(
        Integer,
        ForeignKey("dbo.users.id"),
        nullable=True,
    )
    user: Mapped[Optional["User"]] = relationship("User", lazy="joined")

    # -------------------------
    # Audit
    # -------------------------
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True, default=None)

    def __repr__(self) -> str:
        return f"<HousekeepingChecklist id={self.id} site={self.site!r} inspection_date={self.inspection_date}>"
