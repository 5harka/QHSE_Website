from __future__ import annotations

from datetime import datetime, date
from typing import Optional

from sqlalchemy import Boolean, Date, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship, synonym

from app.db.session import Base


class StandbyGeneratorChecklist(Base):
    """
    Standby Generator HSE checklist (FAE-standard workflow).

    NOTE:
    - SQL Server table must already exist (dbo schema).
    - Do NOT create tables here; only model mapping + columns.
    """

    __tablename__ = "standby_generator_checklist"
    __table_args__ = {"schema": "dbo"}

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)

    # ----------------------------
    # General info
    # ----------------------------
    sector: Mapped[Optional[str]] = mapped_column(String(255))
    wds_cbu: Mapped[Optional[str]] = mapped_column(String(255))
    site: Mapped[Optional[str]] = mapped_column(String(255))
    supervision: Mapped[Optional[str]] = mapped_column(String(255))
    address: Mapped[Optional[str]] = mapped_column(String(500))
    crew_total: Mapped[Optional[str]] = mapped_column(String(50))
    inspection_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)

    # ----------------------------
    # Requirements sg1..sg15 (YES/NO/NA)
    # ----------------------------
    sg1: Mapped[Optional[str]] = mapped_column(String(10))
    sg2: Mapped[Optional[str]] = mapped_column(String(10))
    sg3: Mapped[Optional[str]] = mapped_column(String(10))
    sg4: Mapped[Optional[str]] = mapped_column(String(10))
    sg5: Mapped[Optional[str]] = mapped_column(String(10))
    sg6: Mapped[Optional[str]] = mapped_column(String(10))
    sg7: Mapped[Optional[str]] = mapped_column(String(10))
    sg8: Mapped[Optional[str]] = mapped_column(String(10))
    sg9: Mapped[Optional[str]] = mapped_column(String(10))
    sg10: Mapped[Optional[str]] = mapped_column(String(10))
    sg11: Mapped[Optional[str]] = mapped_column(String(10))
    sg12: Mapped[Optional[str]] = mapped_column(String(10))
    sg13: Mapped[Optional[str]] = mapped_column(String(10))
    sg14: Mapped[Optional[str]] = mapped_column(String(10))
    sg15: Mapped[Optional[str]] = mapped_column(String(10))

    # ----------------------------
    # Inspector sign-off
    # ----------------------------
    inspector_name: Mapped[Optional[str]] = mapped_column(String(255))
    inspector_title: Mapped[Optional[str]] = mapped_column(String(255))
    inspector_signature_data: Mapped[Optional[str]] = mapped_column(Text)
    inspector_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)

    # ----------------------------
    # Site responsible sign-off
    # ----------------------------
    site_resp_name: Mapped[Optional[str]] = mapped_column(String(255))
    site_resp_title: Mapped[Optional[str]] = mapped_column(String(255))
    site_resp_signature_data: Mapped[Optional[str]] = mapped_column(Text)
    site_resp_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)



    # ----------------------------
    # ✅ BSC Days Passed (open/close aware)
    # ----------------------------
    elapsed_days: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    opened_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)

    # ----------------------------
    # ✅ BSC Photos (paths + comments)
    # ----------------------------
    before_photo_comment: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    after_photo_comment: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    before_photo_path: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    after_photo_path: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)


    # ----------------------------
    # Consultant / HSSE Approval (FAE standard)
    # ----------------------------
    approval_status: Mapped[Optional[str]] = mapped_column(String(50))
    approval_comments: Mapped[Optional[str]] = mapped_column(Text)
    approval_name: Mapped[Optional[str]] = mapped_column(String(255))
    approval_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    approval_signature_data: Mapped[Optional[str]] = mapped_column(Text)

    # ----------------------------
    # Visibility + workflow (FAE standard)
    # ----------------------------
    access: Mapped[Optional[str]] = mapped_column(String(10), default="PUBLIC")  # PUBLIC / PRIVATE
    status: Mapped[Optional[str]] = mapped_column(String(50), default="UNDER_REVIEW")
    record_status: Mapped[Optional[str]] = mapped_column(String(10), default="OPEN")  # OPEN / CLOSED
    is_closed: Mapped[bool] = mapped_column(Boolean, default=False)
    closed_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)

    # Role split (CONSULTANT / CONTRACTOR)
    role: Mapped[Optional[str]] = mapped_column(String(20), default="CONSULTANT")

    # Last actor name
    action_by: Mapped[Optional[str]] = mapped_column(String(255))

    # Ownership (FK -> dbo.users.id)
    created_by_id: Mapped[Optional[int]] = mapped_column(Integer, ForeignKey("dbo.users.id"), nullable=True)

    # Backwards compatibility: older routes used `user_id`
    user_id = synonym("created_by_id")

    # Audit timestamps
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[Optional[datetime]] = mapped_column(DateTime, default=None)

    # Relationship to User
    created_by = relationship("User", foreign_keys=[created_by_id])

    def __repr__(self) -> str:
        return f"<StandbyGeneratorChecklist id={self.id} site={self.site!r} date={self.inspection_date}>"
