from __future__ import annotations
from datetime import datetime, date
from typing import Optional

from sqlalchemy import Integer, String, Date, DateTime, Text, Boolean
from sqlalchemy.orm import Mapped, mapped_column

from app.db.session import Base


class ConsultantHSEObservation(Base):
    """
    HSE Observation Record (PMF-017-HSE-012_02)
    """
    __tablename__ = "consultant_hse_observation"
    __table_args__ = {"schema": "dbo"}

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)

    # Header / general
    obs_ref: Mapped[Optional[str]] = mapped_column(String(50))
    date_raised: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    cluster: Mapped[Optional[str]] = mapped_column(String(100))
    directorate_cbu: Mapped[Optional[str]] = mapped_column(String(150))
    project_name: Mapped[Optional[str]] = mapped_column(String(255))
    project_no: Mapped[Optional[str]] = mapped_column(String(100))
    supervising_consultant: Mapped[Optional[str]] = mapped_column(String(255))
    contractor: Mapped[Optional[str]] = mapped_column(String(255))
    location_visited: Mapped[Optional[str]] = mapped_column(String(255))
    observer: Mapped[Optional[str]] = mapped_column(String(150))

    # 1) Observation
    observation_text: Mapped[Optional[str]] = mapped_column(Text)
    observation_sign_name: Mapped[Optional[str]] = mapped_column(String(150))
    observation_signature_data: Mapped[Optional[str]] = mapped_column(Text)  # base64 PNG
    observation_sign_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)

    # 2) Root cause (by contractor)
    root_cause: Mapped[Optional[str]] = mapped_column(Text)

    # 3) Corrective action (by contractor)
    corrective_action: Mapped[Optional[str]] = mapped_column(Text)

    # 4) Preventive action (if applicable)
    preventive_action: Mapped[Optional[str]] = mapped_column(Text)
    proposed_action_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    contractor_sign_name: Mapped[Optional[str]] = mapped_column(String(150))
    contractor_signature_data: Mapped[Optional[str]] = mapped_column(Text)
    contractor_sign_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)

    # Consultant approval (first approval)
    approval_status: Mapped[Optional[str]] = mapped_column(String(40))  # APPROVED | APPROVED_WITH_COMMENTS | REJECTED
    approval_comments: Mapped[Optional[str]] = mapped_column(Text)
    approval_name: Mapped[Optional[str]] = mapped_column(String(150))
    approval_signature_data: Mapped[Optional[str]] = mapped_column(Text)
    approval_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)

    # 5) Follow-up & close-out
    followup_evidence: Mapped[Optional[str]] = mapped_column(Text)
    followup_status: Mapped[Optional[str]] = mapped_column(String(40))  # APPROVED | APPROVED_WITH_COMMENTS | REJECTED
    followup_comments: Mapped[Optional[str]] = mapped_column(Text)
    followup_name: Mapped[Optional[str]] = mapped_column(String(150))
    followup_signature_data: Mapped[Optional[str]] = mapped_column(Text)
    followup_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)

    # Audit / workflow
    status: Mapped[str] = mapped_column(String(30), default="UNDER_REVIEW")  # UNDER_REVIEW | IN_PROGRESS | CLOSED (legacy text)
    action_by: Mapped[Optional[str]] = mapped_column(String(255))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[Optional[datetime]] = mapped_column(DateTime, default=None, onupdate=datetime.utcnow)

    # Explicit open/closed flag + freeze moment
    is_closed: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    closed_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)

    # NEW: visibility and provenance
    access: Mapped[str] = mapped_column(String(16), default="PUBLIC")  # 'PUBLIC' | 'PRIVATE'
    created_by_user_id: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    created_by_role: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)

    @property
    def days_passed(self) -> Optional[int]:
        if not self.created_at:
            return None
        ref = self.closed_at or datetime.utcnow()
        return (ref - self.created_at).days
