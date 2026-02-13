from datetime import datetime, date
from typing import Optional
from sqlalchemy import Integer, String, Date, DateTime, Text, ForeignKey, Boolean
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.db.session import Base

class VehicleSafetyChecklist(Base):
    """One inspection row for the Vehicle Safety Checklist."""
    __tablename__ = "vehicle_safety_checklist"
    __table_args__ = {"schema": "dbo"}

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)

    # Header / general info
    sector: Mapped[Optional[str]] = mapped_column(String(255))
    wds_cbu: Mapped[Optional[str]] = mapped_column(String(255))
    site: Mapped[Optional[str]] = mapped_column(String(255))
    supervision: Mapped[Optional[str]] = mapped_column(String(255))
    operator: Mapped[Optional[str]] = mapped_column(String(255))
    address: Mapped[Optional[str]] = mapped_column(String(500))
    vehicle_serial_number: Mapped[Optional[str]] = mapped_column(String(255))
    vehicle_type: Mapped[Optional[str]] = mapped_column(String(255))
    inspection_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)

    # Section: vs1..vs46  (values: 'YES' | 'NO' | 'NA')
    vs1:  Mapped[Optional[str]] = mapped_column(String(10))
    vs2:  Mapped[Optional[str]] = mapped_column(String(10))
    vs3:  Mapped[Optional[str]] = mapped_column(String(10))
    vs4:  Mapped[Optional[str]] = mapped_column(String(10))
    vs5:  Mapped[Optional[str]] = mapped_column(String(10))
    vs6:  Mapped[Optional[str]] = mapped_column(String(10))
    vs7:  Mapped[Optional[str]] = mapped_column(String(10))
    vs8:  Mapped[Optional[str]] = mapped_column(String(10))
    vs9:  Mapped[Optional[str]] = mapped_column(String(10))
    vs10: Mapped[Optional[str]] = mapped_column(String(10))
    vs11: Mapped[Optional[str]] = mapped_column(String(10))
    vs12: Mapped[Optional[str]] = mapped_column(String(10))
    vs13: Mapped[Optional[str]] = mapped_column(String(10))
    vs14: Mapped[Optional[str]] = mapped_column(String(10))
    vs15: Mapped[Optional[str]] = mapped_column(String(10))
    vs16: Mapped[Optional[str]] = mapped_column(String(10))
    vs17: Mapped[Optional[str]] = mapped_column(String(10))
    vs18: Mapped[Optional[str]] = mapped_column(String(10))
    vs19: Mapped[Optional[str]] = mapped_column(String(10))
    vs20: Mapped[Optional[str]] = mapped_column(String(10))
    vs21: Mapped[Optional[str]] = mapped_column(String(10))
    vs22: Mapped[Optional[str]] = mapped_column(String(10))
    vs23: Mapped[Optional[str]] = mapped_column(String(10))
    vs24: Mapped[Optional[str]] = mapped_column(String(10))
    vs25: Mapped[Optional[str]] = mapped_column(String(10))
    vs26: Mapped[Optional[str]] = mapped_column(String(10))
    vs27: Mapped[Optional[str]] = mapped_column(String(10))
    vs28: Mapped[Optional[str]] = mapped_column(String(10))
    vs29: Mapped[Optional[str]] = mapped_column(String(10))
    vs30: Mapped[Optional[str]] = mapped_column(String(10))
    vs31: Mapped[Optional[str]] = mapped_column(String(10))
    vs32: Mapped[Optional[str]] = mapped_column(String(10))
    vs33: Mapped[Optional[str]] = mapped_column(String(10))
    vs34: Mapped[Optional[str]] = mapped_column(String(10))
    vs35: Mapped[Optional[str]] = mapped_column(String(10))
    vs36: Mapped[Optional[str]] = mapped_column(String(10))
    vs37: Mapped[Optional[str]] = mapped_column(String(10))
    vs38: Mapped[Optional[str]] = mapped_column(String(10))
    vs39: Mapped[Optional[str]] = mapped_column(String(10))
    vs40: Mapped[Optional[str]] = mapped_column(String(10))
    vs41: Mapped[Optional[str]] = mapped_column(String(10))
    vs42: Mapped[Optional[str]] = mapped_column(String(10))
    vs43: Mapped[Optional[str]] = mapped_column(String(10))
    vs44: Mapped[Optional[str]] = mapped_column(String(10))
    vs45: Mapped[Optional[str]] = mapped_column(String(10))
    vs46: Mapped[Optional[str]] = mapped_column(String(10))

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

    # Counting Days
    elapsed_days: Mapped[Optional[int]] = mapped_column(Integer, default=0)
    opened_at: Mapped[Optional[datetime]] = mapped_column(DateTime, default=None)

    # Photos
    before_photo_path: Mapped[Optional[str]] = mapped_column(String(500))
    after_photo_path: Mapped[Optional[str]] = mapped_column(String(500))
    before_photo_comment: Mapped[Optional[str]] = mapped_column(Text)
    after_photo_comment: Mapped[Optional[str]] = mapped_column(Text)


    # consultant part
    approval_status: Mapped[Optional[str]] = mapped_column(String(50))
    approval_comments: Mapped[Optional[str]] = mapped_column(Text)
    approval_name: Mapped[Optional[str]] = mapped_column(String(255))
    approval_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    approval_signature_data: Mapped[Optional[str]] = mapped_column(Text)

    access: Mapped[Optional[str]] = mapped_column(String(20))  # PUBLIC / PRIVATE
    status: Mapped[Optional[str]] = mapped_column(String(50))  # mirror approval_status

    record_status: Mapped[Optional[str]] = mapped_column(String(20))  # OPEN / CLOSED
    is_closed: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    closed_at: Mapped[Optional[datetime]] = mapped_column(DateTime, default=None)

    action_by: Mapped[Optional[str]] = mapped_column(String(255))
    role: Mapped[Optional[str]] = mapped_column(String(20))  # CONSULTANT / CONTRACTOR

    created_by_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("dbo.users.id"), nullable=True
    )
    created_by: Mapped[Optional["User"]] = relationship("User", foreign_keys=[created_by_id])

    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[Optional[datetime]] = mapped_column(DateTime, default=None)

    def __repr__(self) -> str:
        return f"<VehicleSafetyChecklist id={self.id} site={self.site!r} date={self.inspection_date}>"
