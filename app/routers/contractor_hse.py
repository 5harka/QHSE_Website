import os
import uuid
from datetime import datetime, date, timezone, time
from io import BytesIO
from operator import or_
from pathlib import Path
from PIL import Image
from typing import Optional

from fastapi import APIRouter, Request, Depends, HTTPException
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy import func, and_
from sqlalchemy.orm import Session
from starlette.responses import FileResponse
from app.db.session import get_db
from app.models.building_safety_checklist import BuildingSafetyChecklist
from app.models.chlorine_building_checklist import ChlorineBuildingChecklist
from app.models.compressed_gas_checklist import CompressedGasChecklist
from app.models.construction_project_checklist import ConstructionProjectChecklist
from app.models.electricity_rooms_checklist import ElectricityRoomsChecklist
from app.models.elevator_safety_checklist import ElevatorSafetyChecklist
from app.models.emergency_exits_checklist import EmergencyExitsChecklist
from app.models.excavation_trenches_checklist import ExcavationTrenchesChecklist
from app.models.fire_alarm_equipment_checklist import FireAlarmEquipmentChecklist
from app.models.fixed_crane_checklist import FixedCraneChecklist
from app.models.forklift_checklist import ForkliftChecklist
from app.models.housekeeping_checklist import HousekeepingChecklist
from app.models.laboratory_checklist import LaboratoryChecklist
from app.models.ladders_checklist import LaddersChecklist
from app.models.machinery_equipment_checklist import MachineryEquipmentChecklist
from app.models.mobile_cranes_checklist import MobileCranesChecklist
from app.models.scaffolding_safety_checklist import ScaffoldingSafetyChecklist
from app.models.standby_generator_checklist import StandbyGeneratorChecklist
from app.models.user import User
from app.models.vehicle_safety_checklist import VehicleSafetyChecklist
from app.models.warehouse_safety_checklist import WarehouseSafetyChecklist
from app.models.welding_cutting_checklist import WeldingCuttingChecklist

from app.routers.consultant_hse import _get, _get_bool, _get_int, _pick_yna, _parse_date, _get_val, _norm_approval, \
    _days_between, _ensure_aware, _get_choice, _static_safe_path, _cpc_bases
from app.models.consultant_accident_report import ConsultantAccidentReport
from app.models.consultant_hsse_evaluation import ConsultantHSSEEvaluation
from app.models.chemical_material_safety_checklist import ChemicalMaterialSafetyChecklist
from app.routers.consultant_hse import _get_date, _get_time, get_bool
from app.services.auth import get_current_contractor, get_username_for_audit
from app.services.export_accident_report import export_accident_report_docx
from app.services.export_chlorine_building_checklist import export_chlorine_building_checklist_to_word
from app.services.export_compressed_gas_checklist import export_compressed_gas_checklist_to_word
from app.services.export_excavation_mailmerge import export_excavation_trenches_checklist_to_word
from app.services.export_fire_alarm_equipment_checklist import export_fire_alarm_equipment_checklist_to_word
from app.services.export_housekeeping_checklist import export_housekeeping_checklist_to_word
from app.services.hse_common import create_hse_record, list_for_contractor, close_hse_record

templates = Jinja2Templates(directory="app/templates")
router = APIRouter(prefix="/contractor/hse", tags=["contractor-hse"])

#small helpers
def _get_user_safe(request: Request):
    return request.scope.get("user")

UPLOAD_ROOT = Path("app/static/uploads/hse")  # ✅ one root for all HSE modules
ALLOWED_EXT = {".jpg", ".jpeg", ".png", ".webp"}




def _safe_ext(filename: str) -> str | None:
    ext = Path(filename).suffix.lower()
    if ext in {".png", ".jpg", ".jpeg", ".webp"}:
        return ext
    return None

def _save_upload_image(upload, module_slug: str, rec_id: int, which: str) -> str | None:
    """
    Saves upload to:
      app/static/uploads/hse/<module_slug>/<rec_id>/<which>_<uuid>.<ext>

    Returns DB path relative to app/static:
      uploads/hse/<module_slug>/<rec_id>/<filename>

    ✅ If upload is WEBP, it is converted to PNG (or JPG if you prefer) before saving,
    so DB never stores WEBP.
    """
    if not upload:
        return None

    filename = getattr(upload, "filename", None)
    if not filename:
        return None

    ext = _safe_ext(filename)  # your existing helper (make sure it allows .webp)
    if not ext:
        return None

    ctype = getattr(upload, "content_type", "") or ""
    if ctype and not ctype.startswith("image/"):
        return None

    # ✅ normalize module_slug to be safe as a folder name
    module_slug = (module_slug or "").strip().lower().replace(" ", "-")
    module_slug = "".join(ch for ch in module_slug if ch.isalnum() or ch in {"-", "_"})

    folder = UPLOAD_ROOT / module_slug / str(rec_id)
    folder.mkdir(parents=True, exist_ok=True)

    fileobj = getattr(upload, "file", None)
    if not fileobj:
        return None

    raw = fileobj.read()
    if not raw:
        return None

    is_webp = (ext.lower() == ".webp") or (ctype.lower() == "image/webp")

    # ✅ If WEBP → convert to PNG (recommended)
    if is_webp:
        try:
            im = Image.open(BytesIO(raw))
            im.load()

            out_ext = ".png"  # change to ".jpg" if you want
            fname = f"{which}_{uuid.uuid4().hex}{out_ext}"
            abs_path = folder / fname

            # PNG supports transparency; JPG needs RGB
            if out_ext == ".jpg":
                if im.mode in ("RGBA", "LA"):
                    bg = Image.new("RGB", im.size, (255, 255, 255))
                    bg.paste(im, mask=im.split()[-1])
                    im = bg
                else:
                    im = im.convert("RGB")
                im.save(abs_path, format="JPEG", quality=92, optimize=True)
            else:
                # PNG
                if im.mode not in ("RGB", "RGBA"):
                    im = im.convert("RGBA")
                im.save(abs_path, format="PNG", optimize=True)

            return f"uploads/hse/{module_slug}/{rec_id}/{fname}"

        except Exception:
            # If conversion fails, reject to avoid storing a WEBP that breaks export
            return None

    # ✅ Non-WEBP → save as-is
    fname = f"{which}_{uuid.uuid4().hex}{ext.lower()}"
    abs_path = folder / fname

    with abs_path.open("wb") as f:
        f.write(raw)

    return f"uploads/hse/{module_slug}/{rec_id}/{fname}"




# ---------------------------------------------------------------------------
# HSE HOME
# ---------------------------------------------------------------------------
@router.get("/", response_class=HTMLResponse, name="ctr_hse_home")
def ctr_hse_home(request: Request):
    return templates.TemplateResponse(
        "contractor/hse/index.html",
        {
            "request": request,
            "user": _get_user_safe(request),
        },
    )
@router.get(
    "/reports/excel",
    response_class=HTMLResponse,
    name="ctr_hse_reports_excel_index",
)
def ctr_hse_reports_excel_index(request: Request):
    """
    Placeholder view for Contractor Monthly HSE Reports.
    This exists to satisfy url_for('ctr_hse_reports_excel_index') in templates.
    Later you can replace this with the real table / export view.
    """
    return HTMLResponse(
        """
        <html>
          <head><title>Contractor • Monthly HSE Reports</title></head>
          <body style="font-family: sans-serif; background:#f9fafb; padding:2rem;">
            <h1>Contractor Monthly HSE Reports</h1>
            <p>This page is not implemented yet. Please contact the HSE team if you need access.</p>
          </body>
        </html>
        """
    )

# ---------------------------------------------------------------------------
# HSSE PERFORMANCE EVALUATIONS (READ-ONLY LIST FOR CONTRACTOR)
# ---------------------------------------------------------------------------
@router.get("/hsse-evaluation", response_class=HTMLResponse, name="ctr_hsse_eval_index")
def ctr_hsse_eval_index(request: Request, db: Session = Depends(get_db)):
    """
    Read-only list of HSSE evaluations for contractors.
    Currently shows all evaluations; later can be filtered by logged-in contractor.
    """

    query = (
        db.query(ConsultantHSSEEvaluation)
        .order_by(ConsultantHSSEEvaluation.created_at.desc())
    )

    # 🔒 LATER: filter by logged-in contractor
    # current_user = _get_user_safe(request)
    # if current_user and getattr(current_user, "contractor_name", None):
    #     query = query.filter(
    #         ConsultantHSSEEvaluation.contractor_name == current_user.contractor_name
    #     )

    raw_evals = query.all()
    now = datetime.utcnow()

    rows = []
    for ev in raw_evals:
        intake_date = ev.created_at
        days_passed = (now - intake_date).days if intake_date else None

        days_consultant = None
        if hasattr(ev, "consultant_received_at") and ev.consultant_received_at:
            days_consultant = (now - ev.consultant_received_at).days

        days_contractor = None
        if hasattr(ev, "contractor_received_at") and ev.contractor_received_at:
            days_contractor = (now - ev.contractor_received_at).days

        action_by_name = None
        if hasattr(ev, "action_by_user") and ev.action_by_user:
            action_by_name = ev.action_by_user.name
        elif hasattr(ev, "action_by") and ev.action_by:
            action_by_name = ev.action_by

        rows.append(
            {
                "evaluation": ev,
                "intake_date": intake_date.strftime("%Y-%m-%d") if intake_date else None,
                "days_passed": days_passed,
                "days_consultant": days_consultant,
                "days_contractor": days_contractor,
                "action_by_name": action_by_name,
            }
        )

    return templates.TemplateResponse(
        "contractor/hse/hsse_evaluation_list.html",
        {
            "request": request,
            "user": _get_user_safe(request),
            "evaluations": rows,
        },
    )

# =========================
# OTHER CHECKLISTS – STUB ROUTES
# (just to satisfy url_for and avoid 500s)
# You can fill them with real tables later.
# =========================
















# ---------------------------------------------------------------------------
# ACCIDENT REPORT – CONTRACTOR SIDE (USES SHARED CONSULTANT TEMPLATES)
# ---------------------------------------------------------------------------

def _build_accident_row_for_ctr(x: ConsultantAccidentReport):
    """
    Build the dict structure used by consultant/hse/accident_list.html
    for the contractor side (role='contractor').
    """
    # Follow-up pill from approval_status
    fu = (x.approval_status or "").upper()
    if fu == "APPROVED":
        fu_cls, fu_label = "bg-green-100 text-green-700", "Approved"
    elif fu in ("APPROVED_WITH_COMMENTS", "APPROVED WITH COMMENTS", "APPROVED_WITH_COMMENT"):
        fu_cls, fu_label = "bg-blue-100 text-blue-700", "Approved with comments"
    elif fu == "REJECTED":
        fu_cls, fu_label = "bg-red-100 text-red-700", "Rejected"
    else:
        fu_cls, fu_label = "bg-gray-100 text-gray-700", "Under Review"

    # Intake date (prefer incident date, else created_at)
    intake = x.date_of_incident or x.created_at

    if isinstance(intake, datetime):
        intake_str = intake.date().isoformat()
        intake_date = intake.date()
    elif isinstance(intake, date):
        intake_str = intake.isoformat()
        intake_date = intake
    else:
        intake_str = None
        intake_date = None

    now_date = datetime.utcnow().date()
    days_passed = (now_date - intake_date).days if intake_date else None

    # Normalize role
    raw_role = x.role or getattr(getattr(x, "user", None), "role", None) or "CONTRACTOR"
    row_role = str(raw_role).upper()

    return {
        "item": x,
        "fu_cls": fu_cls,
        "fu_label": fu_label,
        "comment": x.approval_comments or "",
        "intake_date": intake_str,
        "days_passed": days_passed,
        "action_by_name": x.action_by or "—",
        "access": (x.access or "PUBLIC").upper(),
        "role": row_role,
    }


@router.get("/accidents", response_class=HTMLResponse, name="ctr_accident_index")
def ctr_accident_index(
    request: Request,
    db: Session = Depends(get_db),
    user = Depends(get_current_contractor),
):
    """
    Contractor view of accident reports.
    Shows only PUBLIC records, split into:
      - contractor_rows  (top)
      - consultant_rows (bottom)
    Uses shared consultant/hse/accident_list.html template.
    """
    q = (
        db.query(ConsultantAccidentReport)
        .filter(
            or_(
                ConsultantAccidentReport.access == None,  # noqa: E711
                ConsultantAccidentReport.access == "PUBLIC",
            )
        )
        .order_by(ConsultantAccidentReport.created_at.desc())
    )

    items = q.all()

    contractor_rows = []
    consultant_rows = []

    for x in items:
        row = _build_accident_row_for_ctr(x)
        if row["role"] == "CONTRACTOR":
            contractor_rows.append(row)
        else:
            consultant_rows.append(row)

    return templates.TemplateResponse(
        "consultant/hse/accident_list.html",
        {
            "request": request,
            "role": "contractor",
            "rows": contractor_rows + consultant_rows,  # optional, for debugging
            "contractor_rows": contractor_rows,
            "consultant_rows": consultant_rows,
            "user": user,
        },
    )



@router.get("/accidents/new", response_class=HTMLResponse, name="ctr_accident_new")
def ctr_accident_new(
    request: Request,
    user = Depends(get_current_contractor),
):
    """
    Show empty accident form for contractor.
    Hides consultant approval section in the template.
    """
    return templates.TemplateResponse(
        "consultant/hse/accident_form.html",
        {
            "request": request,
            "role": "contractor",
            "item": None,
            "record": None,
            "user": user,
            "show_consultant_approval": False,
        },
    )


@router.post("/accidents/new", name="ctr_accident_create")
async def ctr_accident_create(
    request: Request,
    db: Session = Depends(get_db),
    user = Depends(get_current_contractor),
):
    """
    Create a new accident report from contractor form.
    Explicitly sets role='CONTRACTOR' so DB column is NOT NULL.
    """
    form = await request.form()

    item = ConsultantAccidentReport(
        # 1) Site & Parties
        report_ref=_get(form, "report_ref"),
        project_name=_get(form, "project_name"),
        project_no=_get(form, "project_no"),
        contractor=_get(form, "contractor"),

        # Department
        department=_get(form, "department"),
        department_other=_get(form, "department_other"),

        # 2) Incident Date, Time & Location
        date_of_incident=_get_date(form, "date_of_incident"),
        # incident_day NOT in model -> don't set
        start_time=_get_time(form, "start_time"),
        end_time=_get_time(form, "end_time"),
        street=_get(form, "street"),
        district=_get(form, "district"),
        city=_get(form, "city"),
        location=_get(form, "location"),
        time_of_incident=None,  # legacy field

        # 3) Incident Type
        incident_type=_get(form, "incident_type"),
        incident_type_other=_get(form, "incident_type_other"),

        # 4) Description, Reasons & Impact
        accident_description=_get(form, "accident_description"),
        immediate_cause=_get(form, "immediate_cause"),
        underlying_cause=None,
        injury_nature=None,
        body_part_affected=None,
        property_damage=None,
        impact=_get(form, "impact"),

        # 5) Human Losses – person 1
        severity=_get(form, "severity"),
        job_title=_get(form, "job_title"),
        nationality=_get(form, "nationality"),
        id_number=_get(form, "id_number"),
        human_loss_name=_get(form, "human_loss_name"),

        # person 2
        severity_2=_get(form, "severity_2"),
        job_title_2=_get(form, "job_title_2"),
        nationality_2=_get(form, "nationality_2"),
        id_number_2=_get(form, "id_number_2"),
        human_loss_name_2=_get(form, "human_loss_name_2"),

        # person 3
        severity_3=_get(form, "severity_3"),
        job_title_3=_get(form, "job_title_3"),
        nationality_3=_get(form, "nationality_3"),
        id_number_3=_get(form, "id_number_3"),
        human_loss_name_3=_get(form, "human_loss_name_3"),

        # 6) Financial Losses & Control Measures
        financial_losses=_get(form, "financial_losses"),
        control_measures=_get(form, "control_measures"),

        # 7) Involved Entities
        involved_civil_defense=_get_bool(form, "involved_civil_defense"),
        involved_red_crescent=_get_bool(form, "involved_red_crescent"),
        involved_police=_get_bool(form, "involved_police"),
        involved_traffic=_get_bool(form, "involved_traffic"),
        involved_other=_get(form, "involved_other"),

        # 8) Report Type
        report_type=_get(form, "report_type"),

        # 9) Reporter (Contractor)
        reported_by_name=_get(form, "reported_by_name"),
        reported_by_signature_data=_get(form, "reported_by_signature_data"),
        reported_by_date=_get_date(form, "reported_by_date"),

        # Access & status – contractor records are always PUBLIC and OPEN
        access="PUBLIC",
        record_status="OPEN",
        status="OPEN",
        is_closed=False,
        closed_at=None,

        # Audit / ownership
        role="CONTRACTOR",
        action_by=get_username_for_audit(request, db=db),
        user_id=getattr(user, "id", None),
    )

    db.add(item)
    db.commit()
    db.refresh(item)

    return RedirectResponse(
        request.url_for("ctr_accident_index"),
        status_code=303,
    )


@router.get("/accidents/{acc_id}", response_class=HTMLResponse, name="ctr_accident_detail")
def ctr_accident_detail(
    acc_id: int,
    request: Request,
    db: Session = Depends(get_db),
    user = Depends(get_current_contractor),
):
    """
    View/edit contractor accident report.
    """
    item = db.query(ConsultantAccidentReport).get(acc_id)
    if not item:
        raise HTTPException(status_code=404, detail="Accident report not found")

    # Optional security:
    # if item.role != "CONTRACTOR" or (item.user_id and item.user_id != getattr(user, "id", None)):
    #     raise HTTPException(status_code=403, detail="Not allowed to edit this record")

    return templates.TemplateResponse(
        "consultant/hse/accident_form.html",
        {
            "request": request,
            "role": "contractor",
            "item": item,
            "record": item,
            "user": user,
            "show_consultant_approval": False,
        },
    )


@router.post("/accidents/{acc_id}", name="ctr_accident_update")
async def ctr_accident_update(
    acc_id: int,
    request: Request,
    db: Session = Depends(get_db),
    user = Depends(get_current_contractor),
):
    """
    Update contractor accident report.
    Contractor cannot change consultant approval or closed/open status.
    """
    item = db.query(ConsultantAccidentReport).get(acc_id)
    if not item:
        raise HTTPException(status_code=404, detail="Accident report not found")

    form = await request.form()

    # 1) Site & Parties
    item.report_ref = _get(form, "report_ref")
    item.project_name = _get(form, "project_name")
    item.project_no = _get(form, "project_no")
    item.contractor = _get(form, "contractor")

    # Department
    item.department = _get(form, "department")
    item.department_other = _get(form, "department_other")

    # 2) Incident Date, Time & Location
    item.date_of_incident = _get_date(form, "date_of_incident")
    # item.incident_day = _get(form, "incident_day")  # not in model
    item.start_time = _get_time(form, "start_time")
    item.end_time = _get_time(form, "end_time")
    item.street = _get(form, "street")
    item.district = _get(form, "district")
    item.city = _get(form, "city")
    item.location = _get(form, "location")

    # 3) Incident Type
    item.incident_type = _get(form, "incident_type")
    item.incident_type_other = _get(form, "incident_type_other")

    # 4) Description, Reasons & Impact
    item.accident_description = _get(form, "accident_description")
    item.immediate_cause = _get(form, "immediate_cause")
    item.impact = _get(form, "impact")

    # 5) Human Losses
    item.severity = _get(form, "severity")
    item.job_title = _get(form, "job_title")
    item.nationality = _get(form, "nationality")
    item.id_number = _get(form, "id_number")
    item.human_loss_name = _get(form, "human_loss_name")

    item.severity_2 = _get(form, "severity_2")
    item.job_title_2 = _get(form, "job_title_2")
    item.nationality_2 = _get(form, "nationality_2")
    item.id_number_2 = _get(form, "id_number_2")
    item.human_loss_name_2 = _get(form, "human_loss_name_2")

    item.severity_3 = _get(form, "severity_3")
    item.job_title_3 = _get(form, "job_title_3")
    item.nationality_3 = _get(form, "nationality_3")
    item.id_number_3 = _get(form, "id_number_3")
    item.human_loss_name_3 = _get(form, "human_loss_name_3")

    # 6) Financial Losses & Control Measures
    item.financial_losses = _get(form, "financial_losses")
    item.control_measures = _get(form, "control_measures")

    # 7) Involved Entities
    item.involved_civil_defense = _get_bool(form, "involved_civil_defense")
    item.involved_red_crescent = _get_bool(form, "involved_red_crescent")
    item.involved_police = _get_bool(form, "involved_police")
    item.involved_traffic = _get_bool(form, "involved_traffic")
    item.involved_other = _get(form, "involved_other")

    # 8) Report Type
    item.report_type = _get(form, "report_type")

    # 9) Reporter
    item.reported_by_name = _get(form, "reported_by_name")
    item.reported_by_signature_data = _get(form, "reported_by_signature_data")
    item.reported_by_date = _get_date(form, "reported_by_date")

    # Access – contractor records stay PUBLIC
    item.access = "PUBLIC"
    item.role = "CONTRACTOR"

    # Audit
    item.action_by = get_username_for_audit(request, db=db)
    item.updated_at = datetime.utcnow()

    db.commit()
    db.refresh(item)

    return RedirectResponse(
        request.url_for("ctr_accident_index"),
        status_code=303,
    )


@router.get("/accidents/{acc_id}/export", name="ctr_accident_export")
def ctr_accident_export(
    acc_id: int,
    db: Session = Depends(get_db),
    user = Depends(get_current_contractor),
):
    """
    Export accident report from contractor side using the same DOCX template.
    """
    item = db.query(ConsultantAccidentReport).get(acc_id)
    if not item:
        raise HTTPException(status_code=404, detail="Accident report not found")

    out_path = export_accident_report_docx(item)
    return FileResponse(
        out_path,
        filename=f"Accident_Report_{item.report_ref or item.id}.docx",
        media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    )

# -----------------------------------------------
# Chemical Material Safety Checklist (CMSC) – CONTRACTOR
# -----------------------------------------------

def _build_cmsc_row_for_ctr(r: ChemicalMaterialSafetyChecklist):
    """
    Build a row dict for the contractor CMSC list table.
    """
    intake = r.created_at
    now = datetime.utcnow()
    days_passed = (now - intake).days if intake else None

    return {
        "record": r,
        "intake_date": intake.strftime("%Y-%m-%d") if intake else None,
        "days_passed": days_passed,
        "action_by_name": getattr(r, "action_by", None),
        "record_status": r.record_status or "OPEN",
        "access": (r.access or "PUBLIC").upper(),
        "role": (r.role or "CONTRACTOR").upper(),
    }


@router.get("/chemical-safety", response_class=HTMLResponse, name="ctr_cmsc_index")
def ctr_cmsc_index(
    request: Request,
    db: Session = Depends(get_db),
    user=Depends(get_current_contractor),
):
    me_id = getattr(user, "id", None)

    records = (
        db.query(ChemicalMaterialSafetyChecklist)
        .order_by(ChemicalMaterialSafetyChecklist.created_at.desc())
        .all()
    )

    today = date.today()
    contractor_rows = []
    consultant_rows = []

    for ev in records:
        intake = ev.checklist_date or ev.created_at
        intake_date_obj = intake.date() if hasattr(intake, "date") else intake

        intake_str = intake_date_obj.strftime("%Y-%m-%d") if intake_date_obj else None

        # ✅ BSC days passed logic (open/close aware)
        elapsed = getattr(ev, "elapsed_days", None)
        elapsed = int(elapsed) if elapsed is not None else 0

        opened_at = getattr(ev, "opened_at", None)
        is_closed = bool(getattr(ev, "is_closed", False)) or ((ev.record_status or "").upper() == "CLOSED")

        open_days = 0
        if not is_closed:
            if opened_at and hasattr(opened_at, "date"):
                open_days = (today - opened_at.date()).days
            else:
                fallback_start = ev.checklist_date or (ev.created_at.date() if getattr(ev, "created_at", None) else None)
                if fallback_start:
                    open_days = (today - fallback_start).days

        if open_days < 0:
            open_days = 0

        days_passed = elapsed + open_days if (elapsed is not None) else (open_days if open_days else None)

        row = {
            "record": ev,
            "intake_date": intake_str,
            "days_passed": days_passed,
            "action_by_name": getattr(ev, "action_by", None),
            "record_status": (ev.record_status or "OPEN").upper(),
            "access": (ev.access or "PUBLIC").upper(),
            "status": ev.status or "Under Review",
            "role": (ev.role or "CONSULTANT").upper(),
        }

        role = row["role"]
        access = row["access"]
        owner_id = getattr(ev, "user_id", None)

        if role == "CONTRACTOR":
            # ✅ Contractor sees ONLY his own contractor records (editable)
            if owner_id == me_id:
                contractor_rows.append(row)
        else:
            # ✅ Contractor sees consultant PUBLIC records only (view)
            if access == "PUBLIC":
                consultant_rows.append(row)

    return templates.TemplateResponse(
        "consultant/hse/cmsc_list.html",
        {
            "request": request,
            "user": user,
            "role": "contractor",
            "contractor_rows": contractor_rows,
            "consultant_rows": consultant_rows,
        },
    )

@router.get("/chemical-safety/new", response_class=HTMLResponse, name="ctr_cmsc_new")
def ctr_cmsc_new(request: Request, user=Depends(get_current_contractor)):
    return templates.TemplateResponse(
        "consultant/hse/cmsc_form.html",
        {"request": request, "record": None, "user": user, "role": "contractor", "read_only": False},
    )


@router.get("/chemical-safety/{rec_id}", response_class=HTMLResponse, name="ctr_cmsc_detail")
def ctr_cmsc_detail(
    rec_id: int,
    request: Request,
    db: Session = Depends(get_db),
    user=Depends(get_current_contractor),
):
    rec = db.query(ChemicalMaterialSafetyChecklist).get(rec_id)
    if not rec:
        raise HTTPException(status_code=404, detail="Checklist not found")

    me_id = getattr(user, "id", None)
    rec_role = (rec.role or "CONSULTANT").upper()
    rec_access = (rec.access or "PUBLIC").upper()
    rec_owner_id = getattr(rec, "user_id", None)

    if rec_role == "CONTRACTOR":
        # edit only if mine
        if rec_owner_id != me_id:
            raise HTTPException(status_code=403, detail="Not allowed")
        read_only = False
    else:
        # view-only consultant PUBLIC
        if rec_access != "PUBLIC":
            raise HTTPException(status_code=403, detail="Not allowed")
        read_only = True

    return templates.TemplateResponse(
        "consultant/hse/cmsc_form.html",
        {
            "request": request,
            "record": rec,
            "user": user,
            "role": "contractor",
            "read_only": read_only,
        },
    )



@router.post("/chemical-safety/new", name="ctr_cmsc_create")
async def ctr_cmsc_create(
    request: Request,
    db: Session = Depends(get_db),
    user=Depends(get_current_contractor),
):
    form = await request.form()

    rec = ChemicalMaterialSafetyChecklist(
        sector=form.get("sector") or None,
        wds_or_cbu=form.get("wds_or_cbu") or None,
        site=form.get("site") or None,
        supervision=form.get("supervision") or None,
        operator=form.get("operator") or None,
        address=form.get("address") or None,
        crew_total=form.get("crew_total") or None,
        checklist_date=_parse_date(form.get("checklist_date")),

        # 14 items
        **{f"i{i}": _pick_yna(form, f"i{i}") for i in range(1, 15)},

        inspector_name=form.get("inspector_name") or None,
        inspector_title=form.get("inspector_title") or None,
        inspector_date=_parse_date(form.get("inspector_date")),
        inspector_signature_data=form.get("inspector_signature_data") or None,

        site_resp_name=form.get("site_resp_name") or None,
        site_resp_title=form.get("site_resp_title") or None,
        site_resp_date=_parse_date(form.get("site_resp_date")),
        site_resp_signature_data=form.get("site_resp_signature_data") or None,

        # photo comments
        before_photo_comment=form.get("before_photo_comment") or None,
        after_photo_comment=form.get("after_photo_comment") or None,

        # BSC contractor rule
        access="PUBLIC",
        record_status="OPEN",
        role="CONTRACTOR",
        status="Under Review",
        approval_status="UNDER_REVIEW",
        is_closed=False,
        closed_at=None,
        created_at=datetime.utcnow(),
        action_by=get_username_for_audit(request, db=db),
    )

    rec.user_id = getattr(user, "id", None)

    db.add(rec)
    db.commit()
    db.refresh(rec)

    # ✅ save uploaded photos (BSC pattern)
    before_upload = form.get("before_photo")
    after_upload = form.get("after_photo")

    before_path = _save_upload_image(before_upload, "cmsc", rec.id, "before")
    after_path = _save_upload_image(after_upload, "cmsc", rec.id, "after")

    if before_path:
        rec.before_photo_path = before_path
    if after_path:
        rec.after_photo_path = after_path

    if before_path or after_path:
        db.add(rec)
        db.commit()

    return RedirectResponse(url=request.url_for("ctr_cmsc_index"), status_code=303)


@router.post("/chemical-safety/{rec_id}", name="ctr_cmsc_update")
async def ctr_cmsc_update(
    rec_id: int,
    request: Request,
    db: Session = Depends(get_db),
    user=Depends(get_current_contractor),
):
    rec = db.query(ChemicalMaterialSafetyChecklist).get(rec_id)
    if not rec:
        raise HTTPException(status_code=404, detail="Checklist not found")

    if (rec.role or "CONSULTANT").upper() != "CONTRACTOR":
        raise HTTPException(status_code=403, detail="Not allowed")

    me_id = getattr(user, "id", None)
    if getattr(rec, "user_id", None) != me_id:
        raise HTTPException(status_code=403, detail="Not allowed")

    if rec.is_closed or (rec.record_status or "").upper() == "CLOSED":
        raise HTTPException(status_code=403, detail="Record is closed")

    form = await request.form()

    rec.sector = form.get("sector") or None
    rec.wds_or_cbu = form.get("wds_or_cbu") or None
    rec.site = form.get("site") or None
    rec.supervision = form.get("supervision") or None
    rec.operator = form.get("operator") or None
    rec.address = form.get("address") or None
    rec.crew_total = form.get("crew_total") or None
    rec.checklist_date = _parse_date(form.get("checklist_date"))

    for i in range(1, 15):
        setattr(rec, f"i{i}", _pick_yna(form, f"i{i}"))

    rec.inspector_name = form.get("inspector_name") or None
    rec.inspector_title = form.get("inspector_title") or None
    rec.inspector_date = _parse_date(form.get("inspector_date"))
    rec.inspector_signature_data = form.get("inspector_signature_data") or None

    rec.site_resp_name = form.get("site_resp_name") or None
    rec.site_resp_title = form.get("site_resp_title") or None
    rec.site_resp_date = _parse_date(form.get("site_resp_date"))
    rec.site_resp_signature_data = form.get("site_resp_signature_data") or None

    rec.before_photo_comment = form.get("before_photo_comment") or None
    rec.after_photo_comment = form.get("after_photo_comment") or None

    # contractor cannot change these
    rec.access = "PUBLIC"

    # ✅ uploads (overwrite only if new file provided)
    before_upload = form.get("before_photo")
    after_upload = form.get("after_photo")

    before_path = _save_upload_image(before_upload, "cmsc", rec.id, "before")
    after_path = _save_upload_image(after_upload, "cmsc", rec.id, "after")

    if before_path:
        rec.before_photo_path = before_path
    if after_path:
        rec.after_photo_path = after_path

    rec.action_by = get_username_for_audit(request, db=db)
    rec.updated_at = datetime.utcnow()

    db.add(rec)
    db.commit()

    return RedirectResponse(url=request.url_for("ctr_cmsc_index"), status_code=303)


@router.get("/chemical-safety/{rec_id}/photo/{which}", name="ctr_cmsc_photo")
def ctr_cmsc_photo(
    rec_id: int,
    which: str,
    request: Request,
    db: Session = Depends(get_db),
    user=Depends(get_current_contractor),
):
    me_id = getattr(user, "id", None)

    rec = db.query(ChemicalMaterialSafetyChecklist).get(rec_id)
    if not rec:
        raise HTTPException(status_code=404, detail="Checklist not found")

    rec_role = (rec.role or "CONSULTANT").upper()
    rec_access = (rec.access or "PUBLIC").upper()
    owner_id = getattr(rec, "user_id", None)

    if rec_role == "CONTRACTOR":
        if owner_id != me_id:
            raise HTTPException(status_code=403, detail="Not allowed")
    else:
        if rec_access != "PUBLIC":
            raise HTTPException(status_code=403, detail="Not allowed")

    rel = rec.before_photo_path if which == "before" else rec.after_photo_path
    if not rel:
        raise HTTPException(status_code=404, detail="No image")

    abs_path = Path("app/static") / rel
    if not abs_path.exists():
        raise HTTPException(status_code=404, detail="Missing file")

    return FileResponse(abs_path)

# -------------------------------
# Building Safety Checklist (BSC) — Contractor
# -------------------------------

def _pick(form, name):
    v = form.get(name)
    return v if v in ("YES", "NO", "NA") else None


