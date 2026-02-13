# app/routers/consultant_quality.py
import io
import os
import zipfile
from datetime import datetime
from typing import Optional
from urllib.parse import urlparse

from fastapi import APIRouter, Request, Depends, Form, Query, Path, HTTPException, status
from fastapi.responses import RedirectResponse, HTMLResponse, StreamingResponse
from fastapi.templating import Jinja2Templates

from sqlalchemy.orm import Session
from sqlalchemy import desc, exc

from app.db.session import get_db
from app.models.quality_observation import QualityObservation
from app.models.wir import WIRRequest
from app.models.wir_review import WIRReview
from app.models.user import User
from app.models.wir_revision_history import WIRRevisionHistory
from app.services.auth import get_current_user_dev_fallback as get_current_user
from app.services.notifications import create_notification
from app.services.wir_history import record_wir_history
from app.services.wir_sla import refresh_wir_sla,reset_wir_sla
from app.models.wir_photo import WIRPhoto

# Excel export helper
from app.services.export_wir import build_wir_review_xlsx, PROJECT_ROOT

templates = Jinja2Templates(directory="app/templates")
router = APIRouter()

#small helper
def _status_from_approval(supervising_approval: str | None) -> str:
    m = {
        "APPROVED": "Approved",
        "APPROVED_WITH_COMMENTS": "Approved",
        "COMPLY_COMMENTS_AND_RESUBMIT": "Comply & Resubmit",
        "REJECTED": "Rejected",
    }
    return m.get((supervising_approval or "").strip(), "Under Review")


# -------------------------------------------------------------------
# Quality home (cards page)
# -------------------------------------------------------------------
@router.get("/consultant/quality", name="consultant_quality_home", response_class=HTMLResponse)
def consultant_quality_home(request: Request):
    return templates.TemplateResponse(
        "consultant/quality/index.html",
        {"request": request},
    )

# -------------------------------------------------------------------
# QOR: render observation form (GET)
# -------------------------------------------------------------------
@router.get("/consultant/quality/qor", name="con_qor_index", response_class=HTMLResponse)
def con_qor_index(request: Request):
    return templates.TemplateResponse(
        "consultant/quality/observation.html",
        {"request": request, "form": {}, "error": None},
    )

# -------------------------------------------------------------------
# QOR: submit observation form (POST)
# -------------------------------------------------------------------
@router.post("/consultant/quality/qor", name="con_qor_create")
def con_qor_create(
    request: Request,
    db: Session = Depends(get_db),
    current_user: User | None = Depends(get_current_user),

    location: str = Form(...),
    project: str = Form(...),
    consultant: str = Form(""),
    contractor: str = Form(...),
    serial_number: str = Form(""),
    date: str = Form(...),
    activity: str = Form(...),
    other_activity_specify: str = Form(""),
    deficiencies: str = Form(...),
    reference_clauses: str = Form(""),
    corrective_action: str = Form(""),
    preventive_action: str = Form(""),
):
    def _parse_date(s: Optional[str]):
        if not s: return None
        for fmt in ("%Y-%m-%d", "%Y/%m/%d"):
            try:
                return datetime.strptime(s, fmt).date()
            except ValueError:
                pass
        return None

    parsed_date = _parse_date(date)
    final_activity = (
        other_activity_specify.strip()
        if activity == "Other" and (other_activity_specify or "").strip()
        else activity
    )

    row = QualityObservation(
        location=location,
        project=project,
        consultant=(consultant or None),
        contractor=contractor,
        serial_number=(serial_number or None),
        date=parsed_date,
        activity=final_activity,
        other_activity_specify=(other_activity_specify or None),
        deficiencies=deficiencies,
        reference_clauses=(reference_clauses or None),
        corrective_action=(corrective_action or None),
        preventive_action=(preventive_action or None),
        created_by=(current_user.id if current_user else None),
    )

    db.add(row)
    db.commit()
    db.refresh(row)

    return RedirectResponse(
        url=f"/consultant/quality/qor?success=1&ref={row.id}",
        status_code=status.HTTP_303_SEE_OTHER,
    )

