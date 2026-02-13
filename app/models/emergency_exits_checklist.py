from datetime import datetime
from sqlalchemy import Column, Integer, String, Date, DateTime, Boolean, ForeignKey, Text
from sqlalchemy.orm import relationship

from app.db.session import Base


class EmergencyExitsChecklist(Base):
    __tablename__ = "emergency_exits_checklist"
    __table_args__ = {"schema": "dbo"}

    id = Column(Integer, primary_key=True, index=True)

    # ---- header ----
    sector = Column(String(255))
    wds_cbu = Column(String(255))
    site = Column(String(255))
    supervision = Column(String(255))
    operator = Column(String(255))
    address = Column(String(255))
    crew_total = Column(String(50))
    date = Column(Date, nullable=True)

    # ---- questions ----
    q1 = Column(String(10)); q2 = Column(String(10)); q3 = Column(String(10)); q4 = Column(String(10))
    q5 = Column(String(10)); q6 = Column(String(10)); q7 = Column(String(10)); q8 = Column(String(10))
    q9 = Column(String(10)); q10 = Column(String(10)); q11 = Column(String(10)); q12 = Column(String(10))
    q13 = Column(String(10)); q14 = Column(String(10)); q15 = Column(String(10)); q16 = Column(String(10))
    q17 = Column(String(10))

    remarks = Column(Text, nullable=True)

    inspector_name = Column(String(255), nullable=True)
    inspector_title = Column(String(255), nullable=True)
    inspector_date = Column(Date, nullable=True)

    site_responsible_name = Column(String(255), nullable=True)
    site_responsible_title = Column(String(255), nullable=True)
    site_responsible_date = Column(Date, nullable=True)

    before_photo_path = Column(String(500), nullable=True)
    after_photo_path = Column(String(500), nullable=True)
    before_photo_comment = Column(Text, nullable=True)
    after_photo_comment = Column(Text, nullable=True)

    opened_at = Column(DateTime, nullable=True)
    elapsed_days = Column(Integer, nullable=True)


    # ---- approval (CMSC style) ----
    approval_status = Column(String(50), nullable=True)         # APPROVED / APPROVED_WITH_COMMENTS / RESUBMIT_WITH_COMMENTS / REJECTED / UNDER_REVIEW
    approval_comments = Column(Text, nullable=True)
    approval_name = Column(String(255), nullable=True)
    approval_date = Column(Date, nullable=True)
    approval_signature_data = Column(Text, nullable=True)       # base64

    status = Column(String(50), nullable=True)                  # mirror approval_status

    access = Column(String(20), nullable=True)                  # PUBLIC / PRIVATE
    record_status = Column(String(20), nullable=True)           # OPEN / CLOSED
    is_closed = Column(Boolean, default=False)
    closed_at = Column(DateTime, nullable=True)

    role = Column(String(20), nullable=True)                    # CONSULTANT / CONTRACTOR
    action_by = Column(String(255), nullable=True)

    # Ownership
    created_by_id = Column(Integer, ForeignKey("dbo.users.id"), nullable=True)

    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    created_by = relationship(
        "User",
        back_populates="emergency_exits_created",
        foreign_keys=[created_by_id],
    )