@router.get("/building-safety", response_class=HTMLResponse, name="ctr_bsc_index")
def ctr_bsc_index(
    request: Request,
    db: Session = Depends(get_db),
    user=Depends(get_current_contractor),
):
    me_id = getattr(user, "id", None)

    records = (
        db.query(BuildingSafetyChecklist)
        .order_by(BuildingSafetyChecklist.created_at.desc())
        .all()
    )

    today = date.today()
    contractor_rows = []
    consultant_rows = []

    for ev in records:
        intake = ev.checklist_date or ev.created_at
        intake_date_obj = intake.date() if hasattr(intake, "date") else intake

        if intake_date_obj:
            intake_str = intake_date_obj.strftime("%Y-%m-%d")
        else:
            intake_str = None

        # ✅ NEW DAYS PASSED LOGIC (open/close aware)
        elapsed = getattr(ev, "elapsed_days", None)
        elapsed = int(elapsed) if elapsed is not None else 0

        opened_at = getattr(ev, "opened_at", None)
        is_closed = bool(getattr(ev, "is_closed", False)) or ((ev.record_status or "").upper() == "CLOSED")

        open_days = 0
        if not is_closed:
            if opened_at and hasattr(opened_at, "date"):
                open_days = (today - opened_at.date()).days
            else:
                # fallback for older rows missing opened_at:
                fallback_start = ev.checklist_date or (ev.created_at.date() if getattr(ev, "created_at", None) else None)
                if fallback_start:
                    open_days = (today - fallback_start).days

        if open_days < 0:
            open_days = 0

        days_passed = elapsed + open_days if (elapsed is not None) else (open_days if open_days else None)

        row = {
            "record": ev,
            "intake_date": intake_str,
            "days_passed": days_passed,
            "action_by_name": getattr(ev, "action_by", None),
            "record_status": (ev.record_status or "OPEN").upper(),
            "access": (ev.access or "PUBLIC").upper(),
            "status": ev.status or "Under Review",
            "role": (ev.role or "CONSULTANT").upper(),
        }

        role = row["role"]
        access = row["access"]
        owner_id = getattr(ev, "user_id", None)

        if role == "CONTRACTOR":
            # Contractor sees ONLY his own contractor records
            if owner_id == me_id:
                contractor_rows.append(row)
        else:
            # Contractor sees consultant PUBLIC records only
            if access == "PUBLIC":
                consultant_rows.append(row)

    return templates.TemplateResponse(
        "consultant/hse/bsc_list.html",
        {
            "request": request,
            "user": user,
            "role": "contractor",
            "contractor_rows": contractor_rows,
            "consultant_rows": consultant_rows,
        },
    )


@router.get("/building-safety/new", response_class=HTMLResponse, name="ctr_bsc_new")
def ctr_bsc_new(
    request: Request,
    user=Depends(get_current_contractor),
):
    return templates.TemplateResponse(
        "consultant/hse/bsc_form.html",
        {
            "request": request,
            "record": None,
            "user": user,
            "role": "contractor",
            "read_only": False,
        },
    )


@router.get("/building-safety/{rec_id}", response_class=HTMLResponse, name="ctr_bsc_detail")
def ctr_bsc_detail(
    rec_id: int,
    request: Request,
    db: Session = Depends(get_db),
    user=Depends(get_current_contractor),
):
    rec = db.query(BuildingSafetyChecklist).get(rec_id)
    if not rec:
        raise HTTPException(status_code=404, detail="Checklist not found")

    me_id = getattr(user, "id", None)
    rec_role = (rec.role or "CONSULTANT").upper()
    rec_access = (rec.access or "PUBLIC").upper()
    rec_owner_id = getattr(rec, "user_id", None)

    # Contractor can edit ONLY his own contractor records
    if rec_role == "CONTRACTOR":
        if rec_owner_id != me_id:
            raise HTTPException(status_code=403, detail="Not allowed")
        read_only = False
    else:
        # Contractor can only VIEW consultant PUBLIC records
        if rec_access != "PUBLIC":
            raise HTTPException(status_code=403, detail="Not allowed")
        read_only = True

    return templates.TemplateResponse(
        "consultant/hse/bsc_form.html",
        {
            "request": request,
            "record": rec,
            "user": user,
            "role": "contractor",
            "read_only": read_only,
        },
    )


@router.post("/building-safety/new", name="ctr_bsc_create")
async def ctr_bsc_create(
    request: Request,
    db: Session = Depends(get_db),
    user=Depends(get_current_contractor),
):
    form = await request.form()
    username = get_username_for_audit(request, db=db)

    rec = BuildingSafetyChecklist(
        sector=form.get("sector") or None,
        wds_or_cbu=form.get("wds_or_cbu") or None,
        site=form.get("site") or None,
        supervision=form.get("supervision") or None,
        contractor=form.get("contractor") or None,
        address=form.get("address") or None,
        crew_total=form.get("crew_total") or None,
        checklist_date=(form.get("checklist_date") or None),

        # 21 items
        **{f"i{i}": _pick(form, f"i{i}") for i in range(1, 22)},

        # sign-offs
        inspector_name=form.get("inspector_name") or None,
        inspector_title=form.get("inspector_title") or None,
        inspector_date=(form.get("inspector_date") or None),
        inspector_signature_data=form.get("inspector_signature_data") or None,

        site_resp_name=form.get("site_resp_name") or None,
        site_resp_title=form.get("site_resp_title") or None,
        site_resp_date=(form.get("site_resp_date") or None),
        site_resp_signature_data=form.get("site_resp_signature_data") or None,

        # photo comments
        before_photo_comment=form.get("before_photo_comment") or None,
        after_photo_comment=form.get("after_photo_comment") or None,

        # contractor rule: always PUBLIC + under review
        access="PUBLIC",
        record_status="OPEN",
        role="CONTRACTOR",
        status="Under Review",
        approval_status="UNDER_REVIEW",
        created_at=datetime.utcnow(),
        action_by=username,
    )

    rec.user_id = getattr(user, "id", None)

    db.add(rec)
    db.commit()
    db.refresh(rec)

    # ✅ uploads
    before_upload = form.get("before_photo")
    after_upload = form.get("after_photo")

    before_path = _save_upload_image(before_upload, "bsc", rec.id, "before")
    after_path = _save_upload_image(after_upload, "bsc", rec.id, "after")

    if before_path:
        rec.before_photo_path = before_path
    if after_path:
        rec.after_photo_path = after_path

    if before_path or after_path:
        db.add(rec)
        db.commit()

    return RedirectResponse(url=request.url_for("ctr_bsc_index"), status_code=303)


@router.post("/building-safety/{rec_id}", name="ctr_bsc_update")
async def ctr_bsc_update(
    rec_id: int,
    request: Request,
    db: Session = Depends(get_db),
    user=Depends(get_current_contractor),
):
    rec = db.query(BuildingSafetyChecklist).get(rec_id)
    if not rec:
        raise HTTPException(status_code=404, detail="Checklist not found")

    if (rec.role or "CONSULTANT").upper() != "CONTRACTOR":
        raise HTTPException(status_code=403, detail="Not allowed")

    me_id = getattr(user, "id", None)
    if getattr(rec, "user_id", None) != me_id:
        raise HTTPException(status_code=403, detail="Not allowed")

    if rec.is_closed or (rec.record_status or "").upper() == "CLOSED":
        raise HTTPException(status_code=403, detail="Record is closed")

    form = await request.form()

    rec.sector = form.get("sector") or None
    rec.wds_or_cbu = form.get("wds_or_cbu") or None
    rec.site = form.get("site") or None
    rec.supervision = form.get("supervision") or None
    rec.contractor = form.get("contractor") or None
    rec.address = form.get("address") or None
    rec.crew_total = form.get("crew_total") or None
    rec.checklist_date = (form.get("checklist_date") or None)

    for i in range(1, 22):
        setattr(rec, f"i{i}", _pick(form, f"i{i}"))

    rec.inspector_name = form.get("inspector_name") or None
    rec.inspector_title = form.get("inspector_title") or None
    rec.inspector_date = (form.get("inspector_date") or None)
    rec.inspector_signature_data = form.get("inspector_signature_data") or None

    rec.site_resp_name = form.get("site_resp_name") or None
    rec.site_resp_title = form.get("site_resp_title") or None
    rec.site_resp_date = (form.get("site_resp_date") or None)
    rec.site_resp_signature_data = form.get("site_resp_signature_data") or None

    rec.before_photo_comment = form.get("before_photo_comment") or None
    rec.after_photo_comment = form.get("after_photo_comment") or None

    # contractor cannot change approval/access
    rec.access = "PUBLIC"

    # ✅ uploads (overwrite only if new file provided)
    before_upload = form.get("before_photo")
    after_upload = form.get("after_photo")

    before_path = _save_upload_image(before_upload, "bsc", rec.id, "before")
    after_path = _save_upload_image(after_upload, "bsc", rec.id, "after")

    if before_path:
        rec.before_photo_path = before_path
    if after_path:
        rec.after_photo_path = after_path

    rec.action_by = get_username_for_audit(request, db=db)
    rec.updated_at = datetime.utcnow()

    db.add(rec)
    db.commit()
    return RedirectResponse(url=request.url_for("ctr_bsc_index"), status_code=303)

@router.get("/building-safety/{rec_id}/photo/{which}", name="ctr_bsc_photo")
def ctr_bsc_photo(
    rec_id: int,
    which: str,
    request: Request,
    db: Session = Depends(get_db),
    user=Depends(get_current_contractor),
):
    me_id = getattr(user, "id", None)

    rec = db.query(BuildingSafetyChecklist).get(rec_id)
    if not rec:
        raise HTTPException(status_code=404, detail="Checklist not found")

    rec_role = (rec.role or "CONSULTANT").upper()
    rec_access = (rec.access or "PUBLIC").upper()
    owner_id = getattr(rec, "user_id", None)

    if rec_role == "CONTRACTOR":
        if owner_id != me_id:
            raise HTTPException(status_code=403, detail="Not allowed")
    else:
        if rec_access != "PUBLIC":
            raise HTTPException(status_code=403, detail="Not allowed")

    rel = rec.before_photo_path if which == "before" else rec.after_photo_path
    if not rel:
        raise HTTPException(status_code=404, detail="No image")

    abs_path = Path("app/static") / rel
    if not abs_path.exists():
        raise HTTPException(status_code=404, detail="Missing file")

    return FileResponse(abs_path)

@router.get("/building-safety/{rec_id}/export", name="ctr_bsc_export")
def ctr_bsc_export(rec_id: int, request: Request, user=Depends(get_current_contractor)):
    """
    Reuse consultant export endpoint (you said no new export function needed).
    This just redirects to con_bsc_export.
    """
    return RedirectResponse(url=request.url_for("con_bsc_export", rec_id=rec_id), status_code=303)


# -----------------------------------------------
# Chlorine Building Checklist (CONTRACTOR)
# -----------------------------------------------

@router.get("/chlorine-building", response_class=HTMLResponse, name="ctr_cbcl_index")
def ctr_cbcl_index(
    request: Request,
    db: Session = Depends(get_db),
    user=Depends(get_current_contractor),
):
    me_id = getattr(user, "id", None)

    records = (
        db.query(ChlorineBuildingChecklist)
        .order_by(ChlorineBuildingChecklist.created_at.desc())
        .all()
    )

    today = date.today()
    contractor_rows = []
    consultant_rows = []

    for ev in records:
        intake = ev.checklist_date or ev.created_at
        intake_date_obj = intake.date() if hasattr(intake, "date") else intake
        intake_str = intake_date_obj.strftime("%Y-%m-%d") if intake_date_obj else None

        # ✅ BSC days passed logic
        elapsed = getattr(ev, "elapsed_days", None)
        elapsed = int(elapsed) if elapsed is not None else 0

        opened_at = getattr(ev, "opened_at", None)
        is_closed = bool(getattr(ev, "is_closed", False)) or ((ev.record_status or "").upper() == "CLOSED")

        open_days = 0
        if not is_closed:
            if opened_at and hasattr(opened_at, "date"):
                open_days = (today - opened_at.date()).days
            else:
                fallback_start = ev.checklist_date or (ev.created_at.date() if getattr(ev, "created_at", None) else None)
                if fallback_start:
                    open_days = (today - fallback_start).days

        if open_days < 0:
            open_days = 0

        days_passed = elapsed + open_days if (elapsed is not None) else (open_days if open_days else None)

        row = {
            "record": ev,
            "intake_date": intake_str,
            "days_passed": days_passed,
            "action_by_name": getattr(ev, "action_by", None),
            "record_status": (ev.record_status or "OPEN").upper(),
            "access": (ev.access or "PUBLIC").upper(),
            "status": ev.status or "Under Review",
            "role": (ev.role or "CONSULTANT").upper(),
        }

        rec_role = row["role"]
        rec_access = row["access"]
        owner_id = getattr(ev, "user_id", None)

        if rec_role == "CONTRACTOR":
            # Contractor sees ONLY his own contractor records
            if owner_id == me_id:
                contractor_rows.append(row)
        else:
            # Contractor sees consultant PUBLIC records only
            if rec_access == "PUBLIC":
                consultant_rows.append(row)

    return templates.TemplateResponse(
        "consultant/hse/cbcl_list.html",
        {
            "request": request,
            "user": user,
            "role": "contractor",
            "contractor_rows": contractor_rows,
            "consultant_rows": consultant_rows,
        },
    )


@router.get("/chlorine-building/new", response_class=HTMLResponse, name="ctr_cbcl_new")
def ctr_cbcl_new(
    request: Request,
    user=Depends(get_current_contractor),
):
    return templates.TemplateResponse(
        "consultant/hse/cbcl_form.html",
        {
            "request": request,
            "record": None,
            "user": user,
            "role": "contractor",
            "read_only": False,
        },
    )


@router.get("/chlorine-building/{rec_id}", response_class=HTMLResponse, name="ctr_cbcl_detail")
def ctr_cbcl_detail(
    rec_id: int,
    request: Request,
    db: Session = Depends(get_db),
    user=Depends(get_current_contractor),
):
    rec = db.query(ChlorineBuildingChecklist).get(rec_id)
    if not rec:
        raise HTTPException(status_code=404, detail="Checklist not found")

    me_id = getattr(user, "id", None)
    rec_role = (rec.role or "CONSULTANT").upper()
    rec_access = (rec.access or "PUBLIC").upper()
    rec_owner_id = getattr(rec, "user_id", None)

    # Contractor can edit ONLY his own contractor records
    if rec_role == "CONTRACTOR":
        if rec_owner_id != me_id:
            raise HTTPException(status_code=403, detail="Not allowed")
        read_only = False
    else:
        # Contractor can only VIEW consultant PUBLIC records
        if rec_access != "PUBLIC":
            raise HTTPException(status_code=403, detail="Not allowed")
        read_only = True

    return templates.TemplateResponse(
        "consultant/hse/cbcl_form.html",
        {
            "request": request,
            "record": rec,
            "user": user,
            "role": "contractor",
            "read_only": read_only,
        },
    )


@router.post("/chlorine-building/new", name="ctr_cbcl_create")
async def ctr_cbcl_create(
    request: Request,
    db: Session = Depends(get_db),
    user=Depends(get_current_contractor),
):
    form = await request.form()
    username = get_username_for_audit(request, db=db)

    rec = ChlorineBuildingChecklist(
        sector=form.get("sector") or None,
        wds_cbu=form.get("wds_cbu") or None,
        site=form.get("site") or None,
        supervision=form.get("supervision") or None,
        operator=form.get("operator") or None,
        address=form.get("address") or None,
        crew_total=form.get("crew_total") or None,
        checklist_date=(form.get("checklist_date") or None),

        **{f"i{i}": _pick(form, f"i{i}") for i in range(1, 32)},
        **{f"ppe{i}": _pick(form, f"ppe{i}") for i in range(1, 13)},
        **{f"fa{i}": _pick(form, f"fa{i}") for i in range(1, 4)},

        inspector_name=form.get("inspector_name") or None,
        inspector_title=form.get("inspector_title") or None,
        inspector_date=(form.get("inspector_date") or None),
        inspector_signature_data=form.get("inspector_signature_data") or None,

        site_resp_name=form.get("site_resp_name") or None,
        site_resp_title=form.get("site_resp_title") or None,
        site_resp_date=(form.get("site_resp_date") or None),
        site_resp_signature_data=form.get("site_resp_signature_data") or None,

        # ✅ photo comments
        before_photo_comment=form.get("before_photo_comment") or None,
        after_photo_comment=form.get("after_photo_comment") or None,

        # contractor rule: always PUBLIC + under review
        access="PUBLIC",
        record_status="OPEN",
        role="CONTRACTOR",
        status="Under Review",
        approval_status="UNDER_REVIEW",
        created_at=datetime.utcnow(),
        action_by=username,
    )

    rec.user_id = getattr(user, "id", None)

    db.add(rec)
    db.commit()
    db.refresh(rec)

    # ✅ uploads
    before_upload = form.get("before_photo")
    after_upload = form.get("after_photo")

    before_path = _save_upload_image(before_upload, "cbcl", rec.id, "before")
    after_path = _save_upload_image(after_upload, "cbcl", rec.id, "after")

    if before_path:
        rec.before_photo_path = before_path
    if after_path:
        rec.after_photo_path = after_path

    if before_path or after_path:
        db.add(rec)
        db.commit()

    return RedirectResponse(url=request.url_for("ctr_cbcl_index"), status_code=303)


@router.post("/chlorine-building/{rec_id}", name="ctr_cbcl_update")
async def ctr_cbcl_update(
    rec_id: int,
    request: Request,
    db: Session = Depends(get_db),
    user=Depends(get_current_contractor),
):
    rec = db.query(ChlorineBuildingChecklist).get(rec_id)
    if not rec:
        raise HTTPException(status_code=404, detail="Checklist not found")

    if (rec.role or "CONSULTANT").upper() != "CONTRACTOR":
        raise HTTPException(status_code=403, detail="Not allowed")

    me_id = getattr(user, "id", None)
    if getattr(rec, "user_id", None) != me_id:
        raise HTTPException(status_code=403, detail="Not allowed")

    if rec.is_closed or (rec.record_status or "").upper() == "CLOSED":
        raise HTTPException(status_code=403, detail="Record is closed")

    form = await request.form()

    rec.sector = form.get("sector") or None
    rec.wds_cbu = form.get("wds_cbu") or None
    rec.site = form.get("site") or None
    rec.supervision = form.get("supervision") or None
    rec.operator = form.get("operator") or None
    rec.address = form.get("address") or None
    rec.crew_total = form.get("crew_total") or None
    rec.checklist_date = (form.get("checklist_date") or None)

    for i in range(1, 32):
        setattr(rec, f"i{i}", _pick(form, f"i{i}"))
    for i in range(1, 13):
        setattr(rec, f"ppe{i}", _pick(form, f"ppe{i}"))
    for i in range(1, 4):
        setattr(rec, f"fa{i}", _pick(form, f"fa{i}"))

    rec.inspector_name = form.get("inspector_name") or None
    rec.inspector_title = form.get("inspector_title") or None
    rec.inspector_date = (form.get("inspector_date") or None)
    rec.inspector_signature_data = form.get("inspector_signature_data") or None

    rec.site_resp_name = form.get("site_resp_name") or None
    rec.site_resp_title = form.get("site_resp_title") or None
    rec.site_resp_date = (form.get("site_resp_date") or None)
    rec.site_resp_signature_data = form.get("site_resp_signature_data") or None

    rec.before_photo_comment = form.get("before_photo_comment") or None
    rec.after_photo_comment = form.get("after_photo_comment") or None

    rec.access = "PUBLIC"  # contractor cannot change access

    # ✅ uploads
    before_upload = form.get("before_photo")
    after_upload = form.get("after_photo")

    before_path = _save_upload_image(before_upload, "cbcl", rec.id, "before")
    after_path = _save_upload_image(after_upload, "cbcl", rec.id, "after")

    if before_path:
        rec.before_photo_path = before_path
    if after_path:
        rec.after_photo_path = after_path

    rec.action_by = get_username_for_audit(request, db=db)
    rec.updated_at = datetime.utcnow()

    db.add(rec)
    db.commit()
    return RedirectResponse(url=request.url_for("ctr_cbcl_index"), status_code=303)


@router.get("/chlorine-building/{rec_id}/photo/{which}", name="ctr_cbcl_photo")
def ctr_cbcl_photo(
    rec_id: int,
    which: str,
    request: Request,
    db: Session = Depends(get_db),
    user=Depends(get_current_contractor),
):
    me_id = getattr(user, "id", None)

    rec = db.query(ChlorineBuildingChecklist).get(rec_id)
    if not rec:
        raise HTTPException(status_code=404, detail="Checklist not found")

    rec_role = (rec.role or "CONSULTANT").upper()
    rec_access = (rec.access or "PUBLIC").upper()
    owner_id = getattr(rec, "user_id", None)

    if rec_role == "CONTRACTOR":
        if owner_id != me_id:
            raise HTTPException(status_code=403, detail="Not allowed")
    else:
        if rec_access != "PUBLIC":
            raise HTTPException(status_code=403, detail="Not allowed")

    rel = rec.before_photo_path if which == "before" else rec.after_photo_path
    if not rel:
        raise HTTPException(status_code=404, detail="No image")

    abs_path = Path("app/static") / rel
    if not abs_path.exists():
        raise HTTPException(status_code=404, detail="Missing file")

    return FileResponse(abs_path)


@router.get("/chlorine-building/{rec_id}/export", name="ctr_cbcl_export")
def ctr_cbcl_export(rec_id: int, request: Request, user=Depends(get_current_contractor)):
    return RedirectResponse(url=request.url_for("con_cbcl_export", rec_id=rec_id), status_code=303)


# -----------------------------------------------
# Compressed Gas Checklist (Contractor)
# -----------------------------------------------

@router.get("/compressed-gas", response_class=HTMLResponse, name="ctr_cgc_index")
def ctr_cgc_index(request: Request, db: Session = Depends(get_db), user=Depends(get_current_contractor)):
    me_id = getattr(user, "id", None)

    records = (
        db.query(CompressedGasChecklist)
        .order_by(CompressedGasChecklist.created_at.desc())
        .all()
    )

    today = date.today()
    contractor_rows = []
    consultant_rows = []

    for ev in records:
        intake = ev.checklist_date or ev.created_at
        intake_date_obj = intake.date() if hasattr(intake, "date") else intake
        intake_str = intake_date_obj.strftime("%Y-%m-%d") if intake_date_obj else None

        # ✅ BSC DAYS PASSED LOGIC (open/close aware)
        elapsed = getattr(ev, "elapsed_days", None)
        elapsed = int(elapsed) if elapsed is not None else 0

        opened_at = getattr(ev, "opened_at", None)
        is_closed = bool(getattr(ev, "is_closed", False)) or ((ev.record_status or "").upper() == "CLOSED")

        open_days = 0
        if not is_closed:
            if opened_at and hasattr(opened_at, "date"):
                open_days = (today - opened_at.date()).days
            else:
                fallback_start = ev.checklist_date or (ev.created_at.date() if getattr(ev, "created_at", None) else None)
                if fallback_start:
                    open_days = (today - fallback_start).days

        if open_days < 0:
            open_days = 0

        days_passed = elapsed + open_days if (elapsed is not None) else (open_days if open_days else None)

        row = {
            "record": ev,
            "intake_date": intake_str,
            "days_passed": days_passed,
            "action_by_name": getattr(ev, "action_by", None),
            "record_status": (ev.record_status or "OPEN").upper(),
            "access": (ev.access or "PUBLIC").upper(),
            "status": ev.status or "Under Review",
            "role": (ev.role or "CONSULTANT").upper(),
        }

        role = row["role"]
        access = row["access"]
        owner_id = getattr(ev, "user_id", None)

        if role == "CONTRACTOR":
            if owner_id == me_id:
                contractor_rows.append(row)
        else:
            if access == "PUBLIC":
                consultant_rows.append(row)

    return templates.TemplateResponse(
        "consultant/hse/cgc_list.html",
        {
            "request": request,
            "user": user,
            "role": "contractor",
            "contractor_rows": contractor_rows,
            "consultant_rows": consultant_rows,
        },
    )



@router.get("/compressed-gas/new", response_class=HTMLResponse, name="ctr_cgc_new")
def ctr_cgc_new(
    request: Request,
    user=Depends(get_current_contractor),
):
    return templates.TemplateResponse(
        "consultant/hse/cgc_form.html",
        {
            "request": request,
            "record": None,
            "user": user,
            "role": "contractor",
            "read_only": False,
        },
    )


@router.get("/compressed-gas/{rec_id}", response_class=HTMLResponse, name="ctr_cgc_detail")
def ctr_cgc_detail(
    rec_id: int,
    request: Request,
    db: Session = Depends(get_db),
    user=Depends(get_current_contractor),
):
    rec = db.query(CompressedGasChecklist).get(rec_id)
    if not rec:
        raise HTTPException(status_code=404, detail="Checklist not found")

    me_id = getattr(user, "id", None)
    rec_role = (rec.role or "CONSULTANT").upper()
    rec_access = (rec.access or "PUBLIC").upper()
    rec_owner_id = getattr(rec, "created_by_id", None)

    if rec_role == "CONTRACTOR":
        # Contractor can edit ONLY his own contractor record
        if rec_owner_id != me_id:
            raise HTTPException(status_code=403, detail="Not allowed")

        # Optional rule (recommended): prevent edits when closed
        if getattr(rec, "is_closed", False) or (rec.record_status or "").upper() == "CLOSED":
            raise HTTPException(status_code=403, detail="Record is closed")

        read_only = False
    else:
        # Contractor can only VIEW consultant PUBLIC records
        if rec_access != "PUBLIC":
            raise HTTPException(status_code=403, detail="Not allowed")
        read_only = True

    return templates.TemplateResponse(
        "consultant/hse/cgc_form.html",
        {
            "request": request,
            "record": rec,
            "user": user,
            "role": "contractor",
            "read_only": read_only,
        },
    )


@router.post("/compressed-gas/new", name="ctr_cgc_create")
async def ctr_cgc_create(request: Request, db: Session = Depends(get_db), user=Depends(get_current_contractor)):
    form = await request.form()
    username = get_username_for_audit(request, db=db)

    rec = CompressedGasChecklist(
        sector=form.get("sector") or None,
        wds_cbu=form.get("wds_cbu") or None,
        site=form.get("site") or None,
        supervision=form.get("supervision") or None,
        operator=form.get("operator") or None,
        address=form.get("address") or None,
        crew_total=form.get("crew_total") or None,
        checklist_date=(form.get("checklist_date") or None),

        **{f"dw{i}": _pick(form, f"dw{i}") for i in range(1, 17)},
        **{f"hs{i}": _pick(form, f"hs{i}") for i in range(1, 14)},

        inspector_name=form.get("inspector_name") or None,
        inspector_title=form.get("inspector_title") or None,
        inspector_date=(form.get("inspector_date") or None),

        site_resp_name=form.get("site_resp_name") or None,
        site_resp_title=form.get("site_resp_title") or None,
        site_resp_date=(form.get("site_resp_date") or None),

        before_photo_comment=form.get("before_photo_comment") or None,
        after_photo_comment=form.get("after_photo_comment") or None,

        # contractor rule: always PUBLIC + under review
        access="PUBLIC",
        record_status="OPEN",
        role="CONTRACTOR",
        status="Under Review",
        approval_status="UNDER_REVIEW",
        created_at=datetime.utcnow(),
        action_by=username,
    )

    rec.user_id = getattr(user, "id", None)  # ✅ BSC

    db.add(rec)
    db.commit()
    db.refresh(rec)

    # ✅ uploads
    before_upload = form.get("before_photo")
    after_upload = form.get("after_photo")

    before_path = _save_upload_image(before_upload, "cgc", rec.id, "before")
    after_path = _save_upload_image(after_upload, "cgc", rec.id, "after")

    if before_path:
        rec.before_photo_path = before_path
    if after_path:
        rec.after_photo_path = after_path

    if before_path or after_path:
        db.add(rec)
        db.commit()

    return RedirectResponse(url=request.url_for("ctr_cgc_index"), status_code=303)



@router.post("/compressed-gas/{rec_id}", name="ctr_cgc_update")
async def ctr_cgc_update(rec_id: int, request: Request, db: Session = Depends(get_db), user=Depends(get_current_contractor)):
    rec = db.query(CompressedGasChecklist).get(rec_id)
    if not rec:
        raise HTTPException(status_code=404, detail="Checklist not found")

    if (rec.role or "CONSULTANT").upper() != "CONTRACTOR":
        raise HTTPException(status_code=403, detail="Not allowed")

    me_id = getattr(user, "id", None)
    if getattr(rec, "user_id", None) != me_id:
        raise HTTPException(status_code=403, detail="Not allowed")

    if rec.is_closed or (rec.record_status or "").upper() == "CLOSED":
        raise HTTPException(status_code=403, detail="Record is closed")

    form = await request.form()

    rec.sector = form.get("sector") or None
    rec.wds_cbu = form.get("wds_cbu") or None
    rec.site = form.get("site") or None
    rec.supervision = form.get("supervision") or None
    rec.operator = form.get("operator") or None
    rec.address = form.get("address") or None
    rec.crew_total = form.get("crew_total") or None
    rec.checklist_date = (form.get("checklist_date") or None)

    for i in range(1, 17):
        setattr(rec, f"dw{i}", _pick(form, f"dw{i}"))
    for i in range(1, 14):
        setattr(rec, f"hs{i}", _pick(form, f"hs{i}"))

    rec.inspector_name = form.get("inspector_name") or None
    rec.inspector_title = form.get("inspector_title") or None
    rec.inspector_date = (form.get("inspector_date") or None)

    rec.site_resp_name = form.get("site_resp_name") or None
    rec.site_resp_title = form.get("site_resp_title") or None
    rec.site_resp_date = (form.get("site_resp_date") or None)

    rec.before_photo_comment = form.get("before_photo_comment") or None
    rec.after_photo_comment = form.get("after_photo_comment") or None

    rec.access = "PUBLIC"

    # ✅ uploads (overwrite only if new file provided)
    before_upload = form.get("before_photo")
    after_upload = form.get("after_photo")

    before_path = _save_upload_image(before_upload, "cgc", rec.id, "before")
    after_path = _save_upload_image(after_upload, "cgc", rec.id, "after")

    if before_path:
        rec.before_photo_path = before_path
    if after_path:
        rec.after_photo_path = after_path

    rec.action_by = get_username_for_audit(request, db=db)
    rec.updated_at = datetime.utcnow()

    db.add(rec)
    db.commit()
    return RedirectResponse(url=request.url_for("ctr_cgc_index"), status_code=303)



@router.get("/compressed-gas/{rec_id}/export", name="ctr_cgc_export")
def ctr_cgc_export(
    rec_id: int,
    request: Request,
    db: Session = Depends(get_db),
    user=Depends(get_current_contractor),
):
    """
    Permission gate + redirect to consultant export (no duplicated export logic).
    """
    rec = db.query(CompressedGasChecklist).get(rec_id)
    if not rec:
        raise HTTPException(status_code=404, detail="Checklist not found")

    me_id = getattr(user, "id", None)
    rec_role = (rec.role or "CONSULTANT").upper()
    rec_access = (rec.access or "PUBLIC").upper()
    rec_owner_id = getattr(rec, "created_by_id", None)

    if rec_role == "CONTRACTOR":
        if rec_owner_id != me_id:
            raise HTTPException(status_code=403, detail="Not allowed")
    else:
        if rec_access != "PUBLIC":
            raise HTTPException(status_code=403, detail="Not allowed")

    return RedirectResponse(url=request.url_for("con_cgc_export", rec_id=rec_id), status_code=303)

@router.get("/compressed-gas/{rec_id}/photo/{which}", name="ctr_cgc_photo")
def ctr_cgc_photo(rec_id: int, which: str, request: Request, db: Session = Depends(get_db), user=Depends(get_current_contractor)):
    me_id = getattr(user, "id", None)

    rec = db.query(CompressedGasChecklist).get(rec_id)
    if not rec:
        raise HTTPException(status_code=404, detail="Checklist not found")

    rec_role = (rec.role or "CONSULTANT").upper()
    rec_access = (rec.access or "PUBLIC").upper()
    owner_id = _owner_id(rec)

    if rec_role == "CONTRACTOR":
        if owner_id != me_id:
            raise HTTPException(status_code=403, detail="Not allowed")
    else:
        if rec_access != "PUBLIC":
            raise HTTPException(status_code=403, detail="Not allowed")

    rel = rec.before_photo_path if which == "before" else rec.after_photo_path
    if not rel:
        raise HTTPException(status_code=404, detail="No photo")

    abs_path = _static_safe_path(rel)
    if not abs_path.exists():
        raise HTTPException(status_code=404, detail="File not found")

    return FileResponse(abs_path)


# -----------------------------------------------
# Construction  Project Checklist #
# -----------------------------------------------

