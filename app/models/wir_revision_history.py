from datetime import datetime
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy import Integer, String, DateTime, ForeignKey
from app.db.session import Base

class WIRRevisionHistory(Base):
    __tablename__ = "wir_revision_history"
    __table_args__ = {"schema": "dbo"}

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    wir_id: Mapped[int] = mapped_column(Integer, ForeignKey("dbo.wir_requests.wir_id"), nullable=False)

    revision_no: Mapped[int] = mapped_column(Integer, nullable=False)

    actor_user_id: Mapped[int | None] = mapped_column(Integer, ForeignKey("dbo.users.id"), nullable=True)
    actor_role: Mapped[str] = mapped_column(String(50), nullable=False)
    action_type: Mapped[str] = mapped_column(String(50), nullable=False)

    status_after: Mapped[str | None] = mapped_column(String(50), nullable=True)
    approval_comment: Mapped[str | None] = mapped_column(String, nullable=True)

    snapshot_json: Mapped[str] = mapped_column(String, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)