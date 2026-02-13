from datetime import datetime, date
from typing import Optional

from sqlalchemy import Integer, String, Date, DateTime, Text, Boolean, ForeignKey
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.session import Base


class ChlorineBuildingChecklist(Base):
    __tablename__ = "chlorine_building_checklist"
    __table_args__ = {"schema": "dbo"}

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)

    # Header / general info
    sector: Mapped[Optional[str]] = mapped_column(String(150))
    wds_cbu: Mapped[Optional[str]] = mapped_column(String(150))
    site: Mapped[Optional[str]] = mapped_column(String(255))
    supervision: Mapped[Optional[str]] = mapped_column(String(255))
    operator: Mapped[Optional[str]] = mapped_column(String(255))
    address: Mapped[Optional[str]] = mapped_column(String(255))
    crew_total: Mapped[Optional[str]] = mapped_column(String(50))
    checklist_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)

    # Chlorine room items i1..i31 (YES/NO/NA)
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
    i22: Mapped[Optional[str]] = mapped_column(String(3))
    i23: Mapped[Optional[str]] = mapped_column(String(3))
    i24: Mapped[Optional[str]] = mapped_column(String(3))
    i25: Mapped[Optional[str]] = mapped_column(String(3))
    i26: Mapped[Optional[str]] = mapped_column(String(3))
    i27: Mapped[Optional[str]] = mapped_column(String(3))
    i28: Mapped[Optional[str]] = mapped_column(String(3))
    i29: Mapped[Optional[str]] = mapped_column(String(3))
    i30: Mapped[Optional[str]] = mapped_column(String(3))
    i31: Mapped[Optional[str]] = mapped_column(String(3))

    # PPE items ppe1..ppe12
    ppe1: Mapped[Optional[str]] = mapped_column(String(3))
    ppe2: Mapped[Optional[str]] = mapped_column(String(3))
    ppe3: Mapped[Optional[str]] = mapped_column(String(3))
    ppe4: Mapped[Optional[str]] = mapped_column(String(3))
    ppe5: Mapped[Optional[str]] = mapped_column(String(3))
    ppe6: Mapped[Optional[str]] = mapped_column(String(3))
    ppe7: Mapped[Optional[str]] = mapped_column(String(3))
    ppe8: Mapped[Optional[str]] = mapped_column(String(3))
    ppe9: Mapped[Optional[str]] = mapped_column(String(3))
    ppe10: Mapped[Optional[str]] = mapped_column(String(3))
    ppe11: Mapped[Optional[str]] = mapped_column(String(3))
    ppe12: Mapped[Optional[str]] = mapped_column(String(3))

    # First aid items fa1..fa3
    fa1: Mapped[Optional[str]] = mapped_column(String(3))
    fa2: Mapped[Optional[str]] = mapped_column(String(3))
    fa3: Mapped[Optional[str]] = mapped_column(String(3))

    # Sign-off
    inspector_name: Mapped[Optional[str]] = mapped_column(String(150))
    inspector_title: Mapped[Optional[str]] = mapped_column(String(150))
    inspector_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)

    site_resp_name: Mapped[Optional[str]] = mapped_column(String(150))
    site_resp_title: Mapped[Optional[str]] = mapped_column(String(150))
    site_resp_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)

    # ✅ Photos (BSC pattern)
    before_photo_path: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    after_photo_path: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    before_photo_comment: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    after_photo_comment: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    elapsed_days: Mapped[Optional[int]] = mapped_column(Integer, nullable=True, default=0)
    opened_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)


    # 🔹 NEW: Consultant / HSSE Approval fields (same idea as CMSC / Accident)
    approval_status: Mapped[Optional[str]] = mapped_column(
        String(50),
        nullable=True,   # APPROVED / APPROVED_WITH_COMMENTS / REJECTED etc.
    )
    approval_comments: Mapped[Optional[str]] = mapped_column(
        Text,
        nullable=True,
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

    # Access / workflow / role
    access: Mapped[Optional[str]] = mapped_column(
        String(20),
        default="PUBLIC",   # PUBLIC / PRIVATE
    )
    record_status: Mapped[Optional[str]] = mapped_column(
        String(20),
        default="OPEN",     # OPEN / CLOSED
    )
    role: Mapped[Optional[str]] = mapped_column(
        String(20),
        default="CONSULTANT",  # CONSULTANT / CONTRACTOR (originator)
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

    # Link to Users table (for consultant/contractor split & access logic)
    user_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("dbo.users.id"),
        nullable=True,
    )
    user: Mapped["User"] = relationship("User", back_populates="chlorine_building_checklists")

    def __repr__(self) -> str:
        return f"<ChlorineBuildingChecklist id={self.id} site={self.site!r} date={self.checklist_date!r}>"