@router.get("/construction-project", response_class=HTMLResponse, name="ctr_cpc_index")
def ctr_cpc_index(request: Request, db: Session = Depends(get_db), user=Depends(get_current_contractor)):
    me_id = getattr(user, "id", None)

    records = (
        db.query(ConstructionProjectChecklist)
        .order_by(ConstructionProjectChecklist.created_at.desc())
        .all()
    )

    today = date.today()
    contractor_rows = []
    consultant_rows = []

    for ev in records:
        intake = ev.checklist_date or ev.created_at
        intake_date_obj = intake.date() if hasattr(intake, "date") else intake
        intake_str = intake_date_obj.strftime("%Y-%m-%d") if intake_date_obj else None

        # ✅ BSC days passed logic
        elapsed = getattr(ev, "elapsed_days", None)
        elapsed = int(elapsed) if elapsed is not None else 0

        opened_at = getattr(ev, "opened_at", None)
        is_closed = bool(getattr(ev, "is_closed", False)) or ((ev.record_status or "").upper() == "CLOSED")

        open_days = 0
        if not is_closed:
            if opened_at and hasattr(opened_at, "date"):
                open_days = (today - opened_at.date()).days
            else:
                fallback_start = ev.checklist_date or (ev.created_at.date() if getattr(ev, "created_at", None) else None)
                if fallback_start:
                    open_days = (today - fallback_start).days

        if open_days < 0:
            open_days = 0

        days_passed = elapsed + open_days if (elapsed is not None) else (open_days if open_days else None)

        role_val = (ev.role or "CONSULTANT").upper()
        access_val = (ev.access or "PUBLIC").upper()
        owner_id = _owner_id(ev)

        row = {
            "record": ev,
            "intake_date": intake_str,
            "days_passed": days_passed,
            "action_by_name": getattr(ev, "action_by", None),
            "record_status": (ev.record_status or "OPEN").upper(),
            "access": access_val,
            "status": (ev.approval_status or ev.status or "Under Review"),
            "role": role_val,
        }

        if role_val == "CONTRACTOR":
            # ✅ contractor sees ONLY his own contractor records
            if owner_id == me_id:
                contractor_rows.append(row)
        else:
            # ✅ contractor sees consultant PUBLIC only
            if access_val == "PUBLIC":
                consultant_rows.append(row)

    return templates.TemplateResponse(
        "consultant/hse/cpc_list.html",
        {
            "request": request,
            "user": user,
            "role": "contractor",
            "contractor_rows": contractor_rows,
            "consultant_rows": consultant_rows,
        },
    )


@router.get("/construction-project/new", response_class=HTMLResponse, name="ctr_cpc_new")
def ctr_cpc_new(request: Request, user=Depends(get_current_contractor)):
    return templates.TemplateResponse(
        "consultant/hse/cpc_form.html",
        {"request": request, "record": None, "user": user, "role": "contractor", "read_only": False},
    )


@router.get("/construction-project/{rec_id}", response_class=HTMLResponse, name="ctr_cpc_detail")
def ctr_cpc_detail(rec_id: int, request: Request, db: Session = Depends(get_db), user=Depends(get_current_contractor)):
    rec = db.query(ConstructionProjectChecklist).get(rec_id)
    if not rec:
        raise HTTPException(status_code=404, detail="Checklist not found")

    me_id = getattr(user, "id", None)
    rec_role = (rec.role or "CONSULTANT").upper()
    rec_access = (rec.access or "PUBLIC").upper()
    rec_owner_id = _owner_id(rec)

    if rec_role == "CONTRACTOR":
        if rec_owner_id != me_id:
            raise HTTPException(status_code=403, detail="Not allowed")
        read_only = False
    else:
        if rec_access != "PUBLIC":
            raise HTTPException(status_code=403, detail="Not allowed")
        read_only = True

    return templates.TemplateResponse(
        "consultant/hse/cpc_form.html",
        {"request": request, "record": rec, "user": user, "role": "contractor", "read_only": read_only},
    )


@router.post("/construction-project/new", name="ctr_cpc_create")
async def ctr_cpc_create(
    request: Request,
    db: Session = Depends(get_db),
    user=Depends(get_current_contractor),
):
    form = await request.form()
    username = get_username_for_audit(request, db=db)

    rec = ConstructionProjectChecklist(
        # header
        sector=form.get("sector") or None,
        wds_cbu=form.get("wds_cbu") or None,
        site=form.get("site") or None,
        supervision=form.get("supervision") or None,
        contractor=form.get("contractor") or None,
        address=form.get("address") or None,
        crew_total=form.get("crew_total") or None,
        checklist_date=_parse_date(form.get("checklist_date")),

        # sign-offs
        inspector_name=form.get("inspector_name") or None,
        inspector_title=form.get("inspector_title") or None,
        inspector_date=_parse_date(form.get("inspector_date")),

        site_resp_name=form.get("site_resp_name") or None,
        site_resp_title=form.get("site_resp_title") or None,
        site_resp_date=_parse_date(form.get("site_resp_date")),

        # photo comments (optional)
        before_photo_comment=form.get("before_photo_comment") or None,
        after_photo_comment=form.get("after_photo_comment") or None,

        # contractor rule (BSC)
        approval_status="UNDER_REVIEW",
        status="UNDER_REVIEW",
        access="PUBLIC",
        record_status="OPEN",
        is_closed=False,
        role="CONTRACTOR",
        created_at=datetime.utcnow(),
        action_by=username,
    )

    # ✅ ownership (BSC-compatible; prefer user.id)
    me_id = getattr(user, "id", None)
    if hasattr(rec, "user_id"):
        rec.user_id = me_id
    if hasattr(rec, "created_by_id"):
        rec.created_by_id = me_id

    # Y/N/NA fields
    for base in _cpc_bases():
        setattr(rec, base, _pick_yna(form, base))

    db.add(rec)
    db.commit()
    db.refresh(rec)

    # ✅ uploads (safe even if form has no file inputs yet)
    before_upload = form.get("before_photo")
    after_upload = form.get("after_photo")

    before_path = _save_upload_image(before_upload, "cpc", rec.id, "before")
    after_path = _save_upload_image(after_upload, "cpc", rec.id, "after")

    if before_path:
        rec.before_photo_path = before_path
    if after_path:
        rec.after_photo_path = after_path

    if before_path or after_path:
        db.add(rec)
        db.commit()

    return RedirectResponse(url=request.url_for("ctr_cpc_index"), status_code=303)


@router.post("/construction-project/{rec_id}", name="ctr_cpc_update")
async def ctr_cpc_update(
    rec_id: int,
    request: Request,
    db: Session = Depends(get_db),
    user=Depends(get_current_contractor),
):
    rec = db.query(ConstructionProjectChecklist).get(rec_id)
    if not rec:
        raise HTTPException(status_code=404, detail="Checklist not found")

    # role enforcement
    if (rec.role or "CONSULTANT").upper() != "CONTRACTOR":
        raise HTTPException(status_code=403, detail="Not allowed")

    # ownership enforcement (BSC-style via helper)
    me_id = getattr(user, "id", None)
    if _owner_id(rec) != me_id:
        raise HTTPException(status_code=403, detail="Not allowed")

    # closed guard (BSC)
    if bool(getattr(rec, "is_closed", False)) or ((rec.record_status or "").upper() == "CLOSED"):
        raise HTTPException(status_code=403, detail="Record is closed")

    form = await request.form()

    # header
    rec.sector = form.get("sector") or None
    rec.wds_cbu = form.get("wds_cbu") or None
    rec.site = form.get("site") or None
    rec.supervision = form.get("supervision") or None
    rec.contractor = form.get("contractor") or None
    rec.address = form.get("address") or None
    rec.crew_total = form.get("crew_total") or None
    rec.checklist_date = _parse_date(form.get("checklist_date"))

    # Y/N/NA fields
    for base in _cpc_bases():
        setattr(rec, base, _pick_yna(form, base))

    # sign-offs
    rec.inspector_name = form.get("inspector_name") or None
    rec.inspector_title = form.get("inspector_title") or None
    rec.inspector_date = _parse_date(form.get("inspector_date"))

    rec.site_resp_name = form.get("site_resp_name") or None
    rec.site_resp_title = form.get("site_resp_title") or None
    rec.site_resp_date = _parse_date(form.get("site_resp_date"))

    # photo comments
    rec.before_photo_comment = form.get("before_photo_comment") or None
    rec.after_photo_comment = form.get("after_photo_comment") or None

    # contractors cannot change approval/access
    rec.access = "PUBLIC"
    rec.role = "CONTRACTOR"

    # ✅ uploads (overwrite only if new file provided)
    before_upload = form.get("before_photo")
    after_upload = form.get("after_photo")

    before_path = _save_upload_image(before_upload, "cpc", rec.id, "before")
    after_path = _save_upload_image(after_upload, "cpc", rec.id, "after")

    if before_path:
        rec.before_photo_path = before_path
    if after_path:
        rec.after_photo_path = after_path

    rec.action_by = get_username_for_audit(request, db=db)
    rec.updated_at = datetime.utcnow()

    db.add(rec)
    db.commit()
    return RedirectResponse(url=request.url_for("ctr_cpc_index"), status_code=303)


@router.get("/construction-project/{rec_id}/photo/{which}", name="ctr_cpc_photo")
def ctr_cpc_photo(rec_id: int, which: str, request: Request, db: Session = Depends(get_db), user=Depends(get_current_contractor)):
    me_id = getattr(user, "id", None)

    rec = db.query(ConstructionProjectChecklist).get(rec_id)
    if not rec:
        raise HTTPException(status_code=404, detail="Checklist not found")

    rec_role = (rec.role or "CONSULTANT").upper()
    rec_access = (rec.access or "PUBLIC").upper()
    owner_id = _owner_id(rec)

    if rec_role == "CONTRACTOR":
        if owner_id != me_id:
            raise HTTPException(status_code=403, detail="Not allowed")
    else:
        if rec_access != "PUBLIC":
            raise HTTPException(status_code=403, detail="Not allowed")

    rel = rec.before_photo_path if which == "before" else rec.after_photo_path
    if not rel:
        raise HTTPException(status_code=404, detail="No image")

    abs_path = Path("app/static") / rel
    if not abs_path.exists():
        raise HTTPException(status_code=404, detail="Missing file")

    return FileResponse(abs_path)


@router.get("/construction-project/{rec_id}/export", name="ctr_cpc_export")
def ctr_cpc_export(rec_id: int, request: Request, user=Depends(get_current_contractor)):
    return RedirectResponse(url=request.url_for("con_cpc_export", rec_id=rec_id), status_code=303)

# -----------------------------------------------
# Electricity Rooms, Transformers & Generators Checklist (ERTG) - CONTRACTOR
# -----------------------------------------------

@router.get("/electricity-rooms", response_class=HTMLResponse, name="ctr_ertg_index")
def ctr_ertg_index(
    request: Request,
    db: Session = Depends(get_db),
    user=Depends(get_current_contractor),
):
    me_id = getattr(user, "id", None)

    records = (
        db.query(ElectricityRoomsChecklist)
        .order_by(ElectricityRoomsChecklist.created_at.desc())
        .all()
    )

    today = date.today()
    contractor_rows = []
    consultant_rows = []

    for ev in records:
        intake = ev.checklist_date or ev.created_at
        intake_date_obj = intake.date() if hasattr(intake, "date") else intake
        intake_str = intake_date_obj.strftime("%Y-%m-%d") if intake_date_obj else None

        # ✅ BSC days passed logic (open/close aware)
        elapsed = getattr(ev, "elapsed_days", None)
        elapsed = int(elapsed) if elapsed is not None else 0

        opened_at = getattr(ev, "opened_at", None)
        is_closed = bool(getattr(ev, "is_closed", False)) or ((ev.record_status or "").upper() == "CLOSED")

        open_days = 0
        if not is_closed:
            if opened_at and hasattr(opened_at, "date"):
                open_days = (today - opened_at.date()).days
            else:
                fallback_start = ev.checklist_date or (ev.created_at.date() if getattr(ev, "created_at", None) else None)
                if fallback_start:
                    open_days = (today - fallback_start).days

        if open_days < 0:
            open_days = 0

        days_passed = elapsed + open_days if elapsed is not None else (open_days if open_days else None)

        row = {
            "record": ev,
            "intake_date": intake_str,
            "days_passed": days_passed,
            "action_by_name": getattr(ev, "action_by", None),
            "record_status": (ev.record_status or "OPEN").upper(),
            "access": (ev.access or "PUBLIC").upper(),
            "status": ev.status or "Under Review",
            "role": (ev.role or "CONSULTANT").upper(),
        }

        role = row["role"]
        access = row["access"]
        owner_id = _owner_id(ev)

        if role == "CONTRACTOR":
            # Contractor sees ONLY his own contractor records
            if owner_id == me_id:
                contractor_rows.append(row)
        else:
            # Contractor sees consultant PUBLIC records only
            if access == "PUBLIC":
                consultant_rows.append(row)

    return templates.TemplateResponse(
        "consultant/hse/ertg_list.html",
        {
            "request": request,
            "user": user,
            "role": "contractor",
            "contractor_rows": contractor_rows,
            "consultant_rows": consultant_rows,
        },
    )


@router.get("/electricity-rooms/new", response_class=HTMLResponse, name="ctr_ertg_new")
def ctr_ertg_new(request: Request, user=Depends(get_current_contractor)):
    return templates.TemplateResponse(
        "consultant/hse/ertg_form.html",
        {
            "request": request,
            "record": None,
            "user": user,
            "role": "contractor",
            "read_only": False,
        },
    )


@router.get("/electricity-rooms/{rec_id}", response_class=HTMLResponse, name="ctr_ertg_detail")
def ctr_ertg_detail(
    rec_id: int,
    request: Request,
    db: Session = Depends(get_db),
    user=Depends(get_current_contractor),
):
    rec = db.query(ElectricityRoomsChecklist).get(rec_id)
    if not rec:
        raise HTTPException(status_code=404, detail="Checklist not found")

    me_id = getattr(user, "id", None)
    rec_role = (rec.role or "CONSULTANT").upper()
    rec_access = (rec.access or "PUBLIC").upper()
    rec_owner_id = _owner_id(rec)

    if rec_role == "CONTRACTOR":
        if rec_owner_id != me_id:
            raise HTTPException(status_code=403, detail="Not allowed")
        read_only = False
    else:
        if rec_access != "PUBLIC":
            raise HTTPException(status_code=403, detail="Not allowed")
        read_only = True

    return templates.TemplateResponse(
        "consultant/hse/ertg_form.html",
        {
            "request": request,
            "record": rec,
            "user": user,
            "role": "contractor",
            "read_only": read_only,
        },
    )


@router.post("/electricity-rooms/new", name="ctr_ertg_create")
async def ctr_ertg_create(
    request: Request,
    db: Session = Depends(get_db),
    user=Depends(get_current_contractor),
):
    form = await request.form()
    username = get_username_for_audit(request, db=db)

    def _get(name: str) -> str | None:
        v = (form.get(name) or "").strip()
        return v or None

    rec = ElectricityRoomsChecklist(
        sector=_get("sector"),
        wds_cbu=_get("wds_cbu"),
        site=_get("site"),
        supervision=_get("supervision"),
        operator=_get("operator"),
        address=_get("address"),
        crew_total=_get("crew_total"),
        checklist_date=_parse_date(form.get("checklist_date")),

        inspector_name=_get("inspector_name"),
        inspector_title=_get("inspector_title"),
        inspector_date=_parse_date(form.get("inspector_date")),

        site_resp_name=_get("site_resp_name"),
        site_resp_title=_get("site_resp_title"),
        site_resp_date=_parse_date(form.get("site_resp_date")),

        # ✅ photo comments
        before_photo_comment=_get("before_photo_comment"),
        after_photo_comment=_get("after_photo_comment"),

        # contractor rule: always PUBLIC + under review
        approval_status="UNDER_REVIEW",
        status="UNDER_REVIEW",
        approval_comments=None,
        approval_name=None,
        approval_date=None,
        approval_signature_data=None,

        access="PUBLIC",
        record_status="OPEN",
        is_closed=False,
        role="CONTRACTOR",

        created_at=datetime.utcnow(),
        action_by=username,
        created_by_id=getattr(user, "id", None),
    )

    for i in range(1, 19):
        setattr(rec, f"os{i}", _pick_yna(form, f"os{i}"))

    db.add(rec)
    db.commit()
    db.refresh(rec)

    # ✅ uploads
    before_upload = form.get("before_photo")
    after_upload = form.get("after_photo")

    before_path = _save_upload_image(before_upload, "ertg", rec.id, "before")
    after_path = _save_upload_image(after_upload, "ertg", rec.id, "after")

    if before_path:
        rec.before_photo_path = before_path
    if after_path:
        rec.after_photo_path = after_path

    if before_path or after_path:
        db.add(rec)
        db.commit()

    return RedirectResponse(url=request.url_for("ctr_ertg_index"), status_code=303)


@router.post("/electricity-rooms/{rec_id}", name="ctr_ertg_update")
async def ctr_ertg_update(
    rec_id: int,
    request: Request,
    db: Session = Depends(get_db),
    user=Depends(get_current_contractor),
):
    rec = db.query(ElectricityRoomsChecklist).get(rec_id)
    if not rec:
        raise HTTPException(status_code=404, detail="Checklist not found")

    if (rec.role or "CONSULTANT").upper() != "CONTRACTOR":
        raise HTTPException(status_code=403, detail="Not allowed")

    me_id = getattr(user, "id", None)
    if _owner_id(rec) != me_id:
        raise HTTPException(status_code=403, detail="Not allowed")

    if rec.is_closed or (rec.record_status or "").upper() == "CLOSED":
        raise HTTPException(status_code=403, detail="Record is closed")

    form = await request.form()

    def _get(name: str) -> str | None:
        v = (form.get(name) or "").strip()
        return v or None

    rec.sector = _get("sector")
    rec.wds_cbu = _get("wds_cbu")
    rec.site = _get("site")
    rec.supervision = _get("supervision")
    rec.operator = _get("operator")
    rec.address = _get("address")
    rec.crew_total = _get("crew_total")
    rec.checklist_date = _parse_date(form.get("checklist_date"))

    for i in range(1, 19):
        setattr(rec, f"os{i}", _pick_yna(form, f"os{i}"))

    rec.inspector_name = _get("inspector_name")
    rec.inspector_title = _get("inspector_title")
    rec.inspector_date = _parse_date(form.get("inspector_date"))

    rec.site_resp_name = _get("site_resp_name")
    rec.site_resp_title = _get("site_resp_title")
    rec.site_resp_date = _parse_date(form.get("site_resp_date"))

    # ✅ photo comments
    rec.before_photo_comment = _get("before_photo_comment")
    rec.after_photo_comment = _get("after_photo_comment")

    # contractor cannot change approval/access
    rec.access = "PUBLIC"
    rec.approval_status = "UNDER_REVIEW"
    rec.status = "UNDER_REVIEW"

    # ✅ uploads (overwrite only if new file provided)
    before_upload = form.get("before_photo")
    after_upload = form.get("after_photo")

    before_path = _save_upload_image(before_upload, "ertg", rec.id, "before")
    after_path = _save_upload_image(after_upload, "ertg", rec.id, "after")

    if before_path:
        rec.before_photo_path = before_path
    if after_path:
        rec.after_photo_path = after_path

    rec.action_by = get_username_for_audit(request, db=db)
    rec.updated_at = datetime.utcnow()

    db.add(rec)
    db.commit()
    return RedirectResponse(url=request.url_for("ctr_ertg_index"), status_code=303)


@router.get("/electricity-rooms/{rec_id}/photo/{which}", name="ctr_ertg_photo")
def ctr_ertg_photo(
    rec_id: int,
    which: str,
    request: Request,
    db: Session = Depends(get_db),
    user=Depends(get_current_contractor),
):
    me_id = getattr(user, "id", None)

    rec = db.query(ElectricityRoomsChecklist).get(rec_id)
    if not rec:
        raise HTTPException(status_code=404, detail="Checklist not found")

    rec_role = (rec.role or "CONSULTANT").upper()
    rec_access = (rec.access or "PUBLIC").upper()
    owner_id = _owner_id(rec)

    if rec_role == "CONTRACTOR":
        if owner_id != me_id:
            raise HTTPException(status_code=403, detail="Not allowed")
    else:
        if rec_access != "PUBLIC":
            raise HTTPException(status_code=403, detail="Not allowed")

    rel = rec.before_photo_path if which == "before" else rec.after_photo_path
    if not rel:
        raise HTTPException(status_code=404, detail="No image")

    abs_path = Path("app/static") / rel
    if not abs_path.exists():
        raise HTTPException(status_code=404, detail="Missing file")

    return FileResponse(abs_path)


@router.get("/electricity-rooms/{rec_id}/export", name="ctr_ertg_export")
def ctr_ertg_export(rec_id: int, request: Request, user=Depends(get_current_contractor)):
    return RedirectResponse(url=request.url_for("con_ertg_export", rec_id=rec_id), status_code=303)


# ---------------------------------------------------------------------------
# Elevator Safety Checklist
# ---------------------------------------------------------------------------

@router.get("/elevator-safety", response_class=HTMLResponse, name="ctr_esc_index")
def ctr_esc_index(
    request: Request,
    db: Session = Depends(get_db),
    user=Depends(get_current_contractor),
):
    me_id = getattr(user, "id", None)

    records = (
        db.query(ElevatorSafetyChecklist)
        .order_by(ElevatorSafetyChecklist.created_at.desc())
        .all()
    )

    today = date.today()
    contractor_rows = []
    consultant_rows = []

    for ev in records:
        intake = ev.checklist_date or ev.created_at
        intake_date_obj = intake.date() if hasattr(intake, "date") else intake
        intake_str = intake_date_obj.strftime("%Y-%m-%d") if intake_date_obj else None

        # ✅ BSC days passed logic (open/close aware)
        elapsed = getattr(ev, "elapsed_days", None)
        elapsed = int(elapsed) if elapsed is not None else 0

        opened_at = getattr(ev, "opened_at", None)
        is_closed = bool(getattr(ev, "is_closed", False)) or ((ev.record_status or "").upper() == "CLOSED")

        open_days = 0
        if not is_closed:
            if opened_at and hasattr(opened_at, "date"):
                open_days = (today - opened_at.date()).days
            else:
                fallback_start = ev.checklist_date or (ev.created_at.date() if getattr(ev, "created_at", None) else None)
                if fallback_start:
                    open_days = (today - fallback_start).days

        if open_days < 0:
            open_days = 0

        days_passed = elapsed + open_days if (elapsed is not None) else (open_days if open_days else None)

        row = {
            "record": ev,
            "intake_date": intake_str,
            "days_passed": days_passed,
            "action_by_name": getattr(ev, "action_by", None),
            "record_status": (ev.record_status or "OPEN").upper(),
            "access": (ev.access or "PUBLIC").upper(),
            "status": (ev.approval_status or ev.status or "UNDER_REVIEW").upper(),
            "role": (ev.role or "CONSULTANT").upper(),
        }

        role_val = row["role"]
        access_val = row["access"]
        owner_id = _owner_id(ev)

        if role_val == "CONTRACTOR":
            # ✅ Contractor sees ONLY his own contractor records
            if owner_id == me_id:
                contractor_rows.append(row)
        else:
            # ✅ Contractor sees consultant PUBLIC only
            if access_val == "PUBLIC":
                consultant_rows.append(row)

    return templates.TemplateResponse(
        "consultant/hse/elevator_safety_list.html",
        {
            "request": request,
            "user": user,
            "role": "contractor",
            "contractor_rows": contractor_rows,
            "consultant_rows": consultant_rows,
        },
    )

@router.get("/elevator-safety/new", response_class=HTMLResponse, name="ctr_esc_new")
def ctr_esc_new(request: Request, user=Depends(get_current_contractor)):
    return templates.TemplateResponse(
        "consultant/hse/elevator_safety_form.html",
        {
            "request": request,
            "record": None,
            "user": user,
            "role": "contractor",
            "read_only": False,
        },
    )

@router.get("/elevator-safety/{rec_id}", response_class=HTMLResponse, name="ctr_esc_detail")
def ctr_esc_detail(
    rec_id: int,
    request: Request,
    db: Session = Depends(get_db),
    user=Depends(get_current_contractor),
):
    rec = db.query(ElevatorSafetyChecklist).get(rec_id)
    if not rec:
        raise HTTPException(status_code=404, detail="Checklist not found")

    me_id = getattr(user, "id", None)
    rec_role = (rec.role or "CONSULTANT").upper()
    rec_access = (rec.access or "PUBLIC").upper()
    rec_owner_id = _owner_id(rec)

    if rec_role == "CONTRACTOR":
        if rec_owner_id != me_id:
            raise HTTPException(status_code=403, detail="Not allowed")
        read_only = False
    else:
        if rec_access != "PUBLIC":
            raise HTTPException(status_code=403, detail="Not allowed")
        read_only = True

    return templates.TemplateResponse(
        "consultant/hse/elevator_safety_form.html",
        {
            "request": request,
            "record": rec,
            "user": user,
            "role": "contractor",
            "read_only": read_only,
        },
    )

@router.post("/elevator-safety/new", name="ctr_esc_create")
async def ctr_esc_create(
    request: Request,
    db: Session = Depends(get_db),
    user=Depends(get_current_contractor),
):
    form = await request.form()
    username = get_username_for_audit(request, db=db)

    def _get(name: str):
        v = (form.get(name) or "").strip()
        return v or None

    rec = ElevatorSafetyChecklist(
        sector=_get("sector"),
        wds_cbu=_get("wds_cbu"),
        site=_get("site"),
        supervision=_get("supervision"),
        operator=_get("operator"),
        address=_get("address"),
        crew_total=_get("crew_total"),
        checklist_date=_parse_date(form.get("checklist_date")),

        **{f"q{i}": _pick_yna(form, f"q{i}") for i in range(1, 12)},

        remarks=_get("remarks"),

        inspector_name=_get("inspector_name"),
        inspector_title=_get("inspector_title"),
        inspector_date=_parse_date(form.get("inspector_date")),

        site_responsible_name=_get("site_responsible_name"),
        site_responsible_title=_get("site_responsible_title"),
        site_responsible_date=_parse_date(form.get("site_responsible_date")),

        before_photo_comment=_get("before_photo_comment"),
        after_photo_comment=_get("after_photo_comment"),

        # contractor rule: always PUBLIC + under review
        approval_status="UNDER_REVIEW",
        status="UNDER_REVIEW",
        approval_comments=None,
        approval_name=None,
        approval_date=None,
        approval_signature_data=None,

        access="PUBLIC",
        record_status="OPEN",
        is_closed=False,
        role="CONTRACTOR",

        created_at=datetime.utcnow(),
        action_by=username,
    )

    rec.created_by_id = getattr(user, "id", None)

    db.add(rec)
    db.commit()
    db.refresh(rec)

    # ✅ uploads
    before_upload = form.get("before_photo")
    after_upload = form.get("after_photo")

    before_path = _save_upload_image(before_upload, "esc", rec.id, "before")
    after_path = _save_upload_image(after_upload, "esc", rec.id, "after")

    if before_path:
        rec.before_photo_path = before_path
    if after_path:
        rec.after_photo_path = after_path

    if before_path or after_path:
        db.add(rec)
        db.commit()

    return RedirectResponse(url=request.url_for("ctr_esc_index"), status_code=303)

@router.post("/elevator-safety/{rec_id}", name="ctr_esc_update")
async def ctr_esc_update(
    rec_id: int,
    request: Request,
    db: Session = Depends(get_db),
    user=Depends(get_current_contractor),
):
    rec = db.query(ElevatorSafetyChecklist).get(rec_id)
    if not rec:
        raise HTTPException(status_code=404, detail="Checklist not found")

    if (rec.role or "CONSULTANT").upper() != "CONTRACTOR":
        raise HTTPException(status_code=403, detail="Not allowed")

    me_id = getattr(user, "id", None)
    if _owner_id(rec) != me_id:
        raise HTTPException(status_code=403, detail="Not allowed")

    # ✅ prevent editing when closed (BSC behavior)
    if rec.is_closed or (rec.record_status or "").upper() == "CLOSED":
        raise HTTPException(status_code=403, detail="Record is closed")

    form = await request.form()

    def _get(name: str):
        v = (form.get(name) or "").strip()
        return v or None

    rec.sector = _get("sector")
    rec.wds_cbu = _get("wds_cbu")
    rec.site = _get("site")
    rec.supervision = _get("supervision")
    rec.operator = _get("operator")
    rec.address = _get("address")
    rec.crew_total = _get("crew_total")
    rec.checklist_date = _parse_date(form.get("checklist_date"))

    for i in range(1, 12):
        setattr(rec, f"q{i}", _pick_yna(form, f"q{i}"))

    rec.remarks = _get("remarks")

    rec.inspector_name = _get("inspector_name")
    rec.inspector_title = _get("inspector_title")
    rec.inspector_date = _parse_date(form.get("inspector_date"))

    rec.site_responsible_name = _get("site_responsible_name")
    rec.site_responsible_title = _get("site_responsible_title")
    rec.site_responsible_date = _parse_date(form.get("site_responsible_date"))

    rec.before_photo_comment = _get("before_photo_comment")
    rec.after_photo_comment = _get("after_photo_comment")

    # contractor cannot change approval/access
    rec.access = "PUBLIC"
    rec.approval_status = "UNDER_REVIEW"
    rec.status = "UNDER_REVIEW"

    # ✅ uploads (overwrite only if new file provided)
    before_upload = form.get("before_photo")
    after_upload = form.get("after_photo")

    before_path = _save_upload_image(before_upload, "esc", rec.id, "before")
    after_path = _save_upload_image(after_upload, "esc", rec.id, "after")

    if before_path:
        rec.before_photo_path = before_path
    if after_path:
        rec.after_photo_path = after_path

    rec.action_by = get_username_for_audit(request, db=db)
    rec.updated_at = datetime.utcnow()

    db.add(rec)
    db.commit()

    return RedirectResponse(url=request.url_for("ctr_esc_index"), status_code=303)

@router.get("/elevator-safety/{rec_id}/photo/{which}", name="ctr_esc_photo")
def ctr_esc_photo(
    rec_id: int,
    which: str,
    request: Request,
    db: Session = Depends(get_db),
    user=Depends(get_current_contractor),
):
    me_id = getattr(user, "id", None)

    rec = db.query(ElevatorSafetyChecklist).get(rec_id)
    if not rec:
        raise HTTPException(status_code=404, detail="Checklist not found")

    rec_role = (rec.role or "CONSULTANT").upper()
    rec_access = (rec.access or "PUBLIC").upper()
    owner_id = _owner_id(rec)

    if rec_role == "CONTRACTOR":
        if owner_id != me_id:
            raise HTTPException(status_code=403, detail="Not allowed")
    else:
        if rec_access != "PUBLIC":
            raise HTTPException(status_code=403, detail="Not allowed")

    rel = rec.before_photo_path if which == "before" else rec.after_photo_path
    if not rel:
        raise HTTPException(status_code=404, detail="No image")

    abs_path = Path("app/static") / rel
    if not abs_path.exists():
        raise HTTPException(status_code=404, detail="Missing file")

    return FileResponse(abs_path)

@router.get("/elevator-safety/{rec_id}/export", name="ctr_esc_export")
def ctr_esc_export(rec_id: int, request: Request, user=Depends(get_current_contractor)):
    # ✅ Reuse consultant export (BSC pattern)
    return RedirectResponse(url=request.url_for("con_esc_export", rec_id=rec_id), status_code=303)

# ---------------------------------------------------------------------------
# EXCAVATION / TRENCHES CHECKLIST
# ---------------------------------------------------------------------------

@router.get("/excavation-trenches", response_class=HTMLResponse, name="ctr_excavation_index")
def ctr_excavation_index(
    request: Request,
    db: Session = Depends(get_db),
    user=Depends(get_current_contractor),
):
    """
    Contractor view:
      - Contractor rows (CONTRACTOR) -> usually show all their own (optionally their own only)
      - Consultant rows (CONSULTANT, PUBLIC only)
    Calculates days_passed, freezes when closed.
    """
    records = (
        db.query(ExcavationTrenchesChecklist)
        .order_by(ExcavationTrenchesChecklist.created_at.desc())
        .all()
    )

    today = date.today()
    consultant_rows = []
    contractor_rows = []

    me = request.session.get("user_id")  # if you use session user_id in other modules

    for r in records:
        intake = r.inspector_date or (r.created_at.date() if r.created_at else None)

        if intake:
            end_date = today
            if r.is_closed and r.closed_at:
                end_date = r.closed_at.date()
            days_passed = (end_date - intake).days
            intake_str = intake.strftime("%Y-%m-%d")
        else:
            days_passed = None
            intake_str = None

        approval_status = (r.approval_status or r.status or "UNDER_REVIEW").strip().upper()
        access = (r.access or "PUBLIC").strip().upper()
        rec_status = (r.record_status or ("CLOSED" if r.is_closed else "OPEN")).strip().upper()
        role_val = (r.role or "CONTRACTOR").strip().upper()

        row = {
            "record": r,
            "intake_date": intake_str,
            "days_passed": days_passed,
            "action_by_name": getattr(r, "action_by", None),
            "record_status": rec_status,
            "access": access,
            "status": approval_status,
            "role": role_val,
        }

        if role_val == "CONSULTANT":
            # Contractor can only see PUBLIC consultant records
            if access == "PUBLIC":
                consultant_rows.append(row)
        else:
            # Contractor records: show only their own PRIVATE, but allow PUBLIC as well
            # If you want "only my records", enforce created_by_id check:
            # if getattr(r, "created_by_id", None) == getattr(user, "id", None):
            contractor_rows.append(row)

    return templates.TemplateResponse(
        "consultant/hse/excavation_trenches_list.html",
        {
            "request": request,
            "user": _get_user_safe(request),
            "role": "contractor",
            "consultant_rows": consultant_rows,
            "contractor_rows": contractor_rows,
        },
    )


@router.get("/excavation-trenches/new", response_class=HTMLResponse, name="ctr_excavation_new")
def ctr_excavation_new(request: Request, user=Depends(get_current_contractor)):
    return templates.TemplateResponse(
        "consultant/hse/excavation_trenches_form.html",
        {
            "request": request,
            "record": None,
            "user": _get_user_safe(request),
            "role": "contractor",
        },
    )


