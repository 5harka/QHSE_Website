from __future__ import annotations

from datetime import datetime

from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy import Integer, String, ForeignKey, DateTime
from app.db.session import Base

from app.models.wir_review import WIRReview


class User(Base):
    __tablename__ = "users"
    __table_args__ = {"schema": "dbo"}  # ✅ make Users live in dbo

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    email: Mapped[str] = mapped_column(String(255), unique=True, nullable=False)
    role: Mapped[str] = mapped_column(String(50), default="CONTRACTOR")

    # NEW
    name: Mapped[str | None] = mapped_column(String(255), nullable=True)

    hashed_password: Mapped[str | None] = mapped_column(String(255), nullable=True)
    consultant_role: Mapped[str | None] = mapped_column(String(50), nullable=True)
    client: Mapped[str | None] = mapped_column(String(255), nullable=True)


    # QUALITY SECTION


    observations: Mapped[list["QualityObservation"]] = relationship(
        "QualityObservation",
        back_populates="user",
        cascade="all, delete-orphan",
        passive_deletes=False,
    )

    wir_reviews: Mapped[list["WIRReview"]] = relationship(
        "WIRReview",
        back_populates="reviewer",
        cascade="all, delete-orphan",
        passive_deletes=False,
    )


    # HSE SECTION


    # 🔹accident reports created by this user
    consultant_accident_reports: Mapped[list["ConsultantAccidentReport"]] = relationship(
        "ConsultantAccidentReport",
        back_populates="user",
        cascade="all, delete-orphan",
        passive_deletes=False,
    )

    # 🔹 CMSC records created by this user
    cmsc_reports: Mapped[list["ChemicalMaterialSafetyChecklist"]] = relationship(
        "ChemicalMaterialSafetyChecklist",
        back_populates="user",
        cascade="all, delete-orphan",
        passive_deletes=False,
    )
    # 🔹 Building safety checklist
    consultant_bsc_checklists: Mapped[list["BuildingSafetyChecklist"]] = relationship(
        "BuildingSafetyChecklist",
        back_populates="user",
        cascade="all, delete-orphan",
        passive_deletes=False,
    )
    # 🔹 Chlorine Building checklist
    chlorine_building_checklists: Mapped[list["ChlorineBuildingChecklist"]] = relationship(
        "ChlorineBuildingChecklist",
        back_populates="user",
        cascade="all, delete-orphan",
        passive_deletes=False,
    )
    # 🔹 Compressed Gas checklist
    compressed_gas_checklists: Mapped[list["CompressedGasChecklist"]] = relationship(
        "CompressedGasChecklist",
        back_populates="created_by",
        cascade="all, delete-orphan",
    )

    # 🔹 Construction Project Checklist
    cpc_reports = relationship(
        "ConstructionProjectChecklist",
        back_populates="user",
        cascade="all, delete-orphan",
        passive_deletes=False,
    )

    # 🔹 ERTG records created by this user
    ertg_reports: Mapped[list["ElectricityRoomsChecklist"]] = relationship(
        "ElectricityRoomsChecklist",
        back_populates="user",
        cascade="all, delete-orphan",
        passive_deletes=False,
    )
    # 🔹 ERTG records created by this user
    elevator_safety_checklists = relationship(
        "ElevatorSafetyChecklist",
        back_populates="created_by",
        cascade="all, delete-orphan",
        passive_deletes=False
    )

    # 🔹 emergency exits records created by this user
    emergency_exits_created = relationship(
        "EmergencyExitsChecklist",
        back_populates="created_by",
        foreign_keys="EmergencyExitsChecklist.created_by_id",
        cascade="all, delete-orphan",
        passive_deletes=False
    )

    # 🔹 Excavation Trenches records created by this user
    excavation_trenches_checklists: Mapped[list["ExcavationTrenchesChecklist"]] = relationship(
        "ExcavationTrenchesChecklist",
        back_populates="created_by",
        lazy="selectin",
        cascade="all, delete-orphan",
        passive_deletes=False,
    )

    # 🔹 Fire Alarm records created by this user
    fire_alarm_equipment_checklists = relationship(
        "FireAlarmEquipmentChecklist",
        back_populates="user",
        cascade="all, delete-orphan",

    )

    # 🔹 Forklift checklists not created by this user tehe
    forklift_checklists: Mapped[list["ForkliftChecklist"]] = relationship(
    "ForkliftChecklist",
    back_populates="user",
    cascade="all, delete-orphan",
    passive_deletes=False,
    )

    # 🔹 Machine  checklists
    machinery_equipment_checklists = relationship(
        "MachineryEquipmentChecklist",
        back_populates="created_by",
    )

    mobile_cranes_checklists = relationship("MobileCranesChecklist", back_populates="created_by")







