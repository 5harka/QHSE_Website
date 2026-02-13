from sqlalchemy import desc
from fastapi import APIRouter, Depends, Request, HTTPException
from fastapi.responses import JSONResponse, RedirectResponse
from sqlalchemy.orm import Session
from datetime import datetime

from app.db.session import get_db
from app.models.notification import Notification

router = APIRouter(tags=["notifications"])

def _session_user_id(request: Request) -> int:
    uid = request.session.get("user_id")
    if not uid:
        raise HTTPException(status_code=401, detail="Not authenticated")
    return int(uid)

@router.get("/notifications/unread-count", name="notif_unread_count")
def notif_unread_count(request: Request, db: Session = Depends(get_db)):
    uid = _session_user_id(request)
    count = (
        db.query(Notification)
        .filter(Notification.user_id == uid, Notification.is_read == False)  # noqa: E712
        .count()
    )
    return {"unread": count}

@router.get("/notifications/latest", name="notif_latest")
def notif_latest(request: Request, db: Session = Depends(get_db)):
    uid = _session_user_id(request)
    items = (
        db.query(Notification)
        .filter(Notification.user_id == uid)
        .order_by(desc(Notification.created_at))
        .limit(10)
        .all()
    )
    return {
        "items": [
            {
                "id": n.id,
                "title": n.title,
                "message": n.message,
                "link_url": n.link_url,
                "is_read": bool(n.is_read),
                "created_at": n.created_at.isoformat() if n.created_at else None,
            }
            for n in items
        ]
    }



@router.api_route("/notifications/{notif_id}/read", methods=["GET", "POST"], name="notif_mark_read")
def notif_mark_read(notif_id: int, request: Request, db: Session = Depends(get_db)):
    uid = _session_user_id(request)

    n = db.query(Notification).filter(Notification.id == notif_id).first()
    if not n or n.user_id != uid:
        raise HTTPException(status_code=404, detail="Notification not found")

    if not n.is_read:
        n.is_read = True
        n.read_at = datetime.utcnow()
        db.commit()

    # If it has a link, send them there
    if n.link_url:
        return RedirectResponse(url=n.link_url, status_code=303)

    return JSONResponse({"ok": True})