@router.get("/excavation-trenches/{rec_id}", response_class=HTMLResponse, name="ctr_excavation_detail")
def ctr_excavation_detail(
    rec_id: int,
    request: Request,
    db: Session = Depends(get_db),
    user=Depends(get_current_contractor),
):
    rec = db.query(ExcavationTrenchesChecklist).get(rec_id)
    if not rec:
        raise HTTPException(status_code=404, detail="Excavation checklist not found")

    # ownership guard
    uid = getattr(user, "id", None)
    if rec.role != "CONTRACTOR" or not uid or rec.created_by_id != uid:
        raise HTTPException(status_code=403, detail="Not allowed")

    return templates.TemplateResponse(
        "consultant/hse/excavation_trenches_form.html",
        {
            "request": request,
            "record": rec,
            "user": _get_user_safe(request),
            "role": "contractor",
        },
    )


@router.post("/excavation-trenches/new", name="ctr_excavation_create")
async def ctr_excavation_create(
    request: Request,
    db: Session = Depends(get_db),
    user=Depends(get_current_contractor),
):
    form = await request.form()

    # contractors submit under review; consultants approve later
    approval_status = "UNDER_REVIEW"

    rec = ExcavationTrenchesChecklist(
        # general
        sector=_get_val(form, "sector"),
        wds_cbu=_get_val(form, "wds_cbu"),
        project_name=_get_val(form, "project_name"),
        supervision=_get_val(form, "supervision"),
        contractor=_get_val(form, "contractor"),
        contract_no=_get_val(form, "contract_no"),
        city=_get_val(form, "city"),
        district=_get_val(form, "district"),
        street=_get_val(form, "street"),
        line_no=_get_val(form, "line_no"),
        trench_no=_get_val(form, "trench_no"),
        trench_length=_get_val(form, "trench_length"),
        trench_width=_get_val(form, "trench_width"),

        # questions
        **{f"q{i}": _pick_yna(form, f"q{i}") for i in range(1, 54)},

        remarks=_get_val(form, "remarks"),

        # sign-off
        inspector_name=_get_val(form, "inspector_name"),
        inspector_title=_get_val(form, "inspector_title"),
        inspector_date=_parse_date(form.get("inspector_date")),
        inspector_time=_get_val(form, "inspector_time"),
        inspector_day=_get_val(form, "inspector_day"),

        contractor_pm_name=_get_val(form, "contractor_pm_name"),
        contractor_pm_title=_get_val(form, "contractor_pm_title"),
        contractor_pm_date=_parse_date(form.get("contractor_pm_date")),

        consultant_pm_name=_get_val(form, "consultant_pm_name"),
        consultant_pm_title=_get_val(form, "consultant_pm_title"),
        consultant_pm_date=_parse_date(form.get("consultant_pm_date")),

        nwc_pm_name=_get_val(form, "nwc_pm_name"),
        nwc_pm_title=_get_val(form, "nwc_pm_title"),
        nwc_pm_date=_parse_date(form.get("nwc_pm_date")),

        # approval fields (left empty; consultant fills)
        approval_status=approval_status,
        approval_comments=None,
        approval_name=None,
        approval_date=None,
        approval_signature_data=None,

        # meta
        access="PUBLIC",         # keep consistent with your current form (no access selector for contractor)
        record_status="OPEN",
        is_closed=False,
        closed_at=None,
        role="CONTRACTOR",
        status=approval_status,  # keep legacy in sync
        action_by=get_username_for_audit(request, db=db),

        created_at=datetime.utcnow(),
        updated_at=datetime.utcnow(),
        created_by_id=getattr(user, "id", None),
    )

    db.add(rec)
    db.commit()

    return RedirectResponse(url=request.url_for("ctr_excavation_index"), status_code=303)


@router.post("/excavation-trenches/{rec_id}", name="ctr_excavation_update")
async def ctr_excavation_update(
    rec_id: int,
    request: Request,
    db: Session = Depends(get_db),
    user=Depends(get_current_contractor),
):
    rec = db.query(ExcavationTrenchesChecklist).get(rec_id)
    if not rec:
        raise HTTPException(status_code=404, detail="Excavation checklist not found")

    uid = getattr(user, "id", None)
    if rec.role != "CONTRACTOR" or not uid or rec.created_by_id != uid:
        raise HTTPException(status_code=403, detail="Not allowed")

    form = await request.form()

    # general
    rec.sector = _get_val(form, "sector")
    rec.wds_cbu = _get_val(form, "wds_cbu")
    rec.project_name = _get_val(form, "project_name")
    rec.supervision = _get_val(form, "supervision")
    rec.contractor = _get_val(form, "contractor")
    rec.contract_no = _get_val(form, "contract_no")
    rec.city = _get_val(form, "city")
    rec.district = _get_val(form, "district")
    rec.street = _get_val(form, "street")
    rec.line_no = _get_val(form, "line_no")
    rec.trench_no = _get_val(form, "trench_no")
    rec.trench_length = _get_val(form, "trench_length")
    rec.trench_width = _get_val(form, "trench_width")

    for i in range(1, 54):
        setattr(rec, f"q{i}", _pick_yna(form, f"q{i}"))

    rec.remarks = _get_val(form, "remarks")

    # sign-off
    rec.inspector_name = _get_val(form, "inspector_name")
    rec.inspector_title = _get_val(form, "inspector_title")
    rec.inspector_date = _parse_date(form.get("inspector_date"))
    rec.inspector_time = _get_val(form, "inspector_time")
    rec.inspector_day = _get_val(form, "inspector_day")

    rec.contractor_pm_name = _get_val(form, "contractor_pm_name")
    rec.contractor_pm_title = _get_val(form, "contractor_pm_title")
    rec.contractor_pm_date = _parse_date(form.get("contractor_pm_date"))

    rec.consultant_pm_name = _get_val(form, "consultant_pm_name")
    rec.consultant_pm_title = _get_val(form, "consultant_pm_title")
    rec.consultant_pm_date = _parse_date(form.get("consultant_pm_date"))

    rec.nwc_pm_name = _get_val(form, "nwc_pm_name")
    rec.nwc_pm_title = _get_val(form, "nwc_pm_title")
    rec.nwc_pm_date = _parse_date(form.get("nwc_pm_date"))

    # contractor cannot modify approval fields
    rec.action_by = get_username_for_audit(request, db=db)
    rec.updated_at = datetime.utcnow()

    db.add(rec)
    db.commit()

    return RedirectResponse(url=request.url_for("ctr_excavation_index"), status_code=303)


@router.post("/excavation-trenches/{rec_id}/toggle", name="ctr_excavation_toggle")
def ctr_excavation_toggle(
    rec_id: int,
    request: Request,
    db: Session = Depends(get_db),
    user=Depends(get_current_contractor),
):
    rec = db.query(ExcavationTrenchesChecklist).get(rec_id)
    if not rec:
        raise HTTPException(status_code=404, detail="Checklist not found")

    uid = getattr(user, "id", None)
    if rec.role != "CONTRACTOR" or not uid or rec.created_by_id != uid:
        raise HTTPException(status_code=403, detail="Not allowed")

    if rec.is_closed:
        rec.is_closed = False
        rec.record_status = "OPEN"
        rec.closed_at = None
    else:
        rec.is_closed = True
        rec.record_status = "CLOSED"
        rec.closed_at = datetime.utcnow()

    rec.action_by = get_username_for_audit(request, db=db)
    rec.updated_at = datetime.utcnow()

    db.commit()
    db.refresh(rec)

    return RedirectResponse(url=request.url_for("ctr_excavation_index"), status_code=303)


@router.get("/excavation-trenches/{rec_id}/export", response_class=FileResponse, name="ctr_excavation_export")
def ctr_excavation_export(
    rec_id: int,
    db: Session = Depends(get_db),
    user=Depends(get_current_contractor),
):
    rec = db.query(ExcavationTrenchesChecklist).get(rec_id)
    if not rec:
        raise HTTPException(status_code=404, detail="Excavation checklist not found")

    uid = getattr(user, "id", None)
    if rec.role != "CONTRACTOR" or not uid or rec.created_by_id != uid:
        raise HTTPException(status_code=403, detail="Not allowed")

    out_path = export_excavation_trenches_checklist_to_word(rec)
    filename = out_path.split("/")[-1]

    return FileResponse(
        path=out_path,
        filename=filename,
        media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    )


# ---------------------------------------------------------------------------
# EMERGENCY EXITS INSPECTION CHECKLIST (STANDARD MODULE)
# ---------------------------------------------------------------------------


STATIC_DIR = Path(__file__).resolve().parents[1] / "static"  # app/static
from datetime import datetime, date as dt_date
@router.get("/emergency-exits", response_class=HTMLResponse, name="ctr_emergency_exits_index")
def ctr_emergency_exits_index(
    request: Request,
    db: Session = Depends(get_db),
    user=Depends(get_current_contractor),
):
    me_id = getattr(user, "id", None)

    records = (
        db.query(EmergencyExitsChecklist)
        .order_by(EmergencyExitsChecklist.created_at.desc())
        .all()
    )

    today = dt_date.today()
    contractor_rows = []
    consultant_rows = []

    for r in records:
        intake = r.date or (r.created_at.date() if r.created_at else None)

        role_val = (getattr(r, "role", None) or "CONSULTANT").strip().upper()
        access_val = (getattr(r, "access", None) or "PUBLIC").strip().upper()
        appr_val = _norm_approval(getattr(r, "approval_status", None) or getattr(r, "status", None))

        # days passed (same logic as consultant list)
        if getattr(r, "is_closed", False) and getattr(r, "closed_at", None):
            days_passed = r.elapsed_days if r.elapsed_days is not None else ((r.closed_at.date() - intake).days if intake else None)
        else:
            base = (r.opened_at.date() if getattr(r, "opened_at", None) else intake)
            open_days = (today - base).days if base else 0
            days_passed = (r.elapsed_days or 0) + open_days if base else None

        intake_str = intake.strftime("%Y-%m-%d") if intake else None

        row = {
            "record": r,
            "intake_date": intake_str,
            "days_passed": days_passed,
            "action_by_name": getattr(r, "action_by", None),
            "record_status": (getattr(r, "record_status", None) or ("CLOSED" if r.is_closed else "OPEN")).upper(),
            "access": access_val,
            "status": appr_val,
            "role": role_val,
        }

        if role_val == "CONTRACTOR":
            if getattr(r, "created_by_id", None) == me_id:
                contractor_rows.append(row)
        else:
            if access_val == "PUBLIC":
                consultant_rows.append(row)

    return templates.TemplateResponse(
        "consultant/hse/emergency_exits_list.html",
        {
            "request": request,
            "user": user,
            "role": "contractor",
            "contractor_rows": contractor_rows,
            "consultant_rows": consultant_rows,
        },
    )


@router.get("/emergency-exits/new", response_class=HTMLResponse, name="ctr_emergency_exits_new")
def ctr_emergency_exits_new(request: Request, user=Depends(get_current_contractor)):
    return templates.TemplateResponse(
        "consultant/hse/emergency_exits_form.html",
        {"request": request, "record": None, "user": user, "role": "contractor", "read_only": False},
    )


@router.get("/emergency-exits/{rec_id}", response_class=HTMLResponse, name="ctr_emergency_exits_detail")
def ctr_emergency_exits_detail(rec_id: int, request: Request, db: Session = Depends(get_db), user=Depends(get_current_contractor)):
    rec = db.query(EmergencyExitsChecklist).get(rec_id)
    if not rec:
        raise HTTPException(status_code=404, detail="Checklist not found")

    me_id = getattr(user, "id", None)
    rec_role = (rec.role or "CONSULTANT").strip().upper()
    rec_access = (rec.access or "PUBLIC").strip().upper()

    if rec_role == "CONTRACTOR":
        if getattr(rec, "created_by_id", None) != me_id:
            raise HTTPException(status_code=403, detail="Not allowed")
        read_only = False
    else:
        if rec_access != "PUBLIC":
            raise HTTPException(status_code=403, detail="Not allowed")
        read_only = True

    return templates.TemplateResponse(
        "consultant/hse/emergency_exits_form.html",
        {"request": request, "record": rec, "user": user, "role": "contractor", "read_only": read_only},
    )


@router.post("/emergency-exits/new", name="ctr_emergency_exits_create")
async def ctr_emergency_exits_create(request: Request, db: Session = Depends(get_db), user=Depends(get_current_contractor)):
    form = await request.form()

    def _get(name: str) -> Optional[str]:
        v = (form.get(name) or "").strip()
        return v or None

    me_id = getattr(user, "id", None)

    rec = EmergencyExitsChecklist(
        sector=_get("sector"),
        wds_cbu=_get("wds_cbu"),
        site=_get("site"),
        supervision=_get("supervision"),
        operator=_get("operator"),
        address=_get("address"),
        crew_total=_get("crew_total"),
        date=_parse_date(form.get("date")),

        remarks=_get("remarks"),

        inspector_name=_get("inspector_name"),
        inspector_title=_get("inspector_title"),
        inspector_date=_parse_date(form.get("inspector_date")),

        site_responsible_name=_get("site_responsible_name"),
        site_responsible_title=_get("site_responsible_title"),
        site_responsible_date=_parse_date(form.get("site_responsible_date")),

        approval_status="UNDER_REVIEW",
        status="UNDER_REVIEW",

        access="PUBLIC",
        record_status="OPEN",
        is_closed=False,
        role="CONTRACTOR",

        opened_at=datetime.utcnow(),
        elapsed_days=0,

        action_by=get_username_for_audit(request, db=db),
        created_by_id=me_id,
        created_at=datetime.utcnow(),
        updated_at=datetime.utcnow(),
    )

    for i in range(1, 18):
        setattr(rec, f"q{i}", _pick_yna(form, f"q{i}"))

    db.add(rec)
    db.commit()
    db.refresh(rec)

    # photos (optional)
    before_upload = form.get("before_photo")
    after_upload = form.get("after_photo")
    if before_upload:
        rec.before_photo_path = _save_upload_image(before_upload, "emergency-exits", rec.id, "before")
    if after_upload:
        rec.after_photo_path = _save_upload_image(after_upload, "emergency-exits", rec.id, "after")
    rec.before_photo_comment = _get("before_photo_comment")
    rec.after_photo_comment = _get("after_photo_comment")
    if before_upload or after_upload:
        db.commit()

    return RedirectResponse(url=request.url_for("ctr_emergency_exits_index"), status_code=303)


@router.post("/emergency-exits/{rec_id}", name="ctr_emergency_exits_update")
async def ctr_emergency_exits_update(rec_id: int, request: Request, db: Session = Depends(get_db), user=Depends(get_current_contractor)):
    rec = db.query(EmergencyExitsChecklist).get(rec_id)
    if not rec:
        raise HTTPException(status_code=404, detail="Checklist not found")

    if (rec.role or "CONSULTANT").strip().upper() != "CONTRACTOR":
        raise HTTPException(status_code=403, detail="Not allowed")

    me_id = getattr(user, "id", None)
    if getattr(rec, "created_by_id", None) != me_id:
        raise HTTPException(status_code=403, detail="Not allowed")

    if rec.is_closed or (rec.record_status or "").upper() == "CLOSED":
        raise HTTPException(status_code=403, detail="Record is closed")

    form = await request.form()

    def _get(name: str) -> Optional[str]:
        v = (form.get(name) or "").strip()
        return v or None

    rec.sector = _get("sector")
    rec.wds_cbu = _get("wds_cbu")
    rec.site = _get("site")
    rec.supervision = _get("supervision")
    rec.operator = _get("operator")
    rec.address = _get("address")
    rec.crew_total = _get("crew_total")
    rec.date = _parse_date(form.get("date"))

    for i in range(1, 18):
        setattr(rec, f"q{i}", _pick_yna(form, f"q{i}"))

    rec.remarks = _get("remarks")

    rec.inspector_name = _get("inspector_name")
    rec.inspector_title = _get("inspector_title")
    rec.inspector_date = _parse_date(form.get("inspector_date"))

    rec.site_responsible_name = _get("site_responsible_name")
    rec.site_responsible_title = _get("site_responsible_title")
    rec.site_responsible_date = _parse_date(form.get("site_responsible_date"))

    # contractor cannot change workflow fields
    rec.approval_status = "UNDER_REVIEW"
    rec.status = "UNDER_REVIEW"
    rec.access = "PUBLIC"

    # photos
    before_upload = form.get("before_photo")
    after_upload = form.get("after_photo")
    if before_upload:
        rec.before_photo_path = _save_upload_image(before_upload, "emergency-exits", rec.id, "before")
    if after_upload:
        rec.after_photo_path = _save_upload_image(after_upload, "emergency-exits", rec.id, "after")
    rec.before_photo_comment = _get("before_photo_comment")
    rec.after_photo_comment = _get("after_photo_comment")

    rec.action_by = get_username_for_audit(request, db=db)
    rec.updated_at = datetime.utcnow()

    db.commit()
    return RedirectResponse(url=request.url_for("ctr_emergency_exits_index"), status_code=303)


@router.get("/emergency-exits/{rec_id}/photo/{which}", name="ctr_emergency_exits_photo")
def ctr_emergency_exits_photo(rec_id: int, which: str, request: Request, db: Session = Depends(get_db), user=Depends(get_current_contractor)):
    me_id = getattr(user, "id", None)

    rec = db.query(EmergencyExitsChecklist).get(rec_id)
    if not rec:
        raise HTTPException(status_code=404, detail="Checklist not found")

    rec_role = (getattr(rec, "role", None) or "CONSULTANT").upper()
    rec_access = (getattr(rec, "access", None) or "PUBLIC").upper()
    owner_id = getattr(rec, "created_by_id", None)

    if rec_role == "CONTRACTOR":
        if owner_id != me_id:
            raise HTTPException(status_code=403, detail="Not allowed")
    else:
        if rec_access != "PUBLIC":
            raise HTTPException(status_code=403, detail="Not allowed")

    rel = rec.before_photo_path if which == "before" else rec.after_photo_path
    if not rel:
        raise HTTPException(status_code=404, detail="Photo not found")

    abs_path = STATIC_DIR / rel
    if not abs_path.exists():
        raise HTTPException(status_code=404, detail="File missing")

    return FileResponse(str(abs_path))


@router.get("/emergency-exits/{rec_id}/export", name="ctr_emergency_exits_export")
def ctr_emergency_exits_export(rec_id: int, request: Request, user=Depends(get_current_contractor)):
    return RedirectResponse(url=request.url_for("con_emergency_exits_export", rec_id=rec_id), status_code=303)

# ---------------------------------------------------------------------------
# FIXED CRANES CHECKLIST
# ---------------------------------------------------------------------------

def _owner_id(r):
    pass


@router.get("/fixed-cranes/{rec_id}/photo/{which}", name="ctr_fixed_crane_photo")
def ctr_fixed_crane_photo(
    rec_id: int,
    which: str,
    request: Request,
    db: Session = Depends(get_db),
    user=Depends(get_current_contractor),
):
    me_id = getattr(user, "id", None)

    rec = db.query(FixedCraneChecklist).get(rec_id)
    if not rec:
        raise HTTPException(status_code=404, detail="Checklist not found")

    rec_role = (rec.role or "CONSULTANT").upper()
    rec_access = (rec.access or "PUBLIC").upper()
    owner_id = _owner_id(rec)

    if rec_role == "CONTRACTOR":
        if owner_id != me_id:
            raise HTTPException(status_code=403, detail="Not allowed")
    else:
        if rec_access != "PUBLIC":
            raise HTTPException(status_code=403, detail="Not allowed")

    rel = rec.before_photo_path if which == "before" else rec.after_photo_path
    if not rel:
        raise HTTPException(status_code=404, detail="No image")

    abs_path = Path("app/static") / rel
    if not abs_path.exists():
        raise HTTPException(status_code=404, detail="Missing file")

    return FileResponse(abs_path)


@router.get("/fixed-cranes", response_class=HTMLResponse, name="ctr_fixed_crane_index")
def ctr_fixed_crane_index(
    request: Request,
    db: Session = Depends(get_db),
    user=Depends(get_current_contractor),
):
    records = (
        db.query(FixedCraneChecklist)
        .order_by(FixedCraneChecklist.created_at.desc())
        .all()
    )

    me_id = getattr(user, "id", None)

    def _owner_id(r: FixedCraneChecklist):
        return getattr(r, "created_by_id", None)

    consultant_rows = []
    contractor_rows = []

    for r in records:
        access_val = (r.access or "PUBLIC").upper()
        role_val = (r.role or "CONSULTANT").upper()
        owner_id = _owner_id(r)

        # Days passed: start = inspection_date fallback created_at, end = closed_at if closed else now
        start_dt = r.inspection_date or r.created_at
        days_passed = _days_between(start_dt, r.closed_at)

        intake_str = None
        if isinstance(start_dt, datetime):
            intake_str = start_dt.strftime("%Y-%m-%d")
        elif isinstance(start_dt, date):
            intake_str = start_dt.strftime("%Y-%m-%d")

        row = {
            "record": r,
            "inspection_date": r.inspection_date.strftime("%Y-%m-%d") if r.inspection_date else None,
            "intake_date": intake_str,
            "days_passed": days_passed,
            "action_by_name": getattr(r, "action_by", None),
            "record_status": (r.record_status or ("CLOSED" if r.is_closed else "OPEN")).upper(),
            "access": access_val,
            "status": (r.approval_status or r.status or "UNDER_REVIEW").upper(),
            "role": role_val,
        }

        if role_val == "CONTRACTOR":
            # contractor sees his own + legacy rows without created_by_id
            if owner_id in (None, me_id):
                contractor_rows.append(row)
        else:
            # contractor sees consultant PUBLIC only
            if access_val == "PUBLIC":
                consultant_rows.append(row)

    return templates.TemplateResponse(
        "consultant/hse/fixed_cranes_list.html",
        {
            "request": request,
            "user": user,
            "role": "contractor",
            "consultant_rows": consultant_rows,
            "contractor_rows": contractor_rows,
        },
    )



@router.get("/fixed-cranes/new", response_class=HTMLResponse, name="ctr_fixed_crane_new")
def ctr_fixed_crane_new(
    request: Request,
    user=Depends(get_current_contractor),
):
    return templates.TemplateResponse(
        "consultant/hse/fixed_cranes_form.html",
        {
            "request": request,
            "record": None,
            "user": user,
            "role": "contractor",
            "read_only": False,
        },
    )


@router.get("/fixed-cranes/{rec_id}", response_class=HTMLResponse, name="ctr_fixed_crane_detail")
def ctr_fixed_crane_detail(
    rec_id: int,
    request: Request,
    db: Session = Depends(get_db),
    user=Depends(get_current_contractor),
):
    rec = db.query(FixedCraneChecklist).get(rec_id)
    if not rec:
        raise HTTPException(status_code=404, detail="Checklist not found")

    me_id = getattr(user, "id", None)
    role_val = (rec.role or "CONSULTANT").upper()
    access_val = (rec.access or "PUBLIC").upper()
    owner = _owner_id(rec)

    if role_val == "CONTRACTOR":
        # Contractor can edit ONLY their own contractor record
        if owner != me_id:
            raise HTTPException(status_code=403, detail="Not allowed")
        read_only = False
    else:
        # Contractor can only VIEW consultant PUBLIC
        if access_val != "PUBLIC":
            raise HTTPException(status_code=403, detail="Not allowed")
        read_only = True

    return templates.TemplateResponse(
        "consultant/hse/fixed_cranes_form.html",
        {
            "request": request,
            "record": rec,
            "user": user,
            "role": "contractor",
            "read_only": read_only,
        },
    )


@router.post("/fixed-cranes/new", name="ctr_fixed_crane_create")
async def ctr_fixed_crane_create(
    request: Request,
    db: Session = Depends(get_db),
    user=Depends(get_current_contractor),
):
    form = await request.form()
    username = get_username_for_audit(request, db=db)

    def _get(name: str) -> Optional[str]:
        v = (form.get(name) or "").strip()
        return v or None

    rec = FixedCraneChecklist(
        # General
        sector=_get("sector"),
        wds_cbu=_get("wds_cbu"),
        site=_get("site"),
        supervision=_get("supervision"),
        operator=_get("operator"),
        address=_get("address"),
        crew_total=_get_int(form, "crew_total"),
        inspection_date=_parse_date(form.get("inspection_date")),

        # Y/N/NA
        q1=_pick_yna(form, "q1"),
        q2=_pick_yna(form, "q2"),
        q3=_pick_yna(form, "q3"),
        q4=_pick_yna(form, "q4"),
        q5=_pick_yna(form, "q5"),
        q6=_pick_yna(form, "q6"),
        q7=_pick_yna(form, "q7"),
        q8=_pick_yna(form, "q8"),

        # Sign-offs
        inspector_name=_get("inspector_name"),
        inspector_title=_get("inspector_title"),
        inspector_date=_parse_date(form.get("inspector_date")),
        inspector_signature_data=_get("inspector_signature_data"),

        site_resp_name=_get("site_resp_name"),
        site_resp_title=_get("site_resp_title"),
        site_resp_date=_parse_date(form.get("site_resp_date")),
        site_resp_signature_data=_get("site_resp_signature_data"),

        # ✅ Photos (BSC standard)
        before_photo_comment=_get("before_photo_comment"),
        after_photo_comment=_get("after_photo_comment"),

        # Contractor rule (BSC)
        access="PUBLIC",
        record_status="OPEN",
        is_closed=False,
        role="CONTRACTOR",
        status="Under Review",
        approval_status="UNDER_REVIEW",

        created_at=datetime.utcnow(),
        action_by=username,
    )

    # ✅ Ownership (BSC style)
    rec.user_id = getattr(user, "id", None)
    if hasattr(rec, "created_by_id"):
        rec.created_by_id = getattr(user, "id", None)

    db.add(rec)
    db.commit()
    db.refresh(rec)

    # ✅ Save uploaded photos
    before_upload = form.get("before_photo")
    after_upload = form.get("after_photo")

    before_path = _save_upload_image(before_upload, "fixed-cranes", rec.id, "before")
    after_path = _save_upload_image(after_upload, "fixed-cranes", rec.id, "after")

    if before_path:
        rec.before_photo_path = before_path
    if after_path:
        rec.after_photo_path = after_path

    if before_path or after_path:
        db.add(rec)
        db.commit()

    return RedirectResponse(url=request.url_for("ctr_fixed_crane_index"), status_code=303)



@router.post("/fixed-cranes/{rec_id}", name="ctr_fixed_crane_update")
async def ctr_fixed_crane_update(
    rec_id: int,
    request: Request,
    db: Session = Depends(get_db),
    user=Depends(get_current_contractor),
):
    rec = db.query(FixedCraneChecklist).get(rec_id)
    if not rec:
        raise HTTPException(status_code=404, detail="Checklist not found")

    # ✅ Must be contractor record
    if (rec.role or "CONSULTANT").upper() != "CONTRACTOR":
        raise HTTPException(status_code=403, detail="Not allowed")

    # ✅ Must be owner
    me_id = getattr(user, "id", None)
    if _owner_id(rec) != me_id:
        raise HTTPException(status_code=403, detail="Not allowed")

    # ✅ Cannot update if closed
    if rec.is_closed or (rec.record_status or "").upper() == "CLOSED":
        raise HTTPException(status_code=403, detail="Record is closed")

    form = await request.form()

    def _get(name: str) -> Optional[str]:
        v = (form.get(name) or "").strip()
        return v or None

    # General
    rec.sector = _get("sector")
    rec.wds_cbu = _get("wds_cbu")
    rec.site = _get("site")
    rec.supervision = _get("supervision")
    rec.operator = _get("operator")
    rec.address = _get("address")
    rec.crew_total = _get_int(form, "crew_total")
    rec.inspection_date = _parse_date(form.get("inspection_date"))

    # Y/N/NA
    for code in ("q1", "q2", "q3", "q4", "q5", "q6", "q7", "q8"):
        setattr(rec, code, _pick_yna(form, code))

    # Sign-offs
    rec.inspector_name = _get("inspector_name")
    rec.inspector_title = _get("inspector_title")
    rec.inspector_date = _parse_date(form.get("inspector_date"))
    rec.inspector_signature_data = _get("inspector_signature_data")

    rec.site_resp_name = _get("site_resp_name")
    rec.site_resp_title = _get("site_resp_title")
    rec.site_resp_date = _parse_date(form.get("site_resp_date"))
    rec.site_resp_signature_data = _get("site_resp_signature_data")

    # ✅ Photos (BSC standard)
    rec.before_photo_comment = _get("before_photo_comment")
    rec.after_photo_comment = _get("after_photo_comment")

    # Contractor cannot change approval/access
    rec.access = "PUBLIC"
    rec.approval_status = rec.approval_status or "UNDER_REVIEW"
    rec.status = rec.status or "Under Review"

    # ✅ uploads (overwrite only if new file provided)
    before_upload = form.get("before_photo")
    after_upload = form.get("after_photo")

    before_path = _save_upload_image(before_upload, "fixed-cranes", rec.id, "before")
    after_path = _save_upload_image(after_upload, "fixed-cranes", rec.id, "after")

    if before_path:
        rec.before_photo_path = before_path
    if after_path:
        rec.after_photo_path = after_path

    rec.action_by = get_username_for_audit(request, db=db)
    rec.updated_at = datetime.utcnow()

    db.add(rec)
    db.commit()

    return RedirectResponse(url=request.url_for("ctr_fixed_crane_index"), status_code=303)



@router.get("/fixed-cranes/{rec_id}/export", name="ctr_fixed_crane_export")
def ctr_fixed_crane_export(rec_id: int, request: Request, user=Depends(get_current_contractor)):
    # Reuse consultant export
    return RedirectResponse(url=request.url_for("con_fixed_crane_export", rec_id=rec_id), status_code=303)

# -----------------------------------------------
# Fire Alarm Equipment Inspection Checklist
# -----------------------------------------------

@router.get("/fire-alarm-equipment", response_class=HTMLResponse, name="ctr_fae_index")
def ctr_fae_index(request: Request, db: Session = Depends(get_db), user=Depends(get_current_contractor)):
    me_id = getattr(user, "id", None)

    records = (
        db.query(FireAlarmEquipmentChecklist)
        .order_by(FireAlarmEquipmentChecklist.created_at.desc())
        .all()
    )

    today = date.today()
    contractor_rows = []
    consultant_rows = []

    for ev in records:
        intake = ev.checklist_date or ev.created_at
        intake_date_obj = intake.date() if hasattr(intake, "date") else intake
        intake_str = intake_date_obj.strftime("%Y-%m-%d") if intake_date_obj else None

        # ✅ BSC DAYS PASSED LOGIC (open/close aware)
        elapsed = getattr(ev, "elapsed_days", None)
        elapsed = int(elapsed) if elapsed is not None else 0

        opened_at = getattr(ev, "opened_at", None)
        is_closed = bool(getattr(ev, "is_closed", False)) or ((ev.record_status or "").upper() == "CLOSED")

        open_days = 0
        if not is_closed:
            if opened_at and hasattr(opened_at, "date"):
                open_days = (today - opened_at.date()).days
            else:
                fallback_start = ev.checklist_date or (ev.created_at.date() if getattr(ev, "created_at", None) else None)
                if fallback_start:
                    open_days = (today - fallback_start).days

        if open_days < 0:
            open_days = 0

        days_passed = elapsed + open_days if (elapsed is not None) else (open_days if open_days else None)

        row = {
            "record": ev,
            "intake_date": intake_str,
            "days_passed": days_passed,
            "action_by_name": getattr(ev, "action_by", None),
            "record_status": (ev.record_status or "OPEN").upper(),
            "access": (ev.access or "PUBLIC").upper(),
            "status": ev.status or "Under Review",
            "role": (ev.role or "CONSULTANT").upper(),
        }

        role = row["role"]
        access = row["access"]
        owner_id = _owner_id(ev)

        if role == "CONTRACTOR":
            # Contractor sees ONLY his own contractor records
            if owner_id == me_id:
                contractor_rows.append(row)
        else:
            # Contractor sees consultant PUBLIC records only
            if access == "PUBLIC":
                consultant_rows.append(row)

    return templates.TemplateResponse(
        "consultant/hse/fae_list.html",
        {
            "request": request,
            "user": user,
            "role": "contractor",
            "contractor_rows": contractor_rows,
            "consultant_rows": consultant_rows,
        },
    )


@router.get("/fire-alarm-equipment/new", response_class=HTMLResponse, name="ctr_fae_new")
def ctr_fae_new(request: Request, user=Depends(get_current_contractor)):
    return templates.TemplateResponse(
        "consultant/hse/fae_form.html",
        {
            "request": request,
            "record": None,
            "user": user,
            "role": "contractor",
            "read_only": False,
        },
    )


@router.get("/fire-alarm-equipment/{rec_id}", response_class=HTMLResponse, name="ctr_fae_detail")
def ctr_fae_detail(rec_id: int, request: Request, db: Session = Depends(get_db), user=Depends(get_current_contractor)):
    rec = db.query(FireAlarmEquipmentChecklist).get(rec_id)
    if not rec:
        raise HTTPException(status_code=404, detail="Checklist not found")

    me_id = getattr(user, "id", None)
    rec_role = (rec.role or "CONSULTANT").upper()
    rec_access = (rec.access or "PUBLIC").upper()
    rec_owner_id = _owner_id(rec)

    if rec_role == "CONTRACTOR":
        if rec_owner_id != me_id:
            raise HTTPException(status_code=403, detail="Not allowed")
        read_only = False
    else:
        if rec_access != "PUBLIC":
            raise HTTPException(status_code=403, detail="Not allowed")
        read_only = True

    return templates.TemplateResponse(
        "consultant/hse/fae_form.html",
        {
            "request": request,
            "record": rec,
            "user": user,
            "role": "contractor",
            "read_only": read_only,
        },
    )


