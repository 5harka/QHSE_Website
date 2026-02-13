# app/models/consultant_hse_monthly_excel.py
from datetime import datetime
from typing import Optional

from sqlalchemy import Integer, String, DateTime, ForeignKey
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.session import Base


class ConsultantHSEMonthlyHeader(Base):
    """
    Header for the Monthly HSE Report (the top part of your Excel).
    """
    __tablename__ = "consultant_hse_monthly_header"
    __table_args__ = {"schema": "dbo"}

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)

    operational_sector: Mapped[Optional[str]] = mapped_column(String(255))
    cbu_or_wsa: Mapped[Optional[str]] = mapped_column(String(255))
    month: Mapped[Optional[str]] = mapped_column(String(50))  # e.g. "November"
    year: Mapped[Optional[str]] = mapped_column(String(10))
    contractor: Mapped[Optional[str]] = mapped_column(String(255))
    contractor_number: Mapped[Optional[str]] = mapped_column(String(100))
    project_name: Mapped[Optional[str]] = mapped_column(String(255))
    project_site: Mapped[Optional[str]] = mapped_column(String(255))
    duration: Mapped[Optional[str]] = mapped_column(String(100))

    # 2 PM blocks
    project_manager_name: Mapped[Optional[str]] = mapped_column(String(255))
    project_manager_comm: Mapped[Optional[str]] = mapped_column(String(255))
    project_manager_phone: Mapped[Optional[str]] = mapped_column(String(50))

    nwc_pm_name: Mapped[Optional[str]] = mapped_column(String(255))
    nwc_pm_comm: Mapped[Optional[str]] = mapped_column(String(255))
    nwc_pm_phone: Mapped[Optional[str]] = mapped_column(String(50))

    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[Optional[datetime]] = mapped_column(DateTime, default=None)

    # children
    indicators: Mapped[list["ConsultantHSEMonthlyIndicator"]] = relationship(
        "ConsultantHSEMonthlyIndicator",
        back_populates="header",
        cascade="all, delete-orphan",
    )


class ConsultantHSEMonthlyIndicator(Base):
    """
    One row = one indicator (e.g. 'No. of Contractor Employees')
    Columns = jan..dec + total
    """
    __tablename__ = "consultant_hse_monthly_indicator"
    __table_args__ = {"schema": "dbo"}

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)

    header_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("dbo.consultant_hse_monthly_header.id", ondelete="CASCADE")
    )

    # e.g. "A1", "A2", "B1" – useful to regenerate the sheet later
    code: Mapped[str] = mapped_column(String(20))
    section: Mapped[str] = mapped_column(String(1))  # "A" or "B"
    title_en: Mapped[Optional[str]] = mapped_column(String(255))
    title_ar: Mapped[Optional[str]] = mapped_column(String(255))

    # 12 months + total/avg (13 values total)
    jan: Mapped[Optional[str]] = mapped_column(String(50))
    feb: Mapped[Optional[str]] = mapped_column(String(50))
    mar: Mapped[Optional[str]] = mapped_column(String(50))
    apr: Mapped[Optional[str]] = mapped_column(String(50))
    may: Mapped[Optional[str]] = mapped_column(String(50))
    jun: Mapped[Optional[str]] = mapped_column(String(50))
    jul: Mapped[Optional[str]] = mapped_column(String(50))
    aug: Mapped[Optional[str]] = mapped_column(String(50))
    sep: Mapped[Optional[str]] = mapped_column(String(50))
    oct: Mapped[Optional[str]] = mapped_column(String(50))
    nov: Mapped[Optional[str]] = mapped_column(String(50))
    dec: Mapped[Optional[str]] = mapped_column(String(50))
    total_avg: Mapped[Optional[str]] = mapped_column(String(50))

    header: Mapped["ConsultantHSEMonthlyHeader"] = relationship(
        "ConsultantHSEMonthlyHeader",
        back_populates="indicators",
    )
