from datetime import datetime
from sqlalchemy import Integer, String, DateTime, ForeignKey
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.db.session import Base  # adjust if your Base import differs

class WIRPhoto(Base):
    __tablename__ = "wir_photos"
    __table_args__ = {"schema": "dbo"}

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    wir_id: Mapped[int] = mapped_column(
        ForeignKey("dbo.wir_requests.wir_id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )

    uploaded_by_role: Mapped[str | None] = mapped_column(String(32))
    file_path: Mapped[str] = mapped_column(String(500), nullable=False)
    file_name: Mapped[str | None] = mapped_column(String(255))
    uploaded_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, nullable=False)

    wir = relationship("WIRRequest", back_populates="photos")