@router.post("/fire-alarm-equipment/new", name="ctr_fae_create")
async def ctr_fae_create(request: Request, db: Session = Depends(get_db), user=Depends(get_current_contractor)):
    form = await request.form()
    username = get_username_for_audit(request, db=db)

    def _get(name: str):
        v = (form.get(name) or "").strip()
        return v or None

    rec = FireAlarmEquipmentChecklist(
        # General
        sector=_get("sector"),
        wds_cbu=_get("wds_cbu"),
        site=_get("site"),
        supervision=_get("supervision"),
        operator=_get("operator"),
        address=_get("address"),
        crew_total=_get("crew_total"),
        checklist_date=_parse_date(form.get("checklist_date")),

        # Y/N/NA blocks
        **{code: _pick_yna(form, code) for code in (
            [f"fe{i}" for i in range(1, 8)]
            + [f"fb{i}" for i in range(1, 4)]
            + [f"fh{i}" for i in range(1, 6)]
            + [f"fc{i}" for i in range(1, 6)]
            + [f"ss{i}" for i in range(1, 7)]
            + [f"fa{i}" for i in range(1, 5)]
        )},

        # Inspector
        inspector_name=_get("inspector_name"),
        inspector_title=_get("inspector_title"),
        inspector_date=_parse_date(form.get("inspector_date")),
        inspector_signature_data=_get("inspector_signature_data"),

        # Site responsible
        site_resp_name=_get("site_resp_name"),
        site_resp_title=_get("site_resp_title"),
        site_resp_date=_parse_date(form.get("site_resp_date")),
        site_resp_signature_data=_get("site_resp_signature_data"),

        # ✅ Photo comments (BSC)
        before_photo_comment=_get("before_photo_comment"),
        after_photo_comment=_get("after_photo_comment"),

        # contractor rule: always PUBLIC + under review
        access="PUBLIC",
        record_status="OPEN",
        role="CONTRACTOR",
        status="Under Review",
        approval_status="UNDER_REVIEW",
        created_at=datetime.utcnow(),
        action_by=username,
    )

    rec.user_id = getattr(user, "id", None)

    db.add(rec)
    db.commit()
    db.refresh(rec)

    # ✅ uploads (BSC)
    before_upload = form.get("before_photo")
    after_upload = form.get("after_photo")

    before_path = _save_upload_image(before_upload, "fae", rec.id, "before")
    after_path = _save_upload_image(after_upload, "fae", rec.id, "after")

    if before_path:
        rec.before_photo_path = before_path
    if after_path:
        rec.after_photo_path = after_path

    if before_path or after_path:
        db.add(rec)
        db.commit()

    return RedirectResponse(url=request.url_for("ctr_fae_index"), status_code=303)


@router.post("/fire-alarm-equipment/{rec_id}", name="ctr_fae_update")
async def ctr_fae_update(rec_id: int, request: Request, db: Session = Depends(get_db), user=Depends(get_current_contractor)):
    rec = db.query(FireAlarmEquipmentChecklist).get(rec_id)
    if not rec:
        raise HTTPException(status_code=404, detail="Checklist not found")

    if (rec.role or "CONSULTANT").upper() != "CONTRACTOR":
        raise HTTPException(status_code=403, detail="Not allowed")

    me_id = getattr(user, "id", None)
    if _owner_id(rec) != me_id:
        raise HTTPException(status_code=403, detail="Not allowed")

    if rec.is_closed or (rec.record_status or "").upper() == "CLOSED":
        raise HTTPException(status_code=403, detail="Record is closed")

    form = await request.form()

    def _get(name: str):
        v = (form.get(name) or "").strip()
        return v or None

    # General
    rec.sector = _get("sector")
    rec.wds_cbu = _get("wds_cbu")
    rec.site = _get("site")
    rec.supervision = _get("supervision")
    rec.operator = _get("operator")
    rec.address = _get("address")
    rec.crew_total = _get("crew_total")
    rec.checklist_date = _parse_date(form.get("checklist_date"))

    # Y/N/NA blocks
    codes = (
        [f"fe{i}" for i in range(1, 8)]
        + [f"fb{i}" for i in range(1, 4)]
        + [f"fh{i}" for i in range(1, 6)]
        + [f"fc{i}" for i in range(1, 6)]
        + [f"ss{i}" for i in range(1, 7)]
        + [f"fa{i}" for i in range(1, 5)]
    )
    for code in codes:
        setattr(rec, code, _pick_yna(form, code))

    # Inspector
    rec.inspector_name = _get("inspector_name")
    rec.inspector_title = _get("inspector_title")
    rec.inspector_date = _parse_date(form.get("inspector_date"))
    rec.inspector_signature_data = _get("inspector_signature_data")

    # Site responsible
    rec.site_resp_name = _get("site_resp_name")
    rec.site_resp_title = _get("site_resp_title")
    rec.site_resp_date = _parse_date(form.get("site_resp_date"))
    rec.site_resp_signature_data = _get("site_resp_signature_data")

    # ✅ Photo comments
    rec.before_photo_comment = _get("before_photo_comment")
    rec.after_photo_comment = _get("after_photo_comment")

    # contractor invariants
    rec.access = "PUBLIC"
    rec.role = "CONTRACTOR"

    # ✅ uploads (overwrite only if new file)
    before_upload = form.get("before_photo")
    after_upload = form.get("after_photo")

    before_path = _save_upload_image(before_upload, "fae", rec.id, "before")
    after_path = _save_upload_image(after_upload, "fae", rec.id, "after")

    if before_path:
        rec.before_photo_path = before_path
    if after_path:
        rec.after_photo_path = after_path

    rec.action_by = get_username_for_audit(request, db=db)
    rec.updated_at = datetime.utcnow()

    db.add(rec)
    db.commit()
    return RedirectResponse(url=request.url_for("ctr_fae_index"), status_code=303)


@router.get("/fire-alarm-equipment/{rec_id}/photo/{which}", name="ctr_fae_photo")
def ctr_fae_photo(rec_id: int, which: str, request: Request, db: Session = Depends(get_db), user=Depends(get_current_contractor)):
    me_id = getattr(user, "id", None)

    rec = db.query(FireAlarmEquipmentChecklist).get(rec_id)
    if not rec:
        raise HTTPException(status_code=404, detail="Checklist not found")

    rec_role = (rec.role or "CONSULTANT").upper()
    rec_access = (rec.access or "PUBLIC").upper()
    owner_id = _owner_id(rec)

    if rec_role == "CONTRACTOR":
        if owner_id != me_id:
            raise HTTPException(status_code=403, detail="Not allowed")
    else:
        if rec_access != "PUBLIC":
            raise HTTPException(status_code=403, detail="Not allowed")

    rel = rec.before_photo_path if which == "before" else rec.after_photo_path
    if not rel:
        raise HTTPException(status_code=404, detail="No image")

    abs_path = Path("app/static") / rel
    if not abs_path.exists():
        raise HTTPException(status_code=404, detail="Missing file")

    return FileResponse(abs_path)


@router.get("/fire-alarm-equipment/{rec_id}/export", name="ctr_fae_export")
def ctr_fae_export(rec_id: int, request: Request, user=Depends(get_current_contractor)):
    """
    ✅ BSC pattern: redirect to consultant export endpoint.
    """
    return RedirectResponse(url=request.url_for("con_fae_export", rec_id=rec_id), status_code=303)

# -----------------------
# FORKLIFT CHECKLIST
# -----------------------

def _row_from_rec(r, now_utc: datetime):
    created = _ensure_aware(getattr(r, "created_at", None))
    closed = _ensure_aware(getattr(r, "closed_at", None))

    is_closed = bool(getattr(r, "is_closed", False))
    end_dt = closed if (is_closed and closed) else now_utc
    days_passed = (end_dt - created).days if created else None

    return {
        "record": r,
        "inspection_date": r.inspection_date.strftime("%Y-%m-%d") if getattr(r, "inspection_date", None) else None,
        "intake_date": created.strftime("%Y-%m-%d") if created else None,
        "days_passed": days_passed,
        "access": getattr(r, "access", None),
        "record_status": getattr(r, "record_status", None),
        "action_by_name": getattr(r, "action_by", None),
    }

@router.get("/forklifts", response_class=HTMLResponse, name="ctr_forklift_index")
def ctr_forklift_index(
    request: Request,
    db: Session = Depends(get_db),
    user=Depends(get_current_contractor),
):
    me_id = getattr(user, "id", None)

    records = (
        db.query(ForkliftChecklist)
        .order_by(ForkliftChecklist.created_at.desc())
        .all()
    )

    today = date.today()
    contractor_rows = []
    consultant_rows = []

    for ev in records:
        intake = ev.inspection_date or ev.created_at
        intake_date_obj = intake.date() if hasattr(intake, "date") else intake
        intake_str = intake_date_obj.strftime("%Y-%m-%d") if intake_date_obj else None

        # ✅ BSC days passed logic
        elapsed = getattr(ev, "elapsed_days", None)
        elapsed = int(elapsed) if elapsed is not None else 0

        opened_at = getattr(ev, "opened_at", None)
        is_closed = bool(getattr(ev, "is_closed", False)) or ((ev.record_status or "").upper() == "CLOSED")

        open_days = 0
        if not is_closed:
            if opened_at and hasattr(opened_at, "date"):
                open_days = (today - opened_at.date()).days
            else:
                fallback_start = ev.inspection_date or (ev.created_at.date() if getattr(ev, "created_at", None) else None)
                if fallback_start:
                    open_days = (today - fallback_start).days
        if open_days < 0:
            open_days = 0

        days_passed = elapsed + open_days

        row = {
            "record": ev,
            "inspection_date": ev.inspection_date.strftime("%Y-%m-%d") if ev.inspection_date else None,
            "intake_date": intake_str,
            "days_passed": days_passed,
            "action_by_name": getattr(ev, "action_by", None),
            "record_status": (ev.record_status or "OPEN").upper(),
            "access": (ev.access or "PUBLIC").upper(),
            "status": ev.status or "Under Review",
            "role": (ev.role or "CONSULTANT").upper(),
        }

        role = row["role"]
        access = row["access"]
        owner_id = _owner_id(ev)

        if role == "CONTRACTOR":
            # Contractor sees ONLY his own contractor records
            if owner_id == me_id:
                contractor_rows.append(row)
        else:
            # Contractor sees consultant PUBLIC records only
            if access == "PUBLIC":
                consultant_rows.append(row)

    return templates.TemplateResponse(
        "consultant/hse/forklift_list.html",
        {
            "request": request,
            "user": user,
            "role": "contractor",
            "contractor_rows": contractor_rows,
            "consultant_rows": consultant_rows,
        },
    )

@router.get("/forklifts/new", response_class=HTMLResponse, name="ctr_forklift_new")
def ctr_forklift_new(
    request: Request,
    user=Depends(get_current_contractor),
):
    return templates.TemplateResponse(
        "consultant/hse/forklift_form.html",
        {
            "request": request,
            "record": None,
            "checklist": None,
            "user": _get_user_safe(request),
            "role": "contractor",
            "read_only": False,
        },
    )

@router.get("/forklifts/{check_id}", response_class=HTMLResponse, name="ctr_forklift_detail")
def ctr_forklift_detail(
    check_id: int,
    request: Request,
    db: Session = Depends(get_db),
    user=Depends(get_current_contractor),
):
    ck = db.query(ForkliftChecklist).get(check_id)
    if not ck:
        raise HTTPException(status_code=404, detail="Checklist not found")

    rec_role = (getattr(ck, "role", None) or "").upper()
    rec_access = (getattr(ck, "access", None) or "PUBLIC").upper()

    # Contractor can view consultant public entries (read-only)
    if rec_role == "CONSULTANT":
        if rec_access != "PUBLIC":
            raise HTTPException(status_code=403, detail="Not allowed")
        read_only = True

    # Contractor can edit ONLY their own contractor entries
    elif rec_role == "CONTRACTOR":
        if getattr(ck, "user_id", None) != getattr(user, "id", None):
            raise HTTPException(status_code=403, detail="Not allowed")
        read_only = False

    else:
        # fallback: treat as not allowed
        raise HTTPException(status_code=403, detail="Not allowed")

    return templates.TemplateResponse(
        "consultant/hse/forklift_form.html",
        {
            "request": request,
            "record": ck,
            "checklist": ck,
            "user": _get_user_safe(request),
            "role": "contractor",
            "read_only": read_only,
        },
    )

@router.post("/forklifts/new", name="ctr_forklift_create")
async def ctr_forklift_create(
    request: Request,
    db: Session = Depends(get_db),
    user=Depends(get_current_contractor),
):
    form = await request.form()
    username = get_username_for_audit(request, db=db)
    now = datetime.now(timezone.utc)

    def _pick(form, name):
        v = (form.get(name) or "").strip().upper()
        return v if v in ("YES", "NO", "NA") else None

    rec = ForkliftChecklist(
        # General
        sector=form.get("sector") or None,
        wds_cbu=form.get("wds_cbu") or None,
        site=form.get("site") or None,
        supervision=form.get("supervision") or None,
        operator=form.get("operator") or None,
        address=form.get("address") or None,
        crew_total=_get_int(form, "crew_total"),
        inspection_date=_get_date(form, "inspection_date"),

        # q1..q16
        **{f"q{i}": _pick(form, f"q{i}") for i in range(1, 17)},

        # Sign-offs
        inspector_name=form.get("inspector_name") or None,
        inspector_title=form.get("inspector_title") or None,
        inspector_date=_get_date(form, "inspector_date"),
        inspector_signature_data=form.get("inspector_signature_data") or None,

        site_resp_name=form.get("site_resp_name") or None,
        site_resp_title=form.get("site_resp_title") or None,
        site_resp_date=_get_date(form, "site_resp_date"),
        site_resp_signature_data=form.get("site_resp_signature_data") or None,

        # Photo comments
        before_photo_comment=form.get("before_photo_comment") or None,
        after_photo_comment=form.get("after_photo_comment") or None,

        # Contractor rule: always PUBLIC + under review
        access="PUBLIC",
        record_status="OPEN",
        role="CONTRACTOR",
        status="Under Review",
        approval_status="UNDER_REVIEW",
        created_at=datetime.utcnow(),
        action_by=username,

        # Open/close aware fields (BSC)
        elapsed_days=0,
        opened_at=now,
        is_closed=False,
        closed_at=None,
    )

    rec.user_id = getattr(user, "id", None)

    db.add(rec)
    db.commit()
    db.refresh(rec)

    # ✅ Upload photos
    before_upload = form.get("before_photo")
    after_upload = form.get("after_photo")

    before_path = _save_upload_image(before_upload, "forklift", rec.id, "before")
    after_path  = _save_upload_image(after_upload,  "forklift", rec.id, "after")

    if before_path:
        rec.before_photo_path = before_path
    if after_path:
        rec.after_photo_path = after_path

    if before_path or after_path:
        db.add(rec)
        db.commit()

    return RedirectResponse(url=request.url_for("ctr_forklift_index"), status_code=303)


@router.post("/forklifts/{check_id}", name="ctr_forklift_update")
async def ctr_forklift_update(
    check_id: int,
    request: Request,
    db: Session = Depends(get_db),
    user=Depends(get_current_contractor),
):
    rec = db.query(ForkliftChecklist).get(check_id)
    if not rec:
        raise HTTPException(status_code=404, detail="Checklist not found")

    if (rec.role or "CONSULTANT").upper() != "CONTRACTOR":
        raise HTTPException(status_code=403, detail="Not allowed")

    me_id = getattr(user, "id", None)
    if getattr(rec, "user_id", None) != me_id:
        raise HTTPException(status_code=403, detail="Not allowed")

    if rec.is_closed or (rec.record_status or "").upper() == "CLOSED":
        raise HTTPException(status_code=403, detail="Record is closed")

    form = await request.form()

    def _pick(form, name):
        v = (form.get(name) or "").strip().upper()
        return v if v in ("YES", "NO", "NA") else None

    # General
    rec.sector = form.get("sector") or None
    rec.wds_cbu = form.get("wds_cbu") or None
    rec.site = form.get("site") or None
    rec.supervision = form.get("supervision") or None
    rec.operator = form.get("operator") or None
    rec.address = form.get("address") or None
    rec.crew_total = _get_int(form, "crew_total")
    rec.inspection_date = _get_date(form, "inspection_date")

    # q1..q16
    for i in range(1, 17):
        setattr(rec, f"q{i}", _pick(form, f"q{i}"))

    # Sign-offs
    rec.inspector_name = form.get("inspector_name") or None
    rec.inspector_title = form.get("inspector_title") or None
    rec.inspector_date = _get_date(form, "inspector_date")
    rec.inspector_signature_data = form.get("inspector_signature_data") or None

    rec.site_resp_name = form.get("site_resp_name") or None
    rec.site_resp_title = form.get("site_resp_title") or None
    rec.site_resp_date = _get_date(form, "site_resp_date")
    rec.site_resp_signature_data = form.get("site_resp_signature_data") or None

    # Photo comments
    rec.before_photo_comment = form.get("before_photo_comment") or None
    rec.after_photo_comment = form.get("after_photo_comment") or None

    # Contractor cannot change these:
    rec.access = "PUBLIC"
    rec.approval_status = rec.approval_status or "UNDER_REVIEW"
    rec.status = rec.status or "Under Review"

    # ✅ Uploads (overwrite only if new file provided)
    before_upload = form.get("before_photo")
    after_upload = form.get("after_photo")

    before_path = _save_upload_image(before_upload, "forklift", rec.id, "before")
    after_path  = _save_upload_image(after_upload,  "forklift", rec.id, "after")

    if before_path:
        rec.before_photo_path = before_path
    if after_path:
        rec.after_photo_path = after_path

    rec.action_by = get_username_for_audit(request, db=db)
    rec.updated_at = datetime.utcnow()

    db.add(rec)
    db.commit()

    return RedirectResponse(url=request.url_for("ctr_forklift_index"), status_code=303)

@router.get("/forklifts/{check_id}/photo/{which}", name="ctr_forklift_photo")
def ctr_forklift_photo(
    check_id: int,
    which: str,
    request: Request,
    db: Session = Depends(get_db),
    user=Depends(get_current_contractor),
):
    me_id = getattr(user, "id", None)

    rec = db.query(ForkliftChecklist).get(check_id)
    if not rec:
        raise HTTPException(status_code=404, detail="Checklist not found")

    rec_role = (rec.role or "CONSULTANT").upper()
    rec_access = (rec.access or "PUBLIC").upper()
    owner_id = _owner_id(rec)

    if rec_role == "CONTRACTOR":
        if owner_id != me_id:
            raise HTTPException(status_code=403, detail="Not allowed")
    else:
        if rec_access != "PUBLIC":
            raise HTTPException(status_code=403, detail="Not allowed")

    if which not in ("before", "after"):
        raise HTTPException(status_code=404, detail="Invalid image type")

    rel = rec.before_photo_path if which == "before" else rec.after_photo_path
    if not rel:
        raise HTTPException(status_code=404, detail="No image")

    abs_path = Path("app/static") / rel
    if not abs_path.exists():
        raise HTTPException(status_code=404, detail="Missing file")

    return FileResponse(abs_path)


# ----------------------------------------------- Housekeeping Inspection Checklist -----------------------------------------------

@router.get("/housekeeping", response_class=HTMLResponse, name="ctr_housekeeping_index")
def ctr_housekeeping_index(request: Request, db: Session = Depends(get_db), user=Depends(get_current_contractor)):
    me_id = request.session.get("user_id")

    records = (
        db.query(HousekeepingChecklist)
        .order_by(HousekeepingChecklist.created_at.desc())
        .all()
    )

    today = date.today()
    contractor_rows = []
    consultant_rows = []

    for ev in records:
        intake = ev.inspection_date or ev.created_at
        intake_date_obj = intake.date() if hasattr(intake, "date") else intake
        intake_str = intake_date_obj.strftime("%Y-%m-%d") if intake_date_obj else None

        elapsed = int(getattr(ev, "elapsed_days", 0) or 0)
        opened_at = getattr(ev, "opened_at", None)
        is_closed = bool(getattr(ev, "is_closed", False)) or ((ev.record_status or "").upper() == "CLOSED")

        open_days = 0
        if not is_closed:
            if opened_at and hasattr(opened_at, "date"):
                open_days = (today - opened_at.date()).days
            else:
                fallback_start = ev.inspection_date or (ev.created_at.date() if getattr(ev, "created_at", None) else None)
                if fallback_start:
                    open_days = (today - fallback_start).days
        if open_days < 0:
            open_days = 0

        days_passed = elapsed + open_days

        row = {
            "record": ev,
            "intake_date": intake_str,
            "days_passed": days_passed,
            "action_by_name": getattr(ev, "action_by", None),
            "record_status": (ev.record_status or "OPEN").upper(),
            "access": (ev.access or "PUBLIC").upper(),
            "status": (ev.approval_status or ev.status or "UNDER_REVIEW").upper(),
            "role": (ev.role or "CONSULTANT").upper(),
        }

        role_val = row["role"]
        access_val = row["access"]
        owner_id = _owner_id(ev)

        if role_val == "CONTRACTOR":
            if owner_id == me_id:
                contractor_rows.append(row)
        else:
            if access_val == "PUBLIC":
                consultant_rows.append(row)

    return templates.TemplateResponse(
        "consultant/hse/housekeeping_list.html",
        {
            "request": request,
            "user": _get_user_safe(request),
            "role": "contractor",
            "contractor_rows": contractor_rows,
            "consultant_rows": consultant_rows,
        },
    )


# -------------------------------
# Contractor new
# -------------------------------
@router.get("/housekeeping/new", response_class=HTMLResponse, name="ctr_housekeeping_new")
def ctr_housekeeping_new(request: Request, user=Depends(get_current_contractor)):
    return templates.TemplateResponse(
        "consultant/hse/housekeeping_form.html",
        {
            "request": request,
            "record": None,
            "user": _get_user_safe(request),
            "role": "contractor",
            "read_only": False,
        },
    )


# -------------------------------
# Contractor detail
# - If record is CONTRACTOR and owned by me => editable (unless you choose to freeze edits when closed)
# - If record is CONSULTANT and PUBLIC => read-only
# -------------------------------
@router.get("/housekeeping/{rec_id}", response_class=HTMLResponse, name="ctr_housekeeping_detail")
def ctr_housekeeping_detail(
    rec_id: int,
    request: Request,
    db: Session = Depends(get_db),
    user=Depends(get_current_contractor),
):
    rec = db.query(HousekeepingChecklist).get(rec_id)
    if not rec:
        raise HTTPException(status_code=404, detail="Checklist not found")

    me_id = request.session.get("user_id")
    rec_role = (rec.role or "CONSULTANT").upper()
    rec_access = (rec.access or "PUBLIC").upper()
    owner_id = _owner_id(rec)

    if rec_role == "CONTRACTOR":
        if owner_id != me_id:
            raise HTTPException(status_code=403, detail="Not allowed")

        # ✅ BSC-style: closed records are frozen
        if rec.is_closed or (rec.record_status or "").upper() == "CLOSED":
            read_only = True
        else:
            read_only = False
    else:
        if rec_access != "PUBLIC":
            raise HTTPException(status_code=403, detail="Not allowed")
        read_only = True

    return templates.TemplateResponse(
        "consultant/hse/housekeeping_form.html",
        {
            "request": request,
            "record": rec,
            "user": _get_user_safe(request),
            "role": "contractor",
            "read_only": read_only,
        },
    )



@router.post("/housekeeping/new", name="ctr_housekeeping_create")
async def ctr_housekeeping_create(
    request: Request,
    db: Session = Depends(get_db),
    user=Depends(get_current_contractor),
):
    form = await request.form()

    def _get(name: str):
        v = (form.get(name) or "").strip()
        return v or None

    rec = HousekeepingChecklist(
        # General
        sector=_get("sector"),
        wds_cbu=_get("wds_cbu"),
        site=_get("site"),
        supervision=_get("supervision"),
        operator=_get("operator"),
        address=_get("address"),
        crew_total=_get_int(form, "crew_total"),
        inspection_date=_get_date(form, "inspection_date"),

        # q1..q11
        **{f"q{i}": _get_choice(form, f"q{i}") for i in range(1, 12)},

        # Inspector
        inspector_name=_get("inspector_name"),
        inspector_title=_get("inspector_title"),
        inspector_signature_data=_get("inspector_signature_data"),
        inspector_date=_get_date(form, "inspector_date"),

        # Site responsible
        site_resp_name=_get("site_resp_name"),
        site_resp_title=_get("site_resp_title"),
        site_resp_signature_data=_get("site_resp_signature_data"),
        site_resp_date=_get_date(form, "site_resp_date"),

        # ✅ photo comments
        before_photo_comment=_get("before_photo_comment"),
        after_photo_comment=_get("after_photo_comment"),

        # contractor rule
        approval_status="UNDER_REVIEW",
        status="UNDER_REVIEW",
        access="PUBLIC",
        record_status="OPEN",
        is_closed=False,
        role="CONTRACTOR",

        # Ownership + audit
        user_id=request.session.get("user_id"),
        action_by=get_username_for_audit(request, db=db),
        created_at=datetime.utcnow(),
    )

    db.add(rec)
    db.commit()
    db.refresh(rec)  # ✅ need rec.id for photo folder

    # ✅ uploads (BSC pattern)
    before_upload = form.get("before_photo")
    after_upload = form.get("after_photo")

    before_path = _save_upload_image(before_upload, "housekeeping", rec.id, "before")
    after_path = _save_upload_image(after_upload, "housekeeping", rec.id, "after")

    if before_path:
        rec.before_photo_path = before_path
    if after_path:
        rec.after_photo_path = after_path

    if before_path or after_path:
        db.add(rec)
        db.commit()

    return RedirectResponse(url=request.url_for("ctr_housekeeping_index"), status_code=303)


# -------------------------------
# Contractor update (only my contractor records)
# -------------------------------
@router.post("/housekeeping/{rec_id}", name="ctr_housekeeping_update")
async def ctr_housekeeping_update(
    rec_id: int,
    request: Request,
    db: Session = Depends(get_db),
    user=Depends(get_current_contractor),
):
    rec = db.query(HousekeepingChecklist).get(rec_id)
    if not rec:
        raise HTTPException(status_code=404, detail="Checklist not found")

    if (rec.role or "CONSULTANT").upper() != "CONTRACTOR":
        raise HTTPException(status_code=403, detail="Not allowed")

    me_id = request.session.get("user_id")
    if _owner_id(rec) != me_id:
        raise HTTPException(status_code=403, detail="Not allowed")

    if rec.is_closed or (rec.record_status or "").upper() == "CLOSED":
        raise HTTPException(status_code=403, detail="Record is closed")

    form = await request.form()

    def _get(name: str):
        v = (form.get(name) or "").strip()
        return v or None

    # General
    rec.sector = _get("sector")
    rec.wds_cbu = _get("wds_cbu")
    rec.site = _get("site")
    rec.supervision = _get("supervision")
    rec.operator = _get("operator")
    rec.address = _get("address")
    rec.crew_total = _get_int(form, "crew_total")
    rec.inspection_date = _get_date(form, "inspection_date")

    # q1..q11
    for i in range(1, 12):
        setattr(rec, f"q{i}", _get_choice(form, f"q{i}"))

    # Inspector
    rec.inspector_name = _get("inspector_name")
    rec.inspector_title = _get("inspector_title")
    rec.inspector_signature_data = _get("inspector_signature_data")
    rec.inspector_date = _get_date(form, "inspector_date")

    # Site responsible
    rec.site_resp_name = _get("site_resp_name")
    rec.site_resp_title = _get("site_resp_title")
    rec.site_resp_signature_data = _get("site_resp_signature_data")
    rec.site_resp_date = _get_date(form, "site_resp_date")

    # ✅ photo comments
    rec.before_photo_comment = _get("before_photo_comment")
    rec.after_photo_comment = _get("after_photo_comment")

    # contractor cannot change approval/access
    rec.access = "PUBLIC"

    # ✅ uploads (overwrite only if new file)
    before_upload = form.get("before_photo")
    after_upload = form.get("after_photo")

    before_path = _save_upload_image(before_upload, "housekeeping", rec.id, "before")
    after_path = _save_upload_image(after_upload, "housekeeping", rec.id, "after")

    if before_path:
        rec.before_photo_path = before_path
    if after_path:
        rec.after_photo_path = after_path

    rec.action_by = get_username_for_audit(request, db=db)
    rec.updated_at = datetime.utcnow()

    db.add(rec)
    db.commit()

    return RedirectResponse(url=request.url_for("ctr_housekeeping_index"), status_code=303)


@router.get("/housekeeping/{rec_id}/export", name="ctr_housekeeping_export")
def ctr_housekeeping_export(rec_id: int, request: Request, user=Depends(get_current_contractor)):
    return RedirectResponse(url=request.url_for("con_housekeeping_export", rec_id=rec_id), status_code=303)



@router.get("/housekeeping/{rec_id}/photo/{which}", name="ctr_housekeeping_photo")
def ctr_housekeeping_photo(
    rec_id: int,
    which: str,
    request: Request,
    db: Session = Depends(get_db),
    user=Depends(get_current_contractor),
):
    me_id = request.session.get("user_id")

    rec = db.query(HousekeepingChecklist).get(rec_id)
    if not rec:
        raise HTTPException(status_code=404, detail="Checklist not found")

    rec_role = (rec.role or "CONSULTANT").upper()
    rec_access = (rec.access or "PUBLIC").upper()
    owner_id = _owner_id(rec)

    if rec_role == "CONTRACTOR":
        if owner_id != me_id:
            raise HTTPException(status_code=403, detail="Not allowed")
    else:
        if rec_access != "PUBLIC":
            raise HTTPException(status_code=403, detail="Not allowed")

    rel = rec.before_photo_path if which == "before" else rec.after_photo_path
    if not rel:
        raise HTTPException(status_code=404, detail="No image")

    abs_path = Path("app/static") / rel
    if not abs_path.exists():
        raise HTTPException(status_code=404, detail="Missing file")

    return FileResponse(abs_path)


# ----------------------------------------------- Laboratory Checklist -----------------------------------------------


@router.get("/laboratory", response_class=HTMLResponse, name="ctr_laboratory_index")
def ctr_laboratory_index(
    request: Request,
    db: Session = Depends(get_db),
    user=Depends(get_current_contractor),
):
    me_id = getattr(user, "id", None)

    recs = (
        db.query(LaboratoryChecklist)
        .order_by(LaboratoryChecklist.created_at.desc())
        .all()
    )

    now = datetime.now(timezone.utc)

    contractor_rows = []
    consultant_rows = []

    for r in recs:
        role = (getattr(r, "role", None) or "CONSULTANT").upper()
        access_val = (getattr(r, "access", None) or "PUBLIC").upper()
        owner_id = getattr(r, "user_id", None)

        row = _row_from_rec(r, now)

        if role == "CONTRACTOR":
            # contractor sees ONLY his own contractor records
            if owner_id == me_id:
                contractor_rows.append(row)
        else:
            # contractor sees consultant PUBLIC records only
            if access_val == "PUBLIC":
                consultant_rows.append(row)

    return templates.TemplateResponse(
        "consultant/hse/laboratory_list.html",
        {
            "request": request,
            "user": user,
            "role": "contractor",
            "contractor_rows": contractor_rows,
            "consultant_rows": consultant_rows,
        },
    )


@router.get("/laboratory/new", response_class=HTMLResponse, name="ctr_laboratory_new")
def ctr_laboratory_new(
    request: Request,
    user=Depends(get_current_contractor),
):
    return templates.TemplateResponse(
        "consultant/hse/laboratory_form.html",
        {
            "request": request,
            "record": None,
            "user": user,
            "role": "contractor",
            "read_only": False,
        },
    )


@router.get("/laboratory/{rec_id}", response_class=HTMLResponse, name="ctr_laboratory_detail")
def ctr_laboratory_detail(
    rec_id: int,
    request: Request,
    db: Session = Depends(get_db),
    user=Depends(get_current_contractor),
):
    def _owner_id(rec) -> int | None:
        """
        Return the record owner id consistently.
        Prefer user_id first (your contractor create sets this),
        then fall back to created_by_id.
        Normalize to int when possible.
        """
        raw = getattr(rec, "user_id", None) or getattr(rec, "created_by_id", None)
        if raw is None:
            return None
        try:
            return int(raw)
        except (TypeError, ValueError):
            return raw  # if your IDs are UUID strings, keep as-is

    ck = db.query(LaboratoryChecklist).get(rec_id)
    if not ck:
        raise HTTPException(status_code=404, detail="Checklist not found")

    me_id = getattr(user, "id", None)

    rec_role = (ck.role or "CONSULTANT").strip().upper()
    rec_access = (ck.access or "PUBLIC").strip().upper()

    # ✅ IMPORTANT: supports user_id OR created_by_id
    rec_owner_id = _owner_id(ck)

    # Contractor can edit ONLY his own contractor records
    if rec_role == "CONTRACTOR":
        if rec_owner_id != me_id:
            raise HTTPException(status_code=403, detail="Not allowed")
        read_only = False
    else:
        # Contractor can only VIEW consultant PUBLIC records
        if rec_access != "PUBLIC":
            raise HTTPException(status_code=403, detail="Not allowed")
        read_only = True

    return templates.TemplateResponse(
        "consultant/hse/laboratory_form.html",
        {
            "request": request,
            "record": ck,
            "user": user,
            "role": "contractor",
            "read_only": read_only,
        },
    )