# -------------------------------------------------------------------
# Requested WIRs list (consultant view)
# -------------------------------------------------------------------
@router.get("/consultant/quality/wirs", name="con_wirs_index", response_class=HTMLResponse)
def con_wirs_index(
    request: Request,
    db: Session = Depends(get_db),
    q: Optional[str] = Query(None, description="Search by MIR/Project/Contractor"),
    status_filter: Optional[str] = Query(None, alias="status"),
):
    qry = db.query(WIRRequest)

    if q:
        like = f"%{q}%"
        qry = qry.filter(
            (WIRRequest.mir_ser_no.ilike(like)) |
            (WIRRequest.project_name.ilike(like)) |
            (WIRRequest.contractor_name.ilike(like))
        )

    if status_filter:
        qry = qry.filter(WIRRequest.status == status_filter)

    wirs = qry.order_by(desc(WIRRequest.date_submitted)).all()

    # ✅ SLA tick (auto-close + elapsed_days)
    now = datetime.utcnow()
    changed = False
    for wir in wirs:
        before = (wir.is_closed, wir.elapsed_days, wir.status, wir.last_action_at, wir.closed_at)
        refresh_wir_sla(wir, now_dt=now)
        after = (wir.is_closed, wir.elapsed_days, wir.status, wir.last_action_at, wir.closed_at)
        if before != after:
            changed = True

    if changed:
        db.commit()

    return templates.TemplateResponse(
        "consultant/quality/wirs_index.html",
        {
            "request": request,
            "wirs": wirs,
            "q": q or "",
            "status": status_filter or "",
        },
    )

# -------------------------------------------------------------------
# WIR review page (GET)
# -------------------------------------------------------------------
@router.get("/consultant/quality/wirs/{wir_id}/review", response_class=HTMLResponse, name="con_wir_review_get")
def con_wir_review_get(
    wir_id: int = Path(...),
    request: Request = None,
    db: Session = Depends(get_db),
):
    wir = db.query(WIRRequest).filter(WIRRequest.wir_id == wir_id).first()
    if not wir:
        return templates.TemplateResponse(
            "consultant/quality/wir_not_found.html",
            {"request": request, "wir_id": wir_id},
            status_code=404,
        )

    last_review = (
        db.query(WIRReview)
        .filter(WIRReview.wir_id == wir_id)
        .order_by(WIRReview.id.desc())
        .first()
    )

    # ✅ NEW: load photos uploaded by contractor (and consultant if you later add)
    photos = (
        db.query(WIRPhoto)
        .filter(WIRPhoto.wir_id == wir_id)
        .order_by(WIRPhoto.id.asc())
        .all()
    )


    return templates.TemplateResponse(
        "consultant/quality/wir_review.html",
        {
            "request": request,
            "wir": wir,
            "review": last_review,
            "photos": photos,  # ✅ pass to template
            "success": request.query_params.get("success"),
            "closed": request.query_params.get("closed"),
            "locked": request.query_params.get("locked"),
        },
    )

# -------------------------------------------------------------------
# WIR review submit (POST) — accepts canvas signatures
# -------------------------------------------------------------------

@router.post("/consultant/quality/wirs/{wir_id}/review", name="con_wir_review_post")
def con_wir_review_post(
    wir_id: int,
    request: Request,
    db: Session = Depends(get_db),
    current_user: User | None = Depends(get_current_user),

    inspector_comments: str = Form(""),
    inspector_name: str = Form(""),
    inspector_position: str = Form(""),

    inspector_signature_data: str = Form("", alias="inspector_signature_data"),
    inspector_signature_url: str = Form("", alias="inspector_signature_url"),

    inspector_date: str = Form(""),

    test_result: str = Form(None),
    test_result_notes: str = Form(""),

    supervising_comments: str = Form(""),
    supervising_approval: str = Form(None),
    approval_comment: str = Form(""),

    consultant_name: str = Form(""),
    consultant_position: str = Form(""),

    consultant_signature_data: str = Form("", alias="consultant_signature_data"),
    consultant_signature_url: str = Form("", alias="consultant_signature_url"),

    consultant_date: str = Form(""),
):
    wir = db.query(WIRRequest).filter(WIRRequest.wir_id == wir_id).first()
    if not wir:
        return RedirectResponse(url="/consultant/quality/wirs", status_code=status.HTTP_303_SEE_OTHER)

    # ✅ Refresh SLA on open; may auto-close
    now = datetime.utcnow()
    refresh_wir_sla(wir, now_dt=now)
    if wir.is_closed:
        db.commit()
        return RedirectResponse(
            url=f"/consultant/quality/wirs/{wir_id}/review?closed=1",
            status_code=status.HTTP_303_SEE_OTHER,
        )

    # lock if already final
    if (wir.status or "").strip() in {"Approved", "Rejected"}:
        return RedirectResponse(
            url=f"/consultant/quality/wirs/{wir_id}/review?locked=1",
            status_code=status.HTTP_303_SEE_OTHER,
        )

    def _parse_date(s: Optional[str]):
        if not s:
            return None
        for fmt in ("%Y-%m-%d", "%Y/%m/%d"):
            try:
                return datetime.strptime(s, fmt).date()
            except ValueError:
                pass
        return None

    ins_date = _parse_date(inspector_date)
    con_date = _parse_date(consultant_date)

    inspector_sig = inspector_signature_data or inspector_signature_url or None
    consultant_sig = consultant_signature_data or consultant_signature_url or None

    review = WIRReview(
        wir_id=wir_id,
        inspector_comments=(inspector_comments or None),
        inspector_name=(inspector_name or None),
        inspector_position=(inspector_position or None),
        inspector_signature_url=inspector_sig,
        inspector_date=ins_date,

        test_result=(test_result or None),
        test_result_notes=(test_result_notes or None),

        supervising_comments=(supervising_comments or None),
        supervising_approval=(supervising_approval or None),
        final_state=(supervising_approval or None),
        approval_comment=(approval_comment or None),

        consultant_name=(consultant_name or None),
        consultant_position=(consultant_position or None),
        consultant_signature_url=consultant_sig,
        consultant_date=con_date,

        reviewed_by=(current_user.id if current_user else None),
    )

    # ✅ status comes from approval
    wir.status = _status_from_approval(supervising_approval)

    # ✅ reset SLA because consultant acted
    reset_wir_sla(wir, now_dt=now)

    try:
        db.add(review)
        db.add(wir)
        db.commit()
        db.refresh(wir)

        # ✅ History: REVIEW
        record_wir_history(
            db=db,
            wir=wir,
            actor_user_id=(current_user.id if current_user else None),
            actor_role="CONSULTANT",
            action_type="REVIEW",
            status_after=wir.status,
            approval_comment=(approval_comment or None),
        )
        db.commit()


    except exc.SQLAlchemyError as e:
        db.rollback()
        raise HTTPException(status_code=500, detail=f"DB error: {getattr(e, 'orig', e)}")

    if wir.submitted_by_user_id:
        create_notification(
            db=db,
            user_id=wir.submitted_by_user_id,
            title=f"WIR updated: {wir.status}",
            message=(approval_comment or supervising_comments or "Status updated by consultant."),
            link_url=f"/contractor/requests/wir/{wir.wir_id}/edit",
        )
        db.commit()


    return RedirectResponse(
        url=f"/consultant/quality/wirs/{wir_id}/review?success=1",
        status_code=status.HTTP_303_SEE_OTHER,
    )

