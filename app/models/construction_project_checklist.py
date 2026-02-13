# app/models/construction_project_checklist.py
from datetime import datetime, date
from typing import Optional

from sqlalchemy import Integer, String, Date, DateTime, Text, Boolean, ForeignKey
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.session import Base


class ConstructionProjectChecklist(Base):
    __tablename__ = "construction_project_checklist"
    __table_args__ = {"schema": "dbo"}

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)

    # Header / general info (unchanged)
    sector: Mapped[Optional[str]] = mapped_column(String(150))
    wds_cbu: Mapped[Optional[str]] = mapped_column(String(150))
    site: Mapped[Optional[str]] = mapped_column(String(255))
    supervision: Mapped[Optional[str]] = mapped_column(String(255))
    contractor: Mapped[Optional[str]] = mapped_column(String(255))
    address: Mapped[Optional[str]] = mapped_column(String(255))
    crew_total: Mapped[Optional[str]] = mapped_column(String(50))
    checklist_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)

    # ---------------- Y/N/NA fields ----------------
    # General Requirements
    gr1: Mapped[Optional[str]] = mapped_column(String(3), nullable=True)
    gr2: Mapped[Optional[str]] = mapped_column(String(3), nullable=True)
    gr3: Mapped[Optional[str]] = mapped_column(String(3), nullable=True)
    gr4: Mapped[Optional[str]] = mapped_column(String(3), nullable=True)

    # Housekeeping
    hk1: Mapped[Optional[str]] = mapped_column(String(3), nullable=True)
    hk2: Mapped[Optional[str]] = mapped_column(String(3), nullable=True)
    hk3: Mapped[Optional[str]] = mapped_column(String(3), nullable=True)
    hk4: Mapped[Optional[str]] = mapped_column(String(3), nullable=True)
    hk5: Mapped[Optional[str]] = mapped_column(String(3), nullable=True)
    hk6: Mapped[Optional[str]] = mapped_column(String(3), nullable=True)
    hk7: Mapped[Optional[str]] = mapped_column(String(3), nullable=True)
    hk8: Mapped[Optional[str]] = mapped_column(String(3), nullable=True)

    # Safety Requirements
    sr1: Mapped[Optional[str]] = mapped_column(String(3), nullable=True)
    sr2: Mapped[Optional[str]] = mapped_column(String(3), nullable=True)
    sr3: Mapped[Optional[str]] = mapped_column(String(3), nullable=True)

    # Fire Protection
    fp1: Mapped[Optional[str]] = mapped_column(String(3), nullable=True)
    fp2: Mapped[Optional[str]] = mapped_column(String(3), nullable=True)
    fp3: Mapped[Optional[str]] = mapped_column(String(3), nullable=True)
    fp4: Mapped[Optional[str]] = mapped_column(String(3), nullable=True)

    # Flammable Substances
    fs1: Mapped[Optional[str]] = mapped_column(String(3), nullable=True)
    fs2: Mapped[Optional[str]] = mapped_column(String(3), nullable=True)
    fs3: Mapped[Optional[str]] = mapped_column(String(3), nullable=True)
    fs4: Mapped[Optional[str]] = mapped_column(String(3), nullable=True)

    # Electrical Safety
    es1: Mapped[Optional[str]] = mapped_column(String(3), nullable=True)
    es2: Mapped[Optional[str]] = mapped_column(String(3), nullable=True)
    es3: Mapped[Optional[str]] = mapped_column(String(3), nullable=True)
    es4: Mapped[Optional[str]] = mapped_column(String(3), nullable=True)
    es5: Mapped[Optional[str]] = mapped_column(String(3), nullable=True)
    es6: Mapped[Optional[str]] = mapped_column(String(3), nullable=True)
    es7: Mapped[Optional[str]] = mapped_column(String(3), nullable=True)
    es8: Mapped[Optional[str]] = mapped_column(String(3), nullable=True)

    # PPE
    ppe1: Mapped[Optional[str]] = mapped_column(String(3), nullable=True)
    ppe2: Mapped[Optional[str]] = mapped_column(String(3), nullable=True)
    ppe3: Mapped[Optional[str]] = mapped_column(String(3), nullable=True)
    ppe4: Mapped[Optional[str]] = mapped_column(String(3), nullable=True)
    ppe5: Mapped[Optional[str]] = mapped_column(String(3), nullable=True)
    ppe6: Mapped[Optional[str]] = mapped_column(String(3), nullable=True)
    ppe7: Mapped[Optional[str]] = mapped_column(String(3), nullable=True)
    ppe8: Mapped[Optional[str]] = mapped_column(String(3), nullable=True)
    ppe9: Mapped[Optional[str]] = mapped_column(String(3), nullable=True)
    ppe10: Mapped[Optional[str]] = mapped_column(String(3), nullable=True)

    # Hand Tools
    ht1: Mapped[Optional[str]] = mapped_column(String(3), nullable=True)
    ht2: Mapped[Optional[str]] = mapped_column(String(3), nullable=True)
    ht3: Mapped[Optional[str]] = mapped_column(String(3), nullable=True)

    # Ladders
    ld1: Mapped[Optional[str]] = mapped_column(String(3), nullable=True)
    ld2: Mapped[Optional[str]] = mapped_column(String(3), nullable=True)
    ld3: Mapped[Optional[str]] = mapped_column(String(3), nullable=True)
    ld4: Mapped[Optional[str]] = mapped_column(String(3), nullable=True)
    ld5: Mapped[Optional[str]] = mapped_column(String(3), nullable=True)

    # Scaffolds
    sc1: Mapped[Optional[str]] = mapped_column(String(3), nullable=True)
    sc2: Mapped[Optional[str]] = mapped_column(String(3), nullable=True)
    sc3: Mapped[Optional[str]] = mapped_column(String(3), nullable=True)
    sc4: Mapped[Optional[str]] = mapped_column(String(3), nullable=True)
    sc5: Mapped[Optional[str]] = mapped_column(String(3), nullable=True)
    sc6: Mapped[Optional[str]] = mapped_column(String(3), nullable=True)
    sc7: Mapped[Optional[str]] = mapped_column(String(3), nullable=True)
    sc8: Mapped[Optional[str]] = mapped_column(String(3), nullable=True)
    sc9: Mapped[Optional[str]] = mapped_column(String(3), nullable=True)

    # Heavy Vehicles
    hv1: Mapped[Optional[str]] = mapped_column(String(3), nullable=True)
    hv2: Mapped[Optional[str]] = mapped_column(String(3), nullable=True)
    hv3: Mapped[Optional[str]] = mapped_column(String(3), nullable=True)
    hv4: Mapped[Optional[str]] = mapped_column(String(3), nullable=True)
    hv5: Mapped[Optional[str]] = mapped_column(String(3), nullable=True)

    # Hoists & Cranes
    hc1: Mapped[Optional[str]] = mapped_column(String(3), nullable=True)
    hc2: Mapped[Optional[str]] = mapped_column(String(3), nullable=True)
    hc3: Mapped[Optional[str]] = mapped_column(String(3), nullable=True)
    hc4: Mapped[Optional[str]] = mapped_column(String(3), nullable=True)
    hc5: Mapped[Optional[str]] = mapped_column(String(3), nullable=True)
    hc6: Mapped[Optional[str]] = mapped_column(String(3), nullable=True)

    # Welding & Cutting
    wc1: Mapped[Optional[str]] = mapped_column(String(3), nullable=True)
    wc2: Mapped[Optional[str]] = mapped_column(String(3), nullable=True)
    wc3: Mapped[Optional[str]] = mapped_column(String(3), nullable=True)
    wc4: Mapped[Optional[str]] = mapped_column(String(3), nullable=True)
    wc5: Mapped[Optional[str]] = mapped_column(String(3), nullable=True)
    wc6: Mapped[Optional[str]] = mapped_column(String(3), nullable=True)
    wc7: Mapped[Optional[str]] = mapped_column(String(3), nullable=True)
    wc8: Mapped[Optional[str]] = mapped_column(String(3), nullable=True)

    # Sign-off (unchanged)
    inspector_name: Mapped[Optional[str]] = mapped_column(String(150))
    inspector_title: Mapped[Optional[str]] = mapped_column(String(150))
    inspector_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)

    site_resp_name: Mapped[Optional[str]] = mapped_column(String(150))
    site_resp_title: Mapped[Optional[str]] = mapped_column(String(150))
    site_resp_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)

    # ✅ BSC photo fields
    before_photo_path: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    after_photo_path: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    before_photo_comment: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    after_photo_comment: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    # ✅ BSC open/close day tracking
    elapsed_days: Mapped[Optional[int]] = mapped_column(Integer, nullable=True, default=0)
    opened_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)

    # ✅ Standard workflow fields (CMSC-like)
    approval_status: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)  # APPROVED/REJECTED/...
    approval_comments: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    approval_name: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    approval_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    approval_signature_data: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    access: Mapped[Optional[str]] = mapped_column(String(20), default="PUBLIC")        # PUBLIC/PRIVATE
    record_status: Mapped[Optional[str]] = mapped_column(String(20), default="OPEN")  # OPEN/CLOSED
    role: Mapped[Optional[str]] = mapped_column(String(20), default="CONSULTANT")     # CONSULTANT/CONTRACTOR

    is_closed: Mapped[bool] = mapped_column(Boolean, default=False)
    closed_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)

    # Meta
    status: Mapped[Optional[str]] = mapped_column(String(50), default="UNDER_REVIEW")  # legacy display
    action_by: Mapped[Optional[str]] = mapped_column(String(255))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[Optional[datetime]] = mapped_column(DateTime, default=None)

    # ✅ Ownership (your standard)
    created_by_id: Mapped[Optional[int]] = mapped_column(ForeignKey("dbo.users.id"), nullable=True)
    created_by: Mapped["User"] = relationship("User", back_populates="cpc_reports")

    user = relationship(
        "User",
        back_populates="cpc_reports",
        foreign_keys=[created_by_id],
    )

    def __repr__(self) -> str:
        return f"<ConstructionProjectChecklist id={self.id} site={self.site!r} date={self.checklist_date!r}>"