@router.post("/laboratory/new", name="ctr_laboratory_create")
async def ctr_laboratory_create(
    request: Request,
    db: Session = Depends(get_db),
    user=Depends(get_current_contractor),
):
    form = await request.form()

    me_id = getattr(user, "id", None)

    rec = LaboratoryChecklist(
        sector=form.get("sector") or None,
        wds_cbu=form.get("wds_cbu") or None,
        site=form.get("site") or None,
        supervision=form.get("supervision") or None,
        operator=form.get("operator") or None,
        address=form.get("address") or None,
        crew_total=_get_int(form, "crew_total"),
        inspection_date=_get_date(form, "inspection_date"),

        **{f"pw{i}": _pick(form, f"pw{i}") for i in range(1, 14)},
        **{f"dw{i}": _pick(form, f"dw{i}") for i in range(1, 8)},
        **{f"end{i}": _pick(form, f"end{i}") for i in range(1, 13)},

        inspector_name=form.get("inspector_name") or None,
        inspector_title=form.get("inspector_title") or None,
        inspector_signature_data=form.get("inspector_signature_data") or None,
        inspector_date=_get_date(form, "inspector_date"),

        site_resp_name=form.get("site_resp_name") or None,
        site_resp_title=form.get("site_resp_title") or None,
        site_resp_signature_data=form.get("site_resp_signature_data") or None,
        site_resp_date=_get_date(form, "site_resp_date"),

        # ✅ photo comments
        before_photo_comment=form.get("before_photo_comment") or None,
        after_photo_comment=form.get("after_photo_comment") or None,

        # Contractor rules
        access="PUBLIC",
        record_status="OPEN",
        role="CONTRACTOR",
        status="Under Review",
        approval_status="UNDER_REVIEW",
        is_closed=False,
        closed_at=None,

        # ✅ BSC elapsed-days defaults
        elapsed_days=0,
        opened_at=datetime.now(timezone.utc),

        user_id=me_id,
        action_by=get_username_for_audit(request, db=db),
        created_at=datetime.utcnow(),
    )

    db.add(rec)
    db.commit()
    db.refresh(rec)

    # ✅ photo uploads
    before_upload = form.get("before_photo")
    after_upload = form.get("after_photo")

    before_path = _save_upload_image(before_upload, "laboratory", rec.id, "before")
    after_path = _save_upload_image(after_upload, "laboratory", rec.id, "after")

    if before_path:
        rec.before_photo_path = before_path
    if after_path:
        rec.after_photo_path = after_path

    if before_path or after_path:
        db.add(rec)
        db.commit()

    return RedirectResponse(request.url_for("ctr_laboratory_index"), status_code=303)


@router.post("/laboratory/{rec_id}", name="ctr_laboratory_update")
async def ctr_laboratory_update(
    rec_id: int,
    request: Request,
    db: Session = Depends(get_db),
    user=Depends(get_current_contractor),
):
    def _owner_id(rec) -> int | None:
        """
        Return the record owner id consistently.
        Prefer user_id first (your contractor create sets this),
        then fall back to created_by_id.
        Normalize to int when possible.
        """
        raw = getattr(rec, "user_id", None) or getattr(rec, "created_by_id", None)
        if raw is None:
            return None
        try:
            return int(raw)
        except (TypeError, ValueError):
            return raw  # if your IDs are UUID strings, keep as-is
    rec = db.query(LaboratoryChecklist).get(rec_id)
    if not rec:
        raise HTTPException(status_code=404, detail="Checklist not found")

    if (rec.role or "CONSULTANT").strip().upper() != "CONTRACTOR":
        raise HTTPException(status_code=403, detail="Not allowed")

    me_id = getattr(user, "id", None)
    if _owner_id(rec) != me_id:
        raise HTTPException(status_code=403, detail="Not allowed")

    if rec.is_closed or (rec.record_status or "").upper() == "CLOSED":
        raise HTTPException(status_code=403, detail="Record is closed")

    form = await request.form()

    rec.sector = form.get("sector") or None
    rec.wds_cbu = form.get("wds_cbu") or None
    rec.site = form.get("site") or None
    rec.supervision = form.get("supervision") or None
    rec.operator = form.get("operator") or None
    rec.address = form.get("address") or None
    rec.crew_total = _get_int(form, "crew_total")
    rec.inspection_date = _get_date(form, "inspection_date")

    for i in range(1, 14):
        setattr(rec, f"pw{i}", _pick(form, f"pw{i}"))
    for i in range(1, 8):
        setattr(rec, f"dw{i}", _pick(form, f"dw{i}"))
    for i in range(1, 13):
        setattr(rec, f"end{i}", _pick(form, f"end{i}"))

    rec.inspector_name = form.get("inspector_name") or None
    rec.inspector_title = form.get("inspector_title") or None
    rec.inspector_signature_data = form.get("inspector_signature_data") or None
    rec.inspector_date = _get_date(form, "inspector_date")

    rec.site_resp_name = form.get("site_resp_name") or None
    rec.site_resp_title = form.get("site_resp_title") or None
    rec.site_resp_signature_data = form.get("site_resp_signature_data") or None
    rec.site_resp_date = _get_date(form, "site_resp_date")

    # ✅ photo comments
    rec.before_photo_comment = form.get("before_photo_comment") or None
    rec.after_photo_comment = form.get("after_photo_comment") or None

    # contractor cannot change approval/access
    rec.access = "PUBLIC"

    # ✅ uploads (overwrite only if new file provided)
    before_upload = form.get("before_photo")
    after_upload = form.get("after_photo")

    before_path = _save_upload_image(before_upload, "laboratory", rec.id, "before")
    after_path = _save_upload_image(after_upload, "laboratory", rec.id, "after")

    if before_path:
        rec.before_photo_path = before_path
    if after_path:
        rec.after_photo_path = after_path

    rec.action_by = get_username_for_audit(request, db=db)
    rec.updated_at = datetime.utcnow()

    db.add(rec)
    db.commit()
    return RedirectResponse(request.url_for("ctr_laboratory_index"), status_code=303)


@router.get("/laboratory/{rec_id}/photo/{which}", name="ctr_laboratory_photo")
def ctr_laboratory_photo(
    rec_id: int,
    which: str,
    request: Request,
    db: Session = Depends(get_db),
    user=Depends(get_current_contractor),
):
    def _owner_id(rec) -> int | None:
        """
        Return the record owner id consistently.
        Prefer user_id first (your contractor create sets this),
        then fall back to created_by_id.
        Normalize to int when possible.
        """
        raw = getattr(rec, "user_id", None) or getattr(rec, "created_by_id", None)
        if raw is None:
            return None
        try:
            return int(raw)
        except (TypeError, ValueError):
            return raw  # if your IDs are UUID strings, keep as-is
    me_id = getattr(user, "id", None)

    rec = db.query(LaboratoryChecklist).get(rec_id)
    if not rec:
        raise HTTPException(status_code=404, detail="Checklist not found")

    rec_role = (rec.role or "CONSULTANT").upper()
    rec_access = (rec.access or "PUBLIC").upper()
    owner_id = _owner_id(rec)

    if rec_role == "CONTRACTOR":
        if owner_id != me_id:
            raise HTTPException(status_code=403, detail="Not allowed")
    else:
        if rec_access != "PUBLIC":
            raise HTTPException(status_code=403, detail="Not allowed")

    rel = rec.before_photo_path if which == "before" else rec.after_photo_path
    if not rel:
        raise HTTPException(status_code=404, detail="No image")

    abs_path = Path("app/static") / rel
    if not abs_path.exists():
        raise HTTPException(status_code=404, detail="Missing file")

    return FileResponse(abs_path)


@router.get("/laboratory/{rec_id}/export", name="ctr_laboratory_export")
def ctr_laboratory_export(
    rec_id: int,
    request: Request,
    user=Depends(get_current_contractor),
):
    """
    Reuse consultant export endpoint (BSC pattern).
    """
    return RedirectResponse(
        url=request.url_for("con_laboratory_export", check_id=rec_id),
        status_code=303,
    )


# ----------------------- LADDERS CHECKLIST -----------------------

@router.get("/ladders", response_class=HTMLResponse, name="ctr_ladders_index")
def ctr_ladders_index(request: Request, db: Session = Depends(get_db), user=Depends(get_current_contractor)):
    me_id = getattr(user, "id", None)

    records = (
        db.query(LaddersChecklist)
        .order_by(LaddersChecklist.created_at.desc())
        .all()
    )

    today = date.today()
    contractor_rows = []
    consultant_rows = []

    for ev in records:
        intake = ev.inspection_date or ev.created_at
        intake_date_obj = intake.date() if hasattr(intake, "date") else intake
        intake_str = intake_date_obj.strftime("%Y-%m-%d") if intake_date_obj else None

        # ✅ BSC days passed (open/close aware)
        elapsed = getattr(ev, "elapsed_days", None)
        elapsed = int(elapsed) if elapsed is not None else 0

        opened_at = getattr(ev, "opened_at", None)
        is_closed = bool(getattr(ev, "is_closed", False)) or ((ev.record_status or "").upper() == "CLOSED")

        open_days = 0
        if not is_closed:
            if opened_at and hasattr(opened_at, "date"):
                open_days = (today - opened_at.date()).days
            else:
                fallback_start = ev.inspection_date or (ev.created_at.date() if getattr(ev, "created_at", None) else None)
                if fallback_start:
                    open_days = (today - fallback_start).days

        if open_days < 0:
            open_days = 0

        days_passed = elapsed + open_days if (elapsed is not None) else (open_days if open_days else None)

        row = {
            "record": ev,
            "intake_date": intake_str,
            "days_passed": days_passed,
            "action_by_name": getattr(ev, "action_by", None),
            "record_status": (ev.record_status or "OPEN").upper(),
            "access": (ev.access or "PUBLIC").upper(),
            "status": ev.status or "Under Review",
            "role": (ev.role or "CONSULTANT").upper(),
        }

        role = row["role"]
        access = row["access"]
        owner_id = _owner_id(ev)

        if role == "CONTRACTOR":
            # Contractor sees ONLY his own contractor records
            if owner_id == me_id:
                contractor_rows.append(row)
        else:
            # Contractor sees consultant PUBLIC only
            if access == "PUBLIC":
                consultant_rows.append(row)

    return templates.TemplateResponse(
        "consultant/hse/ladders_list.html",
        {
            "request": request,
            "user": user,
            "role": "contractor",
            "contractor_rows": contractor_rows,
            "consultant_rows": consultant_rows,
        },
    )


@router.get("/ladders/new", response_class=HTMLResponse, name="ctr_ladders_new")
def ctr_ladders_new(request: Request, user=Depends(get_current_contractor)):
    return templates.TemplateResponse(
        "consultant/hse/ladders_form.html",
        {
            "request": request,
            "checklist": None,
            "user": user,
            "role": "contractor",
            "read_only": False,
        },
    )


@router.get("/ladders/{rec_id}", response_class=HTMLResponse, name="ctr_ladders_detail")
def ctr_ladders_detail(rec_id: int, request: Request, db: Session = Depends(get_db), user=Depends(get_current_contractor)):
    rec = db.query(LaddersChecklist).get(rec_id)
    if not rec:
        raise HTTPException(status_code=404, detail="Checklist not found")

    me_id = getattr(user, "id", None)
    rec_role = (rec.role or "CONSULTANT").upper()
    rec_access = (rec.access or "PUBLIC").upper()
    rec_owner_id = _owner_id(rec)

    if rec_role == "CONTRACTOR":
        if rec_owner_id != me_id:
            raise HTTPException(status_code=403, detail="Not allowed")
        # ✅ BSC: contractor cannot edit when closed
        read_only = bool(rec.is_closed) or ((rec.record_status or "").upper() == "CLOSED")
    else:
        if rec_access != "PUBLIC":
            raise HTTPException(status_code=403, detail="Not allowed")
        read_only = True

    return templates.TemplateResponse(
        "consultant/hse/ladders_form.html",
        {
            "request": request,
            "checklist": rec,
            "user": user,
            "role": "contractor",
            "read_only": read_only,
        },
    )


@router.post("/ladders/new", name="ctr_ladders_create")
async def ctr_ladders_create(request: Request, db: Session = Depends(get_db), user=Depends(get_current_contractor)):
    f = await request.form()
    me_id = getattr(user, "id", None)

    def _s(name: str):
        v = (f.get(name) or "").strip()
        return v or None

    rec = LaddersChecklist(
        sector=_s("sector"),
        wds_cbu=_s("wds_cbu"),
        site=_s("site"),
        supervision=_s("supervision"),
        operator=_s("operator"),
        address=_s("address"),
        crew_total=_get_int(f, "crew_total"),
        inspection_date=_get_date(f, "inspection_date"),

        req1=_get_choice(f, "req1"),
        req2=_get_choice(f, "req2"),
        req3=_get_choice(f, "req3"),
        req4=_get_choice(f, "req4"),
        req5=_get_choice(f, "req5"),
        req6=_get_choice(f, "req6"),
        req7=_get_choice(f, "req7"),
        req8=_get_choice(f, "req8"),
        req9=_get_choice(f, "req9"),
        req10=_get_choice(f, "req10"),

        inspector_name=_s("inspector_name"),
        inspector_title=_s("inspector_title"),
        inspector_signature_data=_s("inspector_signature_data"),
        inspector_date=_get_date(f, "inspector_date"),

        site_resp_name=_s("site_resp_name"),
        site_resp_title=_s("site_resp_title"),
        site_resp_signature_data=_s("site_resp_signature_data"),
        site_resp_date=_get_date(f, "site_resp_date"),

        # ✅ photo comments
        before_photo_comment=_s("before_photo_comment"),
        after_photo_comment=_s("after_photo_comment"),

        # Contractor rule: always PUBLIC + under review
        approval_status="UNDER_REVIEW",
        status="UNDER_REVIEW",
        approval_comments=None,
        approval_name=None,
        approval_date=None,
        approval_signature_data=None,

        access="PUBLIC",
        record_status="OPEN",
        is_closed=False,
        role="CONTRACTOR",

        created_by_id=me_id,
        action_by=get_username_for_audit(request, db=db),
        created_at=datetime.utcnow(),
        updated_at=datetime.utcnow(),
    )

    db.add(rec)
    db.commit()
    db.refresh(rec)

    # ✅ uploads
    before_upload = f.get("before_photo")
    after_upload = f.get("after_photo")

    before_path = _save_upload_image(before_upload, "ladders", rec.id, "before")
    after_path = _save_upload_image(after_upload, "ladders", rec.id, "after")

    if before_path:
        rec.before_photo_path = before_path
    if after_path:
        rec.after_photo_path = after_path

    if before_path or after_path:
        db.add(rec)
        db.commit()

    return RedirectResponse(url=request.url_for("ctr_ladders_index"), status_code=303)


@router.post("/ladders/{rec_id}", name="ctr_ladders_update")
async def ctr_ladders_update(rec_id: int, request: Request, db: Session = Depends(get_db), user=Depends(get_current_contractor)):
    rec = db.query(LaddersChecklist).get(rec_id)
    if not rec:
        raise HTTPException(status_code=404, detail="Checklist not found")

    if (rec.role or "CONSULTANT").upper() != "CONTRACTOR":
        raise HTTPException(status_code=403, detail="Not allowed")

    me_id = getattr(user, "id", None)
    if _owner_id(rec) != me_id:
        raise HTTPException(status_code=403, detail="Not allowed")

    if rec.is_closed or (rec.record_status or "").upper() == "CLOSED":
        raise HTTPException(status_code=403, detail="Record is closed")

    f = await request.form()

    def _s(name: str):
        v = (f.get(name) or "").strip()
        return v or None

    rec.sector = _s("sector")
    rec.wds_cbu = _s("wds_cbu")
    rec.site = _s("site")
    rec.supervision = _s("supervision")
    rec.operator = _s("operator")
    rec.address = _s("address")
    rec.crew_total = _get_int(f, "crew_total")
    rec.inspection_date = _get_date(f, "inspection_date")

    for code in [f"req{i}" for i in range(1, 11)]:
        setattr(rec, code, _get_choice(f, code))

    rec.inspector_name = _s("inspector_name")
    rec.inspector_title = _s("inspector_title")
    rec.inspector_signature_data = _s("inspector_signature_data")
    rec.inspector_date = _get_date(f, "inspector_date")

    rec.site_resp_name = _s("site_resp_name")
    rec.site_resp_title = _s("site_resp_title")
    rec.site_resp_signature_data = _s("site_resp_signature_data")
    rec.site_resp_date = _get_date(f, "site_resp_date")

    # ✅ photo comments
    rec.before_photo_comment = _s("before_photo_comment")
    rec.after_photo_comment = _s("after_photo_comment")

    # contractor cannot change approval/access
    rec.access = "PUBLIC"
    rec.approval_status = "UNDER_REVIEW"
    rec.status = "UNDER_REVIEW"

    # ✅ uploads (overwrite only if new file provided)
    before_upload = f.get("before_photo")
    after_upload = f.get("after_photo")

    before_path = _save_upload_image(before_upload, "ladders", rec.id, "before")
    after_path = _save_upload_image(after_upload, "ladders", rec.id, "after")

    if before_path:
        rec.before_photo_path = before_path
    if after_path:
        rec.after_photo_path = after_path

    rec.action_by = get_username_for_audit(request, db=db)
    rec.updated_at = datetime.utcnow()

    db.add(rec)
    db.commit()
    return RedirectResponse(url=request.url_for("ctr_ladders_index"), status_code=303)


@router.get("/ladders/{rec_id}/photo/{which}", name="ctr_ladders_photo")
def ctr_ladders_photo(rec_id: int, which: str, request: Request, db: Session = Depends(get_db), user=Depends(get_current_contractor)):
    me_id = getattr(user, "id", None)

    rec = db.query(LaddersChecklist).get(rec_id)
    if not rec:
        raise HTTPException(status_code=404, detail="Checklist not found")

    rec_role = (rec.role or "CONSULTANT").upper()
    rec_access = (rec.access or "PUBLIC").upper()
    owner_id = _owner_id(rec)

    if rec_role == "CONTRACTOR":
        if owner_id != me_id:
            raise HTTPException(status_code=403, detail="Not allowed")
    else:
        if rec_access != "PUBLIC":
            raise HTTPException(status_code=403, detail="Not allowed")

    rel = rec.before_photo_path if which == "before" else rec.after_photo_path
    if not rel:
        raise HTTPException(status_code=404, detail="No image")

    abs_path = Path("app/static") / rel
    if not abs_path.exists():
        raise HTTPException(status_code=404, detail="Missing file")

    return FileResponse(abs_path)


@router.get("/ladders/{rec_id}/export", name="ctr_ladders_export")
def ctr_ladders_export(rec_id: int, request: Request, user=Depends(get_current_contractor)):
    return RedirectResponse(url=request.url_for("con_ladders_export", rec_id=rec_id), status_code=303)

# ---------------- Machinery & Equipment ----------------
@router.get("/machinery-equipment", response_class=HTMLResponse, name="ctr_meq_index")
def ctr_meq_index(request: Request, db: Session = Depends(get_db), user=Depends(get_current_contractor)):
    me_id = getattr(user, "id", None)

    records = (
        db.query(MachineryEquipmentChecklist)
        .order_by(MachineryEquipmentChecklist.created_at.desc())
        .all()
    )

    today = date.today()
    contractor_rows = []
    consultant_rows = []

    for ev in records:
        intake = ev.checklist_date or ev.created_at
        intake_date_obj = intake.date() if hasattr(intake, "date") else intake
        intake_str = intake_date_obj.strftime("%Y-%m-%d") if intake_date_obj else None

        elapsed = getattr(ev, "elapsed_days", None)
        elapsed = int(elapsed) if elapsed is not None else 0

        opened_at = getattr(ev, "opened_at", None)
        is_closed = bool(getattr(ev, "is_closed", False)) or ((ev.record_status or "").upper() == "CLOSED")

        open_days = 0
        if not is_closed:
            if opened_at and hasattr(opened_at, "date"):
                open_days = (today - opened_at.date()).days
            else:
                fallback_start = ev.checklist_date or (ev.created_at.date() if getattr(ev, "created_at", None) else None)
                if fallback_start:
                    open_days = (today - fallback_start).days

        if open_days < 0:
            open_days = 0

        days_passed = elapsed + open_days if (elapsed is not None) else (open_days if open_days else None)

        row = {
            "record": ev,
            "intake_date": intake_str,
            "days_passed": days_passed,
            "action_by_name": getattr(ev, "action_by", None),
            "record_status": (ev.record_status or "OPEN").upper(),
            "access": (ev.access or "PUBLIC").upper(),
            "status": (ev.approval_status or ev.status or "UNDER_REVIEW").upper(),
            "role": (ev.role or "CONSULTANT").upper(),
        }

        role = row["role"]
        access = row["access"]
        owner_id = _owner_id(ev)

        if role == "CONTRACTOR":
            # Contractor sees ONLY his own contractor records
            if owner_id == me_id:
                contractor_rows.append(row)
        else:
            # Contractor sees consultant PUBLIC only
            if access == "PUBLIC":
                consultant_rows.append(row)

    return templates.TemplateResponse(
        "consultant/hse/machinery_equipment_list.html",
        {
            "request": request,
            "user": user,
            "role": "contractor",
            "contractor_rows": contractor_rows,
            "consultant_rows": consultant_rows,
        },
    )


@router.get("/machinery-equipment/new", response_class=HTMLResponse, name="ctr_meq_new")
def ctr_meq_new(
    request: Request,
    user=Depends(get_current_contractor),
):
    return templates.TemplateResponse(
        "consultant/hse/machinery_equipment_form.html",
        {
            "request": request,
            "record": None,
            "user": user,
            "role": "contractor",
            "read_only": False,
        },
    )


@router.get("/machinery-equipment/{rec_id}", response_class=HTMLResponse, name="ctr_meq_detail")
def ctr_meq_detail(rec_id: int, request: Request, db: Session = Depends(get_db), user=Depends(get_current_contractor)):
    rec = db.query(MachineryEquipmentChecklist).get(rec_id)
    if not rec:
        raise HTTPException(status_code=404, detail="Checklist not found")

    me_id = getattr(user, "id", None)
    rec_role = (rec.role or "CONSULTANT").upper()
    rec_access = (rec.access or "PUBLIC").upper()
    rec_owner_id = _owner_id(rec)

    if rec_role == "CONTRACTOR":
        if rec_owner_id != me_id:
            raise HTTPException(status_code=403, detail="Not allowed")
        read_only = False
    else:
        if rec_access != "PUBLIC":
            raise HTTPException(status_code=403, detail="Not allowed")
        read_only = True

    return templates.TemplateResponse(
        "consultant/hse/machinery_equipment_form.html",
        {"request": request, "record": rec, "user": user, "role": "contractor", "read_only": read_only},
    )


@router.post("/machinery-equipment/new", name="ctr_meq_create")
async def ctr_meq_create(
    request: Request,
    db: Session = Depends(get_db),
    user=Depends(get_current_contractor),
):
    form = await request.form()

    def _get(name: str) -> Optional[str]:
        v = (form.get(name) or "").strip()
        return v or None

    # Contractor rule
    approval_status = "UNDER_REVIEW"
    access = "PUBLIC"

    rec = MachineryEquipmentChecklist(
        # General
        sector=_get("sector"),
        wds_cbu=_get("wds_cbu"),
        site=_get("site"),
        supervision=_get("supervision"),
        operator=_get("operator"),
        address=_get("address"),
        crew_total=_get_int(form, "crew_total"),

        # Dates (support both)
        inspection_date=_parse_date(form.get("inspection_date")),
        checklist_date=_parse_date(form.get("checklist_date")) or _parse_date(form.get("inspection_date")),

        # Y/N/NA blocks
        **{f"req{i}": _pick_yna(form, f"req{i}") for i in range(1, 17)},

        # Inspector
        inspector_name=_get("inspector_name"),
        inspector_title=_get("inspector_title"),
        inspector_date=_parse_date(form.get("inspector_date")),
        inspector_signature_data=_get("inspector_signature_data"),

        # Site responsible
        site_resp_name=_get("site_resp_name"),
        site_resp_title=_get("site_resp_title"),
        site_resp_date=_parse_date(form.get("site_resp_date")),
        site_resp_signature_data=_get("site_resp_signature_data"),

        # Approval (contractor can't set, keep under review)
        approval_status=approval_status,
        status=approval_status,
        approval_comments=None,
        approval_name=None,
        approval_date=None,
        approval_signature_data=None,

        # Meta/workflow
        access=access,
        record_status="OPEN",
        is_closed=False,
        role="CONTRACTOR",

        # Ownership + audit
        created_by_id=request.session.get("user_id"),
        action_by=get_username_for_audit(request, db=db),
        created_at=datetime.utcnow(),
    )

    db.add(rec)
    db.commit()
    return RedirectResponse(url=request.url_for("ctr_meq_index"), status_code=303)


@router.post("/machinery-equipment/{rec_id}", name="ctr_meq_update")
async def ctr_meq_update(
    rec_id: int,
    request: Request,
    db: Session = Depends(get_db),
    user=Depends(get_current_contractor),
):
    rec = db.query(MachineryEquipmentChecklist).get(rec_id)
    if not rec:
        raise HTTPException(status_code=404, detail="Checklist not found")

    # Only contractor records are editable by contractor
    if (rec.role or "CONSULTANT").upper() != "CONTRACTOR":
        raise HTTPException(status_code=403, detail="Not allowed")

    me = request.session.get("user_id")
    if not (rec.created_by_id and me and rec.created_by_id == me):
        raise HTTPException(status_code=403, detail="Not allowed")

    # Prevent editing if closed
    if rec.is_closed or (rec.record_status or "").upper() == "CLOSED":
        raise HTTPException(status_code=403, detail="Record is closed")

    form = await request.form()

    def _get(name: str) -> Optional[str]:
        v = (form.get(name) or "").strip()
        return v or None

    # General
    rec.sector = _get("sector")
    rec.wds_cbu = _get("wds_cbu")
    rec.site = _get("site")
    rec.supervision = _get("supervision")
    rec.operator = _get("operator")
    rec.address = _get("address")
    rec.crew_total = _get_int(form, "crew_total")

    rec.inspection_date = _parse_date(form.get("inspection_date"))
    rec.checklist_date = _parse_date(form.get("checklist_date")) or rec.inspection_date

    # Y/N/NA blocks
    for i in range(1, 17):
        setattr(rec, f"req{i}", _pick_yna(form, f"req{i}"))

    # Inspector
    rec.inspector_name = _get("inspector_name")
    rec.inspector_title = _get("inspector_title")
    rec.inspector_date = _parse_date(form.get("inspector_date"))
    rec.inspector_signature_data = _get("inspector_signature_data")

    # Site responsible
    rec.site_resp_name = _get("site_resp_name")
    rec.site_resp_title = _get("site_resp_title")
    rec.site_resp_date = _parse_date(form.get("site_resp_date"))
    rec.site_resp_signature_data = _get("site_resp_signature_data")

    # Contractor cannot change approval/access
    rec.approval_status = "UNDER_REVIEW"
    rec.status = "UNDER_REVIEW"
    rec.access = "PUBLIC"

    # Audit
    rec.action_by = get_username_for_audit(request, db=db)
    rec.updated_at = datetime.utcnow()

    db.commit()
    return RedirectResponse(url=request.url_for("ctr_meq_index"), status_code=303)


@router.post("/machinery-equipment/{rec_id}/toggle", name="ctr_meq_toggle")
def ctr_meq_toggle(
    rec_id: int,
    request: Request,
    db: Session = Depends(get_db),
    user=Depends(get_current_contractor),
):
    """
    Contractor toggle OPEN/CLOSED for contractor-owned contractor records only.
    """
    rec = db.query(MachineryEquipmentChecklist).get(rec_id)
    if not rec:
        raise HTTPException(status_code=404, detail="Checklist not found")

    # must be contractor record + owned by me
    if (rec.role or "CONSULTANT").upper() != "CONTRACTOR":
        raise HTTPException(status_code=403, detail="Not allowed")

    me = request.session.get("user_id")
    if not (rec.created_by_id and me and rec.created_by_id == me):
        raise HTTPException(status_code=403, detail="Not allowed")

    # Flip OPEN/CLOSED (freeze/unfreeze)
    if rec.is_closed:
        rec.is_closed = False
        rec.record_status = "OPEN"
        rec.closed_at = None
    else:
        rec.is_closed = True
        rec.record_status = "CLOSED"
        rec.closed_at = datetime.utcnow()

    rec.action_by = get_username_for_audit(request, db=db)
    rec.updated_at = datetime.utcnow()

    db.commit()
    return RedirectResponse(url=request.url_for("ctr_meq_index"), status_code=303)

@router.get("/machinery-equipment/{rec_id}/photo/{which}", name="ctr_meq_photo")
def ctr_meq_photo(rec_id: int, which: str, request: Request, db: Session = Depends(get_db), user=Depends(get_current_contractor)):
    me_id = getattr(user, "id", None)

    rec = db.query(MachineryEquipmentChecklist).get(rec_id)
    if not rec:
        raise HTTPException(status_code=404, detail="Checklist not found")

    rec_role = (rec.role or "CONSULTANT").upper()
    rec_access = (rec.access or "PUBLIC").upper()
    owner_id = _owner_id(rec)

    if rec_role == "CONTRACTOR":
        if owner_id != me_id:
            raise HTTPException(status_code=403, detail="Not allowed")
    else:
        if rec_access != "PUBLIC":
            raise HTTPException(status_code=403, detail="Not allowed")

    rel = rec.before_photo_path if which == "before" else rec.after_photo_path
    if not rel:
        raise HTTPException(status_code=404, detail="No image")

    abs_path = Path("app/static") / rel
    if not abs_path.exists():
        raise HTTPException(status_code=404, detail="Missing file")

    return FileResponse(abs_path)

@router.get("/machinery-equipment/{check_id}/export", name="ctr_meq_export")
def ctr_meq_export(check_id: int, request: Request, user=Depends(get_current_contractor)):
    """
    Reuse consultant export endpoint.
    """
    return RedirectResponse(url=request.url_for("con_meq_export", check_id=check_id), status_code=303)

# ---------------- Mobile Cranes ----------------
@router.get("/mobile-cranes", response_class=HTMLResponse, name="ctr_mc_index")
def ctr_mc_index(
    request: Request,
    db: Session = Depends(get_db),
    user=Depends(get_current_contractor),
):
    me_id = getattr(user, "id", None)

    records = (
        db.query(MobileCranesChecklist)
        .order_by(MobileCranesChecklist.created_at.desc())
        .all()
    )

    today = date.today()
    contractor_rows = []
    consultant_rows = []

    for ev in records:
        intake = ev.inspection_date or ev.created_at
        intake_date_obj = intake.date() if hasattr(intake, "date") else intake
        intake_str = intake_date_obj.strftime("%Y-%m-%d") if intake_date_obj else None

        # ✅ BSC days passed logic
        elapsed = getattr(ev, "elapsed_days", None)
        elapsed = int(elapsed) if elapsed is not None else 0

        opened_at = getattr(ev, "opened_at", None)
        is_closed = bool(getattr(ev, "is_closed", False)) or ((ev.record_status or "").upper() == "CLOSED")

        open_days = 0
        if not is_closed:
            if opened_at and hasattr(opened_at, "date"):
                open_days = (today - opened_at.date()).days
            else:
                fallback_start = ev.inspection_date or (ev.created_at.date() if getattr(ev, "created_at", None) else None)
                if fallback_start:
                    open_days = (today - fallback_start).days

        if open_days < 0:
            open_days = 0

        days_passed = elapsed + open_days

        row = {
            "record": ev,
            "intake_date": intake_str,
            "days_passed": days_passed,
            "action_by_name": getattr(ev, "action_by", None),
            "record_status": (ev.record_status or "OPEN").upper(),
            "access": (ev.access or "PUBLIC").upper(),
            "status": (ev.approval_status or ev.status or "UNDER_REVIEW").upper(),
            "role": (ev.role or "CONSULTANT").upper(),
        }

        role = row["role"]
        access = row["access"]
        owner = _owner_id(ev)

        if role == "CONTRACTOR":
            # Contractor sees ONLY his own contractor records
            if owner == me_id:
                contractor_rows.append(row)
        else:
            # Contractor sees consultant PUBLIC only
            if access == "PUBLIC":
                consultant_rows.append(row)

    return templates.TemplateResponse(
        "consultant/hse/mobile_cranes_list.html",
        {
            "request": request,
            "user": user,
            "role": "contractor",
            "contractor_rows": contractor_rows,
            "consultant_rows": consultant_rows,
        },
    )


@router.get("/mobile-cranes/new", response_class=HTMLResponse, name="ctr_mc_new")
def ctr_mc_new(request: Request, user=Depends(get_current_contractor)):
    return templates.TemplateResponse(
        "consultant/hse/mobile_cranes_form.html",
        {"request": request, "record": None, "user": user, "role": "contractor", "read_only": False},
    )


