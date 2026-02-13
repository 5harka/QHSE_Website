from __future__ import annotations

from datetime import datetime

from sqlalchemy import Column, Date, DateTime, Integer, String, Text, Boolean, ForeignKey
from sqlalchemy.orm import relationship

from app.db.session import Base


class ForkliftChecklist(Base):
    __tablename__ = "forklift_checklist"
    __table_args__ = {"schema": "dbo"}

    id = Column(Integer, primary_key=True, index=True)

    # General info
    sector = Column(String(255), nullable=True)
    wds_cbu = Column(String(255), nullable=True)
    site = Column(String(255), nullable=True)
    supervision = Column(String(255), nullable=True)
    operator = Column(String(255), nullable=True)
    address = Column(String(255), nullable=True)
    crew_total = Column(Integer, nullable=True)
    inspection_date = Column(Date, nullable=True)

    # Checklist (YES / NO / NA)
    q1 = Column(String(10), nullable=True)
    q2 = Column(String(10), nullable=True)
    q3 = Column(String(10), nullable=True)
    q4 = Column(String(10), nullable=True)
    q5 = Column(String(10), nullable=True)
    q6 = Column(String(10), nullable=True)
    q7 = Column(String(10), nullable=True)
    q8 = Column(String(10), nullable=True)
    q9 = Column(String(10), nullable=True)
    q10 = Column(String(10), nullable=True)
    q11 = Column(String(10), nullable=True)
    q12 = Column(String(10), nullable=True)
    q13 = Column(String(10), nullable=True)
    q14 = Column(String(10), nullable=True)
    q15 = Column(String(10), nullable=True)
    q16 = Column(String(10), nullable=True)


    # Photos (BSC standard)
    before_photo_path = Column(String(500), nullable=True)
    before_photo_comment = Column(Text, nullable=True)
    after_photo_path = Column(String(500), nullable=True)
    after_photo_comment = Column(Text, nullable=True)




    # Sign-off (Inspector)
    inspector_name = Column(String(255), nullable=True)
    inspector_title = Column(String(255), nullable=True)
    inspector_date = Column(Date, nullable=True)
    inspector_signature_data = Column(Text, nullable=True)

    # Sign-off (Site Responsible)
    site_resp_name = Column(String(255), nullable=True)
    site_resp_title = Column(String(255), nullable=True)
    site_resp_date = Column(Date, nullable=True)
    site_resp_signature_data = Column(Text, nullable=True)

    # --- CMSC STYLE FIELDS ---
    approval_status = Column(String(50), nullable=True)      # e.g. UNDER_REVIEW / APPROVED / REJECTED
    approval_comments = Column(Text, nullable=True)
    approval_name = Column(String(255), nullable=True)
    approval_date = Column(Date, nullable=True)
    approval_signature_data = Column(Text, nullable=True)

    access = Column(String(20), nullable=True)              # PUBLIC / PRIVATE
    record_status = Column(String(20), nullable=True)       # OPEN / CLOSED
    role = Column(String(20), nullable=True)                # CONSULTANT / CONTRACTOR
    status = Column(String(50), nullable=True)              # UI-friendly status
    action_by = Column(String(255), nullable=True)          # display name

    is_closed = Column(Boolean, nullable=False, default=False)
    closed_at = Column(DateTime, nullable=True)

    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, nullable=True)

    # Ownership
    user_id = Column(Integer, ForeignKey("dbo.users.id"), nullable=True)
    user = relationship("User", lazy="selectin")  # no back_populates needed
