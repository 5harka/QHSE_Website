# app/models/building_safety_checklist.py

from datetime import datetime, date
from typing import Optional

from sqlalchemy import Integer, String, Date, DateTime, Text, Boolean, ForeignKey
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.session import Base


class BuildingSafetyChecklist(Base):
    __tablename__ = "building_safety_checklist"
    __table_args__ = {"schema": "dbo"}

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)

    # Header / general info
    sector: Mapped[Optional[str]] = mapped_column(String(150))
    wds_or_cbu: Mapped[Optional[str]] = mapped_column(String(150))
    site: Mapped[Optional[str]] = mapped_column(String(255))
    supervision: Mapped[Optional[str]] = mapped_column(String(255))
    contractor: Mapped[Optional[str]] = mapped_column(String(255))
    address: Mapped[Optional[str]] = mapped_column(String(255))
    crew_total: Mapped[Optional[str]] = mapped_column(String(50))
    checklist_date: Mapped[Optional[date]] = mapped_column(Date)

    # Checklist items (21 items YES/NO/NA)
    i1: Mapped[Optional[str]] = mapped_column(String(3))
    i2: Mapped[Optional[str]] = mapped_column(String(3))
    i3: Mapped[Optional[str]] = mapped_column(String(3))
    i4: Mapped[Optional[str]] = mapped_column(String(3))
    i5: Mapped[Optional[str]] = mapped_column(String(3))
    i6: Mapped[Optional[str]] = mapped_column(String(3))
    i7: Mapped[Optional[str]] = mapped_column(String(3))
    i8: Mapped[Optional[str]] = mapped_column(String(3))
    i9: Mapped[Optional[str]] = mapped_column(String(3))
    i10: Mapped[Optional[str]] = mapped_column(String(3))
    i11: Mapped[Optional[str]] = mapped_column(String(3))
    i12: Mapped[Optional[str]] = mapped_column(String(3))
    i13: Mapped[Optional[str]] = mapped_column(String(3))
    i14: Mapped[Optional[str]] = mapped_column(String(3))
    i15: Mapped[Optional[str]] = mapped_column(String(3))
    i16: Mapped[Optional[str]] = mapped_column(String(3))
    i17: Mapped[Optional[str]] = mapped_column(String(3))
    i18: Mapped[Optional[str]] = mapped_column(String(3))
    i19: Mapped[Optional[str]] = mapped_column(String(3))
    i20: Mapped[Optional[str]] = mapped_column(String(3))
    i21: Mapped[Optional[str]] = mapped_column(String(3))


    # days elapsed calculator
    elapsed_days: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    opened_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)

    # Photos comments
    before_photo_comment: Mapped[Optional[str]] = mapped_column(Text)
    after_photo_comment: Mapped[Optional[str]] = mapped_column(Text)

    # ✅ NEW: photo file paths (stored on disk, path saved in DB)
    before_photo_path: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    after_photo_path: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)

    # Inspector
    inspector_name: Mapped[Optional[str]] = mapped_column(String(255))
    inspector_title: Mapped[Optional[str]] = mapped_column(String(255))
    inspector_date: Mapped[Optional[date]] = mapped_column(Date)
    inspector_signature_data: Mapped[Optional[str]] = mapped_column(Text)

    # Site Responsible
    site_resp_name: Mapped[Optional[str]] = mapped_column(String(150))
    site_resp_title: Mapped[Optional[str]] = mapped_column(String(150))
    site_resp_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    site_resp_signature_data: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    # 🔹 NEW: Consultant / HSSE Approval fields
    approval_status: Mapped[Optional[str]] = mapped_column(
        String(50),
        nullable=True,  # APPROVED / REJECTED / etc.
    )
    approval_comments: Mapped[Optional[str]] = mapped_column(
        Text,
        nullable=True,  # shown in list popover
    )
    approval_name: Mapped[Optional[str]] = mapped_column(
        String(255),
        nullable=True,
    )
    approval_date: Mapped[Optional[date]] = mapped_column(
        Date,
        nullable=True,
    )
    approval_signature_data: Mapped[Optional[str]] = mapped_column(
        Text,
        nullable=True,
    )

    # 🔹 NEW: Access / record status / role (like accident & CMSC)
    access: Mapped[Optional[str]] = mapped_column(
        String(20),
        default="PUBLIC",  # PUBLIC / PRIVATE
    )
    record_status: Mapped[Optional[str]] = mapped_column(
        String(20),
        default="OPEN",    # OPEN / CLOSED
    )
    role: Mapped[Optional[str]] = mapped_column(
        String(20),
        default="CONSULTANT",  # CONSULTANT / CONTRACTOR
    )
    is_closed: Mapped[bool] = mapped_column(Boolean, default=False)
    closed_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)

    # Status / audit
    status: Mapped[Optional[str]] = mapped_column(
        String(50),
        default="Under Review",
    )
    action_by: Mapped[Optional[str]] = mapped_column(String(255))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[Optional[datetime]] = mapped_column(DateTime, default=None)

    # 🔹 NEW: link to Users table
    user_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("dbo.users.id"),
        nullable=True,
    )
    user: Mapped["User"] = relationship(
        "User",
        back_populates="consultant_bsc_checklists",
    )

    def __repr__(self) -> str:
        return (
            f"<BuildingSafetyChecklist "
            f"id={self.id} site={self.site!r} date={self.checklist_date!r}>"
        )