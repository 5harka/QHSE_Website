# app/models/laboratory_checklist.py

from __future__ import annotations

from datetime import datetime, date
from typing import Optional, TYPE_CHECKING

from sqlalchemy import (
    Integer,
    String,
    Date,
    DateTime,
    Text,
    Boolean,
    ForeignKey,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.session import Base

if TYPE_CHECKING:
    from app.models.user import User


class LaboratoryChecklist(Base):
    """
    One row = one Laboratory Safety checklist record.
    Includes CMSC-style meta fields + Consultant HSSE approval + ownership.
    """

    __tablename__ = "laboratory_checklist"
    __table_args__ = {"schema": "dbo", "extend_existing": True}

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
    # Prior Working (pw1..pw13)
    # -------------------------
    pw1:  Mapped[Optional[str]] = mapped_column(String(10), nullable=True)
    pw2:  Mapped[Optional[str]] = mapped_column(String(10), nullable=True)
    pw3:  Mapped[Optional[str]] = mapped_column(String(10), nullable=True)
    pw4:  Mapped[Optional[str]] = mapped_column(String(10), nullable=True)
    pw5:  Mapped[Optional[str]] = mapped_column(String(10), nullable=True)
    pw6:  Mapped[Optional[str]] = mapped_column(String(10), nullable=True)
    pw7:  Mapped[Optional[str]] = mapped_column(String(10), nullable=True)
    pw8:  Mapped[Optional[str]] = mapped_column(String(10), nullable=True)
    pw9:  Mapped[Optional[str]] = mapped_column(String(10), nullable=True)
    pw10: Mapped[Optional[str]] = mapped_column(String(10), nullable=True)
    pw11: Mapped[Optional[str]] = mapped_column(String(10), nullable=True)
    pw12: Mapped[Optional[str]] = mapped_column(String(10), nullable=True)
    pw13: Mapped[Optional[str]] = mapped_column(String(10), nullable=True)

    # During Working (dw1..dw7)
    dw1:  Mapped[Optional[str]] = mapped_column(String(10), nullable=True)
    dw2:  Mapped[Optional[str]] = mapped_column(String(10), nullable=True)
    dw3:  Mapped[Optional[str]] = mapped_column(String(10), nullable=True)
    dw4:  Mapped[Optional[str]] = mapped_column(String(10), nullable=True)
    dw5:  Mapped[Optional[str]] = mapped_column(String(10), nullable=True)
    dw6:  Mapped[Optional[str]] = mapped_column(String(10), nullable=True)
    dw7:  Mapped[Optional[str]] = mapped_column(String(10), nullable=True)

    # At Working End (end1..end12)
    end1:  Mapped[Optional[str]] = mapped_column(String(10), nullable=True)
    end2:  Mapped[Optional[str]] = mapped_column(String(10), nullable=True)
    end3:  Mapped[Optional[str]] = mapped_column(String(10), nullable=True)
    end4:  Mapped[Optional[str]] = mapped_column(String(10), nullable=True)
    end5:  Mapped[Optional[str]] = mapped_column(String(10), nullable=True)
    end6:  Mapped[Optional[str]] = mapped_column(String(10), nullable=True)
    end7:  Mapped[Optional[str]] = mapped_column(String(10), nullable=True)
    end8:  Mapped[Optional[str]] = mapped_column(String(10), nullable=True)
    end9:  Mapped[Optional[str]] = mapped_column(String(10), nullable=True)
    end10: Mapped[Optional[str]] = mapped_column(String(10), nullable=True)
    end11: Mapped[Optional[str]] = mapped_column(String(10), nullable=True)
    end12: Mapped[Optional[str]] = mapped_column(String(10), nullable=True)


    # -------------------------
    # ✅ BSC days elapsed calculator (open/close aware)
    # -------------------------
    elapsed_days: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    opened_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)

    # -------------------------
    # ✅ Photos (BSC pattern)
    # -------------------------
    before_photo_comment: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    after_photo_comment: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    before_photo_path: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    after_photo_path: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)



    # -------------------------
    # Inspector sign-off
    # -------------------------
    inspector_name: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    inspector_title: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    inspector_signature_data: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    inspector_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)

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
    # Meta fields (CMSC-style)
    # -------------------------
    access: Mapped[Optional[str]] = mapped_column(String(20), default="PUBLIC")          # PUBLIC/PRIVATE
    record_status: Mapped[Optional[str]] = mapped_column(String(20), default="OPEN")     # OPEN/CLOSED
    role: Mapped[Optional[str]] = mapped_column(String(20), default="CONSULTANT")        # CONSULTANT/CONTRACTOR
    status: Mapped[Optional[str]] = mapped_column(String(50), default="UNDER_REVIEW")    # UNDER_REVIEW/APPROVED/REJECTED/...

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
        return f"<LaboratoryChecklist id={self.id} site={self.site!r} inspection_date={self.inspection_date}>"