@router.get("/mobile-cranes/{rec_id}", response_class=HTMLResponse, name="ctr_mc_detail")
def ctr_mc_detail(
    rec_id: int,
    request: Request,
    db: Session = Depends(get_db),
    user=Depends(get_current_contractor),
):
    rec = db.query(MobileCranesChecklist).get(rec_id)
    if not rec:
        raise HTTPException(status_code=404, detail="Checklist not found")

    me_id = getattr(user, "id", None)

    rec_role = (rec.role or "CONSULTANT").upper()
    rec_access = (rec.access or "PUBLIC").upper()
    owner = _owner_id(rec)

    # Contractor can edit ONLY his own contractor records
    if rec_role == "CONTRACTOR":
        if owner != me_id:
            raise HTTPException(status_code=403, detail="Not allowed")
        read_only = False
    else:
        # Contractor can only VIEW consultant PUBLIC records
        if rec_access != "PUBLIC":
            raise HTTPException(status_code=403, detail="Not allowed")
        read_only = True

    return templates.TemplateResponse(
        "consultant/hse/mobile_cranes_form.html",
        {"request": request, "record": rec, "user": user, "role": "contractor", "read_only": read_only},
    )


@router.post("/mobile-cranes/new", name="ctr_mc_create")
async def ctr_mc_create(
    request: Request,
    db: Session = Depends(get_db),
    user=Depends(get_current_contractor),
):
    form = await request.form()

    def _get(name: str):
        v = (form.get(name) or "").strip()
        return v or None

    me_id = getattr(user, "id", None)

    rec = MobileCranesChecklist(
        # General
        sector=_get("sector"),
        wds_cbu=_get("wds_cbu"),
        site=_get("site"),
        supervision=_get("supervision"),
        operator=_get("operator"),
        address=_get("address"),
        crew_total=_get_int(form, "crew_total"),
        inspection_date=_get_date(form, "inspection_date"),

        **{f"mc{i}": _get_choice(form, f"mc{i}") for i in range(1, 18)},
        **{f"pb{i}": _get_choice(form, f"pb{i}") for i in range(1, 10)},

        inspector_name=_get("inspector_name"),
        inspector_title=_get("inspector_title"),
        inspector_date=_get_date(form, "inspector_date"),
        inspector_signature_data=_get("inspector_signature_data"),

        site_resp_name=_get("site_resp_name"),
        site_resp_title=_get("site_resp_title"),
        site_resp_date=_get_date(form, "site_resp_date"),
        site_resp_signature_data=_get("site_resp_signature_data"),

        # ✅ Photos + comments
        before_photo_comment=_get("before_photo_comment"),
        after_photo_comment=_get("after_photo_comment"),

        # Contractor rule
        approval_status="UNDER_REVIEW",
        status="UNDER_REVIEW",
        approval_comments=None,
        approval_name=None,
        approval_date=None,
        approval_signature_data=None,

        access="PUBLIC",
        record_status="OPEN",
        is_closed=False,
        role="CONTRACTOR",

        # BSC days fields init
        elapsed_days=0,
        opened_at=datetime.utcnow(),

        created_at=datetime.utcnow(),
        action_by=get_username_for_audit(request, db=db),
    )

    # ownership: store in created_by_id (existing) and user_id (forward compat)
    rec.created_by_id = me_id
    rec.user_id = me_id

    db.add(rec)
    db.commit()
    db.refresh(rec)

    # ✅ uploads
    before_upload = form.get("before_photo")
    after_upload = form.get("after_photo")

    before_path = _save_upload_image(before_upload, "vs", rec.id, "before")
    after_path = _save_upload_image(after_upload, "vs", rec.id, "after")

    if before_path:
        rec.before_photo_path = before_path
    if after_path:
        rec.after_photo_path = after_path

    if before_path or after_path:
        db.add(rec)
        db.commit()

    return RedirectResponse(url=request.url_for("ctr_mc_index"), status_code=303)


@router.post("/mobile-cranes/{rec_id}", name="ctr_mc_update")
async def ctr_mc_update(
    rec_id: int,
    request: Request,
    db: Session = Depends(get_db),
    user=Depends(get_current_contractor),
):
    rec = db.query(MobileCranesChecklist).get(rec_id)
    if not rec:
        raise HTTPException(status_code=404, detail="Checklist not found")

    # Must be contractor record
    if (rec.role or "CONSULTANT").upper() != "CONTRACTOR":
        raise HTTPException(status_code=403, detail="Not allowed")

    me_id = getattr(user, "id", None)
    if _owner_id(rec) != me_id:
        raise HTTPException(status_code=403, detail="Not allowed")

    # block editing when closed (BSC-like)
    if rec.is_closed or (rec.record_status or "").upper() == "CLOSED":
        raise HTTPException(status_code=403, detail="Record is closed")

    form = await request.form()

    def _get(name: str):
        v = (form.get(name) or "").strip()
        return v or None

    # General
    rec.sector = _get("sector")
    rec.wds_cbu = _get("wds_cbu")
    rec.site = _get("site")
    rec.supervision = _get("supervision")
    rec.operator = _get("operator")
    rec.address = _get("address")
    rec.crew_total = _get_int(form, "crew_total")
    rec.inspection_date = _get_date(form, "inspection_date")

    for i in range(1, 18):
        setattr(rec, f"mc{i}", _get_choice(form, f"mc{i}"))
    for i in range(1, 10):
        setattr(rec, f"pb{i}", _get_choice(form, f"pb{i}"))

    rec.inspector_name = _get("inspector_name")
    rec.inspector_title = _get("inspector_title")
    rec.inspector_date = _get_date(form, "inspector_date")
    rec.inspector_signature_data = _get("inspector_signature_data")

    rec.site_resp_name = _get("site_resp_name")
    rec.site_resp_title = _get("site_resp_title")
    rec.site_resp_date = _get_date(form, "site_resp_date")
    rec.site_resp_signature_data = _get("site_resp_signature_data")

    # ✅ comments
    rec.before_photo_comment = _get("before_photo_comment")
    rec.after_photo_comment = _get("after_photo_comment")

    # contractor cannot change approval/access
    rec.access = "PUBLIC"

    # ✅ uploads overwrite only if new file provided
    before_upload = form.get("before_photo")
    after_upload = form.get("after_photo")

    before_path = _save_upload_image(before_upload, "vs", rec.id, "before")
    after_path = _save_upload_image(after_upload, "vs", rec.id, "after")

    if before_path:
        rec.before_photo_path = before_path
    if after_path:
        rec.after_photo_path = after_path

    rec.action_by = get_username_for_audit(request, db=db)
    rec.updated_at = datetime.utcnow()

    db.add(rec)
    db.commit()
    return RedirectResponse(url=request.url_for("ctr_mc_index"), status_code=303)


@router.get("/mobile-cranes/{rec_id}/photo/{which}", name="ctr_mc_photo")
def ctr_mc_photo(
    rec_id: int,
    which: str,
    request: Request,
    db: Session = Depends(get_db),
    user=Depends(get_current_contractor),
):
    me_id = getattr(user, "id", None)

    rec = db.query(MobileCranesChecklist).get(rec_id)
    if not rec:
        raise HTTPException(status_code=404, detail="Checklist not found")

    rec_role = (rec.role or "CONSULTANT").upper()
    rec_access = (rec.access or "PUBLIC").upper()
    owner = _owner_id(rec)

    if rec_role == "CONTRACTOR":
        if owner != me_id:
            raise HTTPException(status_code=403, detail="Not allowed")
    else:
        if rec_access != "PUBLIC":
            raise HTTPException(status_code=403, detail="Not allowed")

    rel = rec.before_photo_path if which == "before" else rec.after_photo_path
    if not rel:
        raise HTTPException(status_code=404, detail="No image")

    abs_path = Path("app/static") / rel
    if not abs_path.exists():
        raise HTTPException(status_code=404, detail="Missing file")

    return FileResponse(abs_path)


@router.post("/mobile-cranes/{rec_id}/toggle", name="ctr_mc_toggle")
def ctr_mc_toggle(
    rec_id: int,
    request: Request,
    db: Session = Depends(get_db),
    user=Depends(get_current_contractor),
):
    rec = db.query(MobileCranesChecklist).get(rec_id)
    if not rec:
        raise HTTPException(status_code=404, detail="Checklist not found")

    # Contractor can toggle ONLY his own CONTRACTOR record
    if (rec.role or "CONSULTANT").upper() != "CONTRACTOR":
        raise HTTPException(status_code=403, detail="Not allowed")

    me_id = getattr(user, "id", None)
    if _owner_id(rec) != me_id:
        raise HTTPException(status_code=403, detail="Not allowed")

    # Same toggle logic as consultant (BSC)
    from datetime import timezone

    now = datetime.now(timezone.utc)

    start_dt = rec.created_at
    if rec.inspection_date:
        start_dt = datetime(rec.inspection_date.year, rec.inspection_date.month, rec.inspection_date.day, tzinfo=timezone.utc)
    else:
        if start_dt and start_dt.tzinfo is None:
            start_dt = start_dt.replace(tzinfo=timezone.utc)

    if rec.elapsed_days is None:
        rec.elapsed_days = 0

    if rec.is_closed:
        rec.is_closed = False
        rec.record_status = "OPEN"
        rec.closed_at = None
        rec.opened_at = now
    else:
        opened_at = getattr(rec, "opened_at", None)
        if opened_at:
            if opened_at.tzinfo is None:
                opened_at = opened_at.replace(tzinfo=timezone.utc)
            delta_days = (now - opened_at).days
        else:
            delta_days = (now - start_dt).days if start_dt else 0

        if delta_days < 0:
            delta_days = 0

        rec.elapsed_days = (rec.elapsed_days or 0) + delta_days
        rec.is_closed = True
        rec.record_status = "CLOSED"
        rec.closed_at = now

    rec.action_by = get_username_for_audit(request, db=db)
    rec.updated_at = datetime.utcnow()

    db.add(rec)
    db.commit()
    return RedirectResponse(url=request.url_for("ctr_mc_index"), status_code=303)


@router.get("/mobile-cranes/{rec_id}/export", name="ctr_mc_export")
def ctr_mc_export(rec_id: int, request: Request, user=Depends(get_current_contractor)):
    # ✅ BSC pattern: reuse consultant export
    return RedirectResponse(url=request.url_for("con_mc_export", rec_id=rec_id), status_code=303)

# ---------------- Vehicle Safety ----------------

@router.post("/vehicle-safety/{rec_id}/toggle", name="ctr_vs_toggle")
def ctr_vs_toggle(
    rec_id: int,
    request: Request,
    db: Session = Depends(get_db),
    user=Depends(get_current_contractor),
):
    rec = db.query(VehicleSafetyChecklist).get(rec_id)
    if not rec:
        raise HTTPException(status_code=404, detail="Checklist not found")

    # Only contractor can toggle his own CONTRACTOR records
    if (rec.role or "CONSULTANT").upper() != "CONTRACTOR":
        raise HTTPException(status_code=403, detail="Not allowed")

    me_id = getattr(user, "id", None) or request.session.get("user_id")
    if rec.created_by_id and me_id and rec.created_by_id != me_id:
        raise HTTPException(status_code=403, detail="Not allowed")

    # Flip OPEN/CLOSED (freeze/unfreeze)
    if rec.is_closed:
        rec.is_closed = False
        rec.record_status = "OPEN"
        rec.closed_at = None
    else:
        rec.is_closed = True
        rec.record_status = "CLOSED"
        rec.closed_at = datetime.utcnow()

    rec.action_by = get_username_for_audit(request, db=db)
    rec.updated_at = datetime.utcnow()
    db.commit()

    return RedirectResponse(url=request.url_for("ctr_vs_index"), status_code=303)


@router.get("/vehicle-safety", response_class=HTMLResponse, name="ctr_vs_index")
def ctr_vs_index(request: Request, db: Session = Depends(get_db), user=Depends(get_current_contractor)):
    me_id = getattr(user, "id", None)

    records = (
        db.query(VehicleSafetyChecklist)
        .order_by(VehicleSafetyChecklist.created_at.desc())
        .all()
    )

    today = date.today()
    contractor_rows = []
    consultant_rows = []

    for ev in records:
        intake = ev.inspection_date or ev.created_at
        intake_date_obj = intake.date() if hasattr(intake, "date") else intake
        intake_str = intake_date_obj.strftime("%Y-%m-%d") if intake_date_obj else None

        elapsed = getattr(ev, "elapsed_days", None)
        elapsed = int(elapsed) if elapsed is not None else 0

        opened_at = getattr(ev, "opened_at", None)
        is_closed = bool(getattr(ev, "is_closed", False)) or ((ev.record_status or "").upper() == "CLOSED")

        open_days = 0
        if not is_closed:
            if opened_at and hasattr(opened_at, "date"):
                open_days = (today - opened_at.date()).days
            else:
                fallback_start = ev.inspection_date or (ev.created_at.date() if getattr(ev, "created_at", None) else None)
                if fallback_start:
                    open_days = (today - fallback_start).days
        if open_days < 0:
            open_days = 0

        days_passed = elapsed + open_days if (elapsed is not None) else (open_days if open_days else None)

        row = {
            "record": ev,
            "intake_date": intake_str,
            "days_passed": days_passed,
            "action_by_name": getattr(ev, "action_by", None),
            "record_status": (ev.record_status or "OPEN").upper(),
            "access": (ev.access or "PUBLIC").upper(),
            "status": ev.status or "Under Review",
            "role": (ev.role or "CONSULTANT").upper(),
        }

        role = row["role"]
        access = row["access"]
        owner_id = _owner_id(ev)

        if role == "CONTRACTOR":
            if owner_id == me_id:
                contractor_rows.append(row)
        else:
            if access == "PUBLIC":
                consultant_rows.append(row)

    return templates.TemplateResponse(
        "consultant/hse/vehicle_safety_list.html",
        {
            "request": request,
            "user": user,
            "role": "contractor",
            "contractor_rows": contractor_rows,
            "consultant_rows": consultant_rows,
        },
    )


@router.get("/vehicle-safety/new", response_class=HTMLResponse, name="ctr_vs_new")
def ctr_vs_new(
    request: Request,
    user=Depends(get_current_contractor),
):
    return templates.TemplateResponse(
        "consultant/hse/vehicle_safety_form.html",
        {
            "request": request,
            "record": None,
            "user": user,
            "role": "contractor",
            "read_only": False,
        },
    )


@router.get("/vehicle-safety/{rec_id}", response_class=HTMLResponse, name="ctr_vs_detail")
def ctr_vs_detail(rec_id: int, request: Request, db: Session = Depends(get_db), user=Depends(get_current_contractor)):
    rec = db.query(VehicleSafetyChecklist).get(rec_id)
    if not rec:
        raise HTTPException(status_code=404, detail="Checklist not found")

    me_id = getattr(user, "id", None)
    rec_role = (rec.role or "CONSULTANT").upper()
    rec_access = (rec.access or "PUBLIC").upper()
    rec_owner_id = _owner_id(rec)

    if rec_role == "CONTRACTOR":
        if rec_owner_id != me_id:
            raise HTTPException(status_code=403, detail="Not allowed")
        read_only = False
    else:
        if rec_access != "PUBLIC":
            raise HTTPException(status_code=403, detail="Not allowed")
        read_only = True

    return templates.TemplateResponse(
        "consultant/hse/vehicle_safety_form.html",
        {"request": request, "record": rec, "user": user, "role": "contractor", "read_only": read_only},
    )


@router.post("/vehicle-safety/new", name="ctr_vs_create")
async def ctr_vs_create(
    request: Request,
    db: Session = Depends(get_db),
    user=Depends(get_current_contractor),
):
    f = await request.form()
    username = get_username_for_audit(request, db=db)

    def _get(name: str) -> Optional[str]:
        v = (f.get(name) or "").strip()
        return v or None

    me_id = getattr(user, "id", None)

    rec = VehicleSafetyChecklist(
        # General
        sector=_get("sector"),
        wds_cbu=_get("wds_cbu"),
        site=_get("site"),
        supervision=_get("supervision"),
        operator=_get("operator"),
        address=_get("address"),
        vehicle_serial_number=_get("vehicle_serial_number"),
        vehicle_type=_get("vehicle_type"),
        inspection_date=_get_date(f, "inspection_date"),

        # Y/N/NA
        **{f"vs{i}": _get_choice(f, f"vs{i}") for i in range(1, 47)},

        # Inspector
        inspector_name=_get("inspector_name"),
        inspector_title=_get("inspector_title"),
        inspector_signature_data=_get("inspector_signature_data"),
        inspector_date=_get_date(f, "inspector_date"),

        # Site responsible
        site_resp_name=_get("site_resp_name"),
        site_resp_title=_get("site_resp_title"),
        site_resp_signature_data=_get("site_resp_signature_data"),
        site_resp_date=_get_date(f, "site_resp_date"),

        # ✅ Photo comments (BSC)
        before_photo_comment=_get("before_photo_comment"),
        after_photo_comment=_get("after_photo_comment"),

        # Meta (contractor rules)
        access="PUBLIC",
        record_status="OPEN",
        is_closed=False,
        role="CONTRACTOR",

        # Status/approval locked for contractor submissions
        approval_status="UNDER_REVIEW",
        status="UNDER_REVIEW",

        # ✅ BSC open/close tracking
        elapsed_days=0,
        opened_at=datetime.now(timezone.utc),

        # Ownership + audit
        created_by_id=me_id,
        action_by=username,
        created_at=datetime.utcnow(),
    )

    db.add(rec)
    db.commit()
    db.refresh(rec)  # ✅ we need rec.id for upload path

    # ✅ Save uploaded photos
    before_upload = f.get("before_photo")
    after_upload = f.get("after_photo")

    before_path = _save_upload_image(before_upload, "vs", rec.id, "before")
    after_path = _save_upload_image(after_upload, "vs", rec.id, "after")

    if before_path:
        rec.before_photo_path = before_path
    if after_path:
        rec.after_photo_path = after_path

    if before_path or after_path:
        db.add(rec)
        db.commit()

    return RedirectResponse(url=request.url_for("ctr_vs_index"), status_code=303)


@router.post("/vehicle-safety/{rec_id}", name="ctr_vs_update")
async def ctr_vs_update(
    rec_id: int,
    request: Request,
    db: Session = Depends(get_db),
    user=Depends(get_current_contractor),
):
    rec = db.query(VehicleSafetyChecklist).get(rec_id)
    if not rec:
        raise HTTPException(status_code=404, detail="Checklist not found")

    if (rec.role or "CONSULTANT").upper() != "CONTRACTOR":
        raise HTTPException(status_code=403, detail="Not allowed")

    me_id = getattr(user, "id", None)
    if _owner_id(rec) != me_id:
        raise HTTPException(status_code=403, detail="Not allowed")

    # ✅ prevent editing if closed
    if rec.is_closed or (rec.record_status or "").upper() == "CLOSED":
        raise HTTPException(status_code=403, detail="Record is closed")

    f = await request.form()

    def _get(name: str) -> Optional[str]:
        v = (f.get(name) or "").strip()
        return v or None

    # General
    rec.sector = _get("sector")
    rec.wds_cbu = _get("wds_cbu")
    rec.site = _get("site")
    rec.supervision = _get("supervision")
    rec.operator = _get("operator")
    rec.address = _get("address")
    rec.vehicle_serial_number = _get("vehicle_serial_number")
    rec.vehicle_type = _get("vehicle_type")
    rec.inspection_date = _get_date(f, "inspection_date")

    # Y/N/NA
    for i in range(1, 47):
        setattr(rec, f"vs{i}", _get_choice(f, f"vs{i}"))

    # Inspector
    rec.inspector_name = _get("inspector_name")
    rec.inspector_title = _get("inspector_title")
    rec.inspector_signature_data = _get("inspector_signature_data")
    rec.inspector_date = _get_date(f, "inspector_date")

    # Site responsible
    rec.site_resp_name = _get("site_resp_name")
    rec.site_resp_title = _get("site_resp_title")
    rec.site_resp_signature_data = _get("site_resp_signature_data")
    rec.site_resp_date = _get_date(f, "site_resp_date")

    # ✅ Photo comments
    rec.before_photo_comment = _get("before_photo_comment")
    rec.after_photo_comment = _get("after_photo_comment")

    # Contractor cannot change approval/access
    rec.access = "PUBLIC"
    rec.approval_status = rec.approval_status or "UNDER_REVIEW"
    rec.status = rec.status or "UNDER_REVIEW"

    # ✅ uploads (overwrite only if new file provided)
    before_upload = f.get("before_photo")
    after_upload = f.get("after_photo")

    before_path = _save_upload_image(before_upload, "vs", rec.id, "before")
    after_path = _save_upload_image(after_upload, "vs", rec.id, "after")

    if before_path:
        rec.before_photo_path = before_path
    if after_path:
        rec.after_photo_path = after_path

    rec.action_by = get_username_for_audit(request, db=db)
    rec.updated_at = datetime.utcnow()

    db.add(rec)
    db.commit()
    return RedirectResponse(url=request.url_for("ctr_vs_index"), status_code=303)

@router.get("/vehicle-safety/{rec_id}/photo/{which}", name="ctr_vs_photo")
def ctr_vs_photo(rec_id: int, which: str, request: Request, db: Session = Depends(get_db), user=Depends(get_current_contractor)):
    me_id = getattr(user, "id", None)

    rec = db.query(VehicleSafetyChecklist).get(rec_id)
    if not rec:
        raise HTTPException(status_code=404, detail="Checklist not found")

    rec_role = (rec.role or "CONSULTANT").upper()
    rec_access = (rec.access or "PUBLIC").upper()
    owner_id = _owner_id(rec)

    if rec_role == "CONTRACTOR":
        if owner_id != me_id:
            raise HTTPException(status_code=403, detail="Not allowed")
    else:
        if rec_access != "PUBLIC":
            raise HTTPException(status_code=403, detail="Not allowed")

    rel = rec.before_photo_path if which == "before" else rec.after_photo_path
    if not rel:
        raise HTTPException(status_code=404, detail="No image")

    abs_path = Path("app/static") / rel
    if not abs_path.exists():
        raise HTTPException(status_code=404, detail="Missing file")

    return FileResponse(abs_path)


@router.get("/vehicle-safety/{rec_id}/export", name="ctr_vs_export")
def ctr_vs_export(
    rec_id: int,
    request: Request,
    user=Depends(get_current_contractor),
):
    # reuse consultant export
    return RedirectResponse(url=request.url_for("con_vs_export", rec_id=rec_id), status_code=303)


# -------------------------------- Scaffolding Safety Checklist --------------------------------

@router.post("/scaffolding-safety/{rec_id}/toggle", name="ctr_sc_toggle")
def ctr_sc_toggle(rec_id: int, request: Request, db: Session = Depends(get_db), user=Depends(get_current_contractor)):
    rec = db.query(ScaffoldingSafetyChecklist).get(rec_id)
    if not rec:
        raise HTTPException(status_code=404, detail="Checklist not found")

    me_id = getattr(user, "id", None)
    rec_role = (rec.role or "CONSULTANT").upper()

    if rec_role != "CONTRACTOR":
        raise HTTPException(status_code=403, detail="Not allowed")

    if _owner_id(rec) != me_id:
        raise HTTPException(status_code=403, detail="Not allowed")

    # ✅ toggle (same basic flip; contractor does not manage elapsed_days logic directly — list uses elapsed/opened_at)
    now = datetime.utcnow()
    if rec.is_closed:
        rec.is_closed = False
        rec.record_status = "OPEN"
        rec.closed_at = None
        rec.opened_at = datetime.now(timezone.utc)
    else:
        rec.is_closed = True
        rec.record_status = "CLOSED"
        rec.closed_at = now
        # Note: we keep elapsed_days updated only via consultant toggle in BSC.
        # If you want contractors to freeze/resume identical to consultant,
        # we can mirror the same elapsed_days update here too.

    rec.action_by = get_username_for_audit(request, db=db)
    rec.updated_at = now
    db.add(rec)
    db.commit()

    return RedirectResponse(url=request.url_for("ctr_sc_index"), status_code=303)


@router.get("/scaffolding-safety", response_class=HTMLResponse, name="ctr_sc_index")
def ctr_sc_index(request: Request, db: Session = Depends(get_db), user=Depends(get_current_contractor)):
    me_id = getattr(user, "id", None)

    records = (
        db.query(ScaffoldingSafetyChecklist)
        .order_by(ScaffoldingSafetyChecklist.created_at.desc())
        .all()
    )

    today = date.today()
    contractor_rows = []
    consultant_rows = []

    for ev in records:
        intake = ev.inspection_date or ev.created_at
        intake_date_obj = intake.date() if hasattr(intake, "date") else intake
        intake_str = intake_date_obj.strftime("%Y-%m-%d") if intake_date_obj else None

        elapsed = getattr(ev, "elapsed_days", None)
        elapsed = int(elapsed) if elapsed is not None else 0

        opened_at = getattr(ev, "opened_at", None)
        is_closed = bool(getattr(ev, "is_closed", False)) or ((ev.record_status or "").upper() == "CLOSED")

        open_days = 0
        if not is_closed:
            if opened_at and hasattr(opened_at, "date"):
                open_days = (today - opened_at.date()).days
            else:
                fallback_start = ev.inspection_date or (ev.created_at.date() if getattr(ev, "created_at", None) else None)
                if fallback_start:
                    open_days = (today - fallback_start).days

        if open_days < 0:
            open_days = 0

        days_passed = elapsed + open_days

        row = {
            "record": ev,
            "intake_date": intake_str,
            "days_passed": days_passed,
            "action_by_name": getattr(ev, "action_by", None),
            "record_status": (ev.record_status or "OPEN").upper(),
            "access": (ev.access or "PUBLIC").upper(),
            "status": (ev.approval_status or ev.status or "UNDER_REVIEW").upper(),
            "role": (ev.role or "CONSULTANT").upper(),
        }

        role = row["role"]
        access = row["access"]
        owner_id = _owner_id(ev)

        if role == "CONTRACTOR":
            if owner_id == me_id:
                contractor_rows.append(row)
        else:
            if access == "PUBLIC":
                consultant_rows.append(row)

    return templates.TemplateResponse(
        "consultant/hse/scaffolding_list.html",
        {
            "request": request,
            "user": _get_user_safe(request),
            "role": "contractor",
            "contractor_rows": contractor_rows,
            "consultant_rows": consultant_rows,
            "rows": [],
        },
    )


@router.get("/scaffolding-safety/new", response_class=HTMLResponse, name="ctr_sc_new")
def ctr_sc_new(
    request: Request,
    user=Depends(get_current_contractor),
):
    return templates.TemplateResponse(
        "consultant/hse/scaffolding_form.html",
        {
            "request": request,
            "record": None,
            "user": _get_user_safe(request),
            "role": "contractor",
            "read_only": False,
        },
    )


@router.get("/scaffolding-safety/{rec_id}", response_class=HTMLResponse, name="ctr_sc_detail")
def ctr_sc_detail(
    rec_id: int,
    request: Request,
    db: Session = Depends(get_db),
    user=Depends(get_current_contractor),
):
    rec = db.query(ScaffoldingSafetyChecklist).get(rec_id)
    if not rec:
        raise HTTPException(status_code=404, detail="Checklist not found")

    me_id = getattr(user, "id", None)
    rec_role = (getattr(rec, "role", None) or "CONSULTANT").upper()
    rec_access = (getattr(rec, "access", None) or "PUBLIC").upper()
    owner_id = getattr(rec, "created_by_id", None)

    # Contractor can edit ONLY their own contractor record
    if rec_role == "CONTRACTOR":
        if owner_id and me_id and owner_id != me_id:
            raise HTTPException(status_code=403, detail="Not allowed")

        # Optional: prevent editing when closed
        if getattr(rec, "is_closed", False) or (getattr(rec, "record_status", "") or "").upper() == "CLOSED":
            read_only = True
        else:
            read_only = False
    else:
        # Contractor can only VIEW consultant PUBLIC records
        if rec_access != "PUBLIC":
            raise HTTPException(status_code=403, detail="Not allowed")
        read_only = True

    return templates.TemplateResponse(
        "consultant/hse/scaffolding_form.html",
        {
            "request": request,
            "record": rec,
            "user": _get_user_safe(request),
            "role": "contractor",
            "read_only": read_only,
        },
    )


@router.post("/scaffolding-safety/new", name="ctr_sc_create")
async def ctr_sc_create(
    request: Request,
    db: Session = Depends(get_db),
    user=Depends(get_current_contractor),
):
    form = await request.form()

    def _get(name: str):
        v = (form.get(name) or "").strip()
        return v or None

    me_id = getattr(user, "id", None)

    rec = ScaffoldingSafetyChecklist(
        # General
        sector=_get("sector"),
        wds_cbu=_get("wds_cbu"),
        site=_get("site"),
        supervision=_get("supervision"),
        operator=_get("operator"),
        address=_get("address"),
        crew_total=_get("crew_total"),
        inspection_date=_parse_date(form.get("inspection_date")),

        # Y/N/NA blocks sc1..sc16
        **{f"sc{i}": _pick_yna(form, f"sc{i}") for i in range(1, 17)},

        # Inspector
        inspector_name=_get("inspector_name"),
        inspector_title=_get("inspector_title"),
        inspector_date=_parse_date(form.get("inspector_date")),
        inspector_signature_data=_get("inspector_signature_data"),

        # Site responsible
        site_resp_name=_get("site_resp_name"),
        site_resp_title=_get("site_resp_title"),
        site_resp_date=_parse_date(form.get("site_resp_date")),
        site_resp_signature_data=_get("site_resp_signature_data"),

        # ✅ Photos comments (BSC)
        before_photo_comment=_get("before_photo_comment"),
        after_photo_comment=_get("after_photo_comment"),

        # Contractor rule (BSC)
        approval_status="UNDER_REVIEW",
        status="UNDER_REVIEW",
        access="PUBLIC",
        record_status="OPEN",
        is_closed=False,
        role="CONTRACTOR",

        # ✅ BSC open/close-aware days fields
        elapsed_days=0,
        opened_at=datetime.now(timezone.utc),

        # Ownership + audit
        created_by_id=me_id,
        action_by=get_username_for_audit(request, db=db),
        created_at=datetime.utcnow(),
    )

    db.add(rec)
    db.commit()
    db.refresh(rec)  # ✅ need rec.id for paths

    # ✅ Save uploaded photos (BSC filesystem helper)
    before_upload = form.get("before_photo")
    after_upload = form.get("after_photo")

    before_path = _save_upload_image(before_upload, "sc", rec.id, "before")
    after_path = _save_upload_image(after_upload, "sc", rec.id, "after")

    if before_path:
        rec.before_photo_path = before_path
    if after_path:
        rec.after_photo_path = after_path

    if before_path or after_path:
        db.add(rec)
        db.commit()

    return RedirectResponse(url=request.url_for("ctr_sc_index"), status_code=303)


@router.post("/scaffolding-safety/{rec_id}", name="ctr_sc_update")
async def ctr_sc_update(
    rec_id: int,
    request: Request,
    db: Session = Depends(get_db),
    user=Depends(get_current_contractor),
):
    rec = db.query(ScaffoldingSafetyChecklist).get(rec_id)
    if not rec:
        raise HTTPException(status_code=404, detail="Checklist not found")

    # Must be contractor record
    if (rec.role or "CONSULTANT").upper() != "CONTRACTOR":
        raise HTTPException(status_code=403, detail="Not allowed")

    me_id = getattr(user, "id", None)
    if _owner_id(rec) != me_id:
        raise HTTPException(status_code=403, detail="Not allowed")

    # Prevent editing when closed (BSC)
    if rec.is_closed or (rec.record_status or "").upper() == "CLOSED":
        raise HTTPException(status_code=403, detail="Record is closed")

    form = await request.form()

    def _get(name: str):
        v = form.get(name)
        if v is None:
            return None
        v = str(v).strip()
        return v if v else None

    # General
    rec.sector = _get("sector")
    rec.wds_cbu = _get("wds_cbu")
    rec.site = _get("site")
    rec.supervision = _get("supervision")
    rec.operator = _get("operator")
    rec.address = _get("address")
    rec.crew_total = _get("crew_total")
    rec.inspection_date = _parse_date(form.get("inspection_date"))

    # sc1..sc16
    for i in range(1, 17):
        setattr(rec, f"sc{i}", _pick_yna(form, f"sc{i}"))

    # Inspector
    rec.inspector_name = _get("inspector_name")
    rec.inspector_title = _get("inspector_title")
    rec.inspector_date = _parse_date(form.get("inspector_date"))
    rec.inspector_signature_data = _get("inspector_signature_data")

    # Site responsible
    rec.site_resp_name = _get("site_resp_name")
    rec.site_resp_title = _get("site_resp_title")
    rec.site_resp_date = _parse_date(form.get("site_resp_date"))
    rec.site_resp_signature_data = _get("site_resp_signature_data")

    # ✅ Photo comments
    rec.before_photo_comment = _get("before_photo_comment")
    rec.after_photo_comment = _get("after_photo_comment")

    # Contractor cannot change approval/access (BSC)
    rec.access = "PUBLIC"
    rec.approval_status = rec.approval_status or "UNDER_REVIEW"
    rec.status = rec.status or "UNDER_REVIEW"

    # ✅ uploads (overwrite only if new file provided)
    before_upload = form.get("before_photo")
    after_upload = form.get("after_photo")

    before_path = _save_upload_image(before_upload, "sc", rec.id, "before")
    after_path = _save_upload_image(after_upload, "sc", rec.id, "after")

    if before_path:
        rec.before_photo_path = before_path
    if after_path:
        rec.after_photo_path = after_path

    # Audit
    rec.action_by = get_username_for_audit(request, db=db)
    rec.updated_at = datetime.utcnow()

    db.add(rec)
    db.commit()

    return RedirectResponse(url=request.url_for("ctr_sc_index"), status_code=303)