# -------------------------------------------------------------------
# Export current WIR + latest review to Excel
# -------------------------------------------------------------------
def _resolve_to_fs(path_or_url: str) -> str | None:
    """
    Convert stored attachment/photo path into a real filesystem path if possible.
    Correctly maps /static/... to PROJECT_ROOT/app/static/... because FastAPI mounts:
      app.mount("/static", StaticFiles(directory="app/static"), name="static")
    """
    if not path_or_url:
        return None

    s = str(path_or_url).strip()
    if not s:
        return None

    # If it's a URL, keep only the path part
    if s.startswith("http://") or s.startswith("https://"):
        try:
            s = urlparse(s).path or ""
        except Exception:
            return None

    # Absolute path on disk
    if os.path.isabs(s) and os.path.exists(s):
        return s

    # ✅ Special-case: anything served under /static is physically in app/static
    if s.startswith("/static/"):
        candidate = str(PROJECT_ROOT / "app" / s.lstrip("/"))
        if os.path.exists(candidate):
            return candidate

    # Other site-relative (/uploads/..., etc.)
    if s.startswith("/"):
        # try directly under PROJECT_ROOT/app first (common in your project)
        candidate = str(PROJECT_ROOT / "app" / s.lstrip("/"))
        if os.path.exists(candidate):
            return candidate

        # fallback: direct under root (rare)
        candidate = str(PROJECT_ROOT / s.lstrip("/"))
        if os.path.exists(candidate):
            return candidate

    # Relative path stored in DB
    candidate = str(PROJECT_ROOT / s)
    if os.path.exists(candidate):
        return candidate

    candidate = str(PROJECT_ROOT / "app" / s)
    if os.path.exists(candidate):
        return candidate

    return None


