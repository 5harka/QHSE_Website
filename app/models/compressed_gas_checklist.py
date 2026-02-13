from __future__ import annotations

from datetime import datetime, date
from typing import Optional

from sqlalchemy import (
    Integer,
    String,
    Date,
    DateTime,
    Boolean,
    ForeignKey, Text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.session import Base


class CompressedGasChecklist(Base):
    __tablename__ = "compressed_gas_checklist"
    __table_args__ = {"schema": "dbo"}

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)

    # Header / general info
    sector: Mapped[Optional[str]] = mapped_column(String(150))
    wds_cbu: Mapped[Optional[str]] = mapped_column(String(150))
    site: Mapped[Optional[str]] = mapped_column(String(255))
    supervision: Mapped[Optional[str]] = mapped_column(String(255))
    operator: Mapped[Optional[str]] = mapped_column(String(255))
    address: Mapped[Optional[str]] = mapped_column(String(255))
    crew_total: Mapped[Optional[str]] = mapped_column(String(50))
    checklist_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)

    # During working dw1..dw16 (YES/NO/NA)
    dw1: Mapped[Optional[str]] = mapped_column(String(10))
    dw2: Mapped[Optional[str]] = mapped_column(String(10))
    dw3: Mapped[Optional[str]] = mapped_column(String(10))
    dw4: Mapped[Optional[str]] = mapped_column(String(10))
    dw5: Mapped[Optional[str]] = mapped_column(String(10))
    dw6: Mapped[Optional[str]] = mapped_column(String(10))
    dw7: Mapped[Optional[str]] = mapped_column(String(10))
    dw8: Mapped[Optional[str]] = mapped_column(String(10))
    dw9: Mapped[Optional[str]] = mapped_column(String(10))
    dw10: Mapped[Optional[str]] = mapped_column(String(10))
    dw11: Mapped[Optional[str]] = mapped_column(String(10))
    dw12: Mapped[Optional[str]] = mapped_column(String(10))
    dw13: Mapped[Optional[str]] = mapped_column(String(10))
    dw14: Mapped[Optional[str]] = mapped_column(String(10))
    dw15: Mapped[Optional[str]] = mapped_column(String(10))
    dw16: Mapped[Optional[str]] = mapped_column(String(10))

    # Handling & storage hs1..hs13 (YES/NO/NA)
    hs1: Mapped[Optional[str]] = mapped_column(String(10))
    hs2: Mapped[Optional[str]] = mapped_column(String(10))
    hs3: Mapped[Optional[str]] = mapped_column(String(10))
    hs4: Mapped[Optional[str]] = mapped_column(String(10))
    hs5: Mapped[Optional[str]] = mapped_column(String(10))
    hs6: Mapped[Optional[str]] = mapped_column(String(10))
    hs7: Mapped[Optional[str]] = mapped_column(String(10))
    hs8: Mapped[Optional[str]] = mapped_column(String(10))
    hs9: Mapped[Optional[str]] = mapped_column(String(10))
    hs10: Mapped[Optional[str]] = mapped_column(String(10))
    hs11: Mapped[Optional[str]] = mapped_column(String(10))
    hs12: Mapped[Optional[str]] = mapped_column(String(10))
    hs13: Mapped[Optional[str]] = mapped_column(String(10))

    # Sign-off
    inspector_name: Mapped[Optional[str]] = mapped_column(String(150))
    inspector_title: Mapped[Optional[str]] = mapped_column(String(150))
    inspector_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)

    site_resp_name: Mapped[Optional[str]] = mapped_column(String(150))
    site_resp_title: Mapped[Optional[str]] = mapped_column(String(150))
    site_resp_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)

    # Workflow / approval / access
    status: Mapped[Optional[str]] = mapped_column(
        String(50),
        default="Under Review",
    )

    access: Mapped[str] = mapped_column(
        String(20),
        default="PUBLIC",  # PUBLIC / PRIVATE
    )
    record_status: Mapped[str] = mapped_column(
        String(20),
        default="OPEN",  # OPEN / CLOSED
    )
    role: Mapped[str] = mapped_column(
        String(50),
        default="CONSULTANT",  # CONSULTANT / CONTRACTOR
    )

    is_closed: Mapped[bool] = mapped_column(Boolean, default=False)
    closed_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)


    # ✅ BSC-style elapsed-days accumulator
    elapsed_days: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    opened_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)

    # ✅ Photos (comments + file paths)
    before_photo_comment: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    after_photo_comment: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    before_photo_path: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    after_photo_path: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)


    approval_status: Mapped[Optional[str]] = mapped_column(String(50))
    approval_name: Mapped[Optional[str]] = mapped_column(String(150))
    approval_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    approval_comments: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    approval_signature_data: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    # Link to user who created it
    created_by_id: Mapped[Optional[int]] = mapped_column(
        Integer,
        ForeignKey("dbo.users.id", ondelete="SET NULL"),
        nullable=True,
    )
    created_by: Mapped[Optional["User"]] = relationship(
        "User",
        back_populates="compressed_gas_checklists",
    )

    # The string name that shows in the list as "Action by"
    action_by: Mapped[Optional[str]] = mapped_column(String(255))

    # Audit
    created_at: Mapped[datetime] = mapped_column(
        DateTime,
        default=datetime.utcnow,
    )
    updated_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime,
        default=None,
        onupdate=datetime.utcnow,
    )

    def __repr__(self) -> str:  # pragma: no cover
        return (
            f"<CompressedGasChecklist id={self.id} "
            f"site={self.site!r} date={self.checklist_date!r}>"
        )
