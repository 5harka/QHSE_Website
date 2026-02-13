# app/models/consultant_hsse_evaluation.py
from datetime import datetime, date
from typing import Optional

from sqlalchemy import Integer, String, Date, DateTime, Text, Boolean
from sqlalchemy.orm import Mapped, mapped_column
from app.db.session import Base


class ConsultantHSSEEvaluation(Base):
    """
    Stores the periodic evaluation of contractor HSSE performance.
    This is the backend version of the Word form you shared.

    One row = one evaluation for one contractor on one project for a given period.
    """
    __tablename__ = "consultant_hsse_evaluation"
    __table_args__ = {"schema": "dbo"}  # SQL Server schema

    # PK
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)

    # --- Header / general info ---
    project_name: Mapped[Optional[str]] = mapped_column(String(255))
    contractor_name: Mapped[Optional[str]] = mapped_column(String(255))
    contract_no: Mapped[Optional[str]] = mapped_column(String(100))
    site_name: Mapped[Optional[str]] = mapped_column(String(255))
    cluster: Mapped[Optional[str]] = mapped_column(String(100))

    # 👇 replaced two dates with one free-text period
    evaluation_period: Mapped[Optional[str]] = mapped_column(String(100))

    # who did the evaluation
    evaluator_name: Mapped[Optional[str]] = mapped_column(String(150))
    evaluator_position: Mapped[Optional[str]] = mapped_column(String(150))

    # some forms ask for # of contractor employees on site
    total_employees: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)

    # --- The 10 questions (0, 5, or 10) ---
    # we store the selected score directly
    q1_score: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    q2_score: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    q3_score: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    q4_score: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    q5_score: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    q6_score: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    q7_score: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    q8_score: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    q9_score: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    q10_score: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)

    # optional precomputed total (0..100) – you can fill it in app side
    total_score: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)

    # “Did the contractor achieve satisfactory performance?” (Yes/No in Word)
    satisfactory: Mapped[Optional[bool]] = mapped_column(Boolean, nullable=True)

    # free text: “any specific issues or concerns”
    remarks: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    # Signature
    signature_data: Mapped[str | None] = mapped_column(Text, nullable=True)

    # audit
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[Optional[datetime]] = mapped_column(DateTime, default=None)

    status: Mapped[str | None] = mapped_column(String(50), default="Under Review")
    action_by: Mapped[str | None] = mapped_column(String(255))  # or action_by_user_id:int
    consultant_received_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    contractor_received_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    def __repr__(self) -> str:
        return (
            f"<ConsultantHSSEEvaluation id={self.id} "
            f"project={self.project_name!r} contractor={self.contractor_name!r} "
            f"period={self.evaluation_from}..{self.evaluation_to}>"
        )
