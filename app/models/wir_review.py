# app/models/wir_review.py
from datetime import datetime, date
from sqlalchemy import (
    Integer, String, Text, Date, DateTime, ForeignKey, Enum as SAEnum, func
)
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.db.session import Base

TestResultEnum = SAEnum(
    "PASSED", "FAILED", "NA",
    name="test_result_enum",
    native_enum=False, validate_strings=True, create_constraint=True,
)

ApprovalStateEnum = SAEnum(
    "APPROVED",
    "APPROVED_WITH_COMMENTS",
    "COMPLY_COMMENTS_AND_RESUBMIT",
    "REJECTED",
    name="approval_state_enum",
    native_enum=False, validate_strings=True, create_constraint=True,
)

class WIRReview(Base):
    __tablename__ = "wir_reviews"
    __table_args__ = {"schema": "dbo"}

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)

    wir_id: Mapped[int] = mapped_column(
        ForeignKey("dbo.wir_requests.wir_id", ondelete="CASCADE"),
        index=True, nullable=False
    )

    # Inspector block
    inspector_comments: Mapped[str | None] = mapped_column(Text)
    inspector_name: Mapped[str | None] = mapped_column(String(255))
    inspector_position: Mapped[str | None] = mapped_column(String(255))
    inspector_signature_url: Mapped[str | None] = mapped_column(Text)  # NVARCHAR(MAX)
    inspector_date: Mapped[date | None] = mapped_column(Date)

    # Witnessed site test
    test_result: Mapped[str | None] = mapped_column(TestResultEnum)
    test_result_notes: Mapped[str | None] = mapped_column(Text)

    # Supervising consultant
    supervising_comments: Mapped[str | None] = mapped_column(Text)
    supervising_approval: Mapped[str | None] = mapped_column(ApprovalStateEnum)
    final_state: Mapped[str | None] = mapped_column(ApprovalStateEnum)

    # Consultant signoff (moved to bottom)
    consultant_name: Mapped[str | None] = mapped_column(String(255))
    consultant_position: Mapped[str | None] = mapped_column(String(255))
    consultant_signature_url: Mapped[str | None] = mapped_column(Text)  # NVARCHAR(MAX)
    consultant_date: Mapped[date | None] = mapped_column(Date)

    #Approval Comment
    approval_comment: Mapped[str | None] = mapped_column(String, nullable=True)

    reviewed_by: Mapped[int | None] = mapped_column(ForeignKey("dbo.users.id"))
    reviewed_at: Mapped[datetime] = mapped_column(  # use datetime2 via timezone=False
        DateTime(timezone=False),
        server_default=func.sysutcdatetime(),  # datetime2(7)
        nullable=False,
    )

    wir = relationship("WIRRequest", back_populates="reviews")

    reviewer = relationship("User", back_populates="wir_reviews")
