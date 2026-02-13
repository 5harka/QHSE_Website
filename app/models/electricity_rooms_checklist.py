from sqlalchemy import Column, Integer, String, Date, DateTime, ForeignKey, Text
from sqlalchemy.orm import relationship
from datetime import datetime
from app.db.session import Base


class ElectricityRoomsChecklist(Base):
    __tablename__ = "electricity_rooms_checklist"
    __table_args__ = {"schema": "dbo"}

    id = Column(Integer, primary_key=True, index=True)

    # -----------------------------
    # Checklist fields
    # -----------------------------
    sector = Column(String(255))
    wds_cbu = Column(String(255))
    site = Column(String(255))
    supervision = Column(String(255))
    operator = Column(String(255))
    address = Column(String(255))
    crew_total = Column(String(255))
    checklist_date = Column(Date)

    inspector_name = Column(String(255))
    inspector_title = Column(String(255))
    inspector_date = Column(Date)

    site_resp_name = Column(String(255))
    site_resp_title = Column(String(255))
    site_resp_date = Column(Date)

    os1 = Column(String(10))
    os2 = Column(String(10))
    os3 = Column(String(10))
    os4 = Column(String(10))
    os5 = Column(String(10))
    os6 = Column(String(10))
    os7 = Column(String(10))
    os8 = Column(String(10))
    os9 = Column(String(10))
    os10 = Column(String(10))
    os11 = Column(String(10))
    os12 = Column(String(10))
    os13 = Column(String(10))
    os14 = Column(String(10))
    os15 = Column(String(10))
    os16 = Column(String(10))
    os17 = Column(String(10))
    os18 = Column(String(10))


    # -----------------------------
    # ✅ BSC: Days Passed (open/close aware)
    # -----------------------------
    elapsed_days = Column(Integer, nullable=True)
    opened_at = Column(DateTime, nullable=True)

    # -----------------------------
    # ✅ BSC: Photos (paths + comments)
    # -----------------------------
    before_photo_path = Column(String(500), nullable=True)
    after_photo_path = Column(String(500), nullable=True)
    before_photo_comment = Column(Text, nullable=True)
    after_photo_comment = Column(Text, nullable=True)

    # -----------------------------
    # STANDARD HSE WORKFLOW FIELDS
    # -----------------------------
    # Approval:
    # APPROVED / APPROVED_WITH_COMMENTS / RESUBMIT_WITH_COMMENTS / REJECTED / UNDER_REVIEW
    approval_status = Column(String(50))
    approval_comments = Column(Text)
    approval_name = Column(String(255))
    approval_date = Column(Date)
    approval_signature_data = Column(Text)

    # Keep legacy-compatible "status" (sync with approval_status)
    status = Column(String(50))

    # Access & workflow
    access = Column(String(20), default="PUBLIC")        # PUBLIC / PRIVATE
    record_status = Column(String(20), default="OPEN")   # OPEN / CLOSED
    is_closed = Column(Integer, default=0)
    closed_at = Column(DateTime)

    # Row ownership context (supports contractor later)
    role = Column(String(20), default="CONSULTANT")      # CONSULTANT / CONTRACTOR

    # Audit fields
    action_by = Column(String(255))
    created_by_id = Column(Integer, ForeignKey("dbo.users.id"), nullable=True)

    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, onupdate=datetime.utcnow)

    # Relationship
    user = relationship("User", back_populates="ertg_reports")
