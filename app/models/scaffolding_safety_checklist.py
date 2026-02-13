# app/models/scaffolding_safety_checklist.py

from datetime import datetime, date
from typing import Optional

from sqlalchemy import Integer, String, Date, DateTime, Text, ForeignKey, Boolean
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.session import Base


class ScaffoldingSafetyChecklist(Base):
    __tablename__ = "scaffolding_safety_checklist"
    __table_args__ = {"schema": "dbo"}

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)

    # General
    sector: Mapped[Optional[str]] = mapped_column(String(255))
    wds_cbu: Mapped[Optional[str]] = mapped_column(String(255))
    site: Mapped[Optional[str]] = mapped_column(String(255))
    supervision: Mapped[Optional[str]] = mapped_column(String(255))
    operator: Mapped[Optional[str]] = mapped_column(String(255))
    address: Mapped[Optional[str]] = mapped_column(String(500))
    crew_total: Mapped[Optional[str]] = mapped_column(String(50))
    inspection_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)

    # Requirements (YES/NO/NA)
    sc1:  Mapped[Optional[str]] = mapped_column(String(10))
    sc2:  Mapped[Optional[str]] = mapped_column(String(10))
    sc3:  Mapped[Optional[str]] = mapped_column(String(10))
    sc4:  Mapped[Optional[str]] = mapped_column(String(10))
    sc5:  Mapped[Optional[str]] = mapped_column(String(10))
    sc6:  Mapped[Optional[str]] = mapped_column(String(10))
    sc7:  Mapped[Optional[str]] = mapped_column(String(10))
    sc8:  Mapped[Optional[str]] = mapped_column(String(10))
    sc9:  Mapped[Optional[str]] = mapped_column(String(10))
    sc10: Mapped[Optional[str]] = mapped_column(String(10))
    sc11: Mapped[Optional[str]] = mapped_column(String(10))
    sc12: Mapped[Optional[str]] = mapped_column(String(10))
    sc13: Mapped[Optional[str]] = mapped_column(String(10))
    sc14: Mapped[Optional[str]] = mapped_column(String(10))
    sc15: Mapped[Optional[str]] = mapped_column(String(10))
    sc16: Mapped[Optional[str]] = mapped_column(String(10))

    # Inspector
    inspector_name: Mapped[Optional[str]] = mapped_column(String(255))
    inspector_title: Mapped[Optional[str]] = mapped_column(String(255))
    inspector_signature_data: Mapped[Optional[str]] = mapped_column(Text)
    inspector_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)

    # Site responsible
    site_resp_name: Mapped[Optional[str]] = mapped_column(String(255))
    site_resp_title: Mapped[Optional[str]] = mapped_column(String(255))
    site_resp_signature_data: Mapped[Optional[str]] = mapped_column(Text)
    site_resp_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)

    # ---- FAE workflow fields ----
    approval_status: Mapped[Optional[str]] = mapped_column(String(50))
    approval_comments: Mapped[Optional[str]] = mapped_column(Text)
    approval_name: Mapped[Optional[str]] = mapped_column(String(255))
    approval_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    approval_signature_data: Mapped[Optional[str]] = mapped_column(Text)

    access: Mapped[Optional[str]] = mapped_column(String(20))  # PUBLIC/PRIVATE
    status: Mapped[Optional[str]] = mapped_column(String(50))  # derived from approval_status

    # ---- BSC Open/Close aware days passed (REQUIRED) ----
    elapsed_days: Mapped[Optional[int]] = mapped_column(Integer, default=0)  # accumulated open-days
    opened_at: Mapped[Optional[datetime]] = mapped_column(DateTime)          # when last opened

    record_status: Mapped[Optional[str]] = mapped_column(String(20))  # OPEN/CLOSED
    is_closed: Mapped[Optional[bool]] = mapped_column(Boolean, default=False)
    closed_at: Mapped[Optional[datetime]] = mapped_column(DateTime)

    # ---- BSC Photos (REQUIRED) ----
    before_photo_path: Mapped[Optional[str]] = mapped_column(String(500))
    after_photo_path: Mapped[Optional[str]] = mapped_column(String(500))
    before_photo_comment: Mapped[Optional[str]] = mapped_column(Text)
    after_photo_comment: Mapped[Optional[str]] = mapped_column(Text)

    action_by: Mapped[Optional[str]] = mapped_column(String(255))
    role: Mapped[Optional[str]] = mapped_column(String(20))  # CONSULTANT/CONTRACTOR

    created_by_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("dbo.users.id"), nullable=True
    )
    created_by = relationship("User", foreign_keys=[created_by_id])

    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[Optional[datetime]] = mapped_column(DateTime, default=None)

    def __repr__(self) -> str:
        return f"<ScaffoldingSafetyChecklist id={self.id} site={self.site!r} date={self.inspection_date}>"