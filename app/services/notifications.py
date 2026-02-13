from datetime import datetime
from sqlalchemy.orm import Session
from app.models.notification import Notification

def create_notification(
    db: Session,
    user_id: int,
    title: str,
    message: str | None = None,
    link_url: str | None = None,
) -> None:
    db.add(Notification(
        user_id=user_id,
        title=title,
        message=message,
        link_url=link_url,
        created_at=datetime.utcnow(),
        is_read=False,
        read_at=None,
    ))

def mark_all_read(db: Session, user_id: int) -> int:
    rows = (
        db.query(Notification)
        .filter(Notification.user_id == user_id, Notification.is_read == False)  # noqa: E712
        .all()
    )
    now = datetime.utcnow()
    for n in rows:
        n.is_read = True
        n.read_at = now
    return len(rows)