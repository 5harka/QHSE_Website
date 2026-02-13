# app/routers/contractor_requests.py
from urllib import request

from sqlalchemy import or_, desc

from app.models.user import User
from app.models.wir_review import WIRReview  # ✅ NEW: for approval_comment
from datetime import date, datetime
from typing import List, Optional
from fastapi import APIRouter, Depends, Form, HTTPException, Request, UploadFile, File, status, Query
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session
from sqlalchemy import exc
from app.db.session import get_db
from app.models.wir import WIRRequest  # <-- QOR removed
from app.models.wir_photo import WIRPhoto
from app.routers.contractor_quality import UPLOAD_DIR, _save_wir_photos, _save_optional
from app.services.notifications import create_notification
from app.services.wir_history import record_wir_history
from app.services.wir_sla import reset_wir_sla,refresh_wir_sla

templates = Jinja2Templates(directory="app/templates")
router = APIRouter(prefix="/contractor/requests", tags=["contractor-requests"])


@router.get("/", response_class=HTMLResponse, name="ctr_requests")
def ctr_requests(
    request: Request,
    db: Session = Depends(get_db),
    q: str | None = Query(None, description="search by MIR no, project, contractor"),
    status_filter: str | None = Query(None, description="Under Review/Approved/Rejected/Comply & Resubmit"),
    page: int = Query(1, ge=1),
    page_size: int = Query(10, ge=1, le=100),
):
    query = db.query(WIRRequest)

    # ✅ Option A: only show this contractor's WIRs
    user_id = request.session.get("user_id")
    if user_id:
        query = query.filter(WIRRequest.submitted_by_user_id == user_id)

    if q:
        like = f"%{q}%"
        query = query.filter(or_(
            WIRRequest.mir_ser_no.ilike(like),
            WIRRequest.project_name.ilike(like),
            WIRRequest.contractor_name.ilike(like),
        ))

    if status_filter:
        query = query.filter(WIRRequest.status == status_filter)

    total = query.count()

    items = (
        query.order_by(WIRRequest.wir_id.desc())
             .offset((page - 1) * page_size)
             .limit(page_size)
             .all()
    )

    # ✅ SLA tick for the list items being displayed
    now = datetime.utcnow()
    changed = False
    for wir in items:
        before = (wir.is_closed, wir.elapsed_days, wir.status, wir.last_action_at, wir.closed_at)
        refresh_wir_sla(wir, now_dt=now)
        after = (wir.is_closed, wir.elapsed_days, wir.status, wir.last_action_at, wir.closed_at)
        if before != after:
            changed = True

    if changed:
        db.commit()

    # ✅ Build map of latest approval comment per WIR
    review_map = {}
    if items:
        wir_ids = [w.wir_id for w in items]
        for wid in wir_ids:
            r = (
                db.query(WIRReview)
                .filter(WIRReview.wir_id == wid)
                .order_by(desc(WIRReview.id))
                .first()
            )
            review_map[wid] = {
                "approval_comment": getattr(r, "approval_comment", None) if r else None,
                "supervising_approval": getattr(r, "supervising_approval", None) if r else None,
            }

    return templates.TemplateResponse(
        "contractor/requests/index.html",
        {
            "request": request,
            "wirs": items,
            "total": total,
            "page": page,
            "page_size": page_size,
            "q": q or "",
            "status_filter": status_filter or "",
            "pages": (total + page_size - 1) // page_size,
            "review_map": review_map,
        },
    )


@router.get("/wir/{wir_id}/edit", response_class=HTMLResponse, name="ctr_wir_edit")
def ctr_wir_edit(wir_id: int, request: Request, db: Session = Depends(get_db)):
    wir = db.query(WIRRequest).filter(WIRRequest.wir_id == wir_id).first()
    if not wir:
        raise HTTPException(status_code=404, detail="WIR not found")

    # ✅ security: only owner can view
    session_user_id = request.session.get("user_id")
    if session_user_id and wir.submitted_by_user_id and wir.submitted_by_user_id != session_user_id:
        raise HTTPException(status_code=403, detail="Not allowed (not your WIR)")

    # ✅ read query flag so we can highlight comment when opened from a notification
    from_notif = (request.query_params.get("from_notif") == "1")

    latest_review = (
        db.query(WIRReview)
        .filter(WIRReview.wir_id == wir_id)
        .order_by(desc(WIRReview.id))
        .first()
    )

    photos = (
        db.query(WIRPhoto)
        .filter(WIRPhoto.wir_id == wir_id)
        .order_by(WIRPhoto.id.asc())
        .all()
    )

    # refresh SLA (may close)
    now = datetime.utcnow()
    before = (wir.is_closed, wir.elapsed_days, wir.status, wir.last_action_at, wir.closed_at)
    refresh_wir_sla(wir, now_dt=now)
    after = (wir.is_closed, wir.elapsed_days, wir.status, wir.last_action_at, wir.closed_at)
    if before != after:
        db.commit()

    payload = {
        "request": request,
        "wir": wir,
        "photos": photos,
        "latest_review": latest_review,
        "from_notif": from_notif,  # ✅ pass to template
    }

    # block edit if closed/final
    if wir.is_closed or (wir.status or "") in {"Approved", "Rejected"}:
        payload.update({"mode": "view", "locked": True})
        return templates.TemplateResponse("contractor/quality/wir.html", payload)

    # Only allow edit when consultant requests resubmission
    if (wir.status or "") != "Comply & Resubmit":
        payload.update({"mode": "view", "locked": True})
        return templates.TemplateResponse("contractor/quality/wir.html", payload)

    payload.update({"mode": "edit"})
    return templates.TemplateResponse("contractor/quality/wir.html", payload)