@router.get("/scaffolding-safety/{rec_id}/photo/{which}", name="ctr_sc_photo")
def ctr_sc_photo(rec_id: int, which: str, request: Request, db: Session = Depends(get_db), user=Depends(get_current_contractor)):
    me_id = getattr(user, "id", None)

    rec = db.query(ScaffoldingSafetyChecklist).get(rec_id)
    if not rec:
        raise HTTPException(status_code=404, detail="Checklist not found")

    rec_role = (rec.role or "CONSULTANT").upper()
    rec_access = (rec.access or "PUBLIC").upper()

    if rec_role == "CONTRACTOR":
        if _owner_id(rec) != me_id:
            raise HTTPException(status_code=403, detail="Not allowed")
    else:
        if rec_access != "PUBLIC":
            raise HTTPException(status_code=403, detail="Not allowed")

    rel = rec.before_photo_path if which == "before" else rec.after_photo_path
    if not rel:
        raise HTTPException(status_code=404, detail="No image")

    abs_path = Path("app/static") / rel
    if not abs_path.exists():
        raise HTTPException(status_code=404, detail="Missing file")

    return FileResponse(abs_path)

@router.get("/scaffolding-safety/{rec_id}/export", name="ctr_sc_export")
def ctr_sc_export(rec_id: int, request: Request, user=Depends(get_current_contractor)):
    """
    Reuse consultant export endpoint (no duplicate export).
    """
    return RedirectResponse(url=request.url_for("con_sc_export", rec_id=rec_id), status_code=303)

# -------------------------------- Standby Generator --------------------------------


@router.get("/standby-generator", response_class=HTMLResponse, name="ctr_sg_index")
def ctr_sg_index(
    request: Request,
    db: Session = Depends(get_db),
    user=Depends(get_current_contractor),
):
    owner_id = getattr(user, "id", None)

    records = (
        db.query(StandbyGeneratorChecklist)
        .order_by(StandbyGeneratorChecklist.created_at.desc())
        .all()
    )

    today = date.today()
    contractor_rows = []
    consultant_rows = []

    for ev in records:
        intake = ev.inspection_date or ev.created_at
        intake_date_obj = intake.date() if hasattr(intake, "date") else intake
        intake_str = intake_date_obj.strftime("%Y-%m-%d") if intake_date_obj else None

        # ✅ BSC days passed logic
        elapsed = getattr(ev, "elapsed_days", None)
        elapsed = int(elapsed) if elapsed is not None else 0

        opened_at = getattr(ev, "opened_at", None)
        is_closed = bool(getattr(ev, "is_closed", False)) or ((ev.record_status or "").upper() == "CLOSED")

        open_days = 0
        if not is_closed:
            if opened_at and hasattr(opened_at, "date"):
                open_days = (today - opened_at.date()).days
            else:
                fallback_start = ev.inspection_date or (ev.created_at.date() if getattr(ev, "created_at", None) else None)
                if fallback_start:
                    open_days = (today - fallback_start).days

        if open_days < 0:
            open_days = 0

        days_passed = elapsed + open_days

        row = {
            "record": ev,
            "intake_date": intake_str,
            "days_passed": days_passed,
            "action_by_name": getattr(ev, "action_by", None),
            "record_status": (ev.record_status or "OPEN").upper(),
            "access": (ev.access or "PUBLIC").upper(),
            "status": ev.status or "Under Review",
            "role": (ev.role or "CONSULTANT").upper(),
        }

        role = row["role"]
        access = row["access"]
        owner_id = _owner_id(ev)

        if role == "CONTRACTOR":
            # Contractor sees ONLY his own contractor records
            if owner_id == owner_id:
                contractor_rows.append(row)
        else:
            # Contractor sees consultant PUBLIC records only
            if access == "PUBLIC":
                consultant_rows.append(row)

    return templates.TemplateResponse(
        "consultant/hse/standby_generator_list.html",
        {
            "request": request,
            "user": user,
            "role": "contractor",
            "contractor_rows": contractor_rows,
            "consultant_rows": consultant_rows,
        },
    )


@router.get("/standby-generator/new", response_class=HTMLResponse, name="ctr_sg_new")
def ctr_sg_new(request: Request, user=Depends(get_current_contractor)):
    return templates.TemplateResponse(
        "consultant/hse/standby_generator_form.html",
        {"request": request, "record": None, "user": user, "role": "contractor", "read_only": False},
    )


@router.get("/standby-generator/{rec_id}", response_class=HTMLResponse, name="ctr_sg_detail")
def ctr_sg_detail(
    rec_id: int,
    request: Request,
    db: Session = Depends(get_db),
    user=Depends(get_current_contractor),
):
    rec = db.query(StandbyGeneratorChecklist).get(rec_id)
    if not rec:
        raise HTTPException(status_code=404, detail="Checklist not found")

    me_id = getattr(user, "id", None)
    rec_role = (rec.role or "CONSULTANT").upper()
    rec_access = (rec.access or "PUBLIC").upper()
    rec_owner_id = _owner_id(rec)

    if rec_role == "CONTRACTOR":
        if rec_owner_id != me_id:
            raise HTTPException(status_code=403, detail="Not allowed")
        read_only = False
    else:
        if rec_access != "PUBLIC":
            raise HTTPException(status_code=403, detail="Not allowed")
        read_only = True

    return templates.TemplateResponse(
        "consultant/hse/standby_generator_form.html",
        {"request": request, "record": rec, "user": user, "role": "contractor", "read_only": read_only},
    )


@router.post("/standby-generator/new", name="ctr_sg_create")
async def ctr_sg_create(
    request: Request,
    db: Session = Depends(get_db),
    user=Depends(get_current_contractor),
):
    form = await request.form()
    username = get_username_for_audit(request, db=db)

    def _get(name: str):
        v = (form.get(name) or "").strip()
        return v or None

    rec = StandbyGeneratorChecklist(
        # General
        sector=_get("sector"),
        wds_cbu=_get("wds_cbu"),
        site=_get("site"),
        supervision=_get("supervision"),
        address=_get("address"),
        crew_total=_get("crew_total"),
        inspection_date=_parse_date(form.get("inspection_date")),

        # sg1..sg15
        **{f"sg{i}": _pick_yna(form, f"sg{i}") for i in range(1, 16)},

        # Inspector
        inspector_name=_get("inspector_name"),
        inspector_title=_get("inspector_title"),
        inspector_date=_parse_date(form.get("inspector_date")),
        inspector_signature_data=_get("inspector_signature_data"),

        # Site responsible
        site_resp_name=_get("site_resp_name"),
        site_resp_title=_get("site_resp_title"),
        site_resp_date=_parse_date(form.get("site_resp_date")),
        site_resp_signature_data=_get("site_resp_signature_data"),

        # ✅ Photo comments
        before_photo_comment=_get("before_photo_comment"),
        after_photo_comment=_get("after_photo_comment"),

        # contractor rule
        access="PUBLIC",
        record_status="OPEN",
        is_closed=False,
        role="CONTRACTOR",
        approval_status="UNDER_REVIEW",
        status="UNDER_REVIEW",

        # ownership + audit
        created_by_id=getattr(user, "id", None),
        action_by=username,
        created_at=datetime.utcnow(),

        # ✅ BSC days
        elapsed_days=0,
        opened_at=None,
    )

    db.add(rec)
    db.commit()
    db.refresh(rec)

    # ✅ uploads
    before_upload = form.get("before_photo")
    after_upload = form.get("after_photo")

    before_path = _save_upload_image(before_upload, "sg", rec.id, "before")
    after_path = _save_upload_image(after_upload, "sg", rec.id, "after")

    if before_path:
        rec.before_photo_path = before_path
    if after_path:
        rec.after_photo_path = after_path

    if before_path or after_path:
        db.add(rec)
        db.commit()

    return RedirectResponse(url=request.url_for("ctr_sg_index"), status_code=303)


@router.post("/standby-generator/{rec_id}", name="ctr_sg_update")
async def ctr_sg_update(
    rec_id: int,
    request: Request,
    db: Session = Depends(get_db),
    user=Depends(get_current_contractor),
):
    rec = db.query(StandbyGeneratorChecklist).get(rec_id)
    if not rec:
        raise HTTPException(status_code=404, detail="Checklist not found")

    if (rec.role or "CONSULTANT").upper() != "CONTRACTOR":
        raise HTTPException(status_code=403, detail="Not allowed")

    me_id = getattr(user, "id", None)
    if _owner_id(rec) != me_id:
        raise HTTPException(status_code=403, detail="Not allowed")

    if rec.is_closed or (rec.record_status or "").upper() == "CLOSED":
        raise HTTPException(status_code=403, detail="Record is closed")

    form = await request.form()

    def _get(name: str):
        v = (form.get(name) or "").strip()
        return v or None

    # General
    rec.sector = _get("sector")
    rec.wds_cbu = _get("wds_cbu")
    rec.site = _get("site")
    rec.supervision = _get("supervision")
    rec.address = _get("address")
    rec.crew_total = _get("crew_total")
    rec.inspection_date = _parse_date(form.get("inspection_date"))

    # sg1..sg15
    for i in range(1, 16):
        setattr(rec, f"sg{i}", _pick_yna(form, f"sg{i}"))

    # Inspector
    rec.inspector_name = _get("inspector_name")
    rec.inspector_title = _get("inspector_title")
    rec.inspector_date = _parse_date(form.get("inspector_date"))
    rec.inspector_signature_data = _get("inspector_signature_data")

    # Site responsible
    rec.site_resp_name = _get("site_resp_name")
    rec.site_resp_title = _get("site_resp_title")
    rec.site_resp_date = _parse_date(form.get("site_resp_date"))
    rec.site_resp_signature_data = _get("site_resp_signature_data")

    # ✅ photo comments
    rec.before_photo_comment = _get("before_photo_comment")
    rec.after_photo_comment = _get("after_photo_comment")

    # contractor cannot change approval/access
    rec.access = "PUBLIC"

    # ✅ uploads
    before_upload = form.get("before_photo")
    after_upload = form.get("after_photo")

    before_path = _save_upload_image(before_upload, "sg", rec.id, "before")
    after_path = _save_upload_image(after_upload, "sg", rec.id, "after")

    if before_path:
        rec.before_photo_path = before_path
    if after_path:
        rec.after_photo_path = after_path

    rec.action_by = get_username_for_audit(request, db=db)
    rec.updated_at = datetime.utcnow()

    db.add(rec)
    db.commit()

    return RedirectResponse(url=request.url_for("ctr_sg_index"), status_code=303)


@router.get("/standby-generator/{rec_id}/photo/{which}", name="ctr_sg_photo")
def ctr_sg_photo(
    rec_id: int,
    which: str,
    request: Request,
    db: Session = Depends(get_db),
    user=Depends(get_current_contractor),
):
    me_id = getattr(user, "id", None)

    rec = db.query(StandbyGeneratorChecklist).get(rec_id)
    if not rec:
        raise HTTPException(status_code=404, detail="Checklist not found")

    rec_role = (rec.role or "CONSULTANT").upper()
    rec_access = (rec.access or "PUBLIC").upper()
    owner_id = _owner_id(rec)

    if rec_role == "CONTRACTOR":
        if owner_id != me_id:
            raise HTTPException(status_code=403, detail="Not allowed")
    else:
        if rec_access != "PUBLIC":
            raise HTTPException(status_code=403, detail="Not allowed")

    rel = rec.before_photo_path if which == "before" else rec.after_photo_path
    if not rel:
        raise HTTPException(status_code=404, detail="No image")

    abs_path = Path("app/static") / rel
    if not abs_path.exists():
        raise HTTPException(status_code=404, detail="Missing file")

    return FileResponse(abs_path)


@router.get("/standby-generator/{rec_id}/export", name="ctr_sg_export")
def ctr_sg_export(rec_id: int, request: Request, user=Depends(get_current_contractor)):
    # reuse consultant export endpoint (BSC style)
    return RedirectResponse(url=request.url_for("con_sg_export", rec_id=rec_id), status_code=303)

# -------------------------------- Warehouse Safety --------------------------------

def _owner_id(rec) -> int | None:
    # supports older modules that used user_id + newer modules using created_by_id
    return getattr(rec, "user_id", None) or getattr(rec, "created_by_id", None)


def _wh_parse_date(value: Optional[str]):
    if not value:
        return None
    try:
        return datetime.strptime(value, "%Y-%m-%d").date()
    except ValueError:
        return None


def _wh_pick_yna(form, name: str) -> Optional[str]:
    v = (form.get(name) or "").strip().upper()
    return v if v in ("YES", "NO", "NA") else None


def _wh_as_dt(v):
    if not v:
        return None
    if isinstance(v, datetime):
        return v
    if isinstance(v, date):
        return datetime.combine(v, time.min)
    return None


def _wh_days_between(start, closed_at, now_utc: datetime):
    s = _wh_as_dt(start)
    if not s:
        return None
    e = _wh_as_dt(closed_at) if closed_at else now_utc
    return (e - s).days


def _wh_row_from_rec(r, now_utc: datetime):
    access_val = (getattr(r, "access", None) or "PUBLIC").upper()
    role_val = (getattr(r, "role", None) or "CONSULTANT").upper()

    start_dt = getattr(r, "inspection_date", None) or getattr(r, "created_at", None)

    # Freeze when closed
    is_closed = bool(getattr(r, "is_closed", False))
    closed_at = getattr(r, "closed_at", None) if is_closed else None
    days_passed = _wh_days_between(start_dt, closed_at, now_utc)

    intake_str = None
    if isinstance(start_dt, datetime):
        intake_str = start_dt.strftime("%Y-%m-%d")
    elif isinstance(start_dt, date):
        intake_str = start_dt.isoformat()

    return {
        "record": r,
        "intake_date": intake_str,
        "days_passed": days_passed,
        "action_by_name": getattr(r, "action_by", None),
        "record_status": (getattr(r, "record_status", None) or ("CLOSED" if is_closed else "OPEN")).upper(),
        "access": access_val,
        "status": (getattr(r, "approval_status", None) or getattr(r, "status", None) or "UNDER_REVIEW").upper(),
        "role": role_val,
    }


# -------------------------
# Index (Contractor)
# -------------------------
@router.get("/warehouse-safety", response_class=HTMLResponse, name="ctr_wh_index")
def ctr_wh_index(
    request: Request,
    db: Session = Depends(get_db),
    user=Depends(get_current_contractor),
):
    """
    Contractor list:
    - contractor_rows: CONTRACTOR records owned by this contractor (editable)
    - consultant_rows: CONSULTANT + PUBLIC only (view-only)
    """
    now = datetime.utcnow()
    me_id = getattr(user, "id", None)

    records = (
        db.query(WarehouseSafetyChecklist)
        .order_by(WarehouseSafetyChecklist.created_at.desc())
        .all()
    )

    contractor_rows = []
    consultant_rows = []

    for r in records:
        role_val = (getattr(r, "role", None) or "CONSULTANT").upper()
        access_val = (getattr(r, "access", None) or "PUBLIC").upper()

        if role_val == "CONTRACTOR":
            # ✅ IMPORTANT FIX: use _owner_id (supports created_by_id OR user_id)
            if _owner_id(r) == me_id:
                contractor_rows.append(_wh_row_from_rec(r, now))
        else:
            # Contractor sees consultant PUBLIC only
            if access_val == "PUBLIC":
                consultant_rows.append(_wh_row_from_rec(r, now))

    return templates.TemplateResponse(
        "consultant/hse/warehouse_safety_list.html",
        {
            "request": request,
            "user": user,
            "role": "contractor",
            "contractor_rows": contractor_rows,
            "consultant_rows": consultant_rows,
        },
    )


# -------------------------
# New (Contractor)
# -------------------------
@router.get("/warehouse-safety/new", response_class=HTMLResponse, name="ctr_wh_new")
def ctr_wh_new(
    request: Request,
    user=Depends(get_current_contractor),
):
    return templates.TemplateResponse(
        "consultant/hse/warehouse_safety_form.html",
        {
            "request": request,
            "record": None,
            "user": user,
            "role": "contractor",
            "read_only": False,
        },
    )


# -------------------------
# Detail (Contractor)
# -------------------------
@router.get("/warehouse-safety/{rec_id}", response_class=HTMLResponse, name="ctr_wh_detail")
def ctr_wh_detail(
    rec_id: int,
    request: Request,
    db: Session = Depends(get_db),
    user=Depends(get_current_contractor),
):
    rec = db.query(WarehouseSafetyChecklist).get(rec_id)
    if not rec:
        raise HTTPException(status_code=404, detail="Checklist not found")

    me_id = getattr(user, "id", None)
    rec_role = (getattr(rec, "role", None) or "CONSULTANT").upper()
    rec_access = (getattr(rec, "access", None) or "PUBLIC").upper()

    # ✅ IMPORTANT FIX
    owner_id = _owner_id(rec)

    # Contractor can edit ONLY his own contractor record
    if rec_role == "CONTRACTOR":
        if owner_id != me_id:
            raise HTTPException(status_code=403, detail="Not allowed")
        read_only = False
    else:
        # Contractor can only VIEW consultant PUBLIC
        if rec_access != "PUBLIC":
            raise HTTPException(status_code=403, detail="Not allowed")
        read_only = True

    return templates.TemplateResponse(
        "consultant/hse/warehouse_safety_form.html",
        {
            "request": request,
            "record": rec,
            "user": user,
            "role": "contractor",
            "read_only": read_only,
        },
    )


# -------------------------
# Create (Contractor)
# -------------------------
@router.post("/warehouse-safety/new", name="ctr_wh_create")
async def ctr_wh_create(
    request: Request,
    db: Session = Depends(get_db),
    user=Depends(get_current_contractor),
):
    form = await request.form()
    me_id = getattr(user, "id", None)

    def _get(name: str) -> Optional[str]:
        v = (form.get(name) or "").strip()
        return v or None

    rec = WarehouseSafetyChecklist(
        # General
        sector=_get("sector"),
        wds_cbu=_get("wds_cbu"),
        site=_get("site"),
        supervision=_get("supervision"),
        operator=_get("operator"),
        address=_get("address"),
        crew_total=_get("crew_total"),
        inspection_date=_wh_parse_date(form.get("inspection_date")),

        # Y/N/NA blocks
        **{f"wh{i}": _wh_pick_yna(form, f"wh{i}") for i in range(1, 27)},

        # Inspector
        inspector_name=_get("inspector_name"),
        inspector_title=_get("inspector_title"),
        inspector_date=_wh_parse_date(form.get("inspector_date")),
        inspector_signature_data=_get("inspector_signature_data"),

        # Site responsible
        site_resp_name=_get("site_resp_name"),
        site_resp_title=_get("site_resp_title"),
        site_resp_date=_wh_parse_date(form.get("site_resp_date")),
        site_resp_signature_data=_get("site_resp_signature_data"),

        # Contractor rule: always under review
        approval_status="UNDER_REVIEW",
        status="UNDER_REVIEW",
        approval_comments=None,
        approval_name=None,
        approval_date=None,
        approval_signature_data=None,

        # Meta
        access="PUBLIC",
        record_status="OPEN",
        is_closed=False,
        role="CONTRACTOR",

        # Ownership + audit
        created_by_id=me_id,  # keep as-is for new records
        action_by=get_username_for_audit(request, db=db),
        created_at=datetime.utcnow(),
    )

    db.add(rec)
    db.commit()

    return RedirectResponse(url=request.url_for("ctr_wh_index"), status_code=303)


# -------------------------
# Update (Contractor)
# -------------------------
@router.post("/warehouse-safety/{rec_id}", name="ctr_wh_update")
async def ctr_wh_update(
    rec_id: int,
    request: Request,
    db: Session = Depends(get_db),
    user=Depends(get_current_contractor),
):
    rec = db.query(WarehouseSafetyChecklist).get(rec_id)
    if not rec:
        raise HTTPException(status_code=404, detail="Checklist not found")

    # Only contractor records are editable here
    if (getattr(rec, "role", None) or "CONSULTANT").upper() != "CONTRACTOR":
        raise HTTPException(status_code=403, detail="Not allowed")

    me_id = getattr(user, "id", None)

    # ✅ IMPORTANT FIX (supports user_id OR created_by_id)
    if _owner_id(rec) != me_id:
        raise HTTPException(status_code=403, detail="Not allowed")

    # If closed, block updates
    if getattr(rec, "is_closed", False) or (getattr(rec, "record_status", "") or "").upper() == "CLOSED":
        raise HTTPException(status_code=403, detail="Record is closed")

    form = await request.form()

    def _get(name: str) -> Optional[str]:
        v = (form.get(name) or "").strip()
        return v or None

    # General
    rec.sector = _get("sector")
    rec.wds_cbu = _get("wds_cbu")
    rec.site = _get("site")
    rec.supervision = _get("supervision")
    rec.operator = _get("operator")
    rec.address = _get("address")
    rec.crew_total = _get("crew_total")
    rec.inspection_date = _wh_parse_date(form.get("inspection_date"))

    # Y/N/NA
    for i in range(1, 27):
        setattr(rec, f"wh{i}", _wh_pick_yna(form, f"wh{i}"))

    # Inspector
    rec.inspector_name = _get("inspector_name")
    rec.inspector_title = _get("inspector_title")
    rec.inspector_date = _wh_parse_date(form.get("inspector_date"))
    rec.inspector_signature_data = _get("inspector_signature_data")

    # Site responsible
    rec.site_resp_name = _get("site_resp_name")
    rec.site_resp_title = _get("site_resp_title")
    rec.site_resp_date = _wh_parse_date(form.get("site_resp_date"))
    rec.site_resp_signature_data = _get("site_resp_signature_data")

    # Contractor cannot change approval/access
    rec.access = "PUBLIC"
    rec.approval_status = "UNDER_REVIEW"
    rec.status = "UNDER_REVIEW"

    rec.action_by = get_username_for_audit(request, db=db)
    rec.updated_at = datetime.utcnow()

    db.add(rec)
    db.commit()

    return RedirectResponse(url=request.url_for("ctr_wh_index"), status_code=303)


# -------------------------
# Export (Contractor) - redirect to consultant export
# -------------------------
@router.get("/warehouse-safety/{rec_id}/export", name="ctr_wh_export")
def ctr_wh_export(
    rec_id: int,
    request: Request,
    db: Session = Depends(get_db),
    user=Depends(get_current_contractor),
):
    rec = db.query(WarehouseSafetyChecklist).get(rec_id)
    if not rec:
        raise HTTPException(status_code=404, detail="Checklist not found")

    me_id = getattr(user, "id", None)
    rec_role = (getattr(rec, "role", None) or "CONSULTANT").upper()
    rec_access = (getattr(rec, "access", None) or "PUBLIC").upper()

    # Contractor can export his own contractor records, or consultant PUBLIC
    if rec_role == "CONTRACTOR":
        # ✅ IMPORTANT FIX
        if _owner_id(rec) != me_id:
            raise HTTPException(status_code=403, detail="Not allowed")
    else:
        if rec_access != "PUBLIC":
            raise HTTPException(status_code=403, detail="Not allowed")

    # Use consultant export endpoint (single exporter)
    return RedirectResponse(url=request.url_for("con_wh_export", rec_id=rec_id), status_code=303)

# -------------------------------- Welding & Cutting --------------------------------

@router.get("/welding-cutting", response_class=HTMLResponse, name="ctr_weld_index")
def ctr_weld_index(request: Request, db: Session = Depends(get_db), user=Depends(get_current_contractor)):
    me_id = getattr(user, "id", None)

    records = (
        db.query(WeldingCuttingChecklist)
        .order_by(WeldingCuttingChecklist.created_at.desc())
        .all()
    )

    today = date.today()
    contractor_rows = []
    consultant_rows = []

    for ev in records:
        intake = ev.inspection_date or ev.created_at
        intake_date_obj = intake.date() if hasattr(intake, "date") else intake
        intake_str = intake_date_obj.strftime("%Y-%m-%d") if intake_date_obj else None

        elapsed = getattr(ev, "elapsed_days", None)
        elapsed = int(elapsed) if elapsed is not None else 0

        opened_at = getattr(ev, "opened_at", None)
        is_closed = bool(getattr(ev, "is_closed", False)) or ((ev.record_status or "").upper() == "CLOSED")

        open_days = 0
        if not is_closed:
            if opened_at and hasattr(opened_at, "date"):
                open_days = (today - opened_at.date()).days
            else:
                fallback_start = ev.inspection_date or (ev.created_at.date() if getattr(ev, "created_at", None) else None)
                if fallback_start:
                    open_days = (today - fallback_start).days

        if open_days < 0:
            open_days = 0

        days_passed = elapsed + open_days

        row = {
            "record": ev,
            "intake_date": intake_str,
            "days_passed": days_passed,
            "action_by_name": getattr(ev, "action_by", None),
            "record_status": (ev.record_status or "OPEN").upper(),
            "access": (ev.access or "PUBLIC").upper(),
            "status": (ev.approval_status or ev.status or "UNDER_REVIEW").upper(),
            "role": (ev.role or "CONSULTANT").upper(),
        }

        role = row["role"]
        access = row["access"]
        owner_id = _owner_id(ev)

        if role == "CONTRACTOR":
            # Contractor sees ONLY his own contractor records
            if owner_id == me_id:
                contractor_rows.append(row)
        else:
            # Contractor sees consultant PUBLIC records only
            if access == "PUBLIC":
                consultant_rows.append(row)

    return templates.TemplateResponse(
        "consultant/hse/welding_cutting_list.html",
        {
            "request": request,
            "user": user,
            "role": "contractor",
            "contractor_rows": contractor_rows,
            "consultant_rows": consultant_rows,
        },
    )


@router.get("/welding-cutting/new", response_class=HTMLResponse, name="ctr_weld_new")
def ctr_weld_new(request: Request, user=Depends(get_current_contractor)):
    return templates.TemplateResponse(
        "consultant/hse/welding_cutting_form.html",
        {"request": request, "record": None, "user": user, "role": "contractor", "read_only": False},
    )


@router.get("/welding-cutting/{rec_id}", response_class=HTMLResponse, name="ctr_weld_detail")
def ctr_weld_detail(rec_id: int, request: Request, db: Session = Depends(get_db), user=Depends(get_current_contractor)):
    rec = db.query(WeldingCuttingChecklist).get(rec_id)
    if not rec:
        raise HTTPException(status_code=404, detail="Checklist not found")

    me_id = getattr(user, "id", None)
    rec_role = (rec.role or "CONSULTANT").upper()
    rec_access = (rec.access or "PUBLIC").upper()
    owner_id = _owner_id(rec)

    if rec_role == "CONTRACTOR":
        if owner_id != me_id:
            raise HTTPException(status_code=403, detail="Not allowed")
        read_only = False
    else:
        if rec_access != "PUBLIC":
            raise HTTPException(status_code=403, detail="Not allowed")
        read_only = True

    return templates.TemplateResponse(
        "consultant/hse/welding_cutting_form.html",
        {"request": request, "record": rec, "user": user, "role": "contractor", "read_only": read_only},
    )


@router.post("/welding-cutting/new", name="ctr_weld_create")
async def ctr_weld_create(request: Request, db: Session = Depends(get_db), user=Depends(get_current_contractor)):
    form = await request.form()

    def _get(name: str):
        v = (form.get(name) or "").strip()
        return v or None

    me_id = getattr(user, "id", None)

    rec = WeldingCuttingChecklist(
        sector=_get("sector"),
        wds_cbu=_get("wds_cbu"),
        site=_get("site"),
        supervision=_get("supervision"),
        operator=_get("operator"),
        address=_get("address"),
        crew_total=_get("crew_total"),
        inspection_date=_parse_date(form.get("inspection_date")),

        **{f"pw{i}": _pick_yna(form, f"pw{i}") for i in range(1, 19)},
        **{f"dw{i}": _pick_yna(form, f"dw{i}") for i in range(1, 4)},
        **{f"end{i}": _pick_yna(form, f"end{i}") for i in range(1, 4)},

        inspector_name=_get("inspector_name"),
        inspector_title=_get("inspector_title"),
        inspector_date=_parse_date(form.get("inspector_date")),
        inspector_signature_data=_get("inspector_signature_data"),

        site_resp_name=_get("site_resp_name"),
        site_resp_title=_get("site_resp_title"),
        site_resp_date=_parse_date(form.get("site_resp_date")),
        site_resp_signature_data=_get("site_resp_signature_data"),

        # ✅ photo comments
        before_photo_comment=_get("before_photo_comment"),
        after_photo_comment=_get("after_photo_comment"),

        approval_status="UNDER_REVIEW",
        status="UNDER_REVIEW",
        access="PUBLIC",
        record_status="OPEN",
        is_closed=False,
        role="CONTRACTOR",

        created_by_id=me_id,
        action_by=get_username_for_audit(request, db=db),
        created_at=datetime.utcnow(),
    )

    db.add(rec)
    db.commit()
    db.refresh(rec)

    # ✅ uploads
    before_upload = form.get("before_photo")
    after_upload = form.get("after_photo")

    before_path = _save_upload_image(before_upload, "weld", rec.id, "before")
    after_path = _save_upload_image(after_upload, "weld", rec.id, "after")

    if before_path:
        rec.before_photo_path = before_path
    if after_path:
        rec.after_photo_path = after_path

    if before_path or after_path:
        db.add(rec)
        db.commit()

    return RedirectResponse(url=request.url_for("ctr_weld_index"), status_code=303)


@router.post("/welding-cutting/{rec_id}", name="ctr_weld_update")
async def ctr_weld_update(rec_id: int, request: Request, db: Session = Depends(get_db), user=Depends(get_current_contractor)):
    rec = db.query(WeldingCuttingChecklist).get(rec_id)
    if not rec:
        raise HTTPException(status_code=404, detail="Checklist not found")

    if (rec.role or "CONSULTANT").upper() != "CONTRACTOR":
        raise HTTPException(status_code=403, detail="Not allowed")

    me_id = getattr(user, "id", None)
    if _owner_id(rec) != me_id:
        raise HTTPException(status_code=403, detail="Not allowed")

    if rec.is_closed or (rec.record_status or "").upper() == "CLOSED":
        raise HTTPException(status_code=403, detail="Record is closed")

    form = await request.form()

    def _get(name: str):
        v = (form.get(name) or "").strip()
        return v or None

    rec.sector = _get("sector")
    rec.wds_cbu = _get("wds_cbu")
    rec.site = _get("site")
    rec.supervision = _get("supervision")
    rec.operator = _get("operator")
    rec.address = _get("address")
    rec.crew_total = _get("crew_total")
    rec.inspection_date = _parse_date(form.get("inspection_date"))

    for i in range(1, 19):
        setattr(rec, f"pw{i}", _pick_yna(form, f"pw{i}"))
    for i in range(1, 4):
        setattr(rec, f"dw{i}", _pick_yna(form, f"dw{i}"))
    for i in range(1, 4):
        setattr(rec, f"end{i}", _pick_yna(form, f"end{i}"))

    rec.inspector_name = _get("inspector_name")
    rec.inspector_title = _get("inspector_title")
    rec.inspector_date = _parse_date(form.get("inspector_date"))
    rec.inspector_signature_data = _get("inspector_signature_data")

    rec.site_resp_name = _get("site_resp_name")
    rec.site_resp_title = _get("site_resp_title")
    rec.site_resp_date = _parse_date(form.get("site_resp_date"))
    rec.site_resp_signature_data = _get("site_resp_signature_data")

    # ✅ photo comments
    rec.before_photo_comment = _get("before_photo_comment")
    rec.after_photo_comment = _get("after_photo_comment")

    # contractor cannot change approval/access
    rec.access = "PUBLIC"
    rec.approval_status = rec.approval_status or "UNDER_REVIEW"
    rec.status = rec.approval_status

    # ✅ uploads (overwrite only if new file provided)
    before_upload = form.get("before_photo")
    after_upload = form.get("after_photo")

    before_path = _save_upload_image(before_upload, "weld", rec.id, "before")
    after_path = _save_upload_image(after_upload, "weld", rec.id, "after")

    if before_path:
        rec.before_photo_path = before_path
    if after_path:
        rec.after_photo_path = after_path

    rec.action_by = get_username_for_audit(request, db=db)
    rec.updated_at = datetime.utcnow()

    db.add(rec)
    db.commit()
    return RedirectResponse(url=request.url_for("ctr_weld_index"), status_code=303)


@router.get("/welding-cutting/{rec_id}/photo/{which}", name="ctr_weld_photo")
def ctr_weld_photo(rec_id: int, which: str, request: Request, db: Session = Depends(get_db), user=Depends(get_current_contractor)):
    me_id = getattr(user, "id", None)

    rec = db.query(WeldingCuttingChecklist).get(rec_id)
    if not rec:
        raise HTTPException(status_code=404, detail="Checklist not found")

    rec_role = (rec.role or "CONSULTANT").upper()
    rec_access = (rec.access or "PUBLIC").upper()
    owner_id = _owner_id(rec)

    if rec_role == "CONTRACTOR":
        if owner_id != me_id:
            raise HTTPException(status_code=403, detail="Not allowed")
    else:
        if rec_access != "PUBLIC":
            raise HTTPException(status_code=403, detail="Not allowed")

    rel = rec.before_photo_path if which == "before" else rec.after_photo_path
    if not rel:
        raise HTTPException(status_code=404, detail="No image")

    abs_path = Path("app/static") / rel
    if not abs_path.exists():
        raise HTTPException(status_code=404, detail="Missing file")

    return FileResponse(abs_path)


@router.get("/welding-cutting/{rec_id}/export", name="ctr_weld_export")
def ctr_weld_export(rec_id: int, request: Request, user=Depends(get_current_contractor)):
    return RedirectResponse(url=request.url_for("con_weld_export", rec_id=rec_id), status_code=303)