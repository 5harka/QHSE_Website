# app/services/hse_common.py

from datetime import datetime
from typing import Tuple, Type, Any, Dict

from sqlalchemy.orm import Session
from sqlalchemy import String, DateTime
from sqlalchemy.orm import Mapped, mapped_column

from app.models.user import User


class HSEMetaMixin:
    """
    Mixin for shared HSE metadata fields.
    Use this as a base for all HSE models (accidents, observations, checklists, etc.)
    """
    access: Mapped[str] = mapped_column(String(10), nullable=False, default="PUBLIC")  # PUBLIC / PRIVATE
    record_status: Mapped[str] = mapped_column(String(10), nullable=False, default="OPEN")  # OPEN / CLOSED
    action_by: Mapped[str | None] = mapped_column(String(255), nullable=True)

    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime,
        default=datetime.utcnow,
        onupdate=datetime.utcnow,
    )


def create_hse_record(
    db: Session,
    model: Type[Any],
    data: Dict[str, Any],
    current_user: User,
    side: str,
):
    """
    Generic create helper for any HSE model using HSEMetaMixin.

    side = "consultant" or "contractor"
    """
    obj = model()

    # copy allowed simple fields (you can adjust this if you need more control)
    for k, v in data.items():
        if hasattr(model, k):
            setattr(obj, k, v)

    # link to user
    if hasattr(model, "user_id"):
        obj.user_id = current_user.id
    if hasattr(model, "action_by") and not getattr(obj, "action_by", None):
        obj.action_by = current_user.name or current_user.email

    # access logic
    if hasattr(model, "access"):
        if side == "consultant":
            access = (data.get("access") or "PUBLIC").upper()
            obj.access = "PRIVATE" if access == "PRIVATE" else "PUBLIC"
        else:
            # contractors are always public
            obj.access = "PUBLIC"

    # record status default
    if hasattr(model, "record_status") and not getattr(obj, "record_status", None):
        obj.record_status = "OPEN"

    db.add(obj)
    db.commit()
    db.refresh(obj)
    return obj


def list_for_consultant(
    db: Session,
    model: Type[Any],
    me_id: int,
):
    """
    For consultant list pages:
    - consultant_rows: CONSULTANT records (my PRIVATE + all PUBLIC)
    - contractor_rows: CONTRACTOR records (PUBLIC only)
    """
    q = db.query(model).join(model.user)  # assumes relationship .user -> User

    # consultant-owned rows
    consultant_rows = (
        q.filter(User.role == "CONSULTANT")
         .filter(
             (model.access == "PUBLIC") |
             ((model.access == "PRIVATE") & (model.user_id == me_id))
         )
         .order_by(model.created_at.desc())
         .all()
    )

    # contractor rows (only PUBLIC)
    contractor_rows = (
        q.filter(User.role == "CONTRACTOR")
         .filter(model.access == "PUBLIC")
         .order_by(model.created_at.desc())
         .all()
    )

    return consultant_rows, contractor_rows


def list_for_contractor(
    db: Session,
    model: Type[Any],
):
    """
    For contractor list pages:
    - All PUBLIC records (consultant + contractor)
    """
    q = db.query(model).join(model.user)
    rows = (
        q.filter(model.access == "PUBLIC")
         .order_by(model.created_at.desc())
         .all()
    )
    return rows


def close_hse_record(
    db: Session,
    model: Type[Any],
    record_id: int,
):
    """
    Simple helper to mark an HSE record as CLOSED.
    """
    obj = db.query(model).get(record_id)
    if not obj:
        return None
    if hasattr(obj, "record_status"):
        obj.record_status = "CLOSED"
    db.commit()
    return obj
