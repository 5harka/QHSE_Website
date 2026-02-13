from datetime import datetime, date
from typing import Optional
from sqlalchemy import Integer, String, Date, DateTime, Text, ForeignKey
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.db.session import Base

class MobileCranesChecklist(Base):
    """One inspection row for the Mobile Cranes Checklist."""
    __tablename__ = "mobile_cranes_checklist"
    __table_args__ = {"schema": "dbo"}

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)

    # Header / general info
    sector: Mapped[Optional[str]] = mapped_column(String(255))
    wds_cbu: Mapped[Optional[str]] = mapped_column(String(255))
    site: Mapped[Optional[str]] = mapped_column(String(255))
    supervision: Mapped[Optional[str]] = mapped_column(String(255))
    operator: Mapped[Optional[str]] = mapped_column(String(255))
    address: Mapped[Optional[str]] = mapped_column(String(500))
    crew_total: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    inspection_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)

    # Section A: mc1..mc17  (values: 'YES' | 'NO' | 'NA')
    mc1: Mapped[Optional[str]] = mapped_column(String(10))
    mc2: Mapped[Optional[str]] = mapped_column(String(10))
    mc3: Mapped[Optional[str]] = mapped_column(String(10))
    mc4: Mapped[Optional[str]] = mapped_column(String(10))
    mc5: Mapped[Optional[str]] = mapped_column(String(10))
    mc6: Mapped[Optional[str]] = mapped_column(String(10))
    mc7: Mapped[Optional[str]] = mapped_column(String(10))
    mc8: Mapped[Optional[str]] = mapped_column(String(10))
    mc9: Mapped[Optional[str]] = mapped_column(String(10))
    mc10: Mapped[Optional[str]] = mapped_column(String(10))
    mc11: Mapped[Optional[str]] = mapped_column(String(10))
    mc12: Mapped[Optional[str]] = mapped_column(String(10))
    mc13: Mapped[Optional[str]] = mapped_column(String(10))
    mc14: Mapped[Optional[str]] = mapped_column(String(10))
    mc15: Mapped[Optional[str]] = mapped_column(String(10))
    mc16: Mapped[Optional[str]] = mapped_column(String(10))
    mc17: Mapped[Optional[str]] = mapped_column(String(10))

    # Section B: pb1..pb9  (values: 'YES' | 'NO' | 'NA')
    pb1: Mapped[Optional[str]] = mapped_column(String(10))
    pb2: Mapped[Optional[str]] = mapped_column(String(10))
    pb3: Mapped[Optional[str]] = mapped_column(String(10))
    pb4: Mapped[Optional[str]] = mapped_column(String(10))
    pb5: Mapped[Optional[str]] = mapped_column(String(10))
    pb6: Mapped[Optional[str]] = mapped_column(String(10))
    pb7: Mapped[Optional[str]] = mapped_column(String(10))
    pb8: Mapped[Optional[str]] = mapped_column(String(10))
    pb9: Mapped[Optional[str]] = mapped_column(String(10))

    # Inspector sign-off
    inspector_name: Mapped[Optional[str]] = mapped_column(String(255))
    inspector_title: Mapped[Optional[str]] = mapped_column(String(255))
    inspector_signature_data: Mapped[Optional[str]] = mapped_column(Text)
    inspector_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)

    # Site responsible sign-off
    site_resp_name: Mapped[Optional[str]] = mapped_column(String(255))
    site_resp_title: Mapped[Optional[str]] = mapped_column(String(255))
    site_resp_signature_data: Mapped[Optional[str]] = mapped_column(Text)
    site_resp_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)

    # Audit
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[Optional[datetime]] = mapped_column(DateTime, default=None)

    # ---Photo fields ---
    before_photo_path: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    after_photo_path: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    before_photo_comment: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    after_photo_comment: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    # --- Days Passed fields ---
    elapsed_days: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    opened_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)



    # --- FAE Standard Workflow ---
    approval_status: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    approval_comments: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    approval_name: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    approval_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    approval_signature_data: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    access: Mapped[Optional[str]] = mapped_column(String(10), nullable=True)  # PUBLIC/PRIVATE
    status: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)  # derived from approval_status
    record_status: Mapped[Optional[str]] = mapped_column(String(10), nullable=True)  # OPEN/CLOSED
    is_closed: Mapped[Optional[bool]] = mapped_column(nullable=True)
    closed_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)

    action_by: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    role: Mapped[Optional[str]] = mapped_column(String(20), nullable=True)  # CONSULTANT/CONTRACTOR

    created_by_id: Mapped[Optional[int]] = mapped_column(
        Integer,
        ForeignKey("dbo.users.id"),
        nullable=True,
    )

    created_by = relationship("User", back_populates="mobile_cranes_checklists")  # add back_populates on User

    def __repr__(self) -> str:
        return f"<MobileCranesChecklist id={self.id} site={self.site!r} date={self.inspection_date}>"