@router.post("/wir/{wir_id}/edit", name="ctr_wir_resubmit")
def ctr_wir_resubmit(
    wir_id: int,
    request: Request,  # ✅ needed for session user_id/email

    mir_ser_no: str = Form(...),
    date_submitted: date = Form(..., alias="date"),
    cluster: Optional[str] = Form(None),
    project_name: str = Form(...),
    consultant: Optional[str] = Form(None),
    contractor_name: str = Form(...),

    attachment_location_file: UploadFile | None = File(None),
    attachment_checklist_file: UploadFile | None = File(None),
    attachment_surveyor_file: UploadFile | None = File(None),
    attachment_shop_drawing_file: UploadFile | None = File(None),
    attachment_test_reports_file: UploadFile | None = File(None),
    attachment_others_file: UploadFile | None = File(None),

    photos: List[UploadFile] | None = File(None),

    discipline: Optional[List[str]] = Form(None),
    discipline_others_specify: Optional[str] = Form(None),

    method_statement_no: Optional[str] = Form(None),
    itp_no: Optional[str] = Form(None),
    description_of_works: Optional[str] = Form(None),
    works_quantity: Optional[str] = Form(None),

    db: Session = Depends(get_db),
):
    wir = db.query(WIRRequest).filter(WIRRequest.wir_id == wir_id).first()
    if not wir:
        raise HTTPException(status_code=404, detail="WIR not found")

    # Hard locks
    if wir.is_closed or (wir.status or "") in {"Approved", "Rejected"}:
        raise HTTPException(status_code=403, detail="This WIR is locked")

    # Only allow resubmit when requested
    if (wir.status or "") != "Comply & Resubmit":
        raise HTTPException(status_code=403, detail="Resubmission not allowed for this status")

    # ✅ Ensure ownership stays correct (Option A)
    session_user_id = request.session.get("user_id")
    session_email = request.session.get("email")
    if session_user_id and wir.submitted_by_user_id and wir.submitted_by_user_id != session_user_id:
        raise HTTPException(status_code=403, detail="Not allowed (not your WIR)")

    # Save optional attachments (replace only if a new file was uploaded)
    def keep_or_replace(existing: str | None, f: UploadFile | None) -> str | None:
        new_url = _save_optional(f) if f else None
        return new_url or existing

    wir.attachment_location = keep_or_replace(wir.attachment_location, attachment_location_file)
    wir.attachment_checklist = keep_or_replace(wir.attachment_checklist, attachment_checklist_file)
    wir.attachment_surveyor = keep_or_replace(wir.attachment_surveyor, attachment_surveyor_file)
    wir.attachment_shop_drawing = keep_or_replace(wir.attachment_shop_drawing, attachment_shop_drawing_file)
    wir.attachment_test_reports = keep_or_replace(wir.attachment_test_reports, attachment_test_reports_file)
    wir.attachment_others = keep_or_replace(wir.attachment_others, attachment_others_file)

    selected = set(discipline or [])
    wir.discipline_civil = "Civil" in selected
    wir.discipline_architectural = "Architectural" in selected
    wir.discipline_mechanical = "Mechanical" in selected
    wir.discipline_electrical = "Electrical" in selected
    wir.discipline_others = discipline_others_specify if ("Others" in selected) else None

    wir.mir_ser_no = mir_ser_no
    wir.date_submitted = date_submitted
    wir.cluster = cluster
    wir.project_name = project_name
    wir.consultant = consultant
    wir.contractor_name = contractor_name

    wir.method_statement_no = method_statement_no
    wir.itp_no = itp_no
    wir.description_of_works = description_of_works
    wir.works_quantity = works_quantity

    # ✅ revision + status reset
    wir.revision_no = int(wir.revision_no or 0) + 1
    wir.status = "Under Review"

    # ✅ keep these consistent
    if session_user_id:
        wir.submitted_by_user_id = session_user_id
    if session_email:
        wir.submitted_by = session_email

    # ✅ SLA reset because contractor acted
    now = datetime.utcnow()
    reset_wir_sla(wir, now_dt=now)

    try:
        db.add(wir)
        db.commit()
        db.refresh(wir)

        if photos:
            _save_wir_photos(
                photos=photos,
                upload_dir=UPLOAD_DIR,
                wir_id=wir.wir_id,
                db=db,
                uploaded_by_role="CONTRACTOR",
            )
            db.commit()

        # ✅ History: RESUBMIT
        record_wir_history(
            db=db,
            wir=wir,
            actor_user_id=session_user_id,
            actor_role="CONTRACTOR",
            action_type="RESUBMIT",
            status_after=wir.status,
        )
        db.commit()
        consultants = db.query(User).filter(User.role == "consultant").all()
        for u in consultants:
            create_notification(
                db=db,
                user_id=u.id,
                title="New WIR submitted",
                message=f"{wir.mir_ser_no} • {wir.project_name or ''} • Contractor: {wir.contractor_name or ''}",
                link_url=f"/consultant/quality/wirs/{wir.wir_id}/review",
            )
        db.commit()

    except exc.SQLAlchemyError as e:
        db.rollback()
        raise HTTPException(status_code=500, detail=f"DB error: {getattr(e, 'orig', e)}")

    return RedirectResponse(
        url="/contractor/requests?success=1",
        status_code=status.HTTP_303_SEE_OTHER,
    )