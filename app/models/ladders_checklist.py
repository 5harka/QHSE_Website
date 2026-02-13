from __future__ import annotations

from datetime import datetime, date
from typing import Optional

from sqlalchemy import Integer, String, Date, DateTime, Text, Boolean, ForeignKey
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.session import Base


class LaddersChecklist(Base):
    __tablename__ = "ladders_checklist"
    __table_args__ = {"schema": "dbo"}

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)

    # -----------------------
    # General Information
    # -----------------------
    sector: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    wds_cbu: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    site: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    supervision: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    operator: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    address: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    crew_total: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    inspection_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)

    # -----------------------
    # Requirements (YES/NO/NA)
    # -----------------------
    req1: Mapped[Optional[str]] = mapped_column(String(10), nullable=True)
    req2: Mapped[Optional[str]] = mapped_column(String(10), nullable=True)
    req3: Mapped[Optional[str]] = mapped_column(String(10), nullable=True)
    req4: Mapped[Optional[str]] = mapped_column(String(10), nullable=True)
    req5: Mapped[Optional[str]] = mapped_column(String(10), nullable=True)
    req6: Mapped[Optional[str]] = mapped_column(String(10), nullable=True)
    req7: Mapped[Optional[str]] = mapped_column(String(10), nullable=True)
    req8: Mapped[Optional[str]] = mapped_column(String(10), nullable=True)
    req9: Mapped[Optional[str]] = mapped_column(String(10), nullable=True)
    req10: Mapped[Optional[str]] = mapped_column(String(10), nullable=True)

    # -----------------------
    # Inspector sign-off
    # -----------------------
    inspector_name: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    inspector_title: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    inspector_signature_data: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    inspector_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)

    # -----------------------
    # Site responsible sign-off
    # -----------------------
    site_resp_name: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    site_resp_title: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    site_resp_signature_data: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    site_resp_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)


    # -----------------------
    # ✅ BSC days tracking (open/close aware)
    # -----------------------
    elapsed_days: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    opened_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)

    # -----------------------
    # ✅ Photos comments + paths (BSC pattern)
    # -----------------------
    before_photo_comment: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    after_photo_comment: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    before_photo_path: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    after_photo_path: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)


    # -----------------------
    # Standard workflow fields (FAE pattern)
    # -----------------------
    approval_status: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    approval_comments: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    approval_name: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    approval_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    approval_signature_data: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    access: Mapped[Optional[str]] = mapped_column(String(20), nullable=True)  # PUBLIC/PRIVATE
    status: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)  # derived from approval_status

    record_status: Mapped[Optional[str]] = mapped_column(String(20), nullable=True)  # OPEN/CLOSED
    is_closed: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    closed_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)

    action_by: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)  # last actor name
    role: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)  # CONSULTANT/CONTRACTOR

    # Ownership + FK to users.id
    created_by_id: Mapped[Optional[int]] = mapped_column(
        Integer,
        ForeignKey("dbo.users.id"),
        nullable=True,
        index=True,
    )
    created_by = relationship("User", foreign_keys=[created_by_id])

    # timestamps
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)

    def __repr__(self) -> str:
        return f"<LaddersChecklist id={self.id} site={self.site!r} inspection_date={self.inspection_date}>"
