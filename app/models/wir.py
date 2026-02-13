from datetime import datetime, date
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy import Integer, String, Date, DateTime, Text, Boolean, ForeignKey
from app.db.session import Base

class WIRRequest(Base):
    __tablename__ = "wir_requests"
    __table_args__ = {"schema": "dbo"}  # ✅ SQL Server schema

    wir_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)

    # Basic info
    mir_ser_no: Mapped[str] = mapped_column(String(100))
    date_submitted: Mapped[date] = mapped_column(Date)
    cluster: Mapped[str | None] = mapped_column(String(100))
    project_name: Mapped[str] = mapped_column(String(255))
    consultant: Mapped[str | None] = mapped_column(String(255))
    contractor_name: Mapped[str] = mapped_column(String(255))

    # Attachments
    attachment_location: Mapped[str | None] = mapped_column(String(500))
    attachment_checklist: Mapped[str | None] = mapped_column(String(500))
    attachment_surveyor: Mapped[str | None] = mapped_column(String(500))
    attachment_shop_drawing: Mapped[str | None] = mapped_column(String(500))
    attachment_test_reports: Mapped[str | None] = mapped_column(String(500))
    attachment_others: Mapped[str | None] = mapped_column(String(500))

    # Discipline flags
    discipline_civil: Mapped[bool] = mapped_column(Boolean, default=False)
    discipline_architectural: Mapped[bool] = mapped_column(Boolean, default=False)
    discipline_mechanical: Mapped[bool] = mapped_column(Boolean, default=False)
    discipline_electrical: Mapped[bool] = mapped_column(Boolean, default=False)
    discipline_others: Mapped[str | None] = mapped_column(String(255))

    # Technical
    method_statement_no: Mapped[str | None] = mapped_column(String(100))
    itp_no: Mapped[str | None] = mapped_column(String(100))
    description_of_works: Mapped[str | None] = mapped_column(Text)
    works_quantity: Mapped[str | None] = mapped_column(Text)

    # SLA / Days Passed
    last_action_at: Mapped[datetime | None] = mapped_column(DateTime, default=None)
    elapsed_days: Mapped[int] = mapped_column(Integer, default=0)
    is_closed: Mapped[bool] = mapped_column(Boolean, default=False)
    closed_at: Mapped[datetime | None] = mapped_column(DateTime, default=None)



    # Tracking
    submitted_by_user_id: Mapped[int | None] = mapped_column(Integer,ForeignKey("dbo.users.id"),nullable=True)
    status: Mapped[str | None] = mapped_column(String(50), default="Under Review")
    submitted_by: Mapped[str | None] = mapped_column(String(255))
    submission_timestamp: Mapped[datetime | None] = mapped_column(DateTime, default=None)

    revision_no: Mapped[int] = mapped_column(Integer, default=0)

    photos = relationship(
        "WIRPhoto",
        back_populates="wir",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )


    # ✅ relationship must be INSIDE the class; don’t define a global variable for this
    reviews = relationship(
        "WIRReview",
        back_populates="wir",
        cascade="all, delete-orphan",
        passive_deletes=False,
    )




# # app/models/wir.py
# from datetime import datetime, date
# from sqlalchemy.orm import Mapped, mapped_column
# from sqlalchemy import Integer, String, Date, DateTime, Text, Boolean
# from app.db.session import Base
# # app/models/wir.py (add at bottom of class WIRRequest)
# from sqlalchemy.orm import relationship
# reviews = relationship("WIRReview", back_populates="wir", cascade="all, delete-orphan")
#
# class WIRRequest(Base):
#     """
#     SQLAlchemy model aligned to the SQL table you created via SSMS:
#       - Primary key: wir_id
#       - Date column: date_submitted
#       - Contractor field: contractor_name
#       - Status: NVARCHAR(50) (e.g., 'Under Review', 'Approved', ...)
#     """
#     __tablename__ = "wir_requests"
#     __table_args__ = {"schema": "dbo"}
#     # PK
#     wir_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
#
#     # Basic info
#     mir_ser_no: Mapped[str] = mapped_column(String(100))
#     date_submitted: Mapped[date] = mapped_column(Date)
#     cluster: Mapped[str | None] = mapped_column(String(100))
#     project_name: Mapped[str] = mapped_column(String(255))
#     consultant: Mapped[str | None] = mapped_column(String(255))
#     contractor_name: Mapped[str] = mapped_column(String(255))
#
#     # Attachments (file paths)
#     attachment_location: Mapped[str | None] = mapped_column(String(500))
#     attachment_checklist: Mapped[str | None] = mapped_column(String(500))
#     attachment_surveyor: Mapped[str | None] = mapped_column(String(500))
#     attachment_shop_drawing: Mapped[str | None] = mapped_column(String(500))
#     attachment_test_reports: Mapped[str | None] = mapped_column(String(500))
#     attachment_others: Mapped[str | None] = mapped_column(String(500))
#
#     # Discipline (BIT flags)
#     discipline_civil: Mapped[bool] = mapped_column(Boolean, default=False)
#     discipline_architectural: Mapped[bool] = mapped_column(Boolean, default=False)
#     discipline_mechanical: Mapped[bool] = mapped_column(Boolean, default=False)
#     discipline_electrical: Mapped[bool] = mapped_column(Boolean, default=False)
#     discipline_others: Mapped[str | None] = mapped_column(String(255))
#
#     # Technical fields
#     method_statement_no: Mapped[str | None] = mapped_column(String(100))
#     itp_no: Mapped[str | None] = mapped_column(String(100))
#     description_of_works: Mapped[str | None] = mapped_column(Text)
#     works_quantity: Mapped[str | None] = mapped_column(Text)
#
#     # Tracking
#     status: Mapped[str | None] = mapped_column(String(50), default="Under Review")
#     submitted_by: Mapped[str | None] = mapped_column(String(255))
#     submission_timestamp: Mapped[datetime | None] = mapped_column(DateTime, default=None)
