from __future__ import annotations

from datetime import datetime, date, time
from typing import Optional

from sqlalchemy import (
    Integer,
    String,
    Date,
    Time,
    DateTime,
    Text,
    Boolean,
    ForeignKey,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.session import Base


class ConsultantAccidentReport(Base):
    """
    Accident Reporting Form (00_BS01_FM_010.01_02)
    """
    __tablename__ = "consultant_accident_report"
    __table_args__ = {"schema": "dbo"}

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)

    # 1) Site & Parties
    report_ref: Mapped[Optional[str]] = mapped_column(String(50))
    project_name: Mapped[Optional[str]] = mapped_column(String(255))
    project_no: Mapped[Optional[str]] = mapped_column(String(100))
    contractor: Mapped[Optional[str]] = mapped_column(String(255))

    # 2) Incident Date, Time & Location
    date_of_incident: Mapped[Optional[date]] = mapped_column(Date, nullable=True)

    # Legacy time field (kept for compatibility, we won't really use it now)
    time_of_incident: Mapped[Optional[time]] = mapped_column(Time, nullable=True)

    # Department (O&M / Projects / Other)
    department: Mapped[Optional[str]] = mapped_column(String(50))  # "OM", "PROJECTS", "OTHER"
    department_other: Mapped[Optional[str]] = mapped_column(String(255))

    # New textual times (better for AM/PM in mail merge)
    start_time: Mapped[Optional[str]] = mapped_column(String(20))   # e.g. "01:00 AM"
    end_time: Mapped[Optional[str]] = mapped_column(String(20))     # e.g. "02:30 PM"

    # New detailed location
    street: Mapped[Optional[str]] = mapped_column(String(255))
    district: Mapped[Optional[str]] = mapped_column(String(255))
    city: Mapped[Optional[str]] = mapped_column(String(255))

    # Optional free-text location (kept from old model, safe to leave unused)
    location: Mapped[Optional[str]] = mapped_column(String(255))

    # 3) Incident Type
    # Stored as a single value, e.g. "BREAKDOWN", "THEFT", "FIRE", "ALARM",
    # "COLLAPSE", "SUFFOCATION", "TRAFFIC", "LEAKAGE", "DEATH", "INJURY", "OTHER"
    incident_type: Mapped[Optional[str]] = mapped_column(String(50))
    incident_type_other: Mapped[Optional[str]] = mapped_column(String(255))

    # 4) Description
    accident_description: Mapped[Optional[str]] = mapped_column(Text)

    # 5) Reason (we'll map the single "reason" textarea here)
    immediate_cause: Mapped[Optional[str]] = mapped_column(Text)

    # Legacy cause-related fields (you can still fill/use them in the export if needed)
    underlying_cause: Mapped[Optional[str]] = mapped_column(Text)
    injury_nature: Mapped[Optional[str]] = mapped_column(Text)
    body_part_affected: Mapped[Optional[str]] = mapped_column(Text)
    property_damage: Mapped[Optional[str]] = mapped_column(Text)

    # 6) Work Impact
    impact: Mapped[Optional[str]] = mapped_column(Text)

    # 7) Human Losses — Person 1
    severity: Mapped[Optional[str]] = mapped_column(String(100))  # "Injury", "Death", etc.
    job_title: Mapped[Optional[str]] = mapped_column(String(255))
    nationality: Mapped[Optional[str]] = mapped_column(String(100))
    id_number: Mapped[Optional[str]] = mapped_column(String(100))
    human_loss_name: Mapped[Optional[str]] = mapped_column(String(255))

    # 7) Human Losses — Person 2
    severity_2: Mapped[Optional[str]] = mapped_column(String(100))
    job_title_2: Mapped[Optional[str]] = mapped_column(String(255))
    nationality_2: Mapped[Optional[str]] = mapped_column(String(100))
    id_number_2: Mapped[Optional[str]] = mapped_column(String(100))
    human_loss_name_2: Mapped[Optional[str]] = mapped_column(String(255))

    # 7) Human Losses — Person 3
    severity_3: Mapped[Optional[str]] = mapped_column(String(100))
    job_title_3: Mapped[Optional[str]] = mapped_column(String(255))
    nationality_3: Mapped[Optional[str]] = mapped_column(String(100))
    id_number_3: Mapped[Optional[str]] = mapped_column(String(100))
    human_loss_name_3: Mapped[Optional[str]] = mapped_column(String(255))

    # Human losses section extra fields
    financial_losses: Mapped[Optional[str]] = mapped_column(Text)
    control_measures: Mapped[Optional[str]] = mapped_column(Text)

    # 8) Involved Entities
    involved_civil_defense: Mapped[bool] = mapped_column(Boolean, default=False)
    involved_red_crescent: Mapped[bool] = mapped_column(Boolean, default=False)
    involved_police: Mapped[bool] = mapped_column(Boolean, default=False)
    involved_traffic: Mapped[bool] = mapped_column(Boolean, default=False)
    involved_other: Mapped[Optional[str]] = mapped_column(String(255))

    # 9) Report Type (Final / Initial)
    report_type: Mapped[Optional[str]] = mapped_column(String(20))  # FINAL | INITIAL

    # 10) Reporter / Contractor Details
    reported_by_name: Mapped[Optional[str]] = mapped_column(String(150))
    reported_by_signature_data: Mapped[Optional[str]] = mapped_column(Text)
    reported_by_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)

    # 11) Consultant / HSSE Approval
    approval_status: Mapped[Optional[str]] = mapped_column(String(40))  # APPROVED / APPROVED_WITH_COMMENTS / REJECTED
    approval_comments: Mapped[Optional[str]] = mapped_column(Text)
    approval_name: Mapped[Optional[str]] = mapped_column(String(150))
    approval_signature_data: Mapped[Optional[str]] = mapped_column(Text)
    approval_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)

    # Access & workflow
    access: Mapped[str] = mapped_column(String(10), default="PUBLIC")   # PUBLIC | PRIVATE

    # Record status = open/closed label (separate from approval_status)
    record_status: Mapped[str] = mapped_column(String(20), default="OPEN")

    # Generic status string (you already used OPEN/CLOSED here too)
    status: Mapped[str] = mapped_column(String(30), default="OPEN")

    is_closed: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    closed_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)

    # Audit / ownership
    role: Mapped[Optional[str]] = mapped_column(String(30))   # "CONSULTANT" or "CONTRACTOR" (originator)
    action_by: Mapped[Optional[str]] = mapped_column(String(255))

    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime,
        default=None,
        onupdate=datetime.utcnow,
    )

    # Link to Users table (optional but recommended)
    user_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("dbo.users.id"),
        nullable=True,
    )
    user: Mapped["User"] = relationship("User", back_populates="consultant_accident_reports")

    # Convenience
    @property
    def days_passed(self) -> Optional[int]:
        if not self.created_at:
            return None
        ref = self.closed_at or datetime.utcnow()
        return (ref - self.created_at).days