# -------------------------------------------------------------------
# Export current WIR + latest review to Excel OR ZIP (with photos/attachments)
# -------------------------------------------------------------------
@router.get("/consultant/quality/wirs/{wir_id}/export", name="con_wir_export")
def con_wir_export(
    wir_id: int = Path(...),
    db: Session = Depends(get_db),
):
    # 1) Fetch WIR
    wir = db.query(WIRRequest).filter(WIRRequest.wir_id == wir_id).first()
    if not wir:
        raise HTTPException(status_code=404, detail=f"WIR {wir_id} not found")

    # 2) Latest review (optional)
    review = (
        db.query(WIRReview)
        .filter(WIRReview.wir_id == wir_id)
        .order_by(desc(WIRReview.id))
        .first()
    )

    # 3) Build the XLSX
    try:
        xlsx_stream, xlsx_filename = build_wir_review_xlsx(wir, review)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Failed to generate Excel: {exc}")

    # 4) Gather photos + attachments
    photos = (
        db.query(WIRPhoto)
        .filter(WIRPhoto.wir_id == wir_id)
        .order_by(WIRPhoto.id.asc())
        .all()
    )

    attachment_fields = [
        ("Location", getattr(wir, "attachment_location", None)),
        ("Checklist", getattr(wir, "attachment_checklist", None)),
        ("Surveyor", getattr(wir, "attachment_surveyor", None)),
        ("Shop_Drawing", getattr(wir, "attachment_shop_drawing", None)),
        ("Test_Reports", getattr(wir, "attachment_test_reports", None)),
        ("Others", getattr(wir, "attachment_others", None)),
    ]

    # resolve to local files
    photo_files: list[tuple[str, str]] = []        # (zip_path, fs_path)
    attachment_files: list[tuple[str, str]] = []   # (zip_path, fs_path)

    for p in photos:
        fs = _resolve_to_fs(getattr(p, "file_path", None))
        if fs:
            name = os.path.basename(fs)
            photo_files.append((f"photos/{name}", fs))

    for label, val in attachment_fields:
        fs = _resolve_to_fs(val)
        if fs:
            base = os.path.basename(fs)
            attachment_files.append((f"attachments/{label}_{base}", fs))

    has_extras = bool(photo_files or attachment_files)

    # 5) If no extras, return Excel exactly like before
    if not has_extras:
        return StreamingResponse(
            xlsx_stream,
            media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            headers={
                "Content-Disposition": f'attachment; filename="{xlsx_filename}"',
                "Cache-Control": "no-store",
            },
        )

    # 6) Build ZIP in-memory
    zip_buf = io.BytesIO()
    with zipfile.ZipFile(zip_buf, mode="w", compression=zipfile.ZIP_DEFLATED) as z:
        # Excel
        z.writestr(xlsx_filename, xlsx_stream.getvalue())

        # Photos
        for zip_path, fs_path in photo_files:
            z.write(fs_path, arcname=zip_path)

        # Attachments
        for zip_path, fs_path in attachment_files:
            z.write(fs_path, arcname=zip_path)

        # Optional README
        ts = datetime.utcnow().strftime("%Y-%m-%d %H:%M UTC")
        readme = (
            f"WIR Export Package\n"
            f"------------------\n"
            f"MIR: {wir.mir_ser_no}\n"
            f"Revision: {wir.revision_no or 0}\n"
            f"Status: {wir.status}\n"
            f"Project: {wir.project_name or ''}\n"
            f"Contractor: {wir.contractor_name or ''}\n"
            f"Generated: {ts}\n"
        )
        z.writestr("README.txt", readme)

    zip_buf.seek(0)

    safe_mir = (wir.mir_ser_no or "WIR").replace("/", "_").replace("\\", "_").replace(" ", "_")
    zip_name = f"WIR_{safe_mir}_Rev{wir.revision_no or 0}.zip"

    return StreamingResponse(
        zip_buf,
        media_type="application/zip",
        headers={
            "Content-Disposition": f'attachment; filename="{zip_name}"',
            "Cache-Control": "no-store",
        },
    )

@router.get("/consultant/quality/wirs/{wir_id}/history", response_class=HTMLResponse, name="con_wir_history")
def con_wir_history(
    wir_id: int,
    request: Request,
    db: Session = Depends(get_db),
    current_user: User | None = Depends(get_current_user),  # keeps it consistent with your auth
):
    wir = db.query(WIRRequest).filter(WIRRequest.wir_id == wir_id).first()
    if not wir:
        return templates.TemplateResponse(
            "consultant/quality/wir_not_found.html",
            {"request": request, "wir_id": wir_id},
            status_code=404,
        )

    history = (
        db.query(WIRRevisionHistory)
        .filter(WIRRevisionHistory.wir_id == wir_id)
        .order_by(desc(WIRRevisionHistory.id))
        .all()
    )

    # Contractor owner (who submitted)
    contractor_user = None
    if wir.submitted_by_user_id:
        contractor_user = db.query(User).filter(User.id == wir.submitted_by_user_id).first()

    # Actor lookup (who performed each history event)
    actor_ids = sorted({h.actor_user_id for h in history if h.actor_user_id})
    actors = {}
    if actor_ids:
        for u in db.query(User).filter(User.id.in_(actor_ids)).all():
            actors[u.id] = u

    return templates.TemplateResponse(
        "consultant/quality/wir_history.html",
        {
            "request": request,
            "wir": wir,
            "contractor_user": contractor_user,
            "history": history,
            "actors": actors,
        },
    )