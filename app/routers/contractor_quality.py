# app/routers/contractor_quality.py
from datetime import date, datetime
from typing import List, Optional
import os, uuid
from urllib import request

from fastapi import APIRouter, Depends, Form, HTTPException, Request, UploadFile, File, status
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session
from sqlalchemy import exc

from app.db.session import get_db
from app.models.wir import WIRRequest  # <-- QOR removed
from app.models.wir_photo import WIRPhoto
from app.services.wir_history import record_wir_history
from app.models.user import User
from app.services.notifications import create_notification
from app.services.wir_sla import reset_wir_sla,refresh_wir_sla

# from app.models.quality_observation import QualityObservation  # <-- remove

templates = Jinja2Templates(directory="app/templates")
router = APIRouter(prefix="/contractor/quality", tags=["contractor-quality"])

# ---------- file uploads ----------
UPLOAD_DIR = os.path.join("app", "static", "uploads", "wir")
os.makedirs(UPLOAD_DIR, exist_ok=True)

ALLOWED_EXTS = {".pdf", ".doc", ".docx", ".xls", ".xlsx", ".png", ".jpg", ".jpeg"}
MAX_BYTES = 20 * 1024 * 1024  # 20MB

def _save_optional(file: UploadFile | None) -> Optional[str]:
    if not file or not getattr(file, "filename", None):
        return None
    _, ext = os.path.splitext(file.filename.lower())
    if ext not in ALLOWED_EXTS:
        raise HTTPException(status_code=400, detail=f"Unsupported file type: {ext}")
    data = file.file.read()
    if len(data) > MAX_BYTES:
        raise HTTPException(status_code=400, detail="File too large (max 20MB).")
    unique_name = f"{uuid.uuid4().hex}{ext}"
    dest_fs_path = os.path.join(UPLOAD_DIR, unique_name)
    with open(dest_fs_path, "wb") as out:
        out.write(data)
    return f"/static/uploads/wir/{unique_name}"

# ---------- pages ----------
@router.get("/", response_class=HTMLResponse, name="ctr_quality_home")
def ctr_quality_home(request: Request):
    return templates.TemplateResponse("contractor/quality/index.html", {"request": request})

@router.get("/wir/new", response_class=HTMLResponse, name="ctr_wir_new")
def ctr_wir_new(request: Request):
    return templates.TemplateResponse("contractor/quality/wir.html", {"request": request})

@router.post("/wir/new", name="ctr_wir_create")
def ctr_wir_create(
    request: Request,  # ✅ IMPORTANT: needed for session user_id/email

    mir_ser_no: str = Form(...),
    date_submitted: date = Form(..., alias="date"),
    cluster: Optional[str] = Form(None),
    project_name: str = Form(...),
    consultant: Optional[str] = Form(None),
    contractor_name: str = Form(...),

    # attachments
    attachment_location_file: UploadFile | None = File(None),
    attachment_checklist_file: UploadFile | None = File(None),
    attachment_surveyor_file: UploadFile | None = File(None),
    attachment_shop_drawing_file: UploadFile | None = File(None),
    attachment_test_reports_file: UploadFile | None = File(None),
    attachment_others_file: UploadFile | None = File(None),

    # photos
    photos: List[UploadFile] | None = File(None),

    # discipline
    discipline: Optional[List[str]] = Form(None),
    discipline_others_specify: Optional[str] = Form(None),

    # technical
    method_statement_no: Optional[str] = Form(None),
    itp_no: Optional[str] = Form(None),
    description_of_works: Optional[str] = Form(None),
    works_quantity: Optional[str] = Form(None),

    db: Session = Depends(get_db),
):
    loc_url  = _save_optional(attachment_location_file)
    chk_url  = _save_optional(attachment_checklist_file)
    srv_url  = _save_optional(attachment_surveyor_file)
    shp_url  = _save_optional(attachment_shop_drawing_file)
    tst_url  = _save_optional(attachment_test_reports_file)
    oth_url  = _save_optional(attachment_others_file)

    selected = set(discipline or [])
    civil = "Civil" in selected
    arch  = "Architectural" in selected
    mech  = "Mechanical" in selected
    elec  = "Electrical" in selected
    others_text = discipline_others_specify if ("Others" in selected) else None

    now = datetime.utcnow()

    # ✅ Option A: track contractor owner
    session_user_id = request.session.get("user_id")
    session_email = request.session.get("email")

    wir = WIRRequest(
        mir_ser_no=mir_ser_no,
        date_submitted=date_submitted,
        cluster=cluster,
        project_name=project_name,
        consultant=consultant,
        contractor_name=contractor_name,

        attachment_location=loc_url,
        attachment_checklist=chk_url,
        attachment_surveyor=srv_url,
        attachment_shop_drawing=shp_url,
        attachment_test_reports=tst_url,
        attachment_others=oth_url,

        discipline_civil=civil,
        discipline_architectural=arch,
        discipline_mechanical=mech,
        discipline_electrical=elec,
        discipline_others=others_text,

        method_statement_no=method_statement_no,
        itp_no=itp_no,
        description_of_works=description_of_works,
        works_quantity=works_quantity,

        status="Under Review",

        # ✅ keep string submitted_by as display fallback
        submitted_by=session_email,

        # ✅ new FK owner
        submitted_by_user_id=session_user_id,

        submission_timestamp=now,

        # SLA init
        last_action_at=now,
        elapsed_days=0,
        is_closed=False,
        closed_at=None,
        # revision_no defaults to 0
    )

    try:
        db.add(wir)
        db.commit()
        db.refresh(wir)

        # save photos (optional)
        if photos:
            _save_wir_photos(
                photos=photos,
                upload_dir=UPLOAD_DIR,
                wir_id=wir.wir_id,
                db=db,
                uploaded_by_role="CONTRACTOR",
            )
            db.commit()

        # ✅ Record history AFTER wir exists (wir_id available)
        record_wir_history(
            db=db,
            wir=wir,
            actor_user_id=session_user_id,
            actor_role="CONTRACTOR",
            action_type="SUBMIT",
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
        url="/contractor/quality/wir/new?success=1",
        status_code=status.HTTP_303_SEE_OTHER,
    )


def _save_wir_photos(
    photos: List[UploadFile] | None,
    upload_dir: str,
    wir_id: int,
    db: Session,
    uploaded_by_role: str = "CONTRACTOR",
):
    """
    Saves multiple image files and inserts rows into dbo.wir_photos.
    """
    if not photos:
        return

    os.makedirs(upload_dir, exist_ok=True)

    allowed_ctypes = {"image/jpeg", "image/png"}
    allowed_exts = {".jpg", ".jpeg", ".png"}
    saved = 0

    for f in photos:
        if not f or not getattr(f, "filename", None):
            continue

        ctype = (getattr(f, "content_type", "") or "").lower()
        _, ext = os.path.splitext(f.filename.lower())

        # accept if ctype OR ext looks like an image
        if (ctype not in allowed_ctypes) and (ext not in allowed_exts):
            continue

        base = os.path.basename(f.filename).replace(" ", "_")
        unique = uuid.uuid4().hex[:10]
        filename = f"wir_{wir_id}_photo_{saved+1:02d}_{unique}_{base}"

        dest_fs_path = os.path.join(upload_dir, filename)

        with open(dest_fs_path, "wb") as out:
            out.write(f.file.read())

        # ✅ store PUBLIC path (consistent with your attachments)
        public_url = f"/static/uploads/wir/{filename}"

        # ✅ set uploaded_at so it never inserts NULL
        db.add(WIRPhoto(
            wir_id=wir_id,
            uploaded_by_role=uploaded_by_role,
            file_path=public_url,
            file_name=base,
            uploaded_at=datetime.utcnow(),  # <<< THIS FIXES YOUR ERROR
        ))
        saved += 1


@router.post("/wir/{wir_id}/edit", name="ctr_wir_update")
def ctr_wir_update(
    wir_id: int,
    request: Request,

    mir_ser_no: str = Form(...),
    date_submitted: date = Form(..., alias="date"),
    cluster: Optional[str] = Form(None),
    project_name: str = Form(...),
    consultant: Optional[str] = Form(None),
    contractor_name: str = Form(...),

    # attachments
    attachment_location_file: UploadFile | None = File(None),
    attachment_checklist_file: UploadFile | None = File(None),
    attachment_surveyor_file: UploadFile | None = File(None),
    attachment_shop_drawing_file: UploadFile | None = File(None),
    attachment_test_reports_file: UploadFile | None = File(None),
    attachment_others_file: UploadFile | None = File(None),

    # discipline
    discipline: Optional[List[str]] = Form(None),
    discipline_others_specify: Optional[str] = Form(None),

    # technical
    method_statement_no: Optional[str] = Form(None),
    itp_no: Optional[str] = Form(None),
    description_of_works: Optional[str] = Form(None),
    works_quantity: Optional[str] = Form(None),

    db: Session = Depends(get_db),
):
    wir = db.query(WIRRequest).filter(WIRRequest.wir_id == wir_id).first()
    if not wir:
        raise HTTPException(status_code=404, detail="WIR not found")

    # Save new attachments ONLY if provided (otherwise keep existing links)
    def keep_or_new(existing: str | None, f: UploadFile | None):
        new_url = _save_optional(f)
        return new_url if new_url else existing

    wir.attachment_location     = keep_or_new(wir.attachment_location, attachment_location_file)
    wir.attachment_checklist    = keep_or_new(wir.attachment_checklist, attachment_checklist_file)
    wir.attachment_surveyor     = keep_or_new(wir.attachment_surveyor, attachment_surveyor_file)
    wir.attachment_shop_drawing = keep_or_new(wir.attachment_shop_drawing, attachment_shop_drawing_file)
    wir.attachment_test_reports = keep_or_new(wir.attachment_test_reports, attachment_test_reports_file)
    wir.attachment_others       = keep_or_new(wir.attachment_others, attachment_others_file)

    selected = set(discipline or [])
    wir.discipline_civil          = "Civil" in selected
    wir.discipline_architectural  = "Architectural" in selected
    wir.discipline_mechanical     = "Mechanical" in selected
    wir.discipline_electrical     = "Electrical" in selected
    wir.discipline_others         = discipline_others_specify if ("Others" in selected) else None

    # Update base fields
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
    wir.revision_no = int((wir.revision_no or 0) + 1)
    wir.status = "Under Review"
    wir.submission_timestamp = datetime.utcnow()

    try:
        db.commit()
    except exc.SQLAlchemyError as e:
        db.rollback()
        raise HTTPException(status_code=500, detail=f"DB error: {getattr(e, 'orig', e)}")

    return RedirectResponse(
        url=f"/contractor/quality/wir/{wir_id}/edit?success=1",
        status_code=status.HTTP_303_SEE_OTHER,
    )


