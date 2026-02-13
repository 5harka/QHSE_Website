from __future__ import annotations

from datetime import datetime, date

from sqlalchemy import Date, DateTime, ForeignKey, Integer, String, Boolean, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.session import Base


class ExcavationTrenchesChecklist(Base):
    __tablename__ = "excavation_trenches_checklist"
    __table_args__ = {"schema": "dbo"}  # keep consistent with dbo.users

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)

    # ✅ ownership (CMSC-style)
    created_by_id: Mapped[int | None] = mapped_column(
        Integer,
        ForeignKey("dbo.users.id"),
        nullable=True,
        index=True,
    )

    created_by: Mapped["User"] = relationship(
        "User",
        back_populates="excavation_trenches_checklists",
        lazy="selectin",
    )

    # ----------------------------
    # General info
    # ----------------------------
    sector: Mapped[str | None] = mapped_column(String(255), nullable=True)
    wds_cbu: Mapped[str | None] = mapped_column(String(255), nullable=True)
    project_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    supervision: Mapped[str | None] = mapped_column(String(255), nullable=True)
    contractor: Mapped[str | None] = mapped_column(String(255), nullable=True)
    contract_no: Mapped[str | None] = mapped_column(String(255), nullable=True)
    city: Mapped[str | None] = mapped_column(String(255), nullable=True)
    district: Mapped[str | None] = mapped_column(String(255), nullable=True)
    street: Mapped[str | None] = mapped_column(String(255), nullable=True)
    line_no: Mapped[str | None] = mapped_column(String(255), nullable=True)
    trench_no: Mapped[str | None] = mapped_column(String(255), nullable=True)
    trench_length: Mapped[str | None] = mapped_column(String(255), nullable=True)
    trench_width: Mapped[str | None] = mapped_column(String(255), nullable=True)

    # ----------------------------
    # Questions q1..q53
    # ----------------------------
    q1: Mapped[str | None] = mapped_column(String(10), nullable=True)
    q2: Mapped[str | None] = mapped_column(String(10), nullable=True)
    q3: Mapped[str | None] = mapped_column(String(10), nullable=True)
    q4: Mapped[str | None] = mapped_column(String(10), nullable=True)
    q5: Mapped[str | None] = mapped_column(String(10), nullable=True)
    q6: Mapped[str | None] = mapped_column(String(10), nullable=True)
    q7: Mapped[str | None] = mapped_column(String(10), nullable=True)
    q8: Mapped[str | None] = mapped_column(String(10), nullable=True)
    q9: Mapped[str | None] = mapped_column(String(10), nullable=True)
    q10: Mapped[str | None] = mapped_column(String(10), nullable=True)
    q11: Mapped[str | None] = mapped_column(String(10), nullable=True)
    q12: Mapped[str | None] = mapped_column(String(10), nullable=True)
    q13: Mapped[str | None] = mapped_column(String(10), nullable=True)
    q14: Mapped[str | None] = mapped_column(String(10), nullable=True)
    q15: Mapped[str | None] = mapped_column(String(10), nullable=True)
    q16: Mapped[str | None] = mapped_column(String(10), nullable=True)
    q17: Mapped[str | None] = mapped_column(String(10), nullable=True)
    q18: Mapped[str | None] = mapped_column(String(10), nullable=True)
    q19: Mapped[str | None] = mapped_column(String(10), nullable=True)
    q20: Mapped[str | None] = mapped_column(String(10), nullable=True)
    q21: Mapped[str | None] = mapped_column(String(10), nullable=True)
    q22: Mapped[str | None] = mapped_column(String(10), nullable=True)
    q23: Mapped[str | None] = mapped_column(String(10), nullable=True)
    q24: Mapped[str | None] = mapped_column(String(10), nullable=True)
    q25: Mapped[str | None] = mapped_column(String(10), nullable=True)
    q26: Mapped[str | None] = mapped_column(String(10), nullable=True)
    q27: Mapped[str | None] = mapped_column(String(10), nullable=True)
    q28: Mapped[str | None] = mapped_column(String(10), nullable=True)
    q29: Mapped[str | None] = mapped_column(String(10), nullable=True)
    q30: Mapped[str | None] = mapped_column(String(10), nullable=True)
    q31: Mapped[str | None] = mapped_column(String(10), nullable=True)
    q32: Mapped[str | None] = mapped_column(String(10), nullable=True)
    q33: Mapped[str | None] = mapped_column(String(10), nullable=True)
    q34: Mapped[str | None] = mapped_column(String(10), nullable=True)
    q35: Mapped[str | None] = mapped_column(String(10), nullable=True)
    q36: Mapped[str | None] = mapped_column(String(10), nullable=True)
    q37: Mapped[str | None] = mapped_column(String(10), nullable=True)
    q38: Mapped[str | None] = mapped_column(String(10), nullable=True)
    q39: Mapped[str | None] = mapped_column(String(10), nullable=True)
    q40: Mapped[str | None] = mapped_column(String(10), nullable=True)
    q41: Mapped[str | None] = mapped_column(String(10), nullable=True)
    q42: Mapped[str | None] = mapped_column(String(10), nullable=True)
    q43: Mapped[str | None] = mapped_column(String(10), nullable=True)
    q44: Mapped[str | None] = mapped_column(String(10), nullable=True)
    q45: Mapped[str | None] = mapped_column(String(10), nullable=True)
    q46: Mapped[str | None] = mapped_column(String(10), nullable=True)
    q47: Mapped[str | None] = mapped_column(String(10), nullable=True)
    q48: Mapped[str | None] = mapped_column(String(10), nullable=True)
    q49: Mapped[str | None] = mapped_column(String(10), nullable=True)
    q50: Mapped[str | None] = mapped_column(String(10), nullable=True)
    q51: Mapped[str | None] = mapped_column(String(10), nullable=True)
    q52: Mapped[str | None] = mapped_column(String(10), nullable=True)
    q53: Mapped[str | None] = mapped_column(String(10), nullable=True)

    remarks: Mapped[str | None] = mapped_column(String(2000), nullable=True)

    # ----------------------------
    # Sign-off
    # ----------------------------
    inspector_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    inspector_title: Mapped[str | None] = mapped_column(String(255), nullable=True)
    inspector_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    inspector_time: Mapped[str | None] = mapped_column(String(50), nullable=True)
    inspector_day: Mapped[str | None] = mapped_column(String(50), nullable=True)

    contractor_pm_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    contractor_pm_title: Mapped[str | None] = mapped_column(String(255), nullable=True)
    contractor_pm_date: Mapped[date | None] = mapped_column(Date, nullable=True)

    consultant_pm_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    consultant_pm_title: Mapped[str | None] = mapped_column(String(255), nullable=True)
    consultant_pm_date: Mapped[date | None] = mapped_column(Date, nullable=True)

    nwc_pm_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    nwc_pm_title: Mapped[str | None] = mapped_column(String(255), nullable=True)
    nwc_pm_date: Mapped[date | None] = mapped_column(Date, nullable=True)

    # ----------------------------
    # ✅ STANDARD WORKFLOW FIELDS (CMSC pattern)
    # ----------------------------
    approval_status: Mapped[str | None] = mapped_column(String(50), nullable=True)
    approval_comments: Mapped[str | None] = mapped_column(Text, nullable=True)
    approval_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    approval_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    approval_signature_data: Mapped[str | None] = mapped_column(Text, nullable=True)

    access: Mapped[str] = mapped_column(String(20), nullable=False, default="PUBLIC")  # PUBLIC/PRIVATE
    record_status: Mapped[str] = mapped_column(String(20), nullable=False, default="OPEN")  # OPEN/CLOSED
    role: Mapped[str] = mapped_column(String(20), nullable=False, default="CONSULTANT")  # CONSULTANT/CONTRACTOR

    is_closed: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    closed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    # derived/legacy status (keep in sync with approval_status)
    status: Mapped[str | None] = mapped_column(String(50), nullable=True, default="Under Review")

    action_by: Mapped[str | None] = mapped_column(String(255), nullable=True)

    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    def __repr__(self) -> str:
        return f"<ExcavationTrenchesChecklist id={self.id} project={self.project_name!r}>"
