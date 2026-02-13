# app/routers/consultant_requests.py
from fastapi import APIRouter, Request, Depends
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session
from sqlalchemy import desc
from datetime import datetime

from app.db.session import get_db
from app.models.wir import WIRRequest
from app.models.quality_observation import QualityObservation

# ✅ import SLA helper
from app.services.wir_sla import refresh_wir_sla,reset_wir_sla

templates = Jinja2Templates(directory="app/templates")
router = APIRouter(tags=["consultant-requests"])


@router.get("/consultant/requests", name="con_requests_index")
def con_requests_index(request: Request, db: Session = Depends(get_db)):
    """
    Consultant 'My Requests':
    - requested_wirs: WIRs submitted by contractors (latest first)
    - my_qor: Quality Observations submitted from consultant side
    """

    requested_wirs = (
        db.query(WIRRequest)
        .order_by(desc(WIRRequest.submission_timestamp))
        .all()
    )

    # ✅ SLA tick (auto-close + elapsed_days)
    now = datetime.utcnow()
    changed = False
    for wir in requested_wirs:
        before = (wir.is_closed, wir.elapsed_days, wir.status, wir.last_action_at, wir.closed_at)
        refresh_wir_sla(wir, now_dt=now)
        after = (wir.is_closed, wir.elapsed_days, wir.status, wir.last_action_at, wir.closed_at)
        if before != after:
            changed = True

    if changed:
        db.commit()

    my_qor = (
        db.query(QualityObservation)
        .order_by(desc(QualityObservation.created_at))
        .all()
    )

    return templates.TemplateResponse(
        "consultant/requests/index.html",
        {
            "request": request,
            "requested_wirs": requested_wirs,
            "my_qor": my_qor,
        },
    )