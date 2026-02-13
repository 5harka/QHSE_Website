# app/routers/consultant_hse.py

import os
import uuid
from pathlib import Path
from io import BytesIO
from PIL import Image

from fastapi import APIRouter, Request, Depends, HTTPException
from fastapi.responses import HTMLResponse, RedirectResponse, FileResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session
from datetime import datetime, timezone, date

from app.db.session import get_db
from app.models.consultant_accident_report import ConsultantAccidentReport
from app.models.consultant_hse_observation import ConsultantHSEObservation
from app.models.forklift_checklist import ForkliftChecklist
from app.models.housekeeping_checklist import HousekeepingChecklist

# Monthly HSE models and all other models used
from app.models.hse_monthly_report import (
    ConsultantHSEMonthlyHeader,
    ConsultantHSEMonthlyIndicator,
)
from app.models.consultant_hsse_evaluation import ConsultantHSSEEvaluation
from app.models.compressed_gas_checklist import CompressedGasChecklist
from app.models.construction_project_checklist import ConstructionProjectChecklist
from app.models.elevator_safety_checklist import ElevatorSafetyChecklist
from app.models.building_safety_checklist import BuildingSafetyChecklist
from app.models.chemical_material_safety_checklist import ChemicalMaterialSafetyChecklist
from app.models.chlorine_building_checklist import ChlorineBuildingChecklist
from app.models.electricity_rooms_checklist import ElectricityRoomsChecklist
from app.models.emergency_exits_checklist import EmergencyExitsChecklist
from app.models.excavation_trenches_checklist import ExcavationTrenchesChecklist
from app.models.fire_alarm_equipment_checklist import FireAlarmEquipmentChecklist
from app.models.fixed_crane_checklist import FixedCraneChecklist
from app.models.laboratory_checklist import LaboratoryChecklist
from app.models.ladders_checklist import LaddersChecklist
from app.models.machinery_equipment_checklist import MachineryEquipmentChecklist
from app.models.mobile_cranes_checklist import MobileCranesChecklist
from app.models.scaffolding_safety_checklist import ScaffoldingSafetyChecklist
from app.models.standby_generator_checklist import StandbyGeneratorChecklist
from app.models.vehicle_safety_checklist import VehicleSafetyChecklist
from app.models.warehouse_safety_checklist import WarehouseSafetyChecklist
from app.models.welding_cutting_checklist import WeldingCuttingChecklist
from app.services.auth import get_username_for_audit, get_user_safe_from_session, get_current_consultant
from app.services.export_accident_report import export_accident_report_docx
from app.services.export_forklift_checklist import export_forklift_checklist_to_word
from app.services.export_housekeeping_checklist import export_housekeeping_checklist_to_word
from app.services.export_hse_observation import export_hse_observation_to_word
from app.services.export_laboratory_checklist import export_laboratory_checklist_to_word
from app.services.export_ladders_checklist import export_ladders_checklist_to_word
from app.services.export_machinery_equipment_checklist import export_machinery_equipment_to_word
from app.services.export_mobile_cranes_checklist import export_mobile_cranes_to_word

# services
from app.services.export_monthly_hse_report import export_monthly_hse_report_to_excel
from app.services.export_hsse_mailmerge import export_hsse_evaluation_to_word
from app.services.export_building_safety_checklist import export_building_safety_checklist_to_word
from app.services.export_chemical_material_safety_checklist import export_chemical_material_safety_checklist_to_word
from app.services.export_chlorine_building_checklist import export_chlorine_building_checklist_to_word
from app.services.export_compressed_gas_checklist import export_compressed_gas_checklist_to_word
from app.services.export_construction_project_checklist import export_construction_project_checklist_to_word
from app.services.export_electricity_rooms_checklist import export_electricity_rooms_checklist_to_word
from app.services.export_elevator_mailmerge import export_elevator_safety_checklist_to_word
from app.services.export_emergency_mailmerge import export_emergency_exits_checklist_to_word
from app.services.export_excavation_mailmerge import export_excavation_trenches_checklist_to_word
from app.services.export_fire_alarm_equipment_checklist import export_fire_alarm_equipment_checklist_to_word
from app.services.export_fixed_crane_checklist import export_fixed_crane_checklist_to_word
from app.services.export_scaffolding_safety_checklist import export_scaffolding_safety_to_word
from app.services.export_standby_generator import export_standby_generator_to_word
from app.services.export_vehicle_safety_checklist import export_vehicle_safety_to_word
from app.services.export_warehouse_safety import export_warehouse_safety_to_word
from app.services.export_welding_cutting import export_welding_cutting_to_word
from app.services.hse_common import list_for_consultant, create_hse_record

templates = Jinja2Templates(directory="app/templates")

router = APIRouter(prefix="/consultant/hse", tags=["consultant-hse"])


# ---- small form helpers

def _ensure_aware(dt: datetime | None) -> datetime | None:
    if not dt:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt

def _days_between(start_dt: date | datetime | None, closed_at: datetime | None) -> int | None:
    if not start_dt:
        return None
    # normalize to date
    if isinstance(start_dt, datetime):
        start_d = start_dt.date()
    else:
        start_d = start_dt
    end_d = (closed_at.date() if closed_at else datetime.utcnow().date())
    return (end_d - start_d).days

def _owner_id(rec) -> int | None:
    # supports older modules that used created_by_id + newer modules using user_id
    return getattr(rec, "user_id", None) or getattr(rec, "created_by_id", None)

def _get(form, name: str):
    v = form.get(name)
    if v is None:
        return None
    v = str(v).strip()
    return v if v else None

def _get_choice(form, name: str):
    v = form.get(name)
    return v if v in ("YES", "NO", "NA") else None

def _get_int(form, name: str):
    v = form.get(name)
    if not v: return None
    try: return int(v)
    except ValueError: return None

def _get_date(form, name: str):
    v = form.get(name)
    if not v: return None
    try: return date.fromisoformat(v)
    except ValueError: return None

def _get_time(form, name: str):
    v = (form.get(name) or "").strip()
    if not v:
        return None
    # Accept HH:MM or HH:MM:SS
    try:
        h, m, *rest = v.split(":")
        s = int(rest[0]) if rest else 0
        return datetime(2000, 1, 1, int(h), int(m), int(s)).time()
    except Exception:
        return None

def _get_user_safe(request: Request):
    # no AuthenticationMiddleware → use scope
    return request.scope.get("user")

def _get_bool(form, name: str):
    v = _get(form, name)
    if v is None:
        return None
    return True if v == "1" else False if v == "0" else None
def get_bool(form, name: str, default: bool | None = None) -> bool | None:
    """
    Parse a checkbox/radio into bool. Returns default if field is absent.
    Truthy: "1", "true", "on", "yes", "y", "checked"
    Falsy:  "0", "false", "off", "no", "n"
    """
    raw = form.get(name)
    if raw is None:
        return default
    v = str(raw).strip().lower()
    if v in {"1", "true", "on", "yes", "y", "checked"}:
        return True
    if v in {"0", "false", "off", "no", "n"}:
        return False
    return default

STATIC_DIR = Path("app/static")

def _owner_id(rec) -> int | None:
    return getattr(rec, "user_id", None) or getattr(rec, "created_by_id", None)

def _static_safe_path(rel: str) -> Path:
    p = (STATIC_DIR / rel).resolve()
    if not str(p).startswith(str(STATIC_DIR.resolve())):
        raise HTTPException(status_code=400, detail="Invalid path")
    return p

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


# constants for monthly HSE
MONTHLY_HSE_INDICATORS_A = [
    ("A1", "No. of Contractor Employees", "عدد الموظفين لدى المقاول"),
    ("A2", "Number of Sub-Contractors Employees", "عدد موظفي مقاولي الباطن"),
    ("A3", "Man Hours Worked within day (8 or 12 hrs)", "عدد ساعات العمل في اليوم"),
    ("A4", "Working days within a month", "عدد إيام العمل الفعلية في الشهر"),
    ("A5", "Total man hours worked of month (TMHW)", "إجمالي عدد ساعات العمل الشهرية"),
    ("A6", "Fatality Case (FTL)", "عدد حالات الوفاة"),
    ("A7", "Lost time Injury (LTI) - CASES", "عدد حالات الوقت الضائع نتيجة الإصابة"),
    ("A8", "Occupational Illness (OI)", "عدد حالات الأمراض المهنية"),
    ("A9", "Restricted Work Cases (RWC)", "عدد حالات الإصابات المسببة لنقل المصاب"),
    ("A10", "Permanent Disabilities Cases (PDS)", "حالات العجز الدائم"),
    ("A11", "Medical Treatment Cases (MTC)", "عدد حالات المعالجة الطبية"),
    ("A12", "First Aid Cases (FAC)", "عدد حالات الإسعافات الأولية"),
    ("A13", "Near Miss Report (NMR)", "عدد البلاغات عن الحوادث الوشيكة"),
    ("A14", "Property Damage Cases (PDC)", "عدد حالات حوادث تلف الممتلكات"),
    ("A15", "Environmental Incidents Cases (EIC)", "عدد حالات الحوادث البيئية"),
    ("A16", "Total Recordable Injury (TRI)=(FTL+LTI+RWC+MTC+PDS)", "مجموع حالات الإصابات المسجلة"),
]

MONTHLY_HSE_INDICATORS_B = [
    ("B1", "Number of safety Inspections", "عدد الجولات التفتيشية على مواقع العمل"),
    ("B2", "Number of safety NCRs", "عدد تقارير عدم المطابقة لإجراءات السلامة"),
    ("B3", "No. of HSE Penalties", "عدد غرامات الأمن والسلامة"),
    ("B4", "Number of managerial visits", "عدد الزيارات الميدانية للإدارة"),
    ("B5", "Number of Toolbox meetings", "عدد اجتماعات التوعية قبل بدء العمل"),
    ("B6", "Number of safety alerts", "عدد نشرات التوعية الصادرة"),
]

MONTH_COLUMNS = [
    "jan", "feb", "mar",
    "apr", "may", "jun",
    "jul", "aug", "sep",
    "oct", "nov", "dec",
    "total_avg",
]


# ---------------------------------------------------------------------------
# HSE HOME
# ---------------------------------------------------------------------------
@router.get("/", response_class=HTMLResponse, name="con_hse_home")
def con_hse_home(request: Request):
    return templates.TemplateResponse(
        "consultant/hse/index.html",
        {"request": request, "user": _get_user_safe(request)},
    )


# ---------------------------------------------------------------------------
# HSSE PERIODIC EVALUATION
# ---------------------------------------------------------------------------





@router.get("/hsse-evaluation", response_class=HTMLResponse, name="con_hsse_eval_index")
def con_hsse_eval_index(request: Request, db: Session = Depends(get_db)):
    raw_evals = (
        db.query(ConsultantHSSEEvaluation)
        .order_by(ConsultantHSSEEvaluation.created_at.desc())
        .all()
    )

    now = datetime.utcnow()
    rows = []
    for ev in raw_evals:
        intake_date = ev.created_at
        days_passed = None
        if intake_date:
            # both naive → safe
            days_passed = (now - intake_date).days

        # only work once you add these columns
        days_consultant = None
        if hasattr(ev, "consultant_received_at") and ev.consultant_received_at:
            days_consultant = (now - ev.consultant_received_at).days

        days_contractor = None
        if hasattr(ev, "contractor_received_at") and ev.contractor_received_at:
            days_contractor = (now - ev.contractor_received_at).days

        # action by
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
        "consultant/hse/hsse_evaluation_list.html",
        {
            "request": request,
            "evaluations": rows,
            "user": _get_user_safe(request),
        },
    )



@router.get("/hsse-evaluation/new", response_class=HTMLResponse, name="con_hsse_eval_new")
def con_hsse_eval_new(request: Request):
    return templates.TemplateResponse(
        "consultant/hse/hsse_periodic_evaluation_performance.html",
        {"request": request, "evaluation": None, "user": _get_user_safe(request)},
    )


@router.get("/hsse-evaluation/{eval_id}", response_class=HTMLResponse, name="con_hsse_eval_detail")
def con_hsse_eval_detail(eval_id: int, request: Request, db: Session = Depends(get_db)):
    evaluation = db.query(ConsultantHSSEEvaluation).get(eval_id)
    if not evaluation:
        raise HTTPException(status_code=404, detail="Evaluation not found")
    return templates.TemplateResponse(
        "consultant/hse/hsse_periodic_evaluation_performance.html",
        {"request": request, "evaluation": evaluation, "user": _get_user_safe(request)},
    )


@router.post("/hsse-evaluation/new", name="con_hsse_eval_create")
async def con_hsse_eval_create(request: Request, db: Session = Depends(get_db)):
  form = await request.form()

  def get_int(name: str):
      val = form.get(name)
      if not val:
          return None
      try:
          return int(val)
      except ValueError:
          return None

  status = form.get("status") or "UNDER_REVIEW"

  evaluation = ConsultantHSSEEvaluation(
      contract_no=form.get("contract_no") or None,
      contractor_name=form.get("contractor_name") or None,
      project_name=form.get("project_name") or None,
      site_name=form.get("site_name") or None,
      cluster=form.get("cluster") or None,
      evaluation_period=form.get("evaluation_period") or None,
      total_employees=get_int("total_employees"),

      q1_score=get_int("q1_score"),
      q2_score=get_int("q2_score"),
      q3_score=get_int("q3_score"),
      q4_score=get_int("q4_score"),
      q5_score=get_int("q5_score"),
      q6_score=get_int("q6_score"),
      q7_score=get_int("q7_score"),
      q8_score=get_int("q8_score"),
      q9_score=get_int("q9_score"),
      q10_score=get_int("q10_score"),

      satisfactory=True if form.get("satisfactory") == "1"
      else False if form.get("satisfactory") == "0"
      else None,

      remarks=form.get("remarks") or None,
      evaluator_name=form.get("evaluator_name") or None,
      evaluator_position=form.get("evaluator_position") or None,

      status=status,
      created_at=datetime.utcnow(),
  )

  db.add(evaluation)
  db.commit()
  db.refresh(evaluation)

  return RedirectResponse(
      request.url_for("con_hsse_eval_index"), status_code=303
  )


@router.post("/hsse-evaluation/{eval_id}", name="con_hsse_eval_update")
async def con_hsse_eval_update(eval_id: int, request: Request, db: Session = Depends(get_db)):
  evaluation = db.query(ConsultantHSSEEvaluation).get(eval_id)
  if not evaluation:
      raise HTTPException(status_code=404, detail="Evaluation not found")

  form = await request.form()

  def get_int(name: str):
      val = form.get(name)
      if not val:
          return None
      try:
          return int(val)
      except ValueError:
          return None

  evaluation.contract_no = form.get("contract_no") or None
  evaluation.contractor_name = form.get("contractor_name") or None
  evaluation.project_name = form.get("project_name") or None
  evaluation.site_name = form.get("site_name") or None
  evaluation.cluster = form.get("cluster") or None
  evaluation.evaluation_period = form.get("evaluation_period") or None
  evaluation.total_employees = get_int("total_employees")

  evaluation.q1_score = get_int("q1_score")
  evaluation.q2_score = get_int("q2_score")
  evaluation.q3_score = get_int("q3_score")
  evaluation.q4_score = get_int("q4_score")
  evaluation.q5_score = get_int("q5_score")
  evaluation.q6_score = get_int("q6_score")
  evaluation.q7_score = get_int("q7_score")
  evaluation.q8_score = get_int("q8_score")
  evaluation.q9_score = get_int("q9_score")
  evaluation.q10_score = get_int("q10_score")

  sat_val = form.get("satisfactory")
  if sat_val == "1":
      evaluation.satisfactory = True
  elif sat_val == "0":
      evaluation.satisfactory = False
  else:
      evaluation.satisfactory = None

  evaluation.remarks = form.get("remarks") or None
  evaluation.evaluator_name = form.get("evaluator_name") or None
  evaluation.evaluator_position = form.get("evaluator_position") or None

  status = form.get("status")
  if status:
      evaluation.status = status
  elif not evaluation.status:
      evaluation.status = "UNDER_REVIEW"

  db.commit()
  db.refresh(evaluation)

  return RedirectResponse(
      request.url_for("con_hsse_eval_index"), status_code=303
  )

@router.get(
    "/hsse-evaluation/{eval_id}/export",
    response_class=FileResponse,
    name="con_hsse_eval_export",
)
def con_hsse_eval_export(eval_id: int, db: Session = Depends(get_db)):
    evaluation = db.query(ConsultantHSSEEvaluation).get(eval_id)
    if not evaluation:
        raise HTTPException(status_code=404, detail="Evaluation not found")

    out_path = export_hsse_evaluation_to_word(evaluation)
    filename = out_path.split("/")[-1]
    return FileResponse(
        path=out_path,
        filename=filename,
        media_type=(
            "application/"
            "vnd.openxmlformats-officedocument.wordprocessingml.document"
        ),
    )

# ---------------------------------------------------------------------------
# MONTHLY HSE REPORTS (excel-style)
# ---------------------------------------------------------------------------
@router.get("/reports/excel", response_class=HTMLResponse, name="con_hse_reports_excel_index")
def con_hse_reports_excel_index(request: Request, db: Session = Depends(get_db)):
    rows = (
        db.query(ConsultantHSEMonthlyHeader)
        .order_by(ConsultantHSEMonthlyHeader.created_at.desc())
        .all()
    )
    return templates.TemplateResponse(
        "consultant/hse/monthly_hse_reports_list.html",
        {"request": request, "rows": rows, "user": _get_user_safe(request)},
    )


@router.get("/reports/excel/new", response_class=HTMLResponse, name="con_hse_reports_excel_new")
def con_hse_reports_excel_new(request: Request):
    return templates.TemplateResponse(
        "consultant/hse/monthly_hse_report_form.html",
        {
            "request": request,
            "header": None,
            "indicators_a": MONTHLY_HSE_INDICATORS_A,
            "indicators_b": MONTHLY_HSE_INDICATORS_B,
            "month_columns": MONTH_COLUMNS,
            "user": _get_user_safe(request),
        },
    )


@router.get("/reports/excel/{header_id}", response_class=HTMLResponse, name="con_hse_reports_excel_detail")
def con_hse_reports_excel_detail(header_id: int, request: Request, db: Session = Depends(get_db)):
    header = db.query(ConsultantHSEMonthlyHeader).get(header_id)
    if not header:
        raise HTTPException(status_code=404, detail="Monthly HSE report not found")

    indicators_by_code = {ind.code: ind for ind in header.indicators}

    return templates.TemplateResponse(
        "consultant/hse/monthly_hse_report_form.html",
        {
            "request": request,
            "header": header,
            "indicators_a": MONTHLY_HSE_INDICATORS_A,
            "indicators_b": MONTHLY_HSE_INDICATORS_B,
            "month_columns": MONTH_COLUMNS,
            "indicators_by_code": indicators_by_code,
            "user": _get_user_safe(request),
        },
    )


@router.post("/reports/excel/new", name="con_hse_reports_excel_create")
async def con_hse_reports_excel_create(request: Request, db: Session = Depends(get_db)):
    form = await request.form()

    header = ConsultantHSEMonthlyHeader(
        operational_sector=form.get("operational_sector") or None,
        cbu_or_wsa=form.get("cbu_or_wsa") or None,
        month=form.get("month") or None,
        year=form.get("year") or None,
        contractor=form.get("contractor") or None,
        contractor_number=form.get("contractor_number") or None,
        project_name=form.get("project_name") or None,
        project_site=form.get("project_site") or None,
        duration=form.get("duration") or None,
        project_manager_name=form.get("project_manager_name") or None,
        project_manager_comm=form.get("project_manager_comm") or None,
        project_manager_phone=form.get("project_manager_phone") or None,
        nwc_pm_name=form.get("nwc_pm_name") or None,
        nwc_pm_comm=form.get("nwc_pm_comm") or None,
        nwc_pm_phone=form.get("nwc_pm_phone") or None,
    )

    db.add(header)
    db.flush()  # to get header.id

    # create indicator rows
    all_defs = (
        [("A",) + x for x in MONTHLY_HSE_INDICATORS_A]
        + [("B",) + x for x in MONTHLY_HSE_INDICATORS_B]
    )
    for section, code, title_en, title_ar in all_defs:
        ind = ConsultantHSEMonthlyIndicator(
            header_id=header.id,
            code=code,
            section=section,
            title_en=title_en,
            title_ar=title_ar,
        )
        for col in MONTH_COLUMNS:
            field_name = f"{code}_{col}"
            setattr(ind, col, form.get(field_name) or None)
        db.add(ind)

    db.commit()

    return RedirectResponse(
        url=request.url_for("con_hse_reports_excel_index"),
        status_code=303,
    )


@router.post("/reports/excel/{header_id}", name="con_hse_reports_excel_update")
async def con_hse_reports_excel_update(header_id: int, request: Request, db: Session = Depends(get_db)):
    form = await request.form()

    header = db.query(ConsultantHSEMonthlyHeader).get(header_id)
    if not header:
        raise HTTPException(status_code=404, detail="Monthly HSE report not found")

    header.operational_sector = form.get("operational_sector") or None
    header.cbu_or_wsa = form.get("cbu_or_wsa") or None
    header.month = form.get("month") or None
    header.year = form.get("year") or None
    header.contractor = form.get("contractor") or None
    header.contractor_number = form.get("contractor_number") or None
    header.project_name = form.get("project_name") or None
    header.project_site = form.get("project_site") or None
    header.duration = form.get("duration") or None
    header.project_manager_name = form.get("project_manager_name") or None
    header.project_manager_comm = form.get("project_manager_comm") or None
    header.project_manager_phone = form.get("project_manager_phone") or None
    header.nwc_pm_name = form.get("nwc_pm_name") or None
    header.nwc_pm_comm = form.get("nwc_pm_comm") or None
    header.nwc_pm_phone = form.get("nwc_pm_phone") or None
    header.updated_at = datetime.utcnow()

    indicators_by_code = {ind.code: ind for ind in header.indicators}
    all_defs = (
        [("A",) + x for x in MONTHLY_HSE_INDICATORS_A]
        + [("B",) + x for x in MONTHLY_HSE_INDICATORS_B]
    )

    for section, code, title_en, title_ar in all_defs:
        ind = indicators_by_code.get(code)
        if not ind:
            ind = ConsultantHSEMonthlyIndicator(
                header_id=header.id,
                code=code,
                section=section,
                title_en=title_en,
                title_ar=title_ar,
            )
            db.add(ind)

        for col in MONTH_COLUMNS:
            field_name = f"{code}_{col}"
            setattr(ind, col, form.get(field_name) or None)

    db.commit()

    return RedirectResponse(
        url=request.url_for("con_hse_reports_excel_index"),
        status_code=303,
    )


@router.get("/reports/excel/{header_id}/export", name="con_hse_reports_excel_export")
def con_hse_reports_excel_export(header_id: int, db: Session = Depends(get_db)):
    header = db.query(ConsultantHSEMonthlyHeader).get(header_id)
    if not header:
        raise HTTPException(status_code=404, detail="Monthly HSE report not found")

    indicators = (
        db.query(ConsultantHSEMonthlyIndicator)
        .filter(ConsultantHSEMonthlyIndicator.header_id == header_id)
        .all()
    )

    template_path = "app/files/hse/PMF-017-HSE-014_02 Monthly HSE Report.xlsx"
    if not os.path.exists(template_path):
        raise HTTPException(status_code=500, detail="Template file not found on server")

    out_path = export_monthly_hse_report_to_excel(
        header=header,
        indicators=indicators,
        template_path=template_path,
    )

    filename = os.path.basename(out_path)
    return FileResponse(
        path=out_path,
        filename=filename,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )

# -------------------------------
# Building Safety Checklist (BSC)
# -------------------------------
@router.get("/building-safety", response_class=HTMLResponse, name="con_bsc_index")
def con_bsc_index(request: Request, db: Session = Depends(get_db)):
    user = _get_user_safe(request)
    me_id = getattr(user, "id", None)

    records = (
        db.query(BuildingSafetyChecklist)
        .order_by(BuildingSafetyChecklist.created_at.desc())
        .all()
    )

    today = date.today()
    consultant_rows = []
    contractor_rows = []

    for ev in records:
        # Prefer checklist_date; fall back to created_at
        intake = ev.checklist_date or ev.created_at

        if isinstance(intake, datetime):
            intake_date_obj = intake.date()
        else:
            intake_date_obj = intake  # date or None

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

        if role == "CONSULTANT":
            # my PRIVATE + all PUBLIC; for old data (no user_id) just show it
            if access == "PUBLIC" or owner_id in (None, me_id):
                consultant_rows.append(row)
        elif role == "CONTRACTOR":
            # only PUBLIC
            if access == "PUBLIC":
                contractor_rows.append(row)

    return templates.TemplateResponse(
        "consultant/hse/bsc_list.html",
        {
            "request": request,
            "user": user,
            "role": "consultant",
            "consultant_rows": consultant_rows,
            "contractor_rows": contractor_rows,
        },
    )


@router.get("/building-safety/new", response_class=HTMLResponse, name="con_bsc_new")
def con_bsc_new(request: Request):
    return templates.TemplateResponse(
        "consultant/hse/bsc_form.html",
        {"request": request, "record": None, "user": _get_user_safe(request)},
    )


@router.get("/building-safety/{rec_id}", response_class=HTMLResponse, name="con_bsc_detail")
def con_bsc_detail(rec_id: int, request: Request, db: Session = Depends(get_db)):
    rec = db.query(BuildingSafetyChecklist).get(rec_id)
    if not rec:
        raise HTTPException(status_code=404, detail="Checklist not found")
    return templates.TemplateResponse(
        "consultant/hse/bsc_form.html",
        {"request": request, "record": rec, "user": _get_user_safe(request)},
    )


def _pick(form, name):
    v = form.get(name)
    return v if v in ("YES", "NO", "NA") else None


@router.post("/building-safety/new", name="con_bsc_create")
async def con_bsc_create(request: Request, db: Session = Depends(get_db)):
    form = await request.form()
    user = _get_user_safe(request)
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

        # HSSE approval
        approval_status=form.get("approval_status") or None,
        approval_comments=form.get("approval_comments") or None,
        approval_name=form.get("approval_name") or None,
        approval_date=(form.get("approval_date") or None),
        approval_signature_data=form.get("approval_signature_data") or None,

        # meta
        access=(form.get("access") or "PUBLIC").upper(),
        record_status="OPEN",
        role="CONSULTANT",
        status="Under Review",
        created_at=datetime.utcnow(),
        action_by=username,
    )

    if user is not None:
        rec.user_id = getattr(user, "id", None)

    db.add(rec)
    db.commit()
    db.refresh(rec)  # ✅ get rec.id for path

    # ✅ save uploaded photos (filesystem) + store relative path in DB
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

    return RedirectResponse(url=request.url_for("con_bsc_index"), status_code=303)


@router.post("/building-safety/{rec_id}", name="con_bsc_update")
async def con_bsc_update(rec_id: int, request: Request, db: Session = Depends(get_db)):
    rec = db.query(BuildingSafetyChecklist).get(rec_id)
    if not rec:
        raise HTTPException(status_code=404, detail="Checklist not found")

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

    # HSSE approval updates
    rec.approval_status = form.get("approval_status") or None
    rec.approval_comments = form.get("approval_comments") or None
    rec.approval_name = form.get("approval_name") or None
    rec.approval_date = (form.get("approval_date") or None)
    rec.approval_signature_data = form.get("approval_signature_data") or None

    access = form.get("access")
    if access:
        rec.access = access.upper()

    # ✅ uploads (overwrite only if a new file provided)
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
    return RedirectResponse(url=request.url_for("con_bsc_index"), status_code=303)

@router.get("/building-safety/{rec_id}/photo/{which}", name="con_bsc_photo")
def con_bsc_photo(rec_id: int, which: str, request: Request, db: Session = Depends(get_db)):
    user = _get_user_safe(request)
    me_id = getattr(user, "id", None)

    rec = db.query(BuildingSafetyChecklist).get(rec_id)
    if not rec:
        raise HTTPException(status_code=404, detail="Checklist not found")

    rec_role = (rec.role or "CONSULTANT").upper()
    rec_access = (rec.access or "PUBLIC").upper()
    owner_id = getattr(rec, "user_id", None)

    # ✅ same access rules as your list page
    if rec_role == "CONSULTANT":
        if rec_access == "PRIVATE" and owner_id not in (None, me_id):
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


@router.post("/building-safety/{rec_id}/toggle", name="con_bsc_toggle")
def con_bsc_toggle(rec_id: int, request: Request, db: Session = Depends(get_db)):
    rec = db.query(BuildingSafetyChecklist).get(rec_id)
    if not rec:
        raise HTTPException(status_code=404, detail="Checklist not found")

    now = datetime.now(timezone.utc)

    # Determine the "start" date for counting (prefer checklist_date, else created_at)
    start_dt = rec.created_at
    if rec.checklist_date:
        # treat checklist_date as midnight UTC start
        start_dt = datetime(rec.checklist_date.year, rec.checklist_date.month, rec.checklist_date.day, tzinfo=timezone.utc)
    else:
        # ensure timezone-aware
        if start_dt and start_dt.tzinfo is None:
            start_dt = start_dt.replace(tzinfo=timezone.utc)

    # elapsed_days = accumulated open-days so far
    if rec.elapsed_days is None:
        rec.elapsed_days = 0

    if rec.is_closed:
        # ✅ CLOSED -> OPEN: restart counting from now
        rec.is_closed = False
        rec.record_status = "OPEN"
        rec.closed_at = None
        rec.opened_at = now  # (optional; see below)
    else:
        # ✅ OPEN -> CLOSED: add only the days since the record was opened (or since start if never opened_at)
        opened_at = getattr(rec, "opened_at", None)  # if you add opened_at field
        if opened_at:
            if opened_at.tzinfo is None:
                opened_at = opened_at.replace(tzinfo=timezone.utc)
            delta_days = (now - opened_at).days
        else:
            # fallback: count from start_dt (first cycle)
            delta_days = (now - start_dt).days if start_dt else 0

        if delta_days < 0:
            delta_days = 0

        rec.elapsed_days = (rec.elapsed_days or 0) + delta_days
        rec.is_closed = True
        rec.record_status = "CLOSED"
        rec.closed_at = now

    rec.updated_at = now
    rec.action_by = get_username_for_audit(request, db=db)
    db.add(rec)
    db.commit()

    return RedirectResponse(url=request.url_for("con_bsc_index"), status_code=303)


@router.get("/building-safety/{rec_id}/export", response_class=FileResponse, name="con_bsc_export")
def con_bsc_export(rec_id: int, db: Session = Depends(get_db)):
    rec = db.query(BuildingSafetyChecklist).get(rec_id)
    if not rec:
        raise HTTPException(status_code=404, detail="Checklist not found")
    out_path = export_building_safety_checklist_to_word(rec)
    fn = os.path.basename(out_path)
    return FileResponse(
        path=out_path,
        filename=fn,
        media_type=(
            "application/"
            "vnd.openxmlformats-officedocument.wordprocessingml.document"
        ),
    )


# -----------------------------------------------
# Chemical Material Safety Checklist (CMSC)
# -----------------------------------------------

from typing import Optional  # if not already imported above
from datetime import datetime

def _pick_yna(form, name: str) -> Optional[str]:
    v = form.get(name)
    v = (v or "").upper()
    return v if v in ("YES", "NO", "NA") else None


def _parse_date(value: str):
    if not value:
        return None
    try:
        return datetime.strptime(value, "%Y-%m-%d").date()
    except ValueError:
        return None


@router.post("/chemical-safety/{rec_id}/toggle", name="con_cmsc_toggle")
def con_cmsc_toggle(
    rec_id: int,
    request: Request,
    db: Session = Depends(get_db),
    user=Depends(get_current_consultant),
):
    rec = db.query(ChemicalMaterialSafetyChecklist).get(rec_id)
    if not rec:
        raise HTTPException(status_code=404, detail="Checklist not found")

    now = datetime.now(timezone.utc)

    # Prefer checklist_date; else created_at
    start_dt = rec.created_at
    if rec.checklist_date:
        start_dt = datetime(
            rec.checklist_date.year,
            rec.checklist_date.month,
            rec.checklist_date.day,
            tzinfo=timezone.utc,
        )
    else:
        if start_dt and start_dt.tzinfo is None:
            start_dt = start_dt.replace(tzinfo=timezone.utc)

    if rec.elapsed_days is None:
        rec.elapsed_days = 0

    if rec.is_closed:
        # CLOSED -> OPEN
        rec.is_closed = False
        rec.record_status = "OPEN"
        rec.closed_at = None
        rec.opened_at = now
    else:
        # OPEN -> CLOSED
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

    rec.updated_at = now
    rec.action_by = get_username_for_audit(request, db=db)

    db.add(rec)
    db.commit()

    return RedirectResponse(url=request.url_for("con_cmsc_index"), status_code=303)

@router.get("/chemical-safety", response_class=HTMLResponse, name="con_cmsc_index")
def con_cmsc_index(request: Request, db: Session = Depends(get_db)):
    user = _get_user_safe(request)
    me_id = getattr(user, "id", None)

    records = (
        db.query(ChemicalMaterialSafetyChecklist)
        .order_by(ChemicalMaterialSafetyChecklist.created_at.desc())
        .all()
    )

    today = date.today()
    consultant_rows = []
    contractor_rows = []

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

        if role == "CONSULTANT":
            # ✅ my PRIVATE + all PUBLIC; old rows (no user_id) show
            if access == "PUBLIC" or owner_id in (None, me_id):
                consultant_rows.append(row)
        else:
            # ✅ consultant sees contractor PUBLIC only
            if access == "PUBLIC":
                contractor_rows.append(row)

    return templates.TemplateResponse(
        "consultant/hse/cmsc_list.html",
        {
            "request": request,
            "user": user,
            "role": "consultant",
            "consultant_rows": consultant_rows,
            "contractor_rows": contractor_rows,
        },
    )


@router.get(
    "/chemical-safety/new",
    response_class=HTMLResponse,
    name="con_cmsc_new",
)
def con_cmsc_new(request: Request):
    return templates.TemplateResponse(
        "consultant/hse/cmsc_form.html",
        {
            "request": request,
            "record": None,
            "user": _get_user_safe(request),
            "role": "consultant",  # 👈 important
        },
    )


@router.get(
    "/chemical-safety/{rec_id}",
    response_class=HTMLResponse,
    name="con_cmsc_detail",
)
def con_cmsc_detail(rec_id: int, request: Request, db: Session = Depends(get_db)):
    rec = db.query(ChemicalMaterialSafetyChecklist).get(rec_id)
    if not rec:
        raise HTTPException(status_code=404, detail="Checklist not found")
    return templates.TemplateResponse(
        "consultant/hse/cmsc_form.html",
        {
            "request": request,
            "record": rec,
            "user": _get_user_safe(request),
            "role": "consultant",  # 👈 important
        },
    )


@router.post("/chemical-safety/new", name="con_cmsc_create")
async def con_cmsc_create(request: Request, db: Session = Depends(get_db)):
    form = await request.form()
    user = _get_user_safe(request)
    username = get_username_for_audit(request, db=db)

    def _get(name: str):
        v = (form.get(name) or "").strip()
        return v or None

    approval_status = (form.get("approval_status") or "UNDER_REVIEW").strip().upper()
    access = (form.get("access") or "PUBLIC").strip().upper()

    rec = ChemicalMaterialSafetyChecklist(
        sector=_get("sector"),
        wds_or_cbu=_get("wds_or_cbu"),
        site=_get("site"),
        supervision=_get("supervision"),
        operator=_get("operator"),
        address=_get("address"),
        crew_total=_get("crew_total"),
        checklist_date=_parse_date(form.get("checklist_date")),

        **{f"i{i}": _pick_yna(form, f"i{i}") for i in range(1, 15)},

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

        # approval
        approval_status=approval_status,
        approval_comments=_get("approval_comments"),
        approval_name=_get("approval_name"),
        approval_date=_parse_date(form.get("approval_date")),
        approval_signature_data=_get("approval_signature_data"),

        access=access,
        record_status="OPEN",
        role="CONSULTANT",
        status="Under Review",
        created_at=datetime.utcnow(),
        action_by=username,
    )

    if user is not None:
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

    return RedirectResponse(url=request.url_for("con_cmsc_index"), status_code=303)




@router.post("/chemical-safety/{rec_id}", name="con_cmsc_update")
async def con_cmsc_update(
    rec_id: int,
    request: Request,
    db: Session = Depends(get_db),
):
    rec = db.query(ChemicalMaterialSafetyChecklist).get(rec_id)
    if not rec:
        raise HTTPException(status_code=404, detail="Checklist not found")

    form = await request.form()

    def _get(name: str) -> Optional[str]:
        v = (form.get(name) or "").strip()
        return v or None

    # General
    rec.sector = _get("sector")
    rec.wds_or_cbu = _get("wds_or_cbu")
    rec.site = _get("site")
    rec.supervision = _get("supervision")
    rec.operator = _get("operator")
    rec.address = _get("address")
    rec.crew_total = _get("crew_total")
    rec.checklist_date = _parse_date(form.get("checklist_date"))

    # 14 items
    rec.i1 = _pick_yna(form, "i1")
    rec.i2 = _pick_yna(form, "i2")
    rec.i3 = _pick_yna(form, "i3")
    rec.i4 = _pick_yna(form, "i4")
    rec.i5 = _pick_yna(form, "i5")
    rec.i6 = _pick_yna(form, "i6")
    rec.i7 = _pick_yna(form, "i7")
    rec.i8 = _pick_yna(form, "i8")
    rec.i9 = _pick_yna(form, "i9")
    rec.i10 = _pick_yna(form, "i10")
    rec.i11 = _pick_yna(form, "i11")
    rec.i12 = _pick_yna(form, "i12")
    rec.i13 = _pick_yna(form, "i13")
    rec.i14 = _pick_yna(form, "i14")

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

    # ✅ Photo comments (BSC pattern)
    rec.before_photo_comment = _get("before_photo_comment")
    rec.after_photo_comment = _get("after_photo_comment")

    # Consultant approval/access
    approval_status = (form.get("approval_status") or rec.approval_status or "UNDER_REVIEW").strip().upper()
    rec.approval_status = approval_status
    rec.status = approval_status  # keep legacy status in sync

    rec.approval_comments = _get("approval_comments")
    rec.approval_name = _get("approval_name")
    rec.approval_date = _parse_date(form.get("approval_date"))
    rec.approval_signature_data = _get("approval_signature_data")

    access = (form.get("access") or rec.access or "PUBLIC").strip().upper()
    rec.access = access

    if not rec.role:
        rec.role = "CONSULTANT"

    # ✅ uploads (overwrite only if new file provided) — BSC pattern
    before_upload = form.get("before_photo")
    after_upload = form.get("after_photo")

    before_path = _save_upload_image(before_upload, "cmsc", rec.id, "before")
    after_path = _save_upload_image(after_upload, "cmsc", rec.id, "after")

    if before_path:
        rec.before_photo_path = before_path
    if after_path:
        rec.after_photo_path = after_path

    # Audit fields
    rec.action_by = get_username_for_audit(request, db=db)
    rec.updated_at = datetime.utcnow()

    db.add(rec)
    db.commit()

    return RedirectResponse(
        url=request.url_for("con_cmsc_index"),
        status_code=303,
    )


@router.get("/chemical-safety/{rec_id}/photo/{which}", name="con_cmsc_photo")
def con_cmsc_photo(rec_id: int, which: str, request: Request, db: Session = Depends(get_db)):
    user = _get_user_safe(request)
    me_id = getattr(user, "id", None)

    rec = db.query(ChemicalMaterialSafetyChecklist).get(rec_id)
    if not rec:
        raise HTTPException(status_code=404, detail="Checklist not found")

    rec_role = (rec.role or "CONSULTANT").upper()
    rec_access = (rec.access or "PUBLIC").upper()
    owner_id = getattr(rec, "user_id", None)

    # ✅ same rules as list page (BSC)
    if rec_role == "CONSULTANT":
        if rec_access == "PRIVATE" and owner_id not in (None, me_id):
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

@router.get(
    "/chemical-safety/{rec_id}/export",
    response_class=FileResponse,
    name="con_cmsc_export",
)
def con_cmsc_export(rec_id: int, db: Session = Depends(get_db)):
    rec = db.query(ChemicalMaterialSafetyChecklist).get(rec_id)
    if not rec:
        raise HTTPException(status_code=404, detail="Checklist not found")

    out_path = export_chemical_material_safety_checklist_to_word(rec)
    filename = os.path.basename(out_path)

    return FileResponse(
        path=out_path,
        filename=filename,
        media_type=(
            "application/"
            "vnd.openxmlformats-officedocument.wordprocessingml.document"
        ),
    )

# -----------------------------------------------
# Chlorine Building Checklist #
# -----------------------------------------------

@router.get("/chlorine-building", response_class=HTMLResponse, name="con_cbcl_index")
def con_cbcl_index(request: Request, db: Session = Depends(get_db)):
    user = _get_user_safe(request)
    me_id = getattr(user, "id", None)

    records = (
        db.query(ChlorineBuildingChecklist)
        .order_by(ChlorineBuildingChecklist.created_at.desc())
        .all()
    )

    today = date.today()
    consultant_rows = []
    contractor_rows = []

    for ev in records:
        # Prefer checklist_date; fall back to created_at
        intake = ev.checklist_date or ev.created_at
        intake_date_obj = intake.date() if isinstance(intake, datetime) else intake

        intake_str = intake_date_obj.strftime("%Y-%m-%d") if intake_date_obj else None

        # ✅ BSC: days passed = elapsed_days + open_days if OPEN; else elapsed_days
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

        if role == "CONSULTANT":
            # my PRIVATE + all PUBLIC; for old data (no user_id) just show it
            if access == "PUBLIC" or owner_id in (None, me_id):
                consultant_rows.append(row)
        elif role == "CONTRACTOR":
            # only PUBLIC
            if access == "PUBLIC":
                contractor_rows.append(row)

    return templates.TemplateResponse(
        "consultant/hse/cbcl_list.html",
        {
            "request": request,
            "user": user,
            "role": "consultant",
            "consultant_rows": consultant_rows,
            "contractor_rows": contractor_rows,
        },
    )


@router.get("/chlorine-building/new", response_class=HTMLResponse, name="con_cbcl_new")
def con_cbcl_new(request: Request):
    return templates.TemplateResponse(
        "consultant/hse/cbcl_form.html",
        {"request": request, "record": None, "user": _get_user_safe(request), "role": "consultant"},
    )


@router.get("/chlorine-building/{rec_id}", response_class=HTMLResponse, name="con_cbcl_detail")
def con_cbcl_detail(rec_id: int, request: Request, db: Session = Depends(get_db)):
    rec = db.query(ChlorineBuildingChecklist).get(rec_id)
    if not rec:
        raise HTTPException(status_code=404, detail="Checklist not found")
    return templates.TemplateResponse(
        "consultant/hse/cbcl_form.html",
        {"request": request, "record": rec, "user": _get_user_safe(request), "role": "consultant"},
    )


@router.post("/chlorine-building/new", name="con_cbcl_create")
async def con_cbcl_create(request: Request, db: Session = Depends(get_db)):
    form = await request.form()
    user = _get_user_safe(request)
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

        # Chlorine room i1..i31
        **{f"i{i}": _pick(form, f"i{i}") for i in range(1, 32)},
        # PPE ppe1..ppe12
        **{f"ppe{i}": _pick(form, f"ppe{i}") for i in range(1, 13)},
        # First aid fa1..fa3
        **{f"fa{i}": _pick(form, f"fa{i}") for i in range(1, 4)},

        # sign-offs
        inspector_name=form.get("inspector_name") or None,
        inspector_title=form.get("inspector_title") or None,
        inspector_date=(form.get("inspector_date") or None),
        inspector_signature_data=form.get("inspector_signature_data") or None,

        site_resp_name=form.get("site_resp_name") or None,
        site_resp_title=form.get("site_resp_title") or None,
        site_resp_date=(form.get("site_resp_date") or None),
        site_resp_signature_data=form.get("site_resp_signature_data") or None,

        # ✅ photo comments (BSC)
        before_photo_comment=form.get("before_photo_comment") or None,
        after_photo_comment=form.get("after_photo_comment") or None,

        # HSSE approval (BSC pattern)
        approval_status=form.get("approval_status") or None,
        approval_comments=form.get("approval_comments") or None,
        approval_name=form.get("approval_name") or None,
        approval_date=(form.get("approval_date") or None),
        approval_signature_data=form.get("approval_signature_data") or None,

        # meta
        access=(form.get("access") or "PUBLIC").upper(),
        record_status="OPEN",
        role="CONSULTANT",
        status="Under Review",
        created_at=datetime.utcnow(),
        action_by=username,
    )

    if user is not None:
        rec.user_id = getattr(user, "id", None)

    db.add(rec)
    db.commit()
    db.refresh(rec)

    # ✅ save uploaded photos (filesystem) + store relative path in DB (BSC)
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

    return RedirectResponse(url=request.url_for("con_cbcl_index"), status_code=303)


@router.post("/chlorine-building/{rec_id}", name="con_cbcl_update")
async def con_cbcl_update(rec_id: int, request: Request, db: Session = Depends(get_db)):
    rec = db.query(ChlorineBuildingChecklist).get(rec_id)
    if not rec:
        raise HTTPException(status_code=404, detail="Checklist not found")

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

    # ✅ photo comments (BSC)
    rec.before_photo_comment = form.get("before_photo_comment") or None
    rec.after_photo_comment = form.get("after_photo_comment") or None

    # HSSE approval updates
    rec.approval_status = form.get("approval_status") or None
    rec.approval_comments = form.get("approval_comments") or None
    rec.approval_name = form.get("approval_name") or None
    rec.approval_date = (form.get("approval_date") or None)
    rec.approval_signature_data = form.get("approval_signature_data") or None

    access = form.get("access")
    if access:
        rec.access = access.upper()

    # ✅ uploads (overwrite only if new file provided)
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
    return RedirectResponse(url=request.url_for("con_cbcl_index"), status_code=303)


@router.get("/chlorine-building/{rec_id}/photo/{which}", name="con_cbcl_photo")
def con_cbcl_photo(rec_id: int, which: str, request: Request, db: Session = Depends(get_db)):
    user = _get_user_safe(request)
    me_id = getattr(user, "id", None)

    rec = db.query(ChlorineBuildingChecklist).get(rec_id)
    if not rec:
        raise HTTPException(status_code=404, detail="Checklist not found")

    rec_role = (rec.role or "CONSULTANT").upper()
    rec_access = (rec.access or "PUBLIC").upper()
    owner_id = getattr(rec, "user_id", None)

    # ✅ same access rules as list page (BSC)
    if rec_role == "CONSULTANT":
        if rec_access == "PRIVATE" and owner_id not in (None, me_id):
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


@router.post("/chlorine-building/{rec_id}/toggle", name="con_cbcl_toggle")
def con_cbcl_toggle(rec_id: int, request: Request, db: Session = Depends(get_db)):
    rec = db.query(ChlorineBuildingChecklist).get(rec_id)
    if not rec:
        raise HTTPException(status_code=404, detail="Checklist not found")

    now = datetime.now(timezone.utc)

    # Determine "start" for first-cycle counting (prefer checklist_date else created_at)
    start_dt = rec.created_at
    if rec.checklist_date:
        start_dt = datetime(
            rec.checklist_date.year, rec.checklist_date.month, rec.checklist_date.day, tzinfo=timezone.utc
        )
    else:
        if start_dt and start_dt.tzinfo is None:
            start_dt = start_dt.replace(tzinfo=timezone.utc)

    if rec.elapsed_days is None:
        rec.elapsed_days = 0

    if rec.is_closed:
        # ✅ CLOSED -> OPEN: resume counting from now
        rec.is_closed = False
        rec.record_status = "OPEN"
        rec.closed_at = None
        rec.opened_at = now
    else:
        # ✅ OPEN -> CLOSED: accumulate only open-days since opened_at (or start_dt for first cycle)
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

    rec.updated_at = now
    rec.action_by = get_username_for_audit(request, db=db)

    db.add(rec)
    db.commit()
    return RedirectResponse(url=request.url_for("con_cbcl_index"), status_code=303)


@router.get("/chlorine-building/{rec_id}/export", response_class=FileResponse, name="con_cbcl_export")
def con_cbcl_export(rec_id: int, db: Session = Depends(get_db)):
    rec = db.query(ChlorineBuildingChecklist).get(rec_id)
    if not rec:
        raise HTTPException(status_code=404, detail="Checklist not found")

    out_path = export_chlorine_building_checklist_to_word(rec)
    fn = os.path.basename(out_path)
    return FileResponse(
        path=out_path,
        filename=fn,
        media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    )

# -----------------------------------------------
# Compressed Gas Checklist
# -----------------------------------------------

@router.get("/compressed-gas", response_class=HTMLResponse, name="con_cgc_index")
def con_cgc_index(request: Request, db: Session = Depends(get_db)):
    user = _get_user_safe(request)
    me_id = getattr(user, "id", None)

    records = (
        db.query(CompressedGasChecklist)
        .order_by(CompressedGasChecklist.created_at.desc())
        .all()
    )

    today = date.today()
    consultant_rows = []
    contractor_rows = []

    for ev in records:
        # Prefer checklist_date; fall back to created_at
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
        owner_id = getattr(ev, "user_id", None)  # ✅ BSC pattern

        if role == "CONSULTANT":
            # my PRIVATE + all PUBLIC; for old data (no user_id) just show it
            if access == "PUBLIC" or owner_id in (None, me_id):
                consultant_rows.append(row)
        elif role == "CONTRACTOR":
            # only PUBLIC
            if access == "PUBLIC":
                contractor_rows.append(row)

    return templates.TemplateResponse(
        "consultant/hse/cgc_list.html",
        {
            "request": request,
            "user": user,
            "role": "consultant",
            "consultant_rows": consultant_rows,
            "contractor_rows": contractor_rows,
        },
    )



@router.post(
    "/compressed-gas/{rec_id}/toggle",
    name="con_cgc_toggle",
)
def con_cgc_toggle(
    rec_id: int,
    request: Request,
    db: Session = Depends(get_db),
):
    rec = db.query(CompressedGasChecklist).get(rec_id)
    if not rec:
        raise HTTPException(status_code=404, detail="Checklist not found")

    # Toggle between OPEN / CLOSED and freeze/unfreeze the reference date
    if getattr(rec, "is_closed", False):
        rec.is_closed = False
        rec.record_status = "OPEN"
        rec.closed_at = None
    else:
        rec.is_closed = True
        rec.record_status = "CLOSED"
        rec.closed_at = datetime.utcnow()

    db.add(rec)
    db.commit()

    return RedirectResponse(
        url=request.url_for("con_cgc_index"),
        status_code=303,
    )


@router.get(
    "/compressed-gas/new",
    response_class=HTMLResponse,
    name="con_cgc_new",
)
def con_cgc_new(request: Request):
    return templates.TemplateResponse(
        "consultant/hse/cgc_form.html",
        {"request": request, "record": None, "user": _get_user_safe(request)},
    )


@router.get(
    "/compressed-gas/{rec_id}",
    response_class=HTMLResponse,
    name="con_cgc_detail",
)
def con_cgc_detail(rec_id: int, request: Request, db: Session = Depends(get_db)):
    rec = db.query(CompressedGasChecklist).get(rec_id)
    if not rec:
        raise HTTPException(status_code=404, detail="Checklist not found")
    return templates.TemplateResponse(
        "consultant/hse/cgc_form.html",
        {"request": request, "record": rec, "user": _get_user_safe(request)},
    )


@router.post("/compressed-gas/new", name="con_cgc_create")
async def con_cgc_create(request: Request, db: Session = Depends(get_db)):
    form = await request.form()
    user = _get_user_safe(request)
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

        # dw1..dw16
        **{f"dw{i}": _pick(form, f"dw{i}") for i in range(1, 17)},
        # hs1..hs13
        **{f"hs{i}": _pick(form, f"hs{i}") for i in range(1, 14)},

        inspector_name=form.get("inspector_name") or None,
        inspector_title=form.get("inspector_title") or None,
        inspector_date=(form.get("inspector_date") or None),

        site_resp_name=form.get("site_resp_name") or None,
        site_resp_title=form.get("site_resp_title") or None,
        site_resp_date=(form.get("site_resp_date") or None),

        # ✅ photo comments
        before_photo_comment=form.get("before_photo_comment") or None,
        after_photo_comment=form.get("after_photo_comment") or None,

        # ✅ HSSE approval
        approval_status=form.get("approval_status") or None,
        approval_comments=form.get("approval_comments") or None,
        approval_name=form.get("approval_name") or None,
        approval_date=(form.get("approval_date") or None),
        approval_signature_data=form.get("approval_signature_data") or None,

        # meta (BSC)
        access=(form.get("access") or "PUBLIC").upper(),
        record_status="OPEN",
        role="CONSULTANT",
        status="Under Review",
        is_closed=False,
        created_at=datetime.utcnow(),
        action_by=username,
    )

    if user is not None:
        rec.user_id = getattr(user, "id", None)  # ✅ BSC

    db.add(rec)
    db.commit()
    db.refresh(rec)

    # ✅ save uploaded photos (filesystem) + store relative path in DB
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

    return RedirectResponse(url=request.url_for("con_cgc_index"), status_code=303)


@router.post("/compressed-gas/{rec_id}", name="con_cgc_update")
async def con_cgc_update(rec_id: int, request: Request, db: Session = Depends(get_db)):
    rec = db.query(CompressedGasChecklist).get(rec_id)
    if not rec:
        raise HTTPException(status_code=404, detail="Checklist not found")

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

    # HSSE approval updates
    rec.approval_status = form.get("approval_status") or None
    rec.approval_comments = form.get("approval_comments") or None
    rec.approval_name = form.get("approval_name") or None
    rec.approval_date = (form.get("approval_date") or None)
    rec.approval_signature_data = form.get("approval_signature_data") or None

    access = form.get("access")
    if access:
        rec.access = access.upper()

    # ✅ uploads (overwrite only if a new file provided)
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
    return RedirectResponse(url=request.url_for("con_cgc_index"), status_code=303)


@router.get("/compressed-gas/{rec_id}/export",response_class=FileResponse,name="con_cgc_export",)
def con_cgc_export(rec_id: int, db: Session = Depends(get_db)):
    rec = db.query(CompressedGasChecklist).get(rec_id)
    if not rec:
        raise HTTPException(status_code=404, detail="Checklist not found")

    out_path = export_compressed_gas_checklist_to_word(rec)
    filename = os.path.basename(out_path)

    return FileResponse(
        path=out_path,
        filename=filename,
        media_type=(
            "application/"
            "vnd.openxmlformats-officedocument.wordprocessingml.document"
        ),
    )

@router.get("/compressed-gas/{rec_id}/photo/{which}", name="con_cgc_photo")
def con_cgc_photo(rec_id: int, which: str, request: Request, db: Session = Depends(get_db)):
    user = _get_user_safe(request)
    me_id = getattr(user, "id", None)

    rec = db.query(CompressedGasChecklist).get(rec_id)
    if not rec:
        raise HTTPException(status_code=404, detail="Checklist not found")

    rec_role = (rec.role or "CONSULTANT").upper()
    rec_access = (rec.access or "PUBLIC").upper()
    owner_id = _owner_id(rec)

    # ✅ same access rules as list page
    if rec_role == "CONSULTANT":
        if rec_access == "PRIVATE" and owner_id not in (None, me_id):
            raise HTTPException(status_code=403, detail="Not allowed")
    else:
        # consultant may view contractor submissions (they are PUBLIC anyway)
        pass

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

def _cpc_bases():
    bases = []
    bases += [f"gr{i}" for i in range(1, 5)]
    bases += [f"hk{i}" for i in range(1, 9)]
    bases += [f"sr{i}" for i in range(1, 4)]
    bases += [f"fp{i}" for i in range(1, 5)]
    bases += [f"fs{i}" for i in range(1, 5)]
    bases += [f"es{i}" for i in range(1, 9)]
    bases += [f"ppe{i}" for i in range(1, 11)]
    bases += [f"ht{i}" for i in range(1, 4)]
    bases += [f"ld{i}" for i in range(1, 6)]
    bases += [f"sc{i}" for i in range(1, 10)]
    bases += [f"hv{i}" for i in range(1, 6)]
    bases += [f"hc{i}" for i in range(1, 7)]
    bases += [f"wc{i}" for i in range(1, 9)]
    return bases

@router.get("/construction-project", response_class=HTMLResponse, name="con_cpc_index")
def con_cpc_index(request: Request, db: Session = Depends(get_db)):
    user = _get_user_safe(request)
    me_id = getattr(user, "id", None)

    records = (
        db.query(ConstructionProjectChecklist)
        .order_by(ConstructionProjectChecklist.created_at.desc())
        .all()
    )

    today = date.today()
    consultant_rows = []
    contractor_rows = []

    for ev in records:
        intake = ev.checklist_date or ev.created_at
        intake_date_obj = intake.date() if isinstance(intake, datetime) else intake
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
        owner_id = _owner_id(ev)

        if role == "CONSULTANT":
            # ✅ my PRIVATE + all PUBLIC; old rows w/o owner -> show
            if access == "PUBLIC" or owner_id in (None, me_id):
                consultant_rows.append(row)
        elif role == "CONTRACTOR":
            # ✅ consultant sees contractor PUBLIC only
            if access == "PUBLIC":
                contractor_rows.append(row)

    return templates.TemplateResponse(
        "consultant/hse/cpc_list.html",
        {
            "request": request,
            "user": user,
            "role": "consultant",
            "consultant_rows": consultant_rows,
            "contractor_rows": contractor_rows,
        },
    )


@router.get("/construction-project/new", response_class=HTMLResponse, name="con_cpc_new")
def con_cpc_new(request: Request):
    return templates.TemplateResponse(
        "consultant/hse/cpc_form.html",
        {"request": request, "record": None, "user": _get_user_safe(request), "role": "consultant"},
    )


@router.get("/construction-project/{rec_id}", response_class=HTMLResponse, name="con_cpc_detail")
def con_cpc_detail(rec_id: int, request: Request, db: Session = Depends(get_db)):
    rec = db.query(ConstructionProjectChecklist).get(rec_id)
    if not rec:
        raise HTTPException(status_code=404, detail="Checklist not found")
    return templates.TemplateResponse(
        "consultant/hse/cpc_form.html",
        {"request": request, "record": rec, "user": _get_user_safe(request), "role": "consultant"},
    )


@router.post("/construction-project/new", name="con_cpc_create")
async def con_cpc_create(request: Request, db: Session = Depends(get_db)):
    form = await request.form()
    user = _get_user_safe(request)
    username = get_username_for_audit(request, db=db)

    approval_status = (form.get("approval_status") or "UNDER_REVIEW").strip().upper()
    access = (form.get("access") or "PUBLIC").strip().upper()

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

        # approval (consultant only)
        approval_status=approval_status,
        status=approval_status,  # legacy sync
        approval_comments=form.get("approval_comments") or None,
        approval_name=form.get("approval_name") or None,
        approval_date=_parse_date(form.get("approval_date")),
        approval_signature_data=form.get("approval_signature_data") or None,

        # optional photo comments (won’t break if form doesn’t have them yet)
        before_photo_comment=form.get("before_photo_comment") or None,
        after_photo_comment=form.get("after_photo_comment") or None,

        # meta (BSC-like)
        access=access,
        record_status="OPEN",
        is_closed=False,
        role="CONSULTANT",
        created_at=datetime.utcnow(),
        action_by=username,
    )

    # ✅ ownership (BSC-compatible, supports old/new schemas)
    if user is not None:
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
    db.refresh(rec)  # ✅ needed for photo path folder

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

    return RedirectResponse(url=request.url_for("con_cpc_index"), status_code=303)


@router.post("/construction-project/{rec_id}", name="con_cpc_update")
async def con_cpc_update(rec_id: int, request: Request, db: Session = Depends(get_db)):
    rec = db.query(ConstructionProjectChecklist).get(rec_id)
    if not rec:
        raise HTTPException(status_code=404, detail="Checklist not found")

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

    # approval + access
    approval_status = (form.get("approval_status") or rec.approval_status or "UNDER_REVIEW").strip().upper()
    rec.approval_status = approval_status
    rec.status = approval_status  # legacy sync
    rec.approval_comments = form.get("approval_comments") or None
    rec.approval_name = form.get("approval_name") or None
    rec.approval_date = _parse_date(form.get("approval_date"))
    rec.approval_signature_data = form.get("approval_signature_data") or None

    access = form.get("access")
    if access:
        rec.access = access.strip().upper()

    if not rec.role:
        rec.role = "CONSULTANT"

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
    return RedirectResponse(url=request.url_for("con_cpc_index"), status_code=303)


@router.get("/construction-project/{rec_id}/photo/{which}", name="con_cpc_photo")
def con_cpc_photo(rec_id: int, which: str, request: Request, db: Session = Depends(get_db)):
    user = _get_user_safe(request)
    me_id = getattr(user, "id", None)

    rec = db.query(ConstructionProjectChecklist).get(rec_id)
    if not rec:
        raise HTTPException(status_code=404, detail="Checklist not found")

    rec_role = (rec.role or "CONSULTANT").upper()
    rec_access = (rec.access or "PUBLIC").upper()
    owner_id = _owner_id(rec)

    # ✅ same access rules as list page (BSC)
    if rec_role == "CONSULTANT":
        if rec_access == "PRIVATE" and owner_id not in (None, me_id):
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


@router.post("/construction-project/{rec_id}/toggle", name="con_cpc_toggle")
def con_cpc_toggle(rec_id: int, request: Request, db: Session = Depends(get_db), user=Depends(get_current_consultant)):
    rec = db.query(ConstructionProjectChecklist).get(rec_id)
    if not rec:
        raise HTTPException(status_code=404, detail="Checklist not found")

    # optional hardening: match PRIVATE rule
    me_id = request.session.get("user_id")
    if (rec.access or "PUBLIC").upper() == "PRIVATE":
        owner_id = _owner_id(rec)
        if owner_id and me_id and owner_id != me_id:
            raise HTTPException(status_code=403, detail="Not allowed")

    now = datetime.utcnow()

    # Determine start for first cycle (checklist_date midnight, else created_at)
    start_dt = rec.created_at
    if rec.checklist_date:
        start_dt = datetime(rec.checklist_date.year, rec.checklist_date.month, rec.checklist_date.day)
    # elapsed_days init
    if rec.elapsed_days is None:
        rec.elapsed_days = 0

    if rec.is_closed:
        # ✅ CLOSED -> OPEN
        rec.is_closed = False
        rec.record_status = "OPEN"
        rec.closed_at = None
        rec.opened_at = now
    else:
        # ✅ OPEN -> CLOSED: add days since opened_at (or start_dt if None)
        opened_at = getattr(rec, "opened_at", None)
        if opened_at:
            delta_days = (now - opened_at).days
        else:
            delta_days = (now - start_dt).days if start_dt else 0
        if delta_days < 0:
            delta_days = 0

        rec.elapsed_days = (rec.elapsed_days or 0) + delta_days
        rec.is_closed = True
        rec.record_status = "CLOSED"
        rec.closed_at = now

    rec.updated_at = now
    rec.action_by = get_username_for_audit(request, db=db)

    db.add(rec)
    db.commit()
    return RedirectResponse(url=request.url_for("con_cpc_index"), status_code=303)


@router.get("/construction-project/{rec_id}/export", response_class=FileResponse, name="con_cpc_export")
def con_cpc_export(rec_id: int, db: Session = Depends(get_db)):
    rec = db.query(ConstructionProjectChecklist).get(rec_id)
    if not rec:
        raise HTTPException(status_code=404, detail="Checklist not found")

    out_path = export_construction_project_checklist_to_word(rec)
    fn = os.path.basename(out_path)
    return FileResponse(
        path=out_path,
        filename=fn,
        media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    )


# -----------------------------------------------
# Electricity Rooms, Transformers & Generators Checklist (ERTG)
# -----------------------------------------------

# - approval_status drives status
# - record_status + is_closed control days_passed freeze
# - created_by_id → users.id (NO CASCADE)
# - role is per-record (CONSULTANT / CONTRACTOR)


@router.get("/electricity-rooms", response_class=HTMLResponse, name="con_ertg_index")
def con_ertg_index(request: Request, db: Session = Depends(get_db)):
    user = _get_user_safe(request)
    me_id = getattr(user, "id", None)

    records = (
        db.query(ElectricityRoomsChecklist)
        .order_by(ElectricityRoomsChecklist.created_at.desc())
        .all()
    )

    today = date.today()
    consultant_rows = []
    contractor_rows = []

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

        if role == "CONSULTANT":
            # ✅ my PRIVATE + all PUBLIC; for old data (no owner) just show it
            if access == "PUBLIC" or owner_id in (None, me_id):
                consultant_rows.append(row)
        elif role == "CONTRACTOR":
            # ✅ only PUBLIC
            if access == "PUBLIC":
                contractor_rows.append(row)

    return templates.TemplateResponse(
        "consultant/hse/ertg_list.html",
        {
            "request": request,
            "user": user,
            "role": "consultant",
            "consultant_rows": consultant_rows,
            "contractor_rows": contractor_rows,
        },
    )


@router.get("/electricity-rooms/new", response_class=HTMLResponse, name="con_ertg_new")
def con_ertg_new(request: Request):
    return templates.TemplateResponse(
        "consultant/hse/ertg_form.html",
        {"request": request, "record": None, "user": _get_user_safe(request), "role": "consultant"},
    )


@router.get("/electricity-rooms/{rec_id}", response_class=HTMLResponse, name="con_ertg_detail")
def con_ertg_detail(rec_id: int, request: Request, db: Session = Depends(get_db)):
    rec = db.query(ElectricityRoomsChecklist).get(rec_id)
    if not rec:
        raise HTTPException(status_code=404, detail="Checklist not found")

    return templates.TemplateResponse(
        "consultant/hse/ertg_form.html",
        {"request": request, "record": rec, "user": _get_user_safe(request), "role": "consultant"},
    )


@router.post("/electricity-rooms/new", name="con_ertg_create")
async def con_ertg_create(request: Request, db: Session = Depends(get_db)):
    form = await request.form()
    user = _get_user_safe(request)
    username = get_username_for_audit(request, db=db)

    def _get(name: str) -> str | None:
        v = (form.get(name) or "").strip()
        return v or None

    approval_status = (_get("approval_status") or "UNDER_REVIEW").upper()
    access = (_get("access") or "PUBLIC").upper()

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

        approval_status=approval_status,
        status=approval_status,
        approval_comments=_get("approval_comments"),
        approval_name=_get("approval_name"),
        approval_date=_parse_date(form.get("approval_date")),
        approval_signature_data=_get("approval_signature_data"),

        access=access,
        record_status="OPEN",
        is_closed=False,
        role="CONSULTANT",

        created_at=datetime.utcnow(),
        action_by=username,
        created_by_id=(getattr(user, "id", None) if user is not None else request.session.get("user_id")),
    )

    for i in range(1, 19):
        setattr(rec, f"os{i}", _pick_yna(form, f"os{i}"))

    db.add(rec)
    db.commit()
    db.refresh(rec)  # ✅ get rec.id for photo paths

    # ✅ save uploaded photos (filesystem) + store relative path in DB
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

    return RedirectResponse(url=request.url_for("con_ertg_index"), status_code=303)


@router.post("/electricity-rooms/{rec_id}", name="con_ertg_update")
async def con_ertg_update(rec_id: int, request: Request, db: Session = Depends(get_db)):
    rec = db.query(ElectricityRoomsChecklist).get(rec_id)
    if not rec:
        raise HTTPException(status_code=404, detail="Checklist not found")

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

    approval_status = (_get("approval_status") or rec.approval_status or "UNDER_REVIEW").upper()
    rec.approval_status = approval_status
    rec.status = approval_status
    rec.approval_comments = _get("approval_comments")
    rec.approval_name = _get("approval_name")
    rec.approval_date = _parse_date(form.get("approval_date"))
    rec.approval_signature_data = _get("approval_signature_data")

    access = _get("access")
    if access:
        rec.access = access.upper()

    if not rec.role:
        rec.role = "CONSULTANT"

    # ✅ uploads (overwrite only if a new file provided)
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
    return RedirectResponse(url=request.url_for("con_ertg_index"), status_code=303)


@router.get("/electricity-rooms/{rec_id}/photo/{which}", name="con_ertg_photo")
def con_ertg_photo(rec_id: int, which: str, request: Request, db: Session = Depends(get_db)):
    user = _get_user_safe(request)
    me_id = getattr(user, "id", None)

    rec = db.query(ElectricityRoomsChecklist).get(rec_id)
    if not rec:
        raise HTTPException(status_code=404, detail="Checklist not found")

    rec_role = (rec.role or "CONSULTANT").upper()
    rec_access = (rec.access or "PUBLIC").upper()
    owner_id = _owner_id(rec)

    # ✅ same access rules as BSC list page
    if rec_role == "CONSULTANT":
        if rec_access == "PRIVATE" and owner_id not in (None, me_id):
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


@router.post("/electricity-rooms/{rec_id}/toggle", name="con_ertg_toggle")
def con_ertg_toggle(
    rec_id: int,
    request: Request,
    db: Session = Depends(get_db),
    user=Depends(get_current_consultant),
):
    rec = db.query(ElectricityRoomsChecklist).get(rec_id)
    if not rec:
        raise HTTPException(status_code=404, detail="Checklist not found")

    now = datetime.now(timezone.utc)

    # Determine the "start" date for counting (prefer checklist_date, else created_at)
    start_dt = rec.created_at
    if rec.checklist_date:
        start_dt = datetime(
            rec.checklist_date.year,
            rec.checklist_date.month,
            rec.checklist_date.day,
            tzinfo=timezone.utc,
        )
    else:
        if start_dt and start_dt.tzinfo is None:
            start_dt = start_dt.replace(tzinfo=timezone.utc)

    if rec.elapsed_days is None:
        rec.elapsed_days = 0

    if rec.is_closed:
        # ✅ CLOSED -> OPEN: restart counting from now
        rec.is_closed = False
        rec.record_status = "OPEN"
        rec.closed_at = None
        rec.opened_at = now
    else:
        # ✅ OPEN -> CLOSED: add only the days since last opened_at (or since start on first cycle)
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

    rec.updated_at = now
    rec.action_by = get_username_for_audit(request, db=db)

    db.add(rec)
    db.commit()

    return RedirectResponse(url=request.url_for("con_ertg_index"), status_code=303)


@router.get("/electricity-rooms/{rec_id}/export", response_class=FileResponse, name="con_ertg_export")
def con_ertg_export(rec_id: int, db: Session = Depends(get_db)):
    rec = db.query(ElectricityRoomsChecklist).get(rec_id)
    if not rec:
        raise HTTPException(status_code=404, detail="Checklist not found")

    out_path = export_electricity_rooms_checklist_to_word(rec)
    filename = os.path.basename(out_path)

    return FileResponse(
        path=out_path,
        filename=filename,
        media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    )

# ---------------------------------------------------------------------------
# ELEVATOR SAFETY CHECKLIST (ESC) - STANDARD MODULE
# ---------------------------------------------------------------------------
from datetime import datetime, date
from typing import Optional



@router.get("/elevator-safety", response_class=HTMLResponse, name="con_esc_index")
def con_esc_index(request: Request, db: Session = Depends(get_db)):
    user = _get_user_safe(request)
    me_id = getattr(user, "id", None)

    records = (
        db.query(ElevatorSafetyChecklist)
        .order_by(ElevatorSafetyChecklist.created_at.desc())
        .all()
    )

    today = date.today()
    consultant_rows = []
    contractor_rows = []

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

        if role_val == "CONSULTANT":
            # ✅ my PRIVATE + all PUBLIC; for old data (no owner) show it
            if access_val == "PUBLIC" or owner_id in (None, me_id):
                consultant_rows.append(row)
        elif role_val == "CONTRACTOR":
            # ✅ only PUBLIC contractor records appear in contractor table
            if access_val == "PUBLIC":
                contractor_rows.append(row)

    return templates.TemplateResponse(
        "consultant/hse/elevator_safety_list.html",
        {
            "request": request,
            "user": user,
            "role": "consultant",
            "consultant_rows": consultant_rows,
            "contractor_rows": contractor_rows,
        },
    )

@router.get("/elevator-safety/new", response_class=HTMLResponse, name="con_esc_new")
def con_esc_new(request: Request):
    return templates.TemplateResponse(
        "consultant/hse/elevator_safety_form.html",
        {"request": request, "record": None, "user": _get_user_safe(request), "role": "consultant"},
    )

@router.get("/elevator-safety/{rec_id}", response_class=HTMLResponse, name="con_esc_detail")
def con_esc_detail(rec_id: int, request: Request, db: Session = Depends(get_db)):
    rec = db.query(ElevatorSafetyChecklist).get(rec_id)
    if not rec:
        raise HTTPException(status_code=404, detail="Checklist not found")
    return templates.TemplateResponse(
        "consultant/hse/elevator_safety_form.html",
        {"request": request, "record": rec, "user": _get_user_safe(request), "role": "consultant"},
    )

@router.post("/elevator-safety/new", name="con_esc_create")
async def con_esc_create(request: Request, db: Session = Depends(get_db)):
    form = await request.form()
    user = _get_user_safe(request)
    username = get_username_for_audit(request, db=db)

    def _get(name: str):
        v = (form.get(name) or "").strip()
        return v or None

    approval_status = (_get("approval_status") or "UNDER_REVIEW").upper()
    access = (_get("access") or "PUBLIC").upper()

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

        # photo comments
        before_photo_comment=_get("before_photo_comment"),
        after_photo_comment=_get("after_photo_comment"),

        approval_status=approval_status,
        status=approval_status,
        approval_comments=_get("approval_comments"),
        approval_name=_get("approval_name"),
        approval_date=_parse_date(form.get("approval_date")),
        approval_signature_data=_get("approval_signature_data"),

        access=access,
        record_status="OPEN",
        is_closed=False,
        role="CONSULTANT",

        created_at=datetime.utcnow(),
        action_by=username,
    )

    # ✅ ownership (BSC-equivalent) via your helper strategy
    me_id = getattr(user, "id", None) or request.session.get("user_id")
    if hasattr(rec, "user_id"):
        setattr(rec, "user_id", me_id)
    elif hasattr(rec, "created_by_id"):
        rec.created_by_id = me_id

    db.add(rec)
    db.commit()
    db.refresh(rec)

    # ✅ save uploaded photos (filesystem) + store relative path in DB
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

    return RedirectResponse(url=request.url_for("con_esc_index"), status_code=303)

@router.post("/elevator-safety/{rec_id}", name="con_esc_update")
async def con_esc_update(rec_id: int, request: Request, db: Session = Depends(get_db)):
    rec = db.query(ElevatorSafetyChecklist).get(rec_id)
    if not rec:
        raise HTTPException(status_code=404, detail="Checklist not found")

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

    approval_status = (_get("approval_status") or rec.approval_status or "UNDER_REVIEW").upper()
    rec.approval_status = approval_status
    rec.status = approval_status
    rec.approval_comments = _get("approval_comments")
    rec.approval_name = _get("approval_name")
    rec.approval_date = _parse_date(form.get("approval_date"))
    rec.approval_signature_data = _get("approval_signature_data")

    access = _get("access")
    if access:
        rec.access = access.upper()

    if not rec.role:
        rec.role = "CONSULTANT"

    # ✅ uploads (overwrite only if a new file provided)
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

    return RedirectResponse(url=request.url_for("con_esc_index"), status_code=303)

@router.get("/elevator-safety/{rec_id}/photo/{which}", name="con_esc_photo")
def con_esc_photo(rec_id: int, which: str, request: Request, db: Session = Depends(get_db)):
    user = _get_user_safe(request)
    me_id = getattr(user, "id", None)

    rec = db.query(ElevatorSafetyChecklist).get(rec_id)
    if not rec:
        raise HTTPException(status_code=404, detail="Checklist not found")

    rec_role = (rec.role or "CONSULTANT").upper()
    rec_access = (rec.access or "PUBLIC").upper()
    owner_id = _owner_id(rec)

    # ✅ same access rules as list page (BSC)
    if rec_role == "CONSULTANT":
        if rec_access == "PRIVATE" and owner_id not in (None, me_id):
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

@router.post("/elevator-safety/{rec_id}/toggle", name="con_esc_toggle")
def con_esc_toggle(
    rec_id: int,
    request: Request,
    db: Session = Depends(get_db),
    user=Depends(get_current_consultant),
):
    rec = db.query(ElevatorSafetyChecklist).get(rec_id)
    if not rec:
        raise HTTPException(status_code=404, detail="Checklist not found")

    now = datetime.now(timezone.utc)

    # Determine "start" for first cycle counting
    start_dt = rec.created_at
    if rec.checklist_date:
        start_dt = datetime(
            rec.checklist_date.year, rec.checklist_date.month, rec.checklist_date.day,
            tzinfo=timezone.utc
        )
    else:
        if start_dt and start_dt.tzinfo is None:
            start_dt = start_dt.replace(tzinfo=timezone.utc)

    if rec.elapsed_days is None:
        rec.elapsed_days = 0

    if rec.is_closed:
        # ✅ CLOSED -> OPEN
        rec.is_closed = False
        rec.record_status = "OPEN"
        rec.closed_at = None
        rec.opened_at = now
    else:
        # ✅ OPEN -> CLOSED: add only days since opened_at (or start_dt first cycle)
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

    rec.updated_at = now
    rec.action_by = get_username_for_audit(request, db=db)

    db.add(rec)
    db.commit()

    return RedirectResponse(url=request.url_for("con_esc_index"), status_code=303)

@router.get("/elevator-safety/{rec_id}/export", response_class=FileResponse, name="con_esc_export")
def con_esc_export(rec_id: int, db: Session = Depends(get_db)):
    rec = db.query(ElevatorSafetyChecklist).get(rec_id)
    if not rec:
        raise HTTPException(status_code=404, detail="Checklist not found")

    out_path = export_elevator_safety_checklist_to_word(rec)
    fn = os.path.basename(out_path)
    return FileResponse(
        path=out_path,
        filename=fn,
        media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    )
# ---------------------------------------------------------------------------
# EMERGENCY EXITS INSPECTION CHECKLIST (STANDARD MODULE)
# ---------------------------------------------------------------------------

from typing import Optional
from datetime import datetime, date as dt_date

from fastapi import Request, Depends, HTTPException
from fastapi.responses import HTMLResponse, RedirectResponse, FileResponse
from sqlalchemy.orm import Session

# Ensure these exist in your file:
# - router
# - templates
# - get_db
# - get_current_consultant
# - _get_user_safe
# - get_username_for_audit
# - export_emergency_exits_checklist_to_word
# - EmergencyExitsChecklist model

ALLOWED_APPROVAL = {
    "UNDER_REVIEW",
    "APPROVED",
    "APPROVED_WITH_COMMENTS",
    "RESUBMIT_WITH_COMMENTS",
    "REJECTED",
}

def _norm_approval(v: Optional[str]) -> str:
    v = (v or "").strip().upper()
    return v if v in ALLOWED_APPROVAL else "UNDER_REVIEW"

def _pick_yna(form, name: str) -> Optional[str]:
    v = form.get(name)
    v = (v or "").upper()
    return v if v in ("YES", "NO", "NA") else None

def _parse_date(value: Optional[str]):
    if not value:
        return None
    try:
        return datetime.strptime(value, "%Y-%m-%d").date()
    except ValueError:
        return None

def _owner_id(rec) -> Optional[int]:
    # supports both naming styles across your modules
    return getattr(rec, "created_by_id", None) or getattr(rec, "user_id", None)

STATIC_DIR = Path(__file__).resolve().parents[1] / "static"  # app/static


@router.post("/emergency-exits/{rec_id}/toggle", name="con_emergency_exits_toggle")
def con_emergency_exits_toggle(
    rec_id: int,
    request: Request,
    db: Session = Depends(get_db),
    user=Depends(get_current_consultant),
):
    rec = db.query(EmergencyExitsChecklist).get(rec_id)
    if not rec:
        raise HTTPException(status_code=404, detail="Checklist not found")

    now = datetime.utcnow()

    # ✅ BSC-style open/close + elapsed day accumulation
    if rec.elapsed_days is None:
        rec.elapsed_days = 0

    # determine base start date when opening first time
    start_date = rec.opened_at.date() if rec.opened_at else (rec.date or (rec.created_at.date() if rec.created_at else None))
    today = dt_date.today()

    if rec.is_closed:
        # reopen
        rec.is_closed = False
        rec.record_status = "OPEN"
        rec.closed_at = None
        rec.opened_at = now
    else:
        # close -> accumulate open-days then freeze
        rec.is_closed = True
        rec.record_status = "CLOSED"
        rec.closed_at = now

        if start_date:
            rec.elapsed_days += (today - start_date).days

    rec.action_by = get_username_for_audit(request, db=db)
    rec.updated_at = now

    db.commit()
    return RedirectResponse(url=request.url_for("con_emergency_exits_index"), status_code=303)


@router.get("/emergency-exits", response_class=HTMLResponse, name="con_emergency_exits_index")
def con_emergency_exits_index(request: Request, db: Session = Depends(get_db)):
    me_id = request.session.get("user_id")

    records = (
        db.query(EmergencyExitsChecklist)
        .order_by(EmergencyExitsChecklist.created_at.desc())
        .all()
    )

    today = dt_date.today()
    consultant_rows = []
    contractor_rows = []

    for r in records:
        role_val = (getattr(r, "role", None) or "CONSULTANT").strip().upper()
        access_val = (getattr(r, "access", None) or "PUBLIC").strip().upper()
        appr_val = _norm_approval(getattr(r, "approval_status", None) or getattr(r, "status", None))

        # ✅ BSC rule: consultant sees PUBLIC + my PRIVATE
        owner_id = _owner_id(r)
        if role_val == "CONSULTANT":
            if access_val == "PRIVATE" and owner_id not in (None, me_id):
                continue  # hide other peoples' private
        # contractor records shown to consultant only if PUBLIC
        else:
            if access_val != "PUBLIC":
                continue

        # BSC-style days passed
        intake = r.date or (r.created_at.date() if r.created_at else None)

        # if OPEN -> elapsed_days + open_days since opened_at/intake
        if getattr(r, "is_closed", False) and getattr(r, "closed_at", None):
            # closed -> show frozen value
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
            contractor_rows.append(row)
        else:
            consultant_rows.append(row)

    return templates.TemplateResponse(
        "consultant/hse/emergency_exits_list.html",
        {
            "request": request,
            "user": _get_user_safe(request),
            "role": "consultant",
            "consultant_rows": consultant_rows,
            "contractor_rows": contractor_rows,
        },
    )


@router.get("/emergency-exits/new", response_class=HTMLResponse, name="con_emergency_exits_new")
def con_emergency_exits_new(request: Request):
    return templates.TemplateResponse(
        "consultant/hse/emergency_exits_form.html",
        {"request": request, "record": None, "user": _get_user_safe(request), "role": "consultant"},
    )


@router.get("/emergency-exits/{rec_id}", response_class=HTMLResponse, name="con_emergency_exits_detail")
def con_emergency_exits_detail(rec_id: int, request: Request, db: Session = Depends(get_db)):
    rec = db.query(EmergencyExitsChecklist).get(rec_id)
    if not rec:
        raise HTTPException(status_code=404, detail="Checklist not found")
    return templates.TemplateResponse(
        "consultant/hse/emergency_exits_form.html",
        {"request": request, "record": rec, "user": _get_user_safe(request), "role": "consultant"},
    )


@router.post("/emergency-exits/new", name="con_emergency_exits_create")
async def con_emergency_exits_create(request: Request, db: Session = Depends(get_db), user=Depends(get_current_consultant)):
    form = await request.form()

    def _get(name: str) -> Optional[str]:
        v = (form.get(name) or "").strip()
        return v or None

    approval_status = _norm_approval(form.get("approval_status"))
    access = (form.get("access") or "PUBLIC").strip().upper()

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

        approval_status=approval_status,
        status=approval_status,
        approval_comments=_get("approval_comments"),
        approval_name=_get("approval_name"),
        approval_date=_parse_date(form.get("approval_date")),
        approval_signature_data=_get("approval_signature_data"),

        access=access,
        record_status="OPEN",
        is_closed=False,
        role="CONSULTANT",

        # BSC-style tracking
        opened_at=datetime.utcnow(),
        elapsed_days=0,

        action_by=get_username_for_audit(request, db=db),
        created_by_id=user.id,
        created_at=datetime.utcnow(),
        updated_at=datetime.utcnow(),
    )

    for i in range(1, 18):
        setattr(rec, f"q{i}", _pick_yna(form, f"q{i}"))

    db.add(rec)
    db.commit()
    db.refresh(rec)

    # ✅ optional photos (BSC-style: save after we have rec.id)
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

    return RedirectResponse(url=request.url_for("con_emergency_exits_index"), status_code=303)


@router.post("/emergency-exits/{rec_id}", name="con_emergency_exits_update")
async def con_emergency_exits_update(rec_id: int, request: Request, db: Session = Depends(get_db), user=Depends(get_current_consultant)):
    rec = db.query(EmergencyExitsChecklist).get(rec_id)
    if not rec:
        raise HTTPException(status_code=404, detail="Checklist not found")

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

    approval_status = _norm_approval(form.get("approval_status") or rec.approval_status or rec.status)
    rec.approval_status = approval_status
    rec.status = approval_status
    rec.approval_comments = _get("approval_comments")
    rec.approval_name = _get("approval_name")
    rec.approval_date = _parse_date(form.get("approval_date"))
    rec.approval_signature_data = _get("approval_signature_data")

    rec.access = (form.get("access") or rec.access or "PUBLIC").strip().upper()

    if not rec.role:
        rec.role = "CONSULTANT"
    if not rec.created_by_id:
        rec.created_by_id = user.id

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
    return RedirectResponse(url=request.url_for("con_emergency_exits_index"), status_code=303)


@router.get("/emergency-exits/{rec_id}/photo/{which}", name="con_emergency_exits_photo")
def con_emergency_exits_photo(rec_id: int, which: str, request: Request, db: Session = Depends(get_db)):
    user = _get_user_safe(request)
    me_id = getattr(user, "id", None)

    rec = db.query(EmergencyExitsChecklist).get(rec_id)
    if not rec:
        raise HTTPException(status_code=404, detail="Checklist not found")

    rec_role = (getattr(rec, "role", None) or "CONSULTANT").upper()
    rec_access = (getattr(rec, "access", None) or "PUBLIC").upper()
    owner_id = _owner_id(rec)

    # ✅ same access rules as list page
    if rec_role == "CONSULTANT":
        if rec_access == "PRIVATE" and owner_id not in (None, me_id):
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


@router.get("/emergency-exits/{rec_id}/export", response_class=FileResponse, name="con_emergency_exits_export")
def con_emergency_exits_export(rec_id: int, db: Session = Depends(get_db)):
    rec = db.query(EmergencyExitsChecklist).get(rec_id)
    if not rec:
        raise HTTPException(status_code=404, detail="Emergency exits checklist not found")

    out_path = export_emergency_exits_checklist_to_word(rec)
    filename = os.path.basename(out_path)

    return FileResponse(
        path=out_path,
        filename=filename,
        media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    )

# ---------------------------------------------------------------------------
# EXCAVATION / TRENCHES CHECKLIST
# ---------------------------------------------------------------------------

def _get_val(form, name: str) -> Optional[str]:
    v = (form.get(name) or "").strip()
    return v or None




@router.post("/excavation-trenches/{rec_id}/toggle", name="con_excavation_toggle")
def con_excavation_toggle(
    rec_id: int,
    request: Request,
    db: Session = Depends(get_db),
    user=Depends(get_current_consultant),
):
    """
    Toggle record OPEN/CLOSED for Excavation / Trenches Checklist.

    - When OPEN → set to CLOSED and freeze closed_at.
    - When CLOSED → set back to OPEN and clear closed_at.
    """
    rec = db.query(ExcavationTrenchesChecklist).get(rec_id)
    if not rec:
        raise HTTPException(status_code=404, detail="Checklist not found")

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

    return RedirectResponse(url=request.url_for("con_excavation_index"), status_code=303)


@router.get("/excavation-trenches", response_class=HTMLResponse, name="con_excavation_index")
def con_excavation_index(
    request: Request,
    db: Session = Depends(get_db),
    user=Depends(get_current_consultant),
):
    """
    Consultant view:
      - Consultant rows (CONSULTANT)
      - Contractor rows (CONTRACTOR, PUBLIC only)
    Calculates days_passed, and freezes when closed.
    """
    records = (
        db.query(ExcavationTrenchesChecklist)
        .order_by(ExcavationTrenchesChecklist.created_at.desc())
        .all()
    )

    today = date.today()
    consultant_rows = []
    contractor_rows = []

    for r in records:
        # intake date (prefer inspector_date; fallback created_at)
        intake = r.inspector_date or (r.created_at.date() if r.created_at else None)

        # freeze logic: if closed, use closed_at date as end date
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
        role_val = (r.role or "CONSULTANT").strip().upper()

        row = {
            "record": r,
            "intake_date": intake_str,
            "days_passed": days_passed,
            "action_by_name": getattr(r, "action_by", None),
            "record_status": rec_status,
            "access": access,
            "status": approval_status,  # keep consistent with list pill logic
            "role": role_val,
        }

        if role_val == "CONTRACTOR":
            if access == "PUBLIC":
                contractor_rows.append(row)
        else:
            consultant_rows.append(row)

    return templates.TemplateResponse(
        "consultant/hse/excavation_trenches_list.html",
        {
            "request": request,
            "user": _get_user_safe(request),
            "role": "consultant",
            "consultant_rows": consultant_rows,
            "contractor_rows": contractor_rows,
        },
    )


@router.get("/excavation-trenches/new", response_class=HTMLResponse, name="con_excavation_new")
def con_excavation_new(request: Request, user=Depends(get_current_consultant)):
    return templates.TemplateResponse(
        "consultant/hse/excavation_trenches_form.html",
        {
            "request": request,
            "record": None,
            "user": _get_user_safe(request),
            "role": "consultant",
        },
    )


@router.get("/excavation-trenches/{rec_id}", response_class=HTMLResponse, name="con_excavation_detail")
def con_excavation_detail(
    rec_id: int,
    request: Request,
    db: Session = Depends(get_db),
    user=Depends(get_current_consultant),
):
    rec = db.query(ExcavationTrenchesChecklist).get(rec_id)
    if not rec:
        raise HTTPException(status_code=404, detail="Excavation checklist not found")

    return templates.TemplateResponse(
        "consultant/hse/excavation_trenches_form.html",
        {
            "request": request,
            "record": rec,
            "user": _get_user_safe(request),
            "role": "consultant",
        },
    )


@router.post("/excavation-trenches/new", name="con_excavation_create")
async def con_excavation_create(
    request: Request,
    db: Session = Depends(get_db),
    user=Depends(get_current_consultant),
):
    form = await request.form()

    approval_status = (form.get("approval_status") or "UNDER_REVIEW").strip().upper()
    access = (form.get("access") or "PUBLIC").strip().upper()
    access = "PRIVATE" if access == "PRIVATE" else "PUBLIC"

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
        **{f"q{i}": _get_val(form, f"q{i}") for i in range(1, 54)},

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

        # ✅ approval (CMSC-style names)
        approval_status=approval_status,
        approval_comments=_get_val(form, "approval_comments"),
        approval_name=_get_val(form, "approval_name"),
        approval_date=_parse_date(form.get("approval_date")),
        approval_signature_data=_get_val(form, "approval_signature_data"),

        # ✅ meta
        access=access,
        record_status="OPEN",
        is_closed=False,
        closed_at=None,
        role="CONSULTANT",
        status=approval_status,  # keep legacy status in sync
        action_by=get_username_for_audit(request, db=db),

        created_at=datetime.utcnow(),
        updated_at=datetime.utcnow(),
        created_by_id=getattr(user, "id", None),
    )

    db.add(rec)
    db.commit()

    return RedirectResponse(url=request.url_for("con_excavation_index"), status_code=303)


@router.post("/excavation-trenches/{rec_id}", name="con_excavation_update")
async def con_excavation_update(
    rec_id: int,
    request: Request,
    db: Session = Depends(get_db),
    user=Depends(get_current_consultant),
):
    rec = db.query(ExcavationTrenchesChecklist).get(rec_id)
    if not rec:
        raise HTTPException(status_code=404, detail="Excavation checklist not found")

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
        setattr(rec, f"q{i}", _get_val(form, f"q{i}"))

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

    # ✅ approval (CMSC-style)
    approval_status = (form.get("approval_status") or rec.approval_status or "UNDER_REVIEW").strip().upper()
    rec.approval_status = approval_status
    rec.status = approval_status  # keep legacy status in sync
    rec.approval_comments = _get_val(form, "approval_comments")
    rec.approval_name = _get_val(form, "approval_name")
    rec.approval_date = _parse_date(form.get("approval_date"))
    rec.approval_signature_data = _get_val(form, "approval_signature_data")

    # ✅ access (consultant can flip)
    access = (form.get("access") or rec.access or "PUBLIC").strip().upper()
    rec.access = "PRIVATE" if access == "PRIVATE" else "PUBLIC"

    # ✅ ensure ownership stays set
    if not rec.created_by_id:
        rec.created_by_id = getattr(user, "id", None)
    if not rec.role:
        rec.role = "CONSULTANT"

    # audit
    rec.action_by = get_username_for_audit(request, db=db)
    rec.updated_at = datetime.utcnow()

    db.add(rec)
    db.commit()

    return RedirectResponse(url=request.url_for("con_excavation_index"), status_code=303)


@router.get("/excavation-trenches/{rec_id}/export", response_class=FileResponse, name="con_excavation_export")
def con_excavation_export(
    rec_id: int,
    db: Session = Depends(get_db),
    user=Depends(get_current_consultant),
):
    rec = db.query(ExcavationTrenchesChecklist).get(rec_id)
    if not rec:
        raise HTTPException(status_code=404, detail="Excavation checklist not found")

    out_path = export_excavation_trenches_checklist_to_word(rec)
    filename = out_path.split("/")[-1]

    return FileResponse(
        path=out_path,
        filename=filename,
        media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    )

# -----------------------------------------------
# Fire Alarm Equipment Inspection Checklist
# -----------------------------------------------

@router.get("/fire-alarm-equipment", response_class=HTMLResponse, name="con_fae_index")
def con_fae_index(request: Request, db: Session = Depends(get_db)):
    user = _get_user_safe(request)
    me_id = getattr(user, "id", None)

    records = (
        db.query(FireAlarmEquipmentChecklist)
        .order_by(FireAlarmEquipmentChecklist.created_at.desc())
        .all()
    )

    today = date.today()
    consultant_rows = []
    contractor_rows = []

    for ev in records:
        # Prefer checklist_date; fall back to created_at
        intake = ev.checklist_date or ev.created_at
        intake_date_obj = intake.date() if isinstance(intake, datetime) else intake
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

        if role == "CONSULTANT":
            # my PRIVATE + all PUBLIC; for old data (no owner) just show it
            if access == "PUBLIC" or owner_id in (None, me_id):
                consultant_rows.append(row)
        elif role == "CONTRACTOR":
            # only PUBLIC
            if access == "PUBLIC":
                contractor_rows.append(row)

    return templates.TemplateResponse(
        "consultant/hse/fae_list.html",
        {
            "request": request,
            "user": user,
            "role": "consultant",
            "consultant_rows": consultant_rows,
            "contractor_rows": contractor_rows,
        },
    )


@router.get("/fire-alarm-equipment/new", response_class=HTMLResponse, name="con_fae_new")
def con_fae_new(request: Request):
    return templates.TemplateResponse(
        "consultant/hse/fae_form.html",
        {"request": request, "record": None, "user": _get_user_safe(request), "role": "consultant"},
    )


@router.get("/fire-alarm-equipment/{rec_id}", response_class=HTMLResponse, name="con_fae_detail")
def con_fae_detail(rec_id: int, request: Request, db: Session = Depends(get_db)):
    rec = db.query(FireAlarmEquipmentChecklist).get(rec_id)
    if not rec:
        raise HTTPException(status_code=404, detail="Checklist not found")

    user = _get_user_safe(request)
    me_id = getattr(user, "id", None)

    # ✅ BSC PRIVATE visibility rule
    if (rec.access or "PUBLIC").upper() == "PRIVATE":
        if _owner_id(rec) not in (None, me_id):
            raise HTTPException(status_code=403, detail="Not allowed")

    return templates.TemplateResponse(
        "consultant/hse/fae_form.html",
        {"request": request, "record": rec, "user": user, "role": "consultant"},
    )


@router.post("/fire-alarm-equipment/new", name="con_fae_create")
async def con_fae_create(request: Request, db: Session = Depends(get_db)):
    form = await request.form()
    user = _get_user_safe(request)
    username = get_username_for_audit(request, db=db)

    def _get(name: str):
        v = (form.get(name) or "").strip()
        return v or None

    approval_status = (form.get("approval_status") or "UNDER_REVIEW").strip().upper()
    access = (form.get("access") or "PUBLIC").strip().upper()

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

        # Approval
        approval_status=approval_status,
        status=approval_status,
        approval_comments=_get("approval_comments"),
        approval_name=_get("approval_name"),
        approval_date=_parse_date(form.get("approval_date")),
        approval_signature_data=_get("approval_signature_data"),

        # Meta
        access=access,
        record_status="OPEN",
        role="CONSULTANT",
        created_at=datetime.utcnow(),
        action_by=username,
    )

    if user is not None:
        rec.user_id = getattr(user, "id", None)

    db.add(rec)
    db.commit()
    db.refresh(rec)  # ✅ need rec.id for photo path

    # ✅ save uploaded photos via shared helper (BSC pattern)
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

    return RedirectResponse(url=request.url_for("con_fae_index"), status_code=303)


@router.post("/fire-alarm-equipment/{rec_id}", name="con_fae_update")
async def con_fae_update(rec_id: int, request: Request, db: Session = Depends(get_db)):
    rec = db.query(FireAlarmEquipmentChecklist).get(rec_id)
    if not rec:
        raise HTTPException(status_code=404, detail="Checklist not found")

    user = _get_user_safe(request)
    me_id = getattr(user, "id", None)

    # ✅ BSC PRIVATE visibility rule
    if (rec.access or "PUBLIC").upper() == "PRIVATE":
        if _owner_id(rec) not in (None, me_id):
            raise HTTPException(status_code=403, detail="Not allowed")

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

    # Y/N/NA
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

    # ✅ Photo comments (BSC)
    rec.before_photo_comment = _get("before_photo_comment")
    rec.after_photo_comment = _get("after_photo_comment")

    # Approval
    approval_status = (form.get("approval_status") or rec.approval_status or "UNDER_REVIEW").strip().upper()
    rec.approval_status = approval_status
    rec.status = approval_status
    rec.approval_comments = _get("approval_comments")
    rec.approval_name = _get("approval_name")
    rec.approval_date = _parse_date(form.get("approval_date"))
    rec.approval_signature_data = _get("approval_signature_data")

    # Access
    access = form.get("access")
    if access:
        rec.access = access.strip().upper()

    # ✅ uploads (overwrite only if new file provided) — BSC pattern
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
    return RedirectResponse(url=request.url_for("con_fae_index"), status_code=303)


@router.get("/fire-alarm-equipment/{rec_id}/photo/{which}", name="con_fae_photo")
def con_fae_photo(rec_id: int, which: str, request: Request, db: Session = Depends(get_db)):
    user = _get_user_safe(request)
    me_id = getattr(user, "id", None)

    rec = db.query(FireAlarmEquipmentChecklist).get(rec_id)
    if not rec:
        raise HTTPException(status_code=404, detail="Checklist not found")

    rec_role = (rec.role or "CONSULTANT").upper()
    rec_access = (rec.access or "PUBLIC").upper()
    owner_id = _owner_id(rec)

    # ✅ same access rules as list page (BSC)
    if rec_role == "CONSULTANT":
        if rec_access == "PRIVATE" and owner_id not in (None, me_id):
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


@router.post("/fire-alarm-equipment/{rec_id}/toggle", name="con_fae_toggle")
def con_fae_toggle(rec_id: int, request: Request, db: Session = Depends(get_db)):
    rec = db.query(FireAlarmEquipmentChecklist).get(rec_id)
    if not rec:
        raise HTTPException(status_code=404, detail="Checklist not found")

    now = datetime.now(timezone.utc)

    # Determine the "start" date for counting (prefer checklist_date, else created_at)
    start_dt = rec.created_at
    if rec.checklist_date:
        start_dt = datetime(rec.checklist_date.year, rec.checklist_date.month, rec.checklist_date.day, tzinfo=timezone.utc)
    else:
        if start_dt and getattr(start_dt, "tzinfo", None) is None:
            start_dt = start_dt.replace(tzinfo=timezone.utc)

    if rec.elapsed_days is None:
        rec.elapsed_days = 0

    if rec.is_closed or (rec.record_status or "").upper() == "CLOSED":
        # ✅ CLOSED -> OPEN
        rec.is_closed = False
        rec.record_status = "OPEN"
        rec.closed_at = None
        rec.opened_at = now
    else:
        # ✅ OPEN -> CLOSED: add only days since opened_at (or since start on first cycle)
        opened_at = getattr(rec, "opened_at", None)
        if opened_at:
            if getattr(opened_at, "tzinfo", None) is None:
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

    rec.updated_at = now
    rec.action_by = get_username_for_audit(request, db=db)
    db.add(rec)
    db.commit()

    return RedirectResponse(url=request.url_for("con_fae_index"), status_code=303)


@router.get("/fire-alarm-equipment/{rec_id}/export", response_class=FileResponse, name="con_fae_export")
def con_fae_export(rec_id: int, db: Session = Depends(get_db)):
    rec = db.query(FireAlarmEquipmentChecklist).get(rec_id)
    if not rec:
        raise HTTPException(status_code=404, detail="Checklist not found")

    out_path = export_fire_alarm_equipment_checklist_to_word(rec)
    fn = os.path.basename(out_path)
    return FileResponse(
        path=out_path,
        filename=fn,
        media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    )
# ---------------------------------------------------------------------------
# FIXED CRANES CHECKLIST
# ---------------------------------------------------------------------------

@router.post("/fixed-cranes/{rec_id}/toggle", name="con_fixed_crane_toggle")
def con_fixed_crane_toggle(rec_id: int, request: Request, db: Session = Depends(get_db), user=Depends(get_current_consultant)):
    rec = db.query(FixedCraneChecklist).get(rec_id)
    if not rec:
        raise HTTPException(status_code=404, detail="Checklist not found")

    now = datetime.now(timezone.utc)

    # BSC: choose start baseline (inspection_date else created_at)
    start_dt = rec.created_at
    if rec.inspection_date:
        start_dt = datetime(rec.inspection_date.year, rec.inspection_date.month, rec.inspection_date.day, tzinfo=timezone.utc)
    else:
        if start_dt and start_dt.tzinfo is None:
            start_dt = start_dt.replace(tzinfo=timezone.utc)

    if rec.elapsed_days is None:
        rec.elapsed_days = 0

    if rec.is_closed:
        # CLOSED -> OPEN
        rec.is_closed = False
        rec.record_status = "OPEN"
        rec.closed_at = None
        rec.opened_at = now
    else:
        # OPEN -> CLOSED: accumulate only open-days since opened_at (or start_dt first cycle)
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

    rec.updated_at = now
    rec.action_by = get_username_for_audit(request, db=db)
    db.add(rec)
    db.commit()

    return RedirectResponse(url=request.url_for("con_fixed_crane_index"), status_code=303)


@router.get("/fixed-cranes", response_class=HTMLResponse, name="con_fixed_crane_index")
def con_fixed_crane_index(request: Request, db: Session = Depends(get_db), user=Depends(get_current_consultant)):
    user_obj = _get_user_safe(request)
    me_id = getattr(user_obj, "id", None)

    records = db.query(FixedCraneChecklist).order_by(FixedCraneChecklist.created_at.desc()).all()

    today = date.today()
    consultant_rows = []
    contractor_rows = []

    for ev in records:
        intake = ev.inspection_date or ev.created_at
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

        if role == "CONSULTANT":
            if access == "PUBLIC" or owner_id in (None, me_id):
                consultant_rows.append(row)
        else:
            if access == "PUBLIC":
                contractor_rows.append(row)

    return templates.TemplateResponse(
        "consultant/hse/fixed_cranes_list.html",
        {
            "request": request,
            "user": user_obj,
            "role": "consultant",
            "consultant_rows": consultant_rows,
            "contractor_rows": contractor_rows,
        },
    )


@router.get("/fixed-cranes/new", response_class=HTMLResponse, name="con_fixed_crane_new")
def con_fixed_crane_new(
    request: Request,
    user=Depends(get_current_consultant),
):
    return templates.TemplateResponse(
        "consultant/hse/fixed_cranes_form.html",
        {"request": request, "record": None, "user": _get_user_safe(request), "role": "consultant"},
    )


@router.get("/fixed-cranes/{rec_id}/photo/{which}", name="con_fixed_crane_photo")
def con_fixed_crane_photo(rec_id: int, which: str, request: Request, db: Session = Depends(get_db)):
    user = _get_user_safe(request)
    me_id = getattr(user, "id", None)

    rec = db.query(FixedCraneChecklist).get(rec_id)
    if not rec:
        raise HTTPException(status_code=404, detail="Checklist not found")

    rec_role = (rec.role or "CONSULTANT").upper()
    rec_access = (rec.access or "PUBLIC").upper()
    owner_id = _owner_id(rec)

    if rec_role == "CONSULTANT":
        if rec_access == "PRIVATE" and owner_id not in (None, me_id):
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

@router.get("/fixed-cranes/{rec_id}", response_class=HTMLResponse, name="con_fixed_crane_detail")
def con_fixed_crane_detail(
    rec_id: int,
    request: Request,
    db: Session = Depends(get_db),
    user=Depends(get_current_consultant),
):
    rec = db.query(FixedCraneChecklist).get(rec_id)
    if not rec:
        raise HTTPException(status_code=404, detail="Checklist not found")

    def _owner_id(r: FixedCraneChecklist) -> int | None:
        return getattr(r, "created_by_id", None) or getattr(r, "user_id", None)

    # PRIVATE visibility rule
    me = request.session.get("user_id")
    owner_id = _owner_id(rec)
    if (rec.access or "PUBLIC").upper() == "PRIVATE" and owner_id and me and owner_id != me:
        raise HTTPException(status_code=403, detail="Not allowed")

    return templates.TemplateResponse(
        "consultant/hse/fixed_cranes_form.html",
        {"request": request, "record": rec, "user": _get_user_safe(request), "role": "consultant"},
    )


@router.post("/fixed-cranes/new", name="con_fixed_crane_create")
async def con_fixed_crane_create(
    request: Request,
    db: Session = Depends(get_db),
    user=Depends(get_current_consultant),
):
    form = await request.form()
    username = get_username_for_audit(request, db=db)

    def _get(name: str) -> Optional[str]:
        v = (form.get(name) or "").strip()
        return v or None

    approval_status = (form.get("approval_status") or "UNDER_REVIEW").strip().upper()
    access = (form.get("access") or "PUBLIC").strip().upper()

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

        # Approval (consultant)
        approval_status=approval_status,
        status=approval_status,
        approval_comments=_get("approval_comments"),
        approval_name=_get("approval_name"),
        approval_date=_parse_date(form.get("approval_date")),
        approval_signature_data=_get("approval_signature_data"),

        # Meta
        access=access,
        record_status="OPEN",
        is_closed=False,
        role="CONSULTANT",
        status_text="Under Review" if hasattr(FixedCraneChecklist, "status_text") else None,  # ignore if not in model

        created_at=datetime.utcnow(),
        action_by=username,
    )

    # ✅ Ownership (BSC style: use user object id)
    if user is not None:
        rec.user_id = getattr(user, "id", None)
        # If you still keep created_by_id in this module, set it too:
        if hasattr(rec, "created_by_id"):
            rec.created_by_id = getattr(user, "id", None)

    db.add(rec)
    db.commit()
    db.refresh(rec)  # ✅ ensure rec.id exists for file path

    # ✅ Save uploaded photos (filesystem) + store relative path in DB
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

    return RedirectResponse(url=request.url_for("con_fixed_crane_index"), status_code=303)


@router.post("/fixed-cranes/{rec_id}", name="con_fixed_crane_update")
async def con_fixed_crane_update(
    rec_id: int,
    request: Request,
    db: Session = Depends(get_db),
    user=Depends(get_current_consultant),
):
    rec = db.query(FixedCraneChecklist).get(rec_id)
    if not rec:
        raise HTTPException(status_code=404, detail="Checklist not found")

    # ✅ Same “PRIVATE visibility rule” as your list page, but using _owner_id helper
    current_user = _get_user_safe(request)
    me_id = getattr(current_user, "id", None)
    if (rec.access or "PUBLIC").upper() == "PRIVATE":
        owner_id = _owner_id(rec)
        if owner_id not in (None, me_id):
            raise HTTPException(status_code=403, detail="Not allowed")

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

    # Approval
    approval_status = (form.get("approval_status") or rec.approval_status or "UNDER_REVIEW").strip().upper()
    rec.approval_status = approval_status
    rec.status = approval_status
    rec.approval_comments = _get("approval_comments")
    rec.approval_name = _get("approval_name")
    rec.approval_date = _parse_date(form.get("approval_date"))
    rec.approval_signature_data = _get("approval_signature_data")

    # Access
    access = form.get("access")
    if access:
        rec.access = access.strip().upper()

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

    return RedirectResponse(url=request.url_for("con_fixed_crane_index"), status_code=303)



@router.get("/fixed-cranes/{rec_id}/export", response_class=FileResponse, name="con_fixed_crane_export")
def con_fixed_crane_export(
    rec_id: int,
    db: Session = Depends(get_db),
    user=Depends(get_current_consultant),
):
    rec = db.query(FixedCraneChecklist).get(rec_id)
    if not rec:
        raise HTTPException(status_code=404, detail="Checklist not found")

    out_path = export_fixed_crane_checklist_to_word(rec)
    filename = os.path.basename(out_path)

    return FileResponse(
        path=out_path,
        filename=filename,
        media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    )

# ----------------------- FORKLIFT CHECKLIST -----------------------



@router.get("/forklifts", response_class=HTMLResponse, name="con_forklift_index")
def con_forklift_index(request: Request, db: Session = Depends(get_db)):
    user = _get_user_safe(request)
    me_id = getattr(user, "id", None)

    records = (
        db.query(ForkliftChecklist)
        .order_by(ForkliftChecklist.created_at.desc())
        .all()
    )

    today = date.today()
    consultant_rows = []
    contractor_rows = []

    for ev in records:
        # Prefer inspection_date; fall back to created_at
        intake = ev.inspection_date or ev.created_at
        if isinstance(intake, datetime):
            intake_date_obj = intake.date()
        else:
            intake_date_obj = intake  # date or None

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
            "status": (ev.approval_status or ev.status or "UNDER_REVIEW"),
            "role": (ev.role or "CONSULTANT").upper(),
        }

        role = row["role"]
        access = row["access"]
        owner_id = _owner_id(ev)

        if role == "CONSULTANT":
            # my PRIVATE + all PUBLIC; for old data (no owner) just show it
            if access == "PUBLIC" or owner_id in (None, me_id):
                consultant_rows.append(row)
        elif role == "CONTRACTOR":
            # consultant sees contractor PUBLIC only
            if access == "PUBLIC":
                contractor_rows.append(row)

    return templates.TemplateResponse(
        "consultant/hse/forklift_list.html",
        {
            "request": request,
            "user": user,
            "role": "consultant",
            "consultant_rows": consultant_rows,
            "contractor_rows": contractor_rows,
        },
    )


@router.post("/forklifts/{check_id}/toggle", name="con_forklift_toggle")
def con_forklift_toggle(
    check_id: int,
    request: Request,
    db: Session = Depends(get_db),
    user=Depends(get_current_consultant),
):
    rec = db.query(ForkliftChecklist).get(check_id)
    if not rec:
        raise HTTPException(status_code=404, detail="Checklist not found")

    now = datetime.now(timezone.utc)

    # Determine start (prefer inspection_date else created_at)
    start_dt = rec.created_at
    if rec.inspection_date:
        start_dt = datetime(
            rec.inspection_date.year,
            rec.inspection_date.month,
            rec.inspection_date.day,
            tzinfo=timezone.utc,
        )
    else:
        if start_dt and start_dt.tzinfo is None:
            start_dt = start_dt.replace(tzinfo=timezone.utc)

    if rec.elapsed_days is None:
        rec.elapsed_days = 0

    if rec.is_closed:
        # ✅ CLOSED -> OPEN
        rec.is_closed = False
        rec.record_status = "OPEN"
        rec.closed_at = None
        rec.opened_at = now
    else:
        # ✅ OPEN -> CLOSED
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

    rec.updated_at = now
    rec.action_by = get_username_for_audit(request, db=db)

    db.add(rec)
    db.commit()

    return RedirectResponse(url=request.url_for("con_forklift_index"), status_code=303)





@router.get("/forklifts/new", response_class=HTMLResponse, name="con_forklift_new")
def con_forklift_new(request: Request):
    return templates.TemplateResponse(
        "consultant/hse/forklift_form.html",
        {
            "request": request,
            "record": None,          # Fire-alarm style uses "record"
            "checklist": None,       # Your older forklift form used "checklist"
            "user": _get_user_safe(request),
            "role": "consultant",
        },
    )


@router.get("/forklifts/{check_id}", response_class=HTMLResponse, name="con_forklift_detail")
def con_forklift_detail(check_id: int, request: Request, db: Session = Depends(get_db)):
    ck = db.query(ForkliftChecklist).get(check_id)
    if not ck:
        raise HTTPException(status_code=404, detail="Checklist not found")

    return templates.TemplateResponse(
        "consultant/hse/forklift_form.html",
        {
            "request": request,
            "record": ck,            # Fire-alarm style uses "record"
            "checklist": ck,         # Keep compatibility if template still references checklist
            "user": _get_user_safe(request),
            "role": "consultant",
        },
    )


@router.post("/forklifts/new", name="con_forklift_create")
async def con_forklift_create(request: Request, db: Session = Depends(get_db)):
    form = await request.form()
    user = _get_user_safe(request)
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

        # Photos (BSC)
        before_photo_comment=form.get("before_photo_comment") or None,
        after_photo_comment=form.get("after_photo_comment") or None,

        # HSSE approval (BSC style)
        approval_status=(form.get("approval_status") or "UNDER_REVIEW").upper(),
        approval_comments=form.get("approval_comments") or None,
        approval_name=form.get("approval_name") or (getattr(user, "name", None) if user else None),
        approval_date=_get_date(form, "approval_date"),
        approval_signature_data=form.get("approval_signature_data") or None,

        # Meta (BSC defaults)
        access=(form.get("access") or "PUBLIC").upper(),
        record_status="OPEN",
        role="CONSULTANT",
        status="Under Review",
        action_by=username,
        created_at=datetime.utcnow(),

        # Open/close aware fields (BSC)
        elapsed_days=0,
        opened_at=now,
        is_closed=False,
        closed_at=None,
    )

    # Ownership (BSC)
    if user is not None:
        rec.user_id = getattr(user, "id", None)

    db.add(rec)
    db.commit()
    db.refresh(rec)

    # ✅ Save uploaded photos (BSC helper)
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

    return RedirectResponse(url=request.url_for("con_forklift_index"), status_code=303)


@router.post("/forklifts/{check_id}", name="con_forklift_update")
async def con_forklift_update(check_id: int, request: Request, db: Session = Depends(get_db)):
    rec = db.query(ForkliftChecklist).get(check_id)
    if not rec:
        raise HTTPException(status_code=404, detail="Checklist not found")

    form = await request.form()
    user = _get_user_safe(request)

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

    # HSSE approval (consultant can edit)
    rec.approval_status = (form.get("approval_status") or rec.approval_status or "UNDER_REVIEW").upper()
    rec.approval_comments = form.get("approval_comments") or None
    rec.approval_name = form.get("approval_name") or (getattr(user, "name", None) if user else None)
    rec.approval_date = _get_date(form, "approval_date")
    rec.approval_signature_data = form.get("approval_signature_data") or rec.approval_signature_data

    # Access (consultant can set)
    access = form.get("access")
    if access:
        rec.access = access.upper()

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

    return RedirectResponse(url=request.url_for("con_forklift_index"), status_code=303)



@router.get("/forklifts/{check_id}/export", response_class=FileResponse, name="con_forklift_export")
def con_forklift_export(check_id: int, db: Session = Depends(get_db)):
    ck = db.query(ForkliftChecklist).get(check_id)
    if not ck:
        raise HTTPException(status_code=404, detail="Checklist not found")

    out = export_forklift_checklist_to_word(ck)
    return FileResponse(
        path=out,
        filename=out.split("/")[-1],
        media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    )


@router.get("/forklifts/{check_id}/photo/{which}", name="con_forklift_photo")
def con_forklift_photo(check_id: int, which: str, request: Request, db: Session = Depends(get_db)):
    user = _get_user_safe(request)
    me_id = getattr(user, "id", None)

    rec = db.query(ForkliftChecklist).get(check_id)
    if not rec:
        raise HTTPException(status_code=404, detail="Checklist not found")

    rec_role = (rec.role or "CONSULTANT").upper()
    rec_access = (rec.access or "PUBLIC").upper()
    owner_id = _owner_id(rec)

    # ✅ same access rules as the list page
    if rec_role == "CONSULTANT":
        if rec_access == "PRIVATE" and owner_id not in (None, me_id):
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

@router.post("/housekeeping/{rec_id}/toggle", name="con_housekeeping_toggle")
def con_housekeeping_toggle(
    rec_id: int,
    request: Request,
    db: Session = Depends(get_db),
    user=Depends(get_current_consultant),
):
    rec = db.query(HousekeepingChecklist).get(rec_id)
    if not rec:
        raise HTTPException(status_code=404, detail="Checklist not found")

    # visibility rule must match list rule (PRIVATE only to owner)
    me_id = request.session.get("user_id")
    if (rec.access or "PUBLIC").upper() == "PRIVATE":
        owner_id = _owner_id(rec)
        if owner_id not in (None, me_id):
            raise HTTPException(status_code=403, detail="Not allowed")

    now = datetime.now(timezone.utc)

    # determine fallback "start" (inspection_date at midnight UTC, else created_at)
    start_dt = rec.created_at
    if rec.inspection_date:
        start_dt = datetime(
            rec.inspection_date.year, rec.inspection_date.month, rec.inspection_date.day,
            tzinfo=timezone.utc
        )
    else:
        if start_dt and start_dt.tzinfo is None:
            start_dt = start_dt.replace(tzinfo=timezone.utc)

    if rec.elapsed_days is None:
        rec.elapsed_days = 0

    if rec.is_closed:
        # ✅ CLOSED -> OPEN
        rec.is_closed = False
        rec.record_status = "OPEN"
        rec.closed_at = None
        rec.opened_at = now
    else:
        # ✅ OPEN -> CLOSED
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

    rec.updated_at = now
    rec.action_by = get_username_for_audit(request, db=db)
    db.add(rec)
    db.commit()

    return RedirectResponse(url=request.url_for("con_housekeeping_index"), status_code=303)


@router.get("/housekeeping", response_class=HTMLResponse, name="con_housekeeping_index")
def con_housekeeping_index(
    request: Request,
    db: Session = Depends(get_db),
    user=Depends(get_current_consultant),
):
    user_obj = _get_user_safe(request)
    me_id = getattr(user_obj, "id", None) or request.session.get("user_id")

    records = (
        db.query(HousekeepingChecklist)
        .order_by(HousekeepingChecklist.created_at.desc())
        .all()
    )

    today = date.today()
    consultant_rows = []
    contractor_rows = []

    for ev in records:
        # Prefer inspection_date; fallback created_at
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

        role_val = row["role"]
        access_val = row["access"]
        owner_id = _owner_id(ev)

        if role_val == "CONSULTANT":
            # my PRIVATE + all PUBLIC (same as BSC)
            if access_val == "PUBLIC" or owner_id in (None, me_id):
                consultant_rows.append(row)
        else:
            # contractor records: consultant sees only PUBLIC (same as BSC list split)
            if access_val == "PUBLIC":
                contractor_rows.append(row)

    return templates.TemplateResponse(
        "consultant/hse/housekeeping_list.html",
        {
            "request": request,
            "user": user_obj,
            "role": "consultant",
            "consultant_rows": consultant_rows,
            "contractor_rows": contractor_rows,
        },
    )


@router.get("/housekeeping/new", response_class=HTMLResponse, name="con_housekeeping_new")
def con_housekeeping_new(request: Request, user=Depends(get_current_consultant)):
    return templates.TemplateResponse(
        "consultant/hse/housekeeping_form.html",
        {
            "request": request,
            "record": None,
            "user": _get_user_safe(request),
            "role": "consultant",
        },
    )


@router.get("/housekeeping/{rec_id}", response_class=HTMLResponse, name="con_housekeeping_detail")
def con_housekeeping_detail(
    rec_id: int,
    request: Request,
    db: Session = Depends(get_db),
    user=Depends(get_current_consultant),
):
    rec = db.query(HousekeepingChecklist).get(rec_id)
    if not rec:
        raise HTTPException(status_code=404, detail="Checklist not found")

    # PRIVATE visibility rule
    me = request.session.get("user_id")
    if (rec.access or "PUBLIC").upper() == "PRIVATE" and rec.user_id and me and rec.user_id != me:
        raise HTTPException(status_code=403, detail="Not allowed")

    return templates.TemplateResponse(
        "consultant/hse/housekeeping_form.html",
        {
            "request": request,
            "record": rec,
            "user": _get_user_safe(request),
            "role": "consultant",
        },
    )


@router.post("/housekeeping/new", name="con_housekeeping_create")
async def con_housekeeping_create(request: Request, db: Session = Depends(get_db), user=Depends(get_current_consultant)):
    form = await request.form()

    def _get(name: str):
        v = (form.get(name) or "").strip()
        return v or None

    approval_status = (form.get("approval_status") or "UNDER_REVIEW").strip().upper()
    access = (form.get("access") or "PUBLIC").strip().upper()

    rec = HousekeepingChecklist(
        sector=_get("sector"),
        wds_cbu=_get("wds_cbu"),
        site=_get("site"),
        supervision=_get("supervision"),
        operator=_get("operator"),
        address=_get("address"),
        crew_total=_get_int(form, "crew_total"),
        inspection_date=_get_date(form, "inspection_date"),

        **{f"q{i}": _get_choice(form, f"q{i}") for i in range(1, 12)},

        inspector_name=_get("inspector_name"),
        inspector_title=_get("inspector_title"),
        inspector_signature_data=_get("inspector_signature_data"),
        inspector_date=_get_date(form, "inspector_date"),

        site_resp_name=_get("site_resp_name"),
        site_resp_title=_get("site_resp_title"),
        site_resp_signature_data=_get("site_resp_signature_data"),
        site_resp_date=_get_date(form, "site_resp_date"),

        # ✅ Photo comments
        before_photo_comment=_get("before_photo_comment"),
        after_photo_comment=_get("after_photo_comment"),

        approval_status=approval_status,
        status=approval_status,
        approval_comments=_get("approval_comments"),
        approval_name=_get("approval_name"),
        approval_date=_get_date(form, "approval_date"),
        approval_signature_data=_get("approval_signature_data"),

        access=access,
        record_status="OPEN",
        is_closed=False,
        role="CONSULTANT",

        user_id=request.session.get("user_id"),
        action_by=get_username_for_audit(request, db=db),
        created_at=datetime.utcnow(),
    )

    db.add(rec)
    db.commit()
    db.refresh(rec)  # ✅ need rec.id

    # ✅ save uploaded photos (BSC pattern)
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

    return RedirectResponse(url=request.url_for("con_housekeeping_index"), status_code=303)


@router.post("/housekeeping/{rec_id}", name="con_housekeeping_update")
async def con_housekeeping_update(rec_id: int, request: Request, db: Session = Depends(get_db), user=Depends(get_current_consultant)):
    rec = db.query(HousekeepingChecklist).get(rec_id)
    if not rec:
        raise HTTPException(status_code=404, detail="Checklist not found")

    # PRIVATE visibility (same as list)
    me_id = request.session.get("user_id")
    if (rec.access or "PUBLIC").upper() == "PRIVATE":
        owner_id = _owner_id(rec)
        if owner_id not in (None, me_id):
            raise HTTPException(status_code=403, detail="Not allowed")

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
    rec.crew_total = _get_int(form, "crew_total")
    rec.inspection_date = _get_date(form, "inspection_date")

    for i in range(1, 12):
        setattr(rec, f"q{i}", _get_choice(form, f"q{i}"))

    rec.inspector_name = _get("inspector_name")
    rec.inspector_title = _get("inspector_title")
    rec.inspector_signature_data = _get("inspector_signature_data")
    rec.inspector_date = _get_date(form, "inspector_date")

    rec.site_resp_name = _get("site_resp_name")
    rec.site_resp_title = _get("site_resp_title")
    rec.site_resp_signature_data = _get("site_resp_signature_data")
    rec.site_resp_date = _get_date(form, "site_resp_date")

    # ✅ photo comments
    rec.before_photo_comment = _get("before_photo_comment")
    rec.after_photo_comment = _get("after_photo_comment")

    approval_status = (form.get("approval_status") or rec.approval_status or "UNDER_REVIEW").strip().upper()
    rec.approval_status = approval_status
    rec.status = approval_status
    rec.approval_comments = _get("approval_comments")
    rec.approval_name = _get("approval_name")
    rec.approval_date = _get_date(form, "approval_date")
    rec.approval_signature_data = _get("approval_signature_data")

    rec.access = (form.get("access") or rec.access or "PUBLIC").strip().upper()

    # ✅ uploads (BSC overwrite only if new file)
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
    return RedirectResponse(url=request.url_for("con_housekeeping_index"), status_code=303)


@router.get("/housekeeping/{rec_id}/export", response_class=FileResponse, name="con_housekeeping_export")
def con_housekeeping_export(
    rec_id: int,
    db: Session = Depends(get_db),
    user=Depends(get_current_consultant),
):
    rec = db.query(HousekeepingChecklist).get(rec_id)
    if not rec:
        raise HTTPException(status_code=404, detail="Checklist not found")

    out_path = export_housekeeping_checklist_to_word(rec)
    filename = os.path.basename(out_path)

    return FileResponse(
        path=out_path,
        filename=filename,
        media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    )


@router.get("/housekeeping/{rec_id}/photo/{which}", name="con_housekeeping_photo")
def con_housekeeping_photo(rec_id: int, which: str, request: Request, db: Session = Depends(get_db)):
    user_obj = _get_user_safe(request)
    me_id = getattr(user_obj, "id", None) or request.session.get("user_id")

    rec = db.query(HousekeepingChecklist).get(rec_id)
    if not rec:
        raise HTTPException(status_code=404, detail="Checklist not found")

    rec_role = (rec.role or "CONSULTANT").upper()
    rec_access = (rec.access or "PUBLIC").upper()
    owner_id = _owner_id(rec)

    # ✅ same as list rules
    if rec_role == "CONSULTANT":
        if rec_access == "PRIVATE" and owner_id not in (None, me_id):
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

# ----------------------- LABORATORY SAFETY CHECKLIST -----------------------

@router.get("/laboratory", response_class=HTMLResponse, name="con_laboratory_index")
def con_laboratory_index(request: Request, db: Session = Depends(get_db)):
    user = _get_user_safe(request)
    owner_id = getattr(user, "id", None)

    recs = (
        db.query(LaboratoryChecklist)
        .order_by(LaboratoryChecklist.created_at.desc())
        .all()
    )

    today = date.today()
    consultant_rows = []
    contractor_rows = []

    for ev in recs:
        # Prefer inspection_date; fall back to created_at
        intake = ev.inspection_date or ev.created_at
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
                # fallback for older rows missing opened_at
                fallback_start = ev.inspection_date or (ev.created_at.date() if getattr(ev, "created_at", None) else None)
                if fallback_start:
                    open_days = (today - fallback_start).days

        if open_days < 0:
            open_days = 0

        days_passed = elapsed + open_days if (elapsed is not None) else (open_days if open_days else None)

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
        owner_id = _owner_id(ev)  # ✅ supports user_id OR created_by_id

        if role == "CONSULTANT":
            # my PRIVATE + all PUBLIC; for old data (no owner) show it
            if access == "PUBLIC" or owner_id in (None, owner_id):
                consultant_rows.append(row)
        elif role == "CONTRACTOR":
            # only PUBLIC
            if access == "PUBLIC":
                contractor_rows.append(row)

    return templates.TemplateResponse(
        "consultant/hse/laboratory_list.html",
        {
            "request": request,
            "user": user,
            "role": "consultant",
            "consultant_rows": consultant_rows,
            "contractor_rows": contractor_rows,
        },
    )


@router.get("/laboratory/new", response_class=HTMLResponse, name="con_laboratory_new")
def con_laboratory_new(request: Request):
    return templates.TemplateResponse(
        "consultant/hse/laboratory_form.html",
        {"request": request, "record": None, "user": _get_user_safe(request), "role": "consultant"},
    )


@router.get("/laboratory/{check_id}", response_class=HTMLResponse, name="con_laboratory_detail")
def con_laboratory_detail(check_id: int, request: Request, db: Session = Depends(get_db)):
    rec = db.query(LaboratoryChecklist).get(check_id)
    if not rec:
        raise HTTPException(status_code=404, detail="Checklist not found")

    user = _get_user_safe(request)
    me_id = getattr(user, "id", None)

    rec_role = (rec.role or "CONSULTANT").upper()
    rec_access = (rec.access or "PUBLIC").upper()
    owner_id = _owner_id(rec)

    # Block viewing PRIVATE consultant records that aren't mine
    if rec_role == "CONSULTANT" and rec_access == "PRIVATE" and owner_id not in (None, me_id):
        raise HTTPException(status_code=403, detail="Not allowed")

    return templates.TemplateResponse(
        "consultant/hse/laboratory_form.html",
        {"request": request, "record": rec, "user": user, "role": "consultant"},
    )


@router.post("/laboratory/new", name="con_laboratory_create")
async def con_laboratory_create(request: Request, db: Session = Depends(get_db)):
    form = await request.form()
    user = _get_user_safe(request)
    me_id = getattr(user, "id", None)
    username = get_username_for_audit(request, db=db)

    access = (form.get("access") or "PUBLIC").upper()
    access = "PRIVATE" if access == "PRIVATE" else "PUBLIC"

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

        # HSSE approval (consultant side)
        approval_status=form.get("approval_status") or None,
        approval_comments=form.get("approval_comments") or None,
        approval_name=form.get("approval_name") or None,
        approval_date=_get_date(form, "approval_date"),
        approval_signature_data=form.get("approval_signature_data") or None,

        # meta
        access=access,
        record_status="OPEN",
        role="CONSULTANT",
        status="Under Review",
        created_at=datetime.utcnow(),
        action_by=username,

        # ✅ BSC elapsed-days defaults
        elapsed_days=0,
        opened_at=datetime.now(timezone.utc),
        is_closed=False,
        closed_at=None,

        user_id=me_id,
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

    return RedirectResponse(url=request.url_for("con_laboratory_index"), status_code=303)


@router.post("/laboratory/{check_id}", name="con_laboratory_update")
async def con_laboratory_update(check_id: int, request: Request, db: Session = Depends(get_db)):
    rec = db.query(LaboratoryChecklist).get(check_id)
    if not rec:
        raise HTTPException(status_code=404, detail="Checklist not found")

    user = _get_user_safe(request)
    me_id = getattr(user, "id", None)

    rec_role = (rec.role or "CONSULTANT").upper()
    rec_access = (rec.access or "PUBLIC").upper()
    owner_id = _owner_id(rec)

    # Block updating PRIVATE consultant records that aren't mine
    if rec_role == "CONSULTANT" and rec_access == "PRIVATE" and owner_id not in (None, me_id):
        raise HTTPException(status_code=403, detail="Not allowed")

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

    # HSSE approval updates
    rec.approval_status = form.get("approval_status") or None
    rec.approval_comments = form.get("approval_comments") or None
    rec.approval_name = form.get("approval_name") or None
    rec.approval_date = _get_date(form, "approval_date")
    rec.approval_signature_data = form.get("approval_signature_data") or None

    # access
    access = form.get("access")
    if access:
        rec.access = "PRIVATE" if access.upper() == "PRIVATE" else "PUBLIC"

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
    return RedirectResponse(url=request.url_for("con_laboratory_index"), status_code=303)


@router.get("/laboratory/{rec_id}/photo/{which}", name="con_laboratory_photo")
def con_laboratory_photo(rec_id: int, which: str, request: Request, db: Session = Depends(get_db)):
    user = _get_user_safe(request)
    me_id = getattr(user, "id", None)

    rec = db.query(LaboratoryChecklist).get(rec_id)
    if not rec:
        raise HTTPException(status_code=404, detail="Checklist not found")

    rec_role = (rec.role or "CONSULTANT").upper()
    rec_access = (rec.access or "PUBLIC").upper()
    owner_id = _owner_id(rec)

    # ✅ same access rules as list page
    if rec_role == "CONSULTANT":
        if rec_access == "PRIVATE" and owner_id not in (None, me_id):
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


@router.post("/laboratory/{rec_id}/toggle", name="con_laboratory_toggle")
def con_laboratory_toggle(rec_id: int, request: Request, db: Session = Depends(get_db)):
    rec = db.query(LaboratoryChecklist).get(rec_id)
    if not rec:
        raise HTTPException(status_code=404, detail="Checklist not found")

    user = _get_user_safe(request)
    me_id = getattr(user, "id", None)

    # PRIVATE visibility rule (consultant side)
    if (rec.access or "PUBLIC").upper() == "PRIVATE" and _owner_id(rec) not in (None, me_id):
        raise HTTPException(status_code=403, detail="Not allowed")

    now = datetime.now(timezone.utc)

    # Determine start date (prefer inspection_date else created_at)
    start_dt = rec.created_at
    if rec.inspection_date:
        d = rec.inspection_date
        start_dt = datetime(d.year, d.month, d.day, tzinfo=timezone.utc)
    else:
        if start_dt and start_dt.tzinfo is None:
            start_dt = start_dt.replace(tzinfo=timezone.utc)

    # elapsed_days = accumulated open-days so far
    if rec.elapsed_days is None:
        rec.elapsed_days = 0

    if rec.is_closed:
        # ✅ CLOSED -> OPEN: restart counting from now
        rec.is_closed = False
        rec.record_status = "OPEN"
        rec.closed_at = None
        rec.opened_at = now
    else:
        # ✅ OPEN -> CLOSED: add only days since opened_at (or start_dt if never opened_at)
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

    rec.updated_at = now
    rec.action_by = get_username_for_audit(request, db=db)
    db.add(rec)
    db.commit()

    return RedirectResponse(url=request.url_for("con_laboratory_index"), status_code=303)


@router.get("/laboratory/{check_id}/export", response_class=FileResponse, name="con_laboratory_export")
def con_laboratory_export(check_id: int, db: Session = Depends(get_db)):
    rec = db.query(LaboratoryChecklist).get(check_id)
    if not rec:
        raise HTTPException(status_code=404, detail="Checklist not found")

    out = export_laboratory_checklist_to_word(rec)
    fn = os.path.basename(out)
    return FileResponse(
        path=out,
        filename=fn,
        media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    )
# ----------------------- LADDERS CHECKLIST -----------------------



@router.get("/ladders", response_class=HTMLResponse, name="con_ladders_index")
def con_ladders_index(request: Request, db: Session = Depends(get_db)):
    user = _get_user_safe(request)
    owner_id = getattr(user, "id", None)

    records = (
        db.query(LaddersChecklist)
        .order_by(LaddersChecklist.created_at.desc())
        .all()
    )

    today = date.today()
    consultant_rows = []
    contractor_rows = []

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

        if role == "CONSULTANT":
            # my PRIVATE + all PUBLIC; for old data (no owner) show it
            if access == "PUBLIC" or owner_id in (None, owner_id):
                consultant_rows.append(row)
        elif role == "CONTRACTOR":
            # only PUBLIC
            if access == "PUBLIC":
                contractor_rows.append(row)

    return templates.TemplateResponse(
        "consultant/hse/ladders_list.html",
        {
            "request": request,
            "user": user,
            "role": "consultant",
            "consultant_rows": consultant_rows,
            "contractor_rows": contractor_rows,
        },
    )


@router.get("/ladders/new", response_class=HTMLResponse, name="con_ladders_new")
def con_ladders_new(request: Request):
    return templates.TemplateResponse(
        "consultant/hse/ladders_form.html",
        {"request": request, "checklist": None, "user": _get_user_safe(request), "role": "consultant"},
    )


@router.get("/ladders/{rec_id}", response_class=HTMLResponse, name="con_ladders_detail")
def con_ladders_detail(rec_id: int, request: Request, db: Session = Depends(get_db)):
    rec = db.query(LaddersChecklist).get(rec_id)
    if not rec:
        raise HTTPException(status_code=404, detail="Checklist not found")
    return templates.TemplateResponse(
        "consultant/hse/ladders_form.html",
        {"request": request, "checklist": rec, "user": _get_user_safe(request), "role": "consultant"},
    )


@router.post("/ladders/new", name="con_ladders_create")
async def con_ladders_create(request: Request, db: Session = Depends(get_db)):
    f = await request.form()
    user = _get_user_safe(request)
    username = get_username_for_audit(request, db=db)

    def _s(name: str):
        v = (f.get(name) or "").strip()
        return v or None

    approval_status = (f.get("approval_status") or "UNDER_REVIEW").strip().upper()
    access = (f.get("access") or "PUBLIC").strip().upper()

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

        # ✅ photo comments (BSC)
        before_photo_comment=_s("before_photo_comment"),
        after_photo_comment=_s("after_photo_comment"),

        # Approval
        approval_status=approval_status,
        status=approval_status,
        approval_comments=_s("approval_comments"),
        approval_name=_s("approval_name"),
        approval_date=_get_date(f, "approval_date"),
        approval_signature_data=_s("approval_signature_data"),

        # Meta
        access=access,
        record_status="OPEN",
        is_closed=False,
        role="CONSULTANT",
        created_at=datetime.utcnow(),
        action_by=username,
    )

    # ✅ ownership (use created_by_id for this module, but permissions use _owner_id())
    if user is not None:
        rec.created_by_id = getattr(user, "id", None)

    db.add(rec)
    db.commit()
    db.refresh(rec)  # ✅ get rec.id

    # ✅ save uploaded photos using your standard helper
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

    return RedirectResponse(url=request.url_for("con_ladders_index"), status_code=303)


@router.post("/ladders/{rec_id}", name="con_ladders_update")
async def con_ladders_update(rec_id: int, request: Request, db: Session = Depends(get_db)):
    rec = db.query(LaddersChecklist).get(rec_id)
    if not rec:
        raise HTTPException(status_code=404, detail="Checklist not found")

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

    # Approval
    approval_status = (f.get("approval_status") or rec.approval_status or "UNDER_REVIEW").strip().upper()
    rec.approval_status = approval_status
    rec.status = approval_status
    rec.approval_comments = _s("approval_comments")
    rec.approval_name = _s("approval_name")
    rec.approval_date = _get_date(f, "approval_date")
    rec.approval_signature_data = _s("approval_signature_data")

    # Access
    access = f.get("access")
    if access:
        rec.access = access.strip().upper()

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
    return RedirectResponse(url=request.url_for("con_ladders_index"), status_code=303)


@router.get("/ladders/{rec_id}/photo/{which}", name="con_ladders_photo")
def con_ladders_photo(rec_id: int, which: str, request: Request, db: Session = Depends(get_db)):
    user = _get_user_safe(request)
    me_id = getattr(user, "id", None)

    rec = db.query(LaddersChecklist).get(rec_id)
    if not rec:
        raise HTTPException(status_code=404, detail="Checklist not found")

    rec_role = (rec.role or "CONSULTANT").upper()
    rec_access = (rec.access or "PUBLIC").upper()
    owner_id = _owner_id(rec)

    # ✅ same access rules as your list page (BSC)
    if rec_role == "CONSULTANT":
        if rec_access == "PRIVATE" and owner_id not in (None, me_id):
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


@router.post("/ladders/{rec_id}/toggle", name="con_ladders_toggle")
def con_ladders_toggle(rec_id: int, request: Request, db: Session = Depends(get_db)):
    rec = db.query(LaddersChecklist).get(rec_id)
    if not rec:
        raise HTTPException(status_code=404, detail="Checklist not found")

    now = datetime.now(timezone.utc)

    # Determine start date (prefer inspection_date, else created_at)
    start_dt = rec.created_at
    if rec.inspection_date:
        start_dt = datetime(
            rec.inspection_date.year,
            rec.inspection_date.month,
            rec.inspection_date.day,
            tzinfo=timezone.utc,
        )
    else:
        if start_dt and start_dt.tzinfo is None:
            start_dt = start_dt.replace(tzinfo=timezone.utc)

    if rec.elapsed_days is None:
        rec.elapsed_days = 0

    if rec.is_closed:
        # CLOSED -> OPEN
        rec.is_closed = False
        rec.record_status = "OPEN"
        rec.closed_at = None
        rec.opened_at = now
    else:
        # OPEN -> CLOSED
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

    rec.updated_at = now
    rec.action_by = get_username_for_audit(request, db=db)
    db.add(rec)
    db.commit()

    return RedirectResponse(url=request.url_for("con_ladders_index"), status_code=303)


@router.get("/ladders/{rec_id}/export", response_class=FileResponse, name="con_ladders_export")
def con_ladders_export(rec_id: int, db: Session = Depends(get_db)):
    rec = db.query(LaddersChecklist).get(rec_id)
    if not rec:
        raise HTTPException(status_code=404, detail="Checklist not found")

    out_path = export_ladders_checklist_to_word(rec)
    fn = os.path.basename(out_path)
    return FileResponse(
        path=out_path,
        filename=fn,
        media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    )

# ---------------- Machinery & Equipment  ----------------

@router.post("/machinery-equipment/{rec_id}/toggle", name="con_meq_toggle")
def con_meq_toggle(rec_id: int, request: Request, db: Session = Depends(get_db), user=Depends(get_current_consultant)):
    rec = db.query(MachineryEquipmentChecklist).get(rec_id)
    if not rec:
        raise HTTPException(status_code=404, detail="Checklist not found")

    user_safe = _get_user_safe(request)
    me_id = getattr(user_safe, "id", None)

    # ✅ PRIVATE visibility rule (BSC style) using _owner_id
    if (rec.access or "PUBLIC").upper() == "PRIVATE" and _owner_id(rec) not in (None, me_id):
        raise HTTPException(status_code=403, detail="Not allowed")

    now = datetime.now(timezone.utc)

    # Determine the "start" date for counting (prefer checklist_date, else created_at)
    start_dt = rec.created_at
    if rec.checklist_date:
        start_dt = datetime(rec.checklist_date.year, rec.checklist_date.month, rec.checklist_date.day, tzinfo=timezone.utc)
    else:
        if start_dt and start_dt.tzinfo is None:
            start_dt = start_dt.replace(tzinfo=timezone.utc)

    if rec.elapsed_days is None:
        rec.elapsed_days = 0

    if rec.is_closed:
        # CLOSED -> OPEN
        rec.is_closed = False
        rec.record_status = "OPEN"
        rec.closed_at = None
        rec.opened_at = now
    else:
        # OPEN -> CLOSED: add days since opened_at (or since start_dt if missing)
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
    rec.updated_at = now

    db.add(rec)
    db.commit()
    return RedirectResponse(url=request.url_for("con_meq_index"), status_code=303)


@router.get("/machinery-equipment", response_class=HTMLResponse, name="con_meq_index")
def con_meq_index(
    request: Request,
    db: Session = Depends(get_db),
    user=Depends(get_current_consultant),
):
    user_safe = _get_user_safe(request)
    me_id = getattr(user_safe, "id", None)

    records = (
        db.query(MachineryEquipmentChecklist)
        .order_by(MachineryEquipmentChecklist.created_at.desc())
        .all()
    )

    today = date.today()
    consultant_rows = []
    contractor_rows = []

    for ev in records:
        # Prefer checklist_date; fall back to created_at
        intake = ev.checklist_date or ev.created_at
        intake_date_obj = intake.date() if hasattr(intake, "date") else intake
        intake_str = intake_date_obj.strftime("%Y-%m-%d") if intake_date_obj else None

        # ✅ BSC days_passed (open/close aware)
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

        if role == "CONSULTANT":
            # my PRIVATE + all PUBLIC; for old data (no owner) just show it
            if access == "PUBLIC" or owner_id in (None, me_id):
                consultant_rows.append(row)
        elif role == "CONTRACTOR":
            # consultant sees contractor PUBLIC only
            if access == "PUBLIC":
                contractor_rows.append(row)

    return templates.TemplateResponse(
        "consultant/hse/machinery_equipment_list.html",
        {
            "request": request,
            "user": user_safe,
            "role": "consultant",
            "consultant_rows": consultant_rows,
            "contractor_rows": contractor_rows,
        },
    )


@router.get("/machinery-equipment/new", response_class=HTMLResponse, name="con_meq_new")
def con_meq_new(request: Request, user=Depends(get_current_consultant)):
    return templates.TemplateResponse(
        "consultant/hse/machinery_equipment_form.html",
        {"request": request, "record": None, "user": _get_user_safe(request), "role": "consultant"},
    )


@router.get("/machinery-equipment/{rec_id}", response_class=HTMLResponse, name="con_meq_detail")
def con_meq_detail(
    rec_id: int,
    request: Request,
    db: Session = Depends(get_db),
    user=Depends(get_current_consultant),
):
    rec = db.query(MachineryEquipmentChecklist).get(rec_id)
    if not rec:
        raise HTTPException(status_code=404, detail="Checklist not found")

    # PRIVATE visibility rule
    me = request.session.get("user_id")
    if (rec.access or "PUBLIC").upper() == "PRIVATE" and rec.created_by_id and me and rec.created_by_id != me:
        raise HTTPException(status_code=403, detail="Not allowed")

    return templates.TemplateResponse(
        "consultant/hse/machinery_equipment_form.html",
        {"request": request, "record": rec, "user": _get_user_safe(request), "role": "consultant"},
    )


@router.post("/machinery-equipment/new", name="con_meq_create")
async def con_meq_create(request: Request, db: Session = Depends(get_db), user=Depends(get_current_consultant)):
    form = await request.form()
    user_safe = _get_user_safe(request)
    username = get_username_for_audit(request, db=db)

    def _get(name: str):
        v = (form.get(name) or "").strip()
        return v or None

    approval_status = (form.get("approval_status") or "UNDER_REVIEW").strip().upper()
    access = (form.get("access") or "PUBLIC").strip().upper()

    rec = MachineryEquipmentChecklist(
        sector=_get("sector"),
        wds_cbu=_get("wds_cbu"),
        site=_get("site"),
        supervision=_get("supervision"),
        operator=_get("operator"),
        address=_get("address"),
        crew_total=_get_int(form, "crew_total"),

        inspection_date=_parse_date(form.get("inspection_date")),
        checklist_date=_parse_date(form.get("checklist_date")) or _parse_date(form.get("inspection_date")),

        **{f"req{i}": _pick_yna(form, f"req{i}") for i in range(1, 17)},

        inspector_name=_get("inspector_name"),
        inspector_title=_get("inspector_title"),
        inspector_date=_parse_date(form.get("inspector_date")),
        inspector_signature_data=_get("inspector_signature_data"),

        site_resp_name=_get("site_resp_name"),
        site_resp_title=_get("site_resp_title"),
        site_resp_date=_parse_date(form.get("site_resp_date")),
        site_resp_signature_data=_get("site_resp_signature_data"),

        # ✅ photo comments (BSC)
        before_photo_comment=_get("before_photo_comment"),
        after_photo_comment=_get("after_photo_comment"),

        approval_status=approval_status,
        status=approval_status,
        approval_comments=_get("approval_comments"),
        approval_name=_get("approval_name"),
        approval_date=_parse_date(form.get("approval_date")),
        approval_signature_data=_get("approval_signature_data"),

        access=access,
        record_status="OPEN",
        is_closed=False,
        role="CONSULTANT",

        created_at=datetime.utcnow(),
        action_by=username,
        created_by_id=request.session.get("user_id"),
    )

    # ✅ forward-compatible ownership (optional column)
    if hasattr(rec, "user_id") and user_safe is not None:
        rec.user_id = getattr(user_safe, "id", None)

    db.add(rec)
    db.commit()
    db.refresh(rec)

    # ✅ save uploaded photos (filesystem) + store relative path in DB
    before_upload = form.get("before_photo")
    after_upload = form.get("after_photo")

    before_path = _save_upload_image(before_upload, "meq", rec.id, "before")
    after_path  = _save_upload_image(after_upload,  "meq", rec.id, "after")

    if before_path:
        rec.before_photo_path = before_path
    if after_path:
        rec.after_photo_path = after_path

    if before_path or after_path:
        db.add(rec)
        db.commit()

    return RedirectResponse(url=request.url_for("con_meq_index"), status_code=303)


@router.post("/machinery-equipment/{rec_id}", name="con_meq_update")
async def con_meq_update(rec_id: int, request: Request, db: Session = Depends(get_db), user=Depends(get_current_consultant)):
    rec = db.query(MachineryEquipmentChecklist).get(rec_id)
    if not rec:
        raise HTTPException(status_code=404, detail="Checklist not found")

    user_safe = _get_user_safe(request)
    me_id = getattr(user_safe, "id", None)

    # ✅ BSC-style PRIVATE rule using _owner_id
    if (rec.access or "PUBLIC").upper() == "PRIVATE" and _owner_id(rec) not in (None, me_id):
        raise HTTPException(status_code=403, detail="Not allowed")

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
    rec.crew_total = _get_int(form, "crew_total")

    rec.inspection_date = _parse_date(form.get("inspection_date"))
    rec.checklist_date = _parse_date(form.get("checklist_date")) or rec.inspection_date

    for i in range(1, 17):
        setattr(rec, f"req{i}", _pick_yna(form, f"req{i}"))

    rec.inspector_name = _get("inspector_name")
    rec.inspector_title = _get("inspector_title")
    rec.inspector_date = _parse_date(form.get("inspector_date"))
    rec.inspector_signature_data = _get("inspector_signature_data")

    rec.site_resp_name = _get("site_resp_name")
    rec.site_resp_title = _get("site_resp_title")
    rec.site_resp_date = _parse_date(form.get("site_resp_date"))
    rec.site_resp_signature_data = _get("site_resp_signature_data")

    # ✅ photo comments (BSC)
    rec.before_photo_comment = _get("before_photo_comment")
    rec.after_photo_comment  = _get("after_photo_comment")

    approval_status = (form.get("approval_status") or rec.approval_status or "UNDER_REVIEW").strip().upper()
    rec.approval_status = approval_status
    rec.status = approval_status
    rec.approval_comments = _get("approval_comments")
    rec.approval_name = _get("approval_name")
    rec.approval_date = _parse_date(form.get("approval_date"))
    rec.approval_signature_data = _get("approval_signature_data")

    access = form.get("access")
    if access:
        rec.access = access.strip().upper()

    # ✅ uploads (overwrite only if a new file provided)
    before_upload = form.get("before_photo")
    after_upload = form.get("after_photo")

    before_path = _save_upload_image(before_upload, "meq", rec.id, "before")
    after_path  = _save_upload_image(after_upload,  "meq", rec.id, "after")

    if before_path:
        rec.before_photo_path = before_path
    if after_path:
        rec.after_photo_path = after_path

    rec.action_by = get_username_for_audit(request, db=db)
    rec.updated_at = datetime.utcnow()

    db.add(rec)
    db.commit()
    return RedirectResponse(url=request.url_for("con_meq_index"), status_code=303)


@router.get("/machinery-equipment/{rec_id}/photo/{which}", name="con_meq_photo")
def con_meq_photo(rec_id: int, which: str, request: Request, db: Session = Depends(get_db), user=Depends(get_current_consultant)):
    user_safe = _get_user_safe(request)
    me_id = getattr(user_safe, "id", None)

    rec = db.query(MachineryEquipmentChecklist).get(rec_id)
    if not rec:
        raise HTTPException(status_code=404, detail="Checklist not found")

    rec_role = (rec.role or "CONSULTANT").upper()
    rec_access = (rec.access or "PUBLIC").upper()
    owner_id = _owner_id(rec)

    # ✅ same access rules as list page (BSC)
    if rec_role == "CONSULTANT":
        if rec_access == "PRIVATE" and owner_id not in (None, me_id):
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

@router.get("/machinery-equipment/{check_id}/export", response_class=FileResponse, name="con_meq_export")
def con_meq_export(check_id: int, db: Session = Depends(get_db)):
    ck = db.query(MachineryEquipmentChecklist).get(check_id)
    if not ck: raise HTTPException(status_code=404, detail="Checklist not found")
    out = export_machinery_equipment_to_word(ck)
    return FileResponse(
        path=out,
        filename=out.split("/")[-1],
        media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    )

# ---------------- Mobile Cranes (FAE Standard) ----------------

def _owner_id(rec) -> int | None:
    # your helper (supports old + new)
    return getattr(rec, "user_id", None) or getattr(rec, "created_by_id", None)

@router.get("/mobile-cranes", response_class=HTMLResponse, name="con_mc_index")
def con_mc_index(
    request: Request,
    db: Session = Depends(get_db),
    user=Depends(get_current_consultant),
):
    me_id = getattr(user, "id", None)

    records = (
        db.query(MobileCranesChecklist)
        .order_by(MobileCranesChecklist.created_at.desc())
        .all()
    )

    today = date.today()
    consultant_rows = []
    contractor_rows = []

    for ev in records:
        # Prefer inspection_date; fallback created_at
        intake = ev.inspection_date or ev.created_at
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
        owner = _owner_id(ev)

        if role == "CONSULTANT":
            # consultant sees: my PRIVATE + all PUBLIC; for old data (no owner) show it
            if access == "PUBLIC" or owner in (None, me_id):
                consultant_rows.append(row)
        else:
            # contractor rows: only PUBLIC
            if access == "PUBLIC":
                contractor_rows.append(row)

    return templates.TemplateResponse(
        "consultant/hse/mobile_cranes_list.html",
        {
            "request": request,
            "user": _get_user_safe(request),
            "role": "consultant",
            "consultant_rows": consultant_rows,
            "contractor_rows": contractor_rows,
        },
    )


@router.get("/mobile-cranes/new", response_class=HTMLResponse, name="con_mc_new")
def con_mc_new(request: Request, user=Depends(get_current_consultant)):
    return templates.TemplateResponse(
        "consultant/hse/mobile_cranes_form.html",
        {"request": request, "record": None, "user": _get_user_safe(request), "role": "consultant"},
    )


@router.get("/mobile-cranes/{rec_id}", response_class=HTMLResponse, name="con_mc_detail")
def con_mc_detail(
    rec_id: int,
    request: Request,
    db: Session = Depends(get_db),
    user=Depends(get_current_consultant),
):
    rec = db.query(MobileCranesChecklist).get(rec_id)
    if not rec:
        raise HTTPException(status_code=404, detail="Checklist not found")

    me_id = getattr(user, "id", None)
    owner = _owner_id(rec)

    # ✅ same private rule as list page
    if (rec.access or "PUBLIC").upper() == "PRIVATE" and owner not in (None, me_id):
        raise HTTPException(status_code=403, detail="Not allowed")

    return templates.TemplateResponse(
        "consultant/hse/mobile_cranes_form.html",
        {"request": request, "record": rec, "user": _get_user_safe(request), "role": "consultant"},
    )


@router.post("/mobile-cranes/new", name="con_mc_create")
async def con_mc_create(
    request: Request,
    db: Session = Depends(get_db),
    user=Depends(get_current_consultant),
):
    form = await request.form()

    def _get(name: str):
        v = (form.get(name) or "").strip()
        return v or None

    approval_status = (form.get("approval_status") or "UNDER_REVIEW").strip().upper()
    access = (form.get("access") or "PUBLIC").strip().upper()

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

        # Section A + B
        **{f"mc{i}": _get_choice(form, f"mc{i}") for i in range(1, 18)},
        **{f"pb{i}": _get_choice(form, f"pb{i}") for i in range(1, 10)},

        # Inspector
        inspector_name=_get("inspector_name"),
        inspector_title=_get("inspector_title"),
        inspector_date=_get_date(form, "inspector_date"),
        inspector_signature_data=_get("inspector_signature_data"),

        # Site Responsible
        site_resp_name=_get("site_resp_name"),
        site_resp_title=_get("site_resp_title"),
        site_resp_date=_get_date(form, "site_resp_date"),
        site_resp_signature_data=_get("site_resp_signature_data"),

        # ✅ Photos (BSC)
        before_photo_comment=_get("before_photo_comment"),
        after_photo_comment=_get("after_photo_comment"),

        # Approval (consultant)
        approval_status=approval_status,
        status=approval_status,
        approval_comments=_get("approval_comments"),
        approval_name=_get("approval_name"),
        approval_date=_get_date(form, "approval_date"),
        approval_signature_data=_get("approval_signature_data"),

        # Meta
        access=access,
        record_status="OPEN",
        is_closed=False,
        role="CONSULTANT",

        # BSC days fields init
        elapsed_days=0,
        opened_at=datetime.now(timezone.utc),

        # Audit
        created_at=datetime.utcnow(),
        action_by=get_username_for_audit(request, db=db),
    )

    # ownership: support both
    rec.created_by_id = request.session.get("user_id") or getattr(user, "id", None)
    rec.user_id = getattr(user, "id", None)

    db.add(rec)
    db.commit()
    db.refresh(rec)

    # ✅ save uploaded photos using helper
    before_upload = form.get("before_photo")
    after_upload = form.get("after_photo")

    before_path = _save_upload_image(before_upload, "mc", rec.id, "before")
    after_path = _save_upload_image(after_upload, "mc", rec.id, "after")

    if before_path:
        rec.before_photo_path = before_path
    if after_path:
        rec.after_photo_path = after_path

    if before_path or after_path:
        db.add(rec)
        db.commit()

    return RedirectResponse(url=request.url_for("con_mc_index"), status_code=303)


@router.post("/mobile-cranes/{rec_id}", name="con_mc_update")
async def con_mc_update(
    rec_id: int,
    request: Request,
    db: Session = Depends(get_db),
    user=Depends(get_current_consultant),
):
    rec = db.query(MobileCranesChecklist).get(rec_id)
    if not rec:
        raise HTTPException(status_code=404, detail="Checklist not found")

    me_id = getattr(user, "id", None)
    owner = _owner_id(rec)

    if (rec.access or "PUBLIC").upper() == "PRIVATE" and owner not in (None, me_id):
        raise HTTPException(status_code=403, detail="Not allowed")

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

    # Sections
    for i in range(1, 18):
        setattr(rec, f"mc{i}", _get_choice(form, f"mc{i}"))
    for i in range(1, 10):
        setattr(rec, f"pb{i}", _get_choice(form, f"pb{i}"))

    # Inspector
    rec.inspector_name = _get("inspector_name")
    rec.inspector_title = _get("inspector_title")
    rec.inspector_date = _get_date(form, "inspector_date")
    rec.inspector_signature_data = _get("inspector_signature_data")

    # Site Responsible
    rec.site_resp_name = _get("site_resp_name")
    rec.site_resp_title = _get("site_resp_title")
    rec.site_resp_date = _get_date(form, "site_resp_date")
    rec.site_resp_signature_data = _get("site_resp_signature_data")

    # ✅ photo comments
    rec.before_photo_comment = _get("before_photo_comment")
    rec.after_photo_comment = _get("after_photo_comment")

    # Approval
    approval_status = (form.get("approval_status") or rec.approval_status or "UNDER_REVIEW").strip().upper()
    rec.approval_status = approval_status
    rec.status = approval_status
    rec.approval_comments = _get("approval_comments")
    rec.approval_name = _get("approval_name")
    rec.approval_date = _get_date(form, "approval_date")
    rec.approval_signature_data = _get("approval_signature_data")

    # Access
    rec.access = (form.get("access") or rec.access or "PUBLIC").strip().upper()

    # ✅ uploads overwrite only if new file provided
    before_upload = form.get("before_photo")
    after_upload = form.get("after_photo")

    before_path = _save_upload_image(before_upload, "mc", rec.id, "before")
    after_path = _save_upload_image(after_upload, "mc", rec.id, "after")

    if before_path:
        rec.before_photo_path = before_path
    if after_path:
        rec.after_photo_path = after_path

    rec.action_by = get_username_for_audit(request, db=db)
    rec.updated_at = datetime.utcnow()

    db.add(rec)
    db.commit()
    return RedirectResponse(url=request.url_for("con_mc_index"), status_code=303)


@router.get("/mobile-cranes/{rec_id}/photo/{which}", name="con_mc_photo")
def con_mc_photo(
    rec_id: int,
    which: str,
    request: Request,
    db: Session = Depends(get_db),
    user=Depends(get_current_consultant),
):
    me_id = getattr(user, "id", None)

    rec = db.query(MobileCranesChecklist).get(rec_id)
    if not rec:
        raise HTTPException(status_code=404, detail="Checklist not found")

    rec_role = (rec.role or "CONSULTANT").upper()
    rec_access = (rec.access or "PUBLIC").upper()
    owner = _owner_id(rec)

    # ✅ same rules as list
    if rec_role == "CONSULTANT":
        if rec_access == "PRIVATE" and owner not in (None, me_id):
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


@router.post("/mobile-cranes/{rec_id}/toggle", name="con_mc_toggle")
def con_mc_toggle(
    rec_id: int,
    request: Request,
    db: Session = Depends(get_db),
    user=Depends(get_current_consultant),
):
    rec = db.query(MobileCranesChecklist).get(rec_id)
    if not rec:
        raise HTTPException(status_code=404, detail="Checklist not found")

    me_id = getattr(user, "id", None)
    owner = _owner_id(rec)

    # ✅ private rule
    if (rec.access or "PUBLIC").upper() == "PRIVATE" and owner not in (None, me_id):
        raise HTTPException(status_code=403, detail="Not allowed")

    now = datetime.now(timezone.utc)

    # Determine start_dt (prefer inspection_date, else created_at)
    start_dt = rec.created_at
    if rec.inspection_date:
        start_dt = datetime(rec.inspection_date.year, rec.inspection_date.month, rec.inspection_date.day, tzinfo=timezone.utc)
    else:
        if start_dt and start_dt.tzinfo is None:
            start_dt = start_dt.replace(tzinfo=timezone.utc)

    if rec.elapsed_days is None:
        rec.elapsed_days = 0

    if rec.is_closed:
        # CLOSED -> OPEN
        rec.is_closed = False
        rec.record_status = "OPEN"
        rec.closed_at = None
        rec.opened_at = now
    else:
        # OPEN -> CLOSED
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

    rec.updated_at = now
    rec.action_by = get_username_for_audit(request, db=db)

    db.add(rec)
    db.commit()
    return RedirectResponse(url=request.url_for("con_mc_index"), status_code=303)

@router.get("/vehicle-safety/{rec_id}/photo/{which}", name="con_vs_photo")
def con_vs_photo(rec_id: int, which: str, request: Request, db: Session = Depends(get_db), user=Depends(get_current_consultant)):
    user_safe = _get_user_safe(request)
    me_id = getattr(user_safe, "id", None)

    rec = db.query(VehicleSafetyChecklist).get(rec_id)
    if not rec:
        raise HTTPException(status_code=404, detail="Checklist not found")

    rec_role = (rec.role or "CONSULTANT").upper()
    rec_access = (rec.access or "PUBLIC").upper()
    owner_id = _owner_id(rec)

    # same access rules as list
    if rec_role == "CONSULTANT":
        if rec_access == "PRIVATE" and owner_id not in (None, me_id):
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

@router.get("/mobile-cranes/{rec_id}/export", response_class=FileResponse, name="con_mc_export")
def con_mc_export(
    rec_id: int,
    db: Session = Depends(get_db),
    user=Depends(get_current_consultant),
):
    rec = db.query(MobileCranesChecklist).get(rec_id)
    if not rec:
        raise HTTPException(status_code=404, detail="Checklist not found")

    out_path = export_mobile_cranes_to_word(rec)
    fn = os.path.basename(out_path)

    return FileResponse(
        path=out_path,
        filename=fn,
        media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    )

# ---------------- Vehicle Safety (FAE Standard) ----------------

@router.post("/vehicle-safety/{rec_id}/toggle", name="con_vs_toggle")
def con_vs_toggle(rec_id: int, request: Request, db: Session = Depends(get_db), user=Depends(get_current_consultant)):
    rec = db.query(VehicleSafetyChecklist).get(rec_id)
    if not rec:
        raise HTTPException(status_code=404, detail="Checklist not found")

    user_safe = _get_user_safe(request)
    me_id = getattr(user_safe, "id", None)

    # PRIVATE visibility rule (BSC): creator only (via _owner_id)
    if (rec.access or "PUBLIC").upper() == "PRIVATE" and _owner_id(rec) not in (None, me_id):
        raise HTTPException(status_code=403, detail="Not allowed")

    now = datetime.now(timezone.utc)

    # Determine the "start" date for counting (prefer inspection_date, else created_at)
    start_dt = rec.created_at
    if rec.inspection_date:
        start_dt = datetime(rec.inspection_date.year, rec.inspection_date.month, rec.inspection_date.day, tzinfo=timezone.utc)
    else:
        if start_dt and start_dt.tzinfo is None:
            start_dt = start_dt.replace(tzinfo=timezone.utc)

    if rec.elapsed_days is None:
        rec.elapsed_days = 0

    if rec.is_closed:
        # CLOSED -> OPEN
        rec.is_closed = False
        rec.record_status = "OPEN"
        rec.closed_at = None
        rec.opened_at = now
    else:
        # OPEN -> CLOSED: add days since opened_at (or since start_dt if first cycle)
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

    rec.updated_at = now
    rec.action_by = get_username_for_audit(request, db=db)
    db.add(rec)
    db.commit()

    return RedirectResponse(url=request.url_for("con_vs_index"), status_code=303)


@router.get("/vehicle-safety", response_class=HTMLResponse, name="con_vs_index")
def con_vs_index(request: Request, db: Session = Depends(get_db), user=Depends(get_current_consultant)):
    user_safe = _get_user_safe(request)
    me_id = getattr(user_safe, "id", None)

    records = (
        db.query(VehicleSafetyChecklist)
        .order_by(VehicleSafetyChecklist.created_at.desc())
        .all()
    )

    today = date.today()
    consultant_rows = []
    contractor_rows = []

    for ev in records:
        # Prefer inspection_date; fall back to created_at (BSC intake logic)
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

        if role == "CONSULTANT":
            # my PRIVATE + all PUBLIC; for old data (no owner) show it
            if access == "PUBLIC" or owner_id in (None, me_id):
                consultant_rows.append(row)
        elif role == "CONTRACTOR":
            # consultant sees contractor PUBLIC only
            if access == "PUBLIC":
                contractor_rows.append(row)

    return templates.TemplateResponse(
        "consultant/hse/vehicle_safety_list.html",
        {
            "request": request,
            "user": user_safe,
            "role": "consultant",
            "consultant_rows": consultant_rows,
            "contractor_rows": contractor_rows,
        },
    )


@router.get("/vehicle-safety/new", response_class=HTMLResponse, name="con_vs_new")
def con_vs_new(request: Request, user=Depends(get_current_consultant)):
    return templates.TemplateResponse(
        "consultant/hse/vehicle_safety_form.html",
        {"request": request, "record": None, "user": _get_user_safe(request), "role": "consultant"},
    )


@router.get("/vehicle-safety/{rec_id}", response_class=HTMLResponse, name="con_vs_detail")
def con_vs_detail(
    rec_id: int,
    request: Request,
    db: Session = Depends(get_db),
    user=Depends(get_current_consultant),
):
    rec = db.query(VehicleSafetyChecklist).get(rec_id)
    if not rec:
        raise HTTPException(status_code=404, detail="Checklist not found")

    # ✅ PRIVATE visibility rule (BSC): creator only (via _owner_id)
    user_safe = _get_user_safe(request)
    me_id = getattr(user_safe, "id", None)
    if (rec.access or "PUBLIC").upper() == "PRIVATE" and _owner_id(rec) not in (None, me_id):
        raise HTTPException(status_code=403, detail="Not allowed")

    return templates.TemplateResponse(
        "consultant/hse/vehicle_safety_form.html",
        {"request": request, "record": rec, "user": user_safe, "role": "consultant"},
    )


@router.post("/vehicle-safety/new", name="con_vs_create")
async def con_vs_create(request: Request, db: Session = Depends(get_db), user=Depends(get_current_consultant)):
    f = await request.form()
    username = get_username_for_audit(request, db=db)

    def _get(name: str):
        v = (f.get(name) or "").strip()
        return v or None

    approval_status = (f.get("approval_status") or "UNDER_REVIEW").strip().upper()
    access = (f.get("access") or "PUBLIC").strip().upper()

    rec = VehicleSafetyChecklist(
        sector=_get("sector"),
        wds_cbu=_get("wds_cbu"),
        site=_get("site"),
        supervision=_get("supervision"),
        operator=_get("operator"),
        address=_get("address"),
        vehicle_serial_number=_get("vehicle_serial_number"),
        vehicle_type=_get("vehicle_type"),
        inspection_date=_get_date(f, "inspection_date"),

        **{f"vs{i}": _get_choice(f, f"vs{i}") for i in range(1, 47)},

        inspector_name=_get("inspector_name"),
        inspector_title=_get("inspector_title"),
        inspector_signature_data=_get("inspector_signature_data"),
        inspector_date=_get_date(f, "inspector_date"),

        site_resp_name=_get("site_resp_name"),
        site_resp_title=_get("site_resp_title"),
        site_resp_signature_data=_get("site_resp_signature_data"),
        site_resp_date=_get_date(f, "site_resp_date"),

        # ✅ photo comments (BSC)
        before_photo_comment=_get("before_photo_comment"),
        after_photo_comment=_get("after_photo_comment"),

        approval_status=approval_status,
        status=approval_status,
        approval_comments=_get("approval_comments"),
        approval_name=_get("approval_name"),
        approval_date=_get_date(f, "approval_date"),
        approval_signature_data=_get("approval_signature_data"),

        access=access,
        record_status="OPEN",
        is_closed=False,
        role="CONSULTANT",

        # ✅ BSC open/close tracking
        elapsed_days=0,
        opened_at=datetime.now(timezone.utc),

        # Ownership + audit
        created_by_id=request.session.get("user_id"),
        action_by=username,
        created_at=datetime.utcnow(),
    )

    db.add(rec)
    db.commit()
    db.refresh(rec)

    # ✅ save uploaded photos (BSC)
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

    return RedirectResponse(url=request.url_for("con_vs_index"), status_code=303)


@router.post("/vehicle-safety/{rec_id}", name="con_vs_update")
async def con_vs_update(rec_id: int, request: Request, db: Session = Depends(get_db), user=Depends(get_current_consultant)):
    rec = db.query(VehicleSafetyChecklist).get(rec_id)
    if not rec:
        raise HTTPException(status_code=404, detail="Checklist not found")

    # ✅ PRIVATE visibility rule using _owner_id (BSC)
    user_safe = _get_user_safe(request)
    me_id = getattr(user_safe, "id", None)
    if (rec.access or "PUBLIC").upper() == "PRIVATE":
        if _owner_id(rec) not in (None, me_id):
            raise HTTPException(status_code=403, detail="Not allowed")

    f = await request.form()

    def _get(name: str):
        v = (f.get(name) or "").strip()
        return v or None

    rec.sector = _get("sector")
    rec.wds_cbu = _get("wds_cbu")
    rec.site = _get("site")
    rec.supervision = _get("supervision")
    rec.operator = _get("operator")
    rec.address = _get("address")
    rec.vehicle_serial_number = _get("vehicle_serial_number")
    rec.vehicle_type = _get("vehicle_type")
    rec.inspection_date = _get_date(f, "inspection_date")

    for i in range(1, 47):
        setattr(rec, f"vs{i}", _get_choice(f, f"vs{i}"))

    rec.inspector_name = _get("inspector_name")
    rec.inspector_title = _get("inspector_title")
    rec.inspector_signature_data = _get("inspector_signature_data")
    rec.inspector_date = _get_date(f, "inspector_date")

    rec.site_resp_name = _get("site_resp_name")
    rec.site_resp_title = _get("site_resp_title")
    rec.site_resp_signature_data = _get("site_resp_signature_data")
    rec.site_resp_date = _get_date(f, "site_resp_date")

    # ✅ photo comments
    rec.before_photo_comment = _get("before_photo_comment")
    rec.after_photo_comment = _get("after_photo_comment")

    approval_status = (f.get("approval_status") or rec.approval_status or "UNDER_REVIEW").strip().upper()
    rec.approval_status = approval_status
    rec.status = approval_status
    rec.approval_comments = _get("approval_comments")
    rec.approval_name = _get("approval_name")
    rec.approval_date = _get_date(f, "approval_date")
    rec.approval_signature_data = _get("approval_signature_data")

    access = f.get("access")
    if access:
        rec.access = access.strip().upper()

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
    return RedirectResponse(url=request.url_for("con_vs_index"), status_code=303)


@router.get("/vehicle-safety/{rec_id}/export", response_class=FileResponse, name="con_vs_export")
def con_vs_export(
    rec_id: int,
    db: Session = Depends(get_db),
    user=Depends(get_current_consultant),
):
    rec = db.query(VehicleSafetyChecklist).get(rec_id)
    if not rec:
        raise HTTPException(status_code=404, detail="Checklist not found")

    out = export_vehicle_safety_to_word(rec)
    filename = os.path.basename(out)

    return FileResponse(
        path=out,
        filename=filename,
        media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    )


# ---------------- Scaffolding Safety Checklist (FAE Standard) ----------------

@router.post("/scaffolding-safety/{rec_id}/toggle", name="con_sc_toggle")
def con_sc_toggle(rec_id: int, request: Request, db: Session = Depends(get_db), user=Depends(get_current_consultant)):
    rec = db.query(ScaffoldingSafetyChecklist).get(rec_id)
    if not rec:
        raise HTTPException(status_code=404, detail="Checklist not found")

    # PRIVATE visibility rule (same as list) using _owner_id
    user_safe = _get_user_safe(request)
    me_id = getattr(user_safe, "id", None)
    rec_access = (rec.access or "PUBLIC").upper()
    owner_id = _owner_id(rec)
    if rec_access == "PRIVATE" and owner_id not in (None, me_id):
        raise HTTPException(status_code=403, detail="Not allowed")

    now = datetime.now(timezone.utc)

    # Determine start date for first cycle (prefer inspection_date else created_at) (BSC)
    start_dt = rec.created_at
    if rec.inspection_date:
        start_dt = datetime(rec.inspection_date.year, rec.inspection_date.month, rec.inspection_date.day, tzinfo=timezone.utc)
    else:
        if start_dt and start_dt.tzinfo is None:
            start_dt = start_dt.replace(tzinfo=timezone.utc)

    if rec.elapsed_days is None:
        rec.elapsed_days = 0

    if rec.is_closed:
        # ✅ CLOSED -> OPEN
        rec.is_closed = False
        rec.record_status = "OPEN"
        rec.closed_at = None
        rec.opened_at = now
    else:
        # ✅ OPEN -> CLOSED: add days since opened_at (or from start_dt if never opened_at)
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
    rec.updated_at = now

    db.add(rec)
    db.commit()
    return RedirectResponse(url=request.url_for("con_sc_index"), status_code=303)


@router.get("/scaffolding-safety", response_class=HTMLResponse, name="con_sc_index")
def con_sc_index(request: Request, db: Session = Depends(get_db), user=Depends(get_current_consultant)):
    user_safe = _get_user_safe(request)
    owner_id = getattr(user_safe, "id", None)

    records = (
        db.query(ScaffoldingSafetyChecklist)
        .order_by(ScaffoldingSafetyChecklist.created_at.desc())
        .all()
    )

    today = date.today()
    consultant_rows = []
    contractor_rows = []

    for ev in records:
        # Prefer inspection_date; fall back to created_at (BSC pattern)
        intake = ev.inspection_date or ev.created_at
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
                # fallback for older rows missing opened_at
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

        if role == "CONSULTANT":
            # my PRIVATE + all PUBLIC; for old rows (no owner) show it (BSC)
            if access == "PUBLIC" or owner_id in (None, owner_id):
                consultant_rows.append(row)
        elif role == "CONTRACTOR":
            # consultant sees contractor PUBLIC only
            if access == "PUBLIC":
                contractor_rows.append(row)

    return templates.TemplateResponse(
        "consultant/hse/scaffolding_list.html",
        {
            "request": request,
            "user": user_safe,
            "role": "consultant",
            "consultant_rows": consultant_rows,
            "contractor_rows": contractor_rows,
            "rows": [],  # prevent fallback
        },
    )


@router.get("/scaffolding-safety/new", response_class=HTMLResponse, name="con_sc_new")
def con_sc_new(request: Request, user=Depends(get_current_consultant)):
    return templates.TemplateResponse(
        "consultant/hse/scaffolding_form.html",
        {"request": request, "record": None, "user": _get_user_safe(request), "role": "consultant"},
    )


@router.get("/scaffolding-safety/{rec_id}", response_class=HTMLResponse, name="con_sc_detail")
def con_sc_detail(
    rec_id: int,
    request: Request,
    db: Session = Depends(get_db),
    user=Depends(get_current_consultant),
):
    rec = db.query(ScaffoldingSafetyChecklist).get(rec_id)
    if not rec:
        raise HTTPException(status_code=404, detail="Checklist not found")

    # ✅ PRIVATE visibility rule (same as BSC list logic), using _owner_id
    user_safe = _get_user_safe(request)
    me_id = getattr(user_safe, "id", None)

    rec_access = (rec.access or "PUBLIC").upper()
    owner_id = _owner_id(rec)

    if rec_access == "PRIVATE" and owner_id not in (None, me_id):
        raise HTTPException(status_code=403, detail="Not allowed")

    return templates.TemplateResponse(
        "consultant/hse/scaffolding_form.html",
        {
            "request": request,
            "record": rec,
            "user": user_safe,
            "role": "consultant",
        },
    )


@router.post("/scaffolding-safety/new", name="con_sc_create")
async def con_sc_create(request: Request, db: Session = Depends(get_db), user=Depends(get_current_consultant)):
    form = await request.form()

    def _get(name: str):
        v = (form.get(name) or "").strip()
        return v or None

    approval_status = (form.get("approval_status") or "UNDER_REVIEW").strip().upper()
    access = (form.get("access") or "PUBLIC").strip().upper()

    uid = request.session.get("user_id")  # keep your existing ownership storage

    rec = ScaffoldingSafetyChecklist(
        sector=_get("sector"),
        wds_cbu=_get("wds_cbu"),
        site=_get("site"),
        supervision=_get("supervision"),
        operator=_get("operator"),
        address=_get("address"),
        crew_total=_get("crew_total"),
        inspection_date=_parse_date(form.get("inspection_date")),

        **{f"sc{i}": _pick_yna(form, f"sc{i}") for i in range(1, 17)},

        inspector_name=_get("inspector_name"),
        inspector_title=_get("inspector_title"),
        inspector_date=_parse_date(form.get("inspector_date")),
        inspector_signature_data=_get("inspector_signature_data"),

        site_resp_name=_get("site_resp_name"),
        site_resp_title=_get("site_resp_title"),
        site_resp_date=_parse_date(form.get("site_resp_date")),
        site_resp_signature_data=_get("site_resp_signature_data"),

        # ✅ BSC photo comments
        before_photo_comment=_get("before_photo_comment"),
        after_photo_comment=_get("after_photo_comment"),

        approval_status=approval_status,
        status=approval_status,
        approval_comments=_get("approval_comments"),
        approval_name=_get("approval_name"),
        approval_date=_parse_date(form.get("approval_date")),
        approval_signature_data=_get("approval_signature_data"),

        access=access,
        record_status="OPEN",
        is_closed=False,
        role="CONSULTANT",

        # ✅ BSC days fields (start clean)
        elapsed_days=0,
        opened_at=datetime.now(timezone.utc),

        created_by_id=uid,
        action_by=get_username_for_audit(request, db=db),
        created_at=datetime.utcnow(),
    )

    db.add(rec)
    db.commit()
    db.refresh(rec)  # ✅ need rec.id for photo paths

    # ✅ BSC photo saving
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

    return RedirectResponse(url=request.url_for("con_sc_index"), status_code=303)


@router.post("/scaffolding-safety/{rec_id}", name="con_sc_update")
async def con_sc_update(rec_id: int, request: Request, db: Session = Depends(get_db), user=Depends(get_current_consultant)):
    rec = db.query(ScaffoldingSafetyChecklist).get(rec_id)
    if not rec:
        raise HTTPException(status_code=404, detail="Checklist not found")

    # PRIVATE visibility rule (BSC) using _owner_id
    user_safe = _get_user_safe(request)
    me_id = getattr(user_safe, "id", None)
    if (rec.access or "PUBLIC").upper() == "PRIVATE" and _owner_id(rec) not in (None, me_id):
        raise HTTPException(status_code=403, detail="Not allowed")

    form = await request.form()

    def _get(name: str):
        v = form.get(name)
        if v is None:
            return None
        v = str(v).strip()
        return v if v else None

    rec.sector = _get("sector")
    rec.wds_cbu = _get("wds_cbu")
    rec.site = _get("site")
    rec.supervision = _get("supervision")
    rec.operator = _get("operator")
    rec.address = _get("address")
    rec.crew_total = _get("crew_total")
    rec.inspection_date = _parse_date(form.get("inspection_date"))

    for i in range(1, 17):
        setattr(rec, f"sc{i}", _pick_yna(form, f"sc{i}"))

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

    approval_status = (_get("approval_status") or rec.approval_status or "UNDER_REVIEW").upper()
    rec.approval_status = approval_status
    rec.status = approval_status
    rec.approval_comments = _get("approval_comments")
    rec.approval_name = _get("approval_name")
    rec.approval_date = _parse_date(form.get("approval_date"))
    rec.approval_signature_data = _get("approval_signature_data")

    access = _get("access")
    if access:
        rec.access = access.upper()

    # ✅ uploads (overwrite only if new file provided)
    before_upload = form.get("before_photo")
    after_upload = form.get("after_photo")

    before_path = _save_upload_image(before_upload, "sc", rec.id, "before")
    after_path = _save_upload_image(after_upload, "sc", rec.id, "after")

    if before_path:
        rec.before_photo_path = before_path
    if after_path:
        rec.after_photo_path = after_path

    rec.action_by = get_username_for_audit(request, db=db)
    rec.updated_at = datetime.utcnow()

    db.add(rec)
    db.commit()
    return RedirectResponse(url=request.url_for("con_sc_index"), status_code=303)

@router.get("/scaffolding-safety/{rec_id}/photo/{which}", name="con_sc_photo")
def con_sc_photo(rec_id: int, which: str, request: Request, db: Session = Depends(get_db), user=Depends(get_current_consultant)):
    user_safe = _get_user_safe(request)
    me_id = getattr(user_safe, "id", None)

    rec = db.query(ScaffoldingSafetyChecklist).get(rec_id)
    if not rec:
        raise HTTPException(status_code=404, detail="Checklist not found")

    rec_role = (rec.role or "CONSULTANT").upper()
    rec_access = (rec.access or "PUBLIC").upper()
    owner_id = _owner_id(rec)

    # ✅ same access rules as list
    if rec_role == "CONSULTANT":
        if rec_access == "PRIVATE" and owner_id not in (None, me_id):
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

@router.get("/scaffolding-safety/{rec_id}/export", response_class=FileResponse, name="con_sc_export")
def con_sc_export(
    rec_id: int,
    db: Session = Depends(get_db),
    user=Depends(get_current_consultant),
):
    rec = db.query(ScaffoldingSafetyChecklist).get(rec_id)
    if not rec:
        raise HTTPException(status_code=404, detail="Checklist not found")

    out_path = export_scaffolding_safety_to_word(rec)
    filename = os.path.basename(out_path)

    return FileResponse(
        path=out_path,
        filename=filename,
        media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    )



# ---------------- Standby Generator ----------------

@router.get("/standby-generator", response_class=HTMLResponse, name="con_sg_index")
def con_sg_index(request: Request, db: Session = Depends(get_db)):
    user = _get_user_safe(request)
    me_id = getattr(user, "id", None)

    records = (
        db.query(StandbyGeneratorChecklist)
        .order_by(StandbyGeneratorChecklist.created_at.desc())
        .all()
    )

    today = date.today()
    consultant_rows = []
    contractor_rows = []

    for ev in records:
        # Prefer inspection_date; fall back to created_at
        intake = ev.inspection_date or ev.created_at

        if isinstance(intake, datetime):
            intake_date_obj = intake.date()
        else:
            intake_date_obj = intake  # date or None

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
                # fallback for older rows missing opened_at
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

        if role == "CONSULTANT":
            # my PRIVATE + all PUBLIC; for old data (no owner) show it
            if access == "PUBLIC" or owner_id in (None, me_id):
                consultant_rows.append(row)
        elif role == "CONTRACTOR":
            # consultant sees only contractor PUBLIC
            if access == "PUBLIC":
                contractor_rows.append(row)

    return templates.TemplateResponse(
        "consultant/hse/standby_generator_list.html",
        {
            "request": request,
            "user": user,
            "role": "consultant",
            "consultant_rows": consultant_rows,
            "contractor_rows": contractor_rows,
        },
    )


@router.get("/standby-generator/new", response_class=HTMLResponse, name="con_sg_new")
def con_sg_new(request: Request):
    return templates.TemplateResponse(
        "consultant/hse/standby_generator_form.html",
        {"request": request, "record": None, "user": _get_user_safe(request), "role": "consultant"},
    )


@router.get("/standby-generator/{rec_id}", response_class=HTMLResponse, name="con_sg_detail")
def con_sg_detail(rec_id: int, request: Request, db: Session = Depends(get_db)):
    user = _get_user_safe(request)
    me_id = getattr(user, "id", None)

    rec = db.query(StandbyGeneratorChecklist).get(rec_id)
    if not rec:
        raise HTTPException(status_code=404, detail="Checklist not found")

    # ✅ PRIVATE visibility rule (BSC): creator only
    rec_access = (rec.access or "PUBLIC").upper()
    owner_id = _owner_id(rec)
    if rec_access == "PRIVATE" and owner_id not in (None, me_id):
        raise HTTPException(status_code=403, detail="Not allowed")

    return templates.TemplateResponse(
        "consultant/hse/standby_generator_form.html",
        {"request": request, "record": rec, "user": user, "role": "consultant"},
    )


@router.post("/standby-generator/new", name="con_sg_create")
async def con_sg_create(request: Request, db: Session = Depends(get_db)):
    form = await request.form()
    user = _get_user_safe(request)
    username = get_username_for_audit(request, db=db)

    def _get(name: str):
        v = (form.get(name) or "").strip()
        return v or None

    approval_status = (form.get("approval_status") or "UNDER_REVIEW").strip().upper()
    access = (form.get("access") or "PUBLIC").strip().upper()

    rec = StandbyGeneratorChecklist(
        # General
        sector=_get("sector"),
        wds_cbu=_get("wds_cbu"),
        site=_get("site"),
        supervision=_get("supervision"),
        address=_get("address"),
        crew_total=_get("crew_total"),
        inspection_date=_parse_date(form.get("inspection_date")),

        # Y/N/NA blocks sg1..sg15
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

        # Approval (consultant only)
        approval_status=approval_status,
        status=approval_status,
        approval_comments=_get("approval_comments"),
        approval_name=_get("approval_name"),
        approval_date=_parse_date(form.get("approval_date")),
        approval_signature_data=_get("approval_signature_data"),

        # ✅ BSC meta
        access=access,
        record_status="OPEN",
        is_closed=False,
        role="CONSULTANT",
        created_at=datetime.utcnow(),
        action_by=username,
        elapsed_days=0,
        opened_at=None,
    )

    if user is not None:
        rec.user_id = getattr(user, "id", None)  # synonym -> created_by_id

    db.add(rec)
    db.commit()
    db.refresh(rec)  # ✅ need ID for image path

    # ✅ save uploaded photos (filesystem) + store relative path in DB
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

    return RedirectResponse(url=request.url_for("con_sg_index"), status_code=303)


@router.post("/standby-generator/{rec_id}", name="con_sg_update")
async def con_sg_update(rec_id: int, request: Request, db: Session = Depends(get_db)):
    user = _get_user_safe(request)
    me_id = getattr(user, "id", None)

    rec = db.query(StandbyGeneratorChecklist).get(rec_id)
    if not rec:
        raise HTTPException(status_code=404, detail="Checklist not found")

    # ✅ PRIVATE visibility rule (BSC)
    rec_access = (rec.access or "PUBLIC").upper()
    owner_id = _owner_id(rec)
    if rec_access == "PRIVATE" and owner_id not in (None, me_id):
        raise HTTPException(status_code=403, detail="Not allowed")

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

    # Y/N/NA blocks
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

    # Approval updates
    approval_status = (form.get("approval_status") or rec.approval_status or "UNDER_REVIEW").strip().upper()
    rec.approval_status = approval_status
    rec.status = approval_status
    rec.approval_comments = _get("approval_comments")
    rec.approval_name = _get("approval_name")
    rec.approval_date = _parse_date(form.get("approval_date"))
    rec.approval_signature_data = _get("approval_signature_data")

    # Access (consultant can switch)
    access = form.get("access")
    if access:
        rec.access = access.strip().upper()

    # ✅ uploads (overwrite only if new file provided)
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

    return RedirectResponse(url=request.url_for("con_sg_index"), status_code=303)


@router.get("/standby-generator/{rec_id}/photo/{which}", name="con_sg_photo")
def con_sg_photo(rec_id: int, which: str, request: Request, db: Session = Depends(get_db)):
    user = _get_user_safe(request)
    me_id = getattr(user, "id", None)

    rec = db.query(StandbyGeneratorChecklist).get(rec_id)
    if not rec:
        raise HTTPException(status_code=404, detail="Checklist not found")

    rec_role = (rec.role or "CONSULTANT").upper()
    rec_access = (rec.access or "PUBLIC").upper()
    owner_id = _owner_id(rec)

    # ✅ same access rules as list page (BSC)
    if rec_role == "CONSULTANT":
        if rec_access == "PRIVATE" and owner_id not in (None, me_id):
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


@router.post("/standby-generator/{rec_id}/toggle", name="con_sg_toggle")
def con_sg_toggle(rec_id: int, request: Request, db: Session = Depends(get_db)):
    user = _get_user_safe(request)
    me_id = getattr(user, "id", None)

    rec = db.query(StandbyGeneratorChecklist).get(rec_id)
    if not rec:
        raise HTTPException(status_code=404, detail="Checklist not found")

    # ✅ PRIVATE visibility rule (BSC)
    if (rec.access or "PUBLIC").upper() == "PRIVATE":
        owner_id = _owner_id(rec)
        if owner_id not in (None, me_id):
            raise HTTPException(status_code=403, detail="Not allowed")

    now = datetime.now(timezone.utc)

    # Determine start date (prefer inspection_date else created_at)
    start_dt = rec.created_at
    if rec.inspection_date:
        start_dt = datetime(rec.inspection_date.year, rec.inspection_date.month, rec.inspection_date.day, tzinfo=timezone.utc)
    else:
        if start_dt and start_dt.tzinfo is None:
            start_dt = start_dt.replace(tzinfo=timezone.utc)

    if rec.elapsed_days is None:
        rec.elapsed_days = 0

    if rec.is_closed or (rec.record_status or "").upper() == "CLOSED":
        # ✅ CLOSED -> OPEN
        rec.is_closed = False
        rec.record_status = "OPEN"
        rec.closed_at = None
        rec.opened_at = now
    else:
        # ✅ OPEN -> CLOSED: add days since opened_at else since start_dt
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

    rec.updated_at = now
    rec.action_by = get_username_for_audit(request, db=db)

    db.add(rec)
    db.commit()

    return RedirectResponse(url=request.url_for("con_sg_index"), status_code=303)


@router.get("/standby-generator/{rec_id}/export", response_class=FileResponse, name="con_sg_export")
def con_sg_export(rec_id: int, db: Session = Depends(get_db)):
    rec = db.query(StandbyGeneratorChecklist).get(rec_id)
    if not rec:
        raise HTTPException(status_code=404, detail="Checklist not found")

    out_path = export_standby_generator_to_word(rec)
    filename = os.path.basename(out_path)

    return FileResponse(
        path=out_path,
        filename=filename,
        media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    )

# ---------------- Warehouse Safety ----------------

# -------------------------
# WH helpers (match BSC style)
# -------------------------
def _wh_parse_date(value: Optional[str]):
    if not value:
        return None
    try:
        return datetime.strptime(value, "%Y-%m-%d").date()
    except ValueError:
        return None


def _wh_pick(form, name: str) -> Optional[str]:
    v = (form.get(name) or "").strip().upper()
    return v if v in ("YES", "NO", "NA") else None


# -------------------------
# Index (Consultant) - BSC open/close aware days_passed
# -------------------------
@router.get("/warehouse-safety", response_class=HTMLResponse, name="con_wh_index")
def con_wh_index(
    request: Request,
    db: Session = Depends(get_db),
    user=Depends(get_current_consultant),
):
    user_safe = _get_user_safe(request)
    owner_id = getattr(user_safe, "id", None)

    records = (
        db.query(WarehouseSafetyChecklist)
        .order_by(WarehouseSafetyChecklist.created_at.desc())
        .all()
    )

    today = date.today()
    consultant_rows = []
    contractor_rows = []

    for ev in records:
        # Prefer inspection_date; fall back to created_at (BSC pattern)
        intake = ev.inspection_date or ev.created_at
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
                fallback_start = ev.inspection_date or (ev.created_at.date() if getattr(ev, "created_at", None) else None)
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
        owner = _owner_id(ev)

        if role == "CONSULTANT":
            # my PRIVATE + all PUBLIC; for old data (no owner) show it
            if access == "PUBLIC" or owner in (None, owner_id):
                consultant_rows.append(row)
        elif role == "CONTRACTOR":
            # consultant sees contractor PUBLIC only
            if access == "PUBLIC":
                contractor_rows.append(row)

    return templates.TemplateResponse(
        "consultant/hse/warehouse_safety_list.html",
        {
            "request": request,
            "user": user_safe,
            "role": "consultant",
            "consultant_rows": consultant_rows,
            "contractor_rows": contractor_rows,
        },
    )


# -------------------------
# New (Consultant)
# -------------------------
@router.get("/warehouse-safety/new", response_class=HTMLResponse, name="con_wh_new")
def con_wh_new(request: Request, user=Depends(get_current_consultant)):
    return templates.TemplateResponse(
        "consultant/hse/warehouse_safety_form.html",
        {"request": request, "record": None, "user": _get_user_safe(request), "role": "consultant"},
    )


# -------------------------
# Detail (Consultant)
# -------------------------
@router.get("/warehouse-safety/{rec_id}", response_class=HTMLResponse, name="con_wh_detail")
def con_wh_detail(
    rec_id: int,
    request: Request,
    db: Session = Depends(get_db),
    user=Depends(get_current_consultant),
):
    rec = db.query(WarehouseSafetyChecklist).get(rec_id)
    if not rec:
        raise HTTPException(status_code=404, detail="Checklist not found")

    # PRIVATE visibility rule (BSC-style, using owner helper)
    me_id = getattr(_get_user_safe(request), "id", None)
    if (rec.access or "PUBLIC").upper() == "PRIVATE":
        if _owner_id(rec) not in (None, me_id):
            raise HTTPException(status_code=403, detail="Not allowed")

    return templates.TemplateResponse(
        "consultant/hse/warehouse_safety_form.html",
        {"request": request, "record": rec, "user": _get_user_safe(request), "role": "consultant"},
    )


# -------------------------
# Create (Consultant) - includes photos + comments
# -------------------------
@router.post("/warehouse-safety/new", name="con_wh_create")
async def con_wh_create(
    request: Request,
    db: Session = Depends(get_db),
    user=Depends(get_current_consultant),
):
    form = await request.form()

    def _get(name: str) -> Optional[str]:
        v = (form.get(name) or "").strip()
        return v or None

    approval_status = (form.get("approval_status") or "UNDER_REVIEW").strip().upper()
    access = (form.get("access") or "PUBLIC").strip().upper()

    rec = WarehouseSafetyChecklist(
        sector=_get("sector"),
        wds_cbu=_get("wds_cbu"),
        site=_get("site"),
        supervision=_get("supervision"),
        operator=_get("operator"),
        address=_get("address"),
        crew_total=_get("crew_total"),
        inspection_date=_wh_parse_date(form.get("inspection_date")),

        **{f"wh{i}": _wh_pick(form, f"wh{i}") for i in range(1, 27)},

        inspector_name=_get("inspector_name"),
        inspector_title=_get("inspector_title"),
        inspector_date=_wh_parse_date(form.get("inspector_date")),
        inspector_signature_data=_get("inspector_signature_data"),

        site_resp_name=_get("site_resp_name"),
        site_resp_title=_get("site_resp_title"),
        site_resp_date=_wh_parse_date(form.get("site_resp_date")),
        site_resp_signature_data=_get("site_resp_signature_data"),

        # photo comments
        before_photo_comment=_get("before_photo_comment"),
        after_photo_comment=_get("after_photo_comment"),

        approval_status=approval_status,
        status=approval_status,
        approval_comments=_get("approval_comments"),
        approval_name=_get("approval_name"),
        approval_date=_wh_parse_date(form.get("approval_date")),
        approval_signature_data=_get("approval_signature_data"),

        access=access,
        record_status="OPEN",
        is_closed=False,
        role="CONSULTANT",

        created_by_id=request.session.get("user_id"),
        action_by=get_username_for_audit(request, db=db),
        created_at=datetime.utcnow(),
    )

    db.add(rec)
    db.commit()
    db.refresh(rec)

    # ✅ save uploaded photos (BSC)
    before_upload = form.get("before_photo")
    after_upload = form.get("after_photo")

    before_path = _save_upload_image(before_upload, "wh", rec.id, "before")
    after_path = _save_upload_image(after_upload, "wh", rec.id, "after")

    if before_path:
        rec.before_photo_path = before_path
    if after_path:
        rec.after_photo_path = after_path

    if before_path or after_path:
        db.add(rec)
        db.commit()

    return RedirectResponse(url=request.url_for("con_wh_index"), status_code=303)


# -------------------------
# Update (Consultant) - includes photos + comments
# -------------------------
@router.post("/warehouse-safety/{rec_id}", name="con_wh_update")
async def con_wh_update(
    rec_id: int,
    request: Request,
    db: Session = Depends(get_db),
    user=Depends(get_current_consultant),
):
    rec = db.query(WarehouseSafetyChecklist).get(rec_id)
    if not rec:
        raise HTTPException(status_code=404, detail="Checklist not found")

    # PRIVATE visibility rule (BSC-style)
    me_id = getattr(_get_user_safe(request), "id", None)
    if (rec.access or "PUBLIC").upper() == "PRIVATE":
        if _owner_id(rec) not in (None, me_id):
            raise HTTPException(status_code=403, detail="Not allowed")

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
    rec.inspection_date = _wh_parse_date(form.get("inspection_date"))

    for i in range(1, 27):
        setattr(rec, f"wh{i}", _wh_pick(form, f"wh{i}"))

    rec.inspector_name = _get("inspector_name")
    rec.inspector_title = _get("inspector_title")
    rec.inspector_date = _wh_parse_date(form.get("inspector_date"))
    rec.inspector_signature_data = _get("inspector_signature_data")

    rec.site_resp_name = _get("site_resp_name")
    rec.site_resp_title = _get("site_resp_title")
    rec.site_resp_date = _wh_parse_date(form.get("site_resp_date"))
    rec.site_resp_signature_data = _get("site_resp_signature_data")

    # photo comments
    rec.before_photo_comment = _get("before_photo_comment")
    rec.after_photo_comment = _get("after_photo_comment")

    approval_status = (form.get("approval_status") or rec.approval_status or "UNDER_REVIEW").strip().upper()
    rec.approval_status = approval_status
    rec.status = approval_status
    rec.approval_comments = _get("approval_comments")
    rec.approval_name = _get("approval_name")
    rec.approval_date = _wh_parse_date(form.get("approval_date"))
    rec.approval_signature_data = _get("approval_signature_data")

    rec.access = (form.get("access") or rec.access or "PUBLIC").strip().upper()

    # ✅ uploads (overwrite only if new file provided)
    before_upload = form.get("before_photo")
    after_upload = form.get("after_photo")

    before_path = _save_upload_image(before_upload, "wh", rec.id, "before")
    after_path = _save_upload_image(after_upload, "wh", rec.id, "after")

    if before_path:
        rec.before_photo_path = before_path
    if after_path:
        rec.after_photo_path = after_path

    rec.action_by = get_username_for_audit(request, db=db)
    rec.updated_at = datetime.utcnow()

    db.add(rec)
    db.commit()

    return RedirectResponse(url=request.url_for("con_wh_index"), status_code=303)


# -------------------------
# Photo (Consultant) - same rules as list page (BSC)
# -------------------------
@router.get("/warehouse-safety/{rec_id}/photo/{which}", name="con_wh_photo")
def con_wh_photo(rec_id: int, which: str, request: Request, db: Session = Depends(get_db)):
    user = _get_user_safe(request)
    me_id = getattr(user, "id", None)

    rec = db.query(WarehouseSafetyChecklist).get(rec_id)
    if not rec:
        raise HTTPException(status_code=404, detail="Checklist not found")

    rec_role = (rec.role or "CONSULTANT").upper()
    rec_access = (rec.access or "PUBLIC").upper()
    owner = _owner_id(rec)

    # ✅ same access rules as your list page
    if rec_role == "CONSULTANT":
        if rec_access == "PRIVATE" and owner not in (None, me_id):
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


# -------------------------
# Toggle (Consultant) - BSC elapsed_days/opened_at logic
# -------------------------
@router.post("/warehouse-safety/{rec_id}/toggle", name="con_wh_toggle")
def con_wh_toggle(
    rec_id: int,
    request: Request,
    db: Session = Depends(get_db),
    user=Depends(get_current_consultant),
):
    rec = db.query(WarehouseSafetyChecklist).get(rec_id)
    if not rec:
        raise HTTPException(status_code=404, detail="Checklist not found")

    # PRIVATE visibility rule (consultant side) - BSC (owner helper)
    me_id = getattr(_get_user_safe(request), "id", None)
    if (rec.access or "PUBLIC").upper() == "PRIVATE":
        if _owner_id(rec) not in (None, me_id):
            raise HTTPException(status_code=403, detail="Not allowed")

    now = datetime.now(timezone.utc)

    # Determine the "start" date for counting (prefer inspection_date, else created_at)
    start_dt = rec.created_at
    if rec.inspection_date:
        start_dt = datetime(rec.inspection_date.year, rec.inspection_date.month, rec.inspection_date.day, tzinfo=timezone.utc)
    else:
        if start_dt and start_dt.tzinfo is None:
            start_dt = start_dt.replace(tzinfo=timezone.utc)

    if rec.elapsed_days is None:
        rec.elapsed_days = 0

    if rec.is_closed:
        # ✅ CLOSED -> OPEN: resume counting from now
        rec.is_closed = False
        rec.record_status = "OPEN"
        rec.closed_at = None
        rec.opened_at = now
    else:
        # ✅ OPEN -> CLOSED: add days since opened_at (or since start_dt if never opened_at)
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

    rec.updated_at = now
    rec.action_by = get_username_for_audit(request, db=db)
    db.add(rec)
    db.commit()

    return RedirectResponse(url=request.url_for("con_wh_index"), status_code=303)


# -------------------------
# Export (Consultant)
# -------------------------
@router.get("/warehouse-safety/{rec_id}/export", response_class=FileResponse, name="con_wh_export")
def con_wh_export(rec_id: int, db: Session = Depends(get_db), user=Depends(get_current_consultant)):
    rec = db.query(WarehouseSafetyChecklist).get(rec_id)
    if not rec:
        raise HTTPException(status_code=404, detail="Checklist not found")

    out_path = export_warehouse_safety_to_word(rec)
    fn = os.path.basename(out_path)
    return FileResponse(
        path=out_path,
        filename=fn,
        media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    )

# ---------------- Welding & Cutting (FAE Standard) ----------------

@router.get("/welding-cutting", response_class=HTMLResponse, name="con_weld_index")
def con_weld_index(request: Request, db: Session = Depends(get_db), user=Depends(get_current_consultant)):
    user_safe = _get_user_safe(request)
    me_id = getattr(user_safe, "id", None)

    records = (
        db.query(WeldingCuttingChecklist)
        .order_by(WeldingCuttingChecklist.created_at.desc())
        .all()
    )

    today = date.today()
    consultant_rows = []
    contractor_rows = []

    for ev in records:
        # Prefer inspection_date; fall back to created_at (BSC pattern)
        intake = ev.inspection_date or ev.created_at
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

        if role == "CONSULTANT":
            # my PRIVATE + all PUBLIC; for old rows (no owner) just show
            if access == "PUBLIC" or owner_id in (None, me_id):
                consultant_rows.append(row)
        elif role == "CONTRACTOR":
            # only PUBLIC
            if access == "PUBLIC":
                contractor_rows.append(row)

    return templates.TemplateResponse(
        "consultant/hse/welding_cutting_list.html",
        {
            "request": request,
            "user": user_safe,
            "role": "consultant",
            "consultant_rows": consultant_rows,
            "contractor_rows": contractor_rows,
        },
    )


@router.get("/welding-cutting/new", response_class=HTMLResponse, name="con_weld_new")
def con_weld_new(request: Request, user=Depends(get_current_consultant)):
    return templates.TemplateResponse(
        "consultant/hse/welding_cutting_form.html",
        {"request": request, "record": None, "user": _get_user_safe(request), "role": "consultant"},
    )


@router.get("/welding-cutting/{rec_id}", response_class=HTMLResponse, name="con_weld_detail")
def con_weld_detail(rec_id: int, request: Request, db: Session = Depends(get_db), user=Depends(get_current_consultant)):
    rec = db.query(WeldingCuttingChecklist).get(rec_id)
    if not rec:
        raise HTTPException(status_code=404, detail="Checklist not found")

    user_safe = _get_user_safe(request)
    me_id = getattr(user_safe, "id", None)

    # PRIVATE visibility rule (BSC-style)
    if (rec.access or "PUBLIC").upper() == "PRIVATE" and _owner_id(rec) not in (None, me_id):
        raise HTTPException(status_code=403, detail="Not allowed")

    return templates.TemplateResponse(
        "consultant/hse/welding_cutting_form.html",
        {"request": request, "record": rec, "user": user_safe, "role": "consultant"},
    )


@router.post("/welding-cutting/new", name="con_weld_create")
async def con_weld_create(request: Request, db: Session = Depends(get_db), user=Depends(get_current_consultant)):
    form = await request.form()
    user_safe = _get_user_safe(request)

    def _get(name: str):
        v = (form.get(name) or "").strip()
        return v or None

    approval_status = (form.get("approval_status") or "UNDER_REVIEW").strip().upper()
    access = (form.get("access") or "PUBLIC").strip().upper()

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

        approval_status=approval_status,
        status=approval_status,
        approval_comments=_get("approval_comments"),
        approval_name=_get("approval_name"),
        approval_date=_parse_date(form.get("approval_date")),
        approval_signature_data=_get("approval_signature_data"),

        access=access,
        record_status="OPEN",
        role="CONSULTANT",
        is_closed=False,

        # ownership + audit
        created_by_id=getattr(user_safe, "id", None),
        action_by=get_username_for_audit(request, db=db),
        created_at=datetime.utcnow(),
    )

    db.add(rec)
    db.commit()
    db.refresh(rec)  # ✅ get rec.id for photo paths

    # ✅ save uploaded photos (filesystem) + store relative path in DB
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

    return RedirectResponse(url=request.url_for("con_weld_index"), status_code=303)


@router.post("/welding-cutting/{rec_id}", name="con_weld_update")
async def con_weld_update(rec_id: int, request: Request, db: Session = Depends(get_db), user=Depends(get_current_consultant)):
    rec = db.query(WeldingCuttingChecklist).get(rec_id)
    if not rec:
        raise HTTPException(status_code=404, detail="Checklist not found")

    user_safe = _get_user_safe(request)
    me_id = getattr(user_safe, "id", None)

    # PRIVATE visibility rule
    if (rec.access or "PUBLIC").upper() == "PRIVATE" and _owner_id(rec) not in (None, me_id):
        raise HTTPException(status_code=403, detail="Not allowed")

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
    rec.inspection_date = _parse_date(form.get("inspection_date"))

    for i in range(1, 19):
        setattr(rec, f"pw{i}", _pick_yna(form, f"pw{i}"))
    for i in range(1, 4):
        setattr(rec, f"dw{i}", _pick_yna(form, f"dw{i}"))
    for i in range(1, 4):
        setattr(rec, f"end{i}", _pick_yna(form, f"end{i}"))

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

    # Approval (consultant)
    approval_status = (form.get("approval_status") or rec.approval_status or "UNDER_REVIEW").strip().upper()
    rec.approval_status = approval_status
    rec.status = approval_status
    rec.approval_comments = _get("approval_comments")
    rec.approval_name = _get("approval_name")
    rec.approval_date = _parse_date(form.get("approval_date"))
    rec.approval_signature_data = _get("approval_signature_data")

    # Access
    access = form.get("access")
    if access:
        rec.access = access.strip().upper()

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
    return RedirectResponse(url=request.url_for("con_weld_index"), status_code=303)


@router.get("/welding-cutting/{rec_id}/photo/{which}", name="con_weld_photo")
def con_weld_photo(rec_id: int, which: str, request: Request, db: Session = Depends(get_db), user=Depends(get_current_consultant)):
    user_safe = _get_user_safe(request)
    me_id = getattr(user_safe, "id", None)

    rec = db.query(WeldingCuttingChecklist).get(rec_id)
    if not rec:
        raise HTTPException(status_code=404, detail="Checklist not found")

    rec_role = (rec.role or "CONSULTANT").upper()
    rec_access = (rec.access or "PUBLIC").upper()
    owner_id = _owner_id(rec)

    # ✅ same access rules as list page
    if rec_role == "CONSULTANT":
        if rec_access == "PRIVATE" and owner_id not in (None, me_id):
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


@router.post("/welding-cutting/{rec_id}/toggle", name="con_weld_toggle")
def con_weld_toggle(rec_id: int, request: Request, db: Session = Depends(get_db), user=Depends(get_current_consultant)):
    rec = db.query(WeldingCuttingChecklist).get(rec_id)
    if not rec:
        raise HTTPException(status_code=404, detail="Checklist not found")

    user_safe = _get_user_safe(request)
    me_id = getattr(user_safe, "id", None)

    # PRIVATE visibility rule (BSC-style)
    if (rec.access or "PUBLIC").upper() == "PRIVATE" and _owner_id(rec) not in (None, me_id):
        raise HTTPException(status_code=403, detail="Not allowed")

    now = datetime.now(timezone.utc)

    # Determine start_dt (prefer inspection_date else created_at)
    start_dt = rec.created_at
    if rec.inspection_date:
        start_dt = datetime(rec.inspection_date.year, rec.inspection_date.month, rec.inspection_date.day, tzinfo=timezone.utc)
    else:
        if start_dt and start_dt.tzinfo is None:
            start_dt = start_dt.replace(tzinfo=timezone.utc)

    if rec.elapsed_days is None:
        rec.elapsed_days = 0

    if rec.is_closed:
        # CLOSED -> OPEN
        rec.is_closed = False
        rec.record_status = "OPEN"
        rec.closed_at = None
        rec.opened_at = now
    else:
        # OPEN -> CLOSED: add days since opened_at (or start_dt if first cycle)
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

    rec.updated_at = now
    rec.action_by = get_username_for_audit(request, db=db)
    db.add(rec)
    db.commit()

    return RedirectResponse(url=request.url_for("con_weld_index"), status_code=303)


@router.get("/welding-cutting/{rec_id}/export", response_class=FileResponse, name="con_weld_export")
def con_weld_export(rec_id: int, db: Session = Depends(get_db), user=Depends(get_current_consultant)):
    rec = db.query(WeldingCuttingChecklist).get(rec_id)
    if not rec:
        raise HTTPException(status_code=404, detail="Checklist not found")

    out_path = export_welding_cutting_to_word(rec)
    filename = os.path.basename(out_path)
    return FileResponse(
        path=out_path,
        filename=filename,
        media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    )



# ----------------------- HSE OBSERVATION RECORD -----------------------

@router.get("/consultant/hse/observation", response_class=HTMLResponse, name="con_hse_observation_index")
def con_hse_observation_index(request: Request, db: Session = Depends(get_db)):
    """
    Consultants can see:
      - Their own items (any access)
      - All PUBLIC consultant items
      - All contractor items (created_by_role == 'CONTRACTOR')
    """
    cur = get_user_safe_from_session(request) or {}
    cur_id = cur.get("id")

    q = (
        db.query(ConsultantHSEObservation)
        .filter(
            (ConsultantHSEObservation.created_by_user_id == cur_id)
            | (ConsultantHSEObservation.access == "PUBLIC")
            | (ConsultantHSEObservation.created_by_role == "CONTRACTOR")
        )
        .order_by(ConsultantHSEObservation.created_at.desc())
    )
    items = q.all()

    rows = []
    for x in items:
        # map follow-up status to label + color
        fu = (x.followup_status or "").upper()
        if fu == "APPROVED":
            fu_cls, fu_label = "bg-green-100 text-green-700", "Approved"
        elif fu in ("APPROVED_WITH_COMMENT", "APPROVED WITH COMMENT", "APPROVED_WITH_COMMENTS"):
            fu_cls, fu_label = "bg-blue-100 text-blue-700", "Approved with comment"
        elif fu == "REJECTED":
            fu_cls, fu_label = "bg-red-100 text-red-700", "Rejected"
        else:
            fu_cls, fu_label = "bg-gray-100 text-gray-700", "Under Review"

        intake = x.date_raised or x.created_at
        days_passed = _days_between(intake, x.closed_at)

        rows.append({
            "item": x,
            "fu_cls": fu_cls,
            "fu_label": fu_label,
            "comment": x.approval_comments or x.followup_evidence or "",
            "intake_date": (
                intake.date().isoformat()
                if hasattr(intake, "date") else (intake.isoformat() if intake else None)
            ),
            "days_passed": days_passed,
        })

    return templates.TemplateResponse(
        "consultant/hse/observation_list.html",
        {"request": request, "rows": rows},
    )




# Toggle Open/Closed

@router.post("/consultant/hse/observation/{obs_id}/toggle", name="con_hse_observation_toggle")
async def con_hse_observation_toggle(obs_id: int, request: Request, db: Session = Depends(get_db)):
    item = db.query(ConsultantHSEObservation).get(obs_id)
    if not item:
        raise HTTPException(status_code=404, detail="Observation not found")

    new_closed = not bool(item.is_closed)
    item.is_closed = new_closed
    item.closed_at = datetime.utcnow() if new_closed else None

    # Keep legacy text status synced if you wish
    item.status = "CLOSED" if item.is_closed else "OPEN"

    # Stamp who toggled
    item.action_by = get_username_for_audit(request, db=None)

    db.commit()
    return RedirectResponse(url=request.url_for("con_hse_observation_index"), status_code=303)


# -----------------------
# Create / Detail / Update
# -----------------------
@router.get("/consultant/hse/observations/new", response_class=HTMLResponse, name="con_hse_observation_new")
def con_hse_observation_new(request: Request):
    return templates.TemplateResponse(
        "consultant/hse/observation_form.html",
        {"request": request, "item": None, "user": get_user_safe_from_session(request)},
    )

@router.get("/consultant/hse/observations/{obs_id}", response_class=HTMLResponse, name="con_hse_observation_detail")
def con_hse_observation_detail(obs_id: int, request: Request, db: Session = Depends(get_db)):
    item = db.query(ConsultantHSEObservation).get(obs_id)
    if not item:
        raise HTTPException(status_code=404, detail="Observation not found")
    return templates.TemplateResponse(
        "consultant/hse/observation_form.html",
        {"request": request, "item": item, "user": get_user_safe_from_session(request)},
    )

@router.post("/consultant/hse/observations/new", name="con_hse_observation_create")
async def con_hse_observation_create(request: Request, db: Session = Depends(get_db)):
    """
    Create a new HSE observation.
    - Sets provenance (created_by_user_id, created_by_role)
    - Sets access (PUBLIC/PRIVATE)
    - Stamps action_by from session name (prefers users.name)
    """
    form = await request.form()
    def get(name): return (form.get(name) or "").strip() or None

    # provenance
    cur = get_user_safe_from_session(request) or {}
    cur_id = cur.get("id")
    cur_role = (cur.get("role") or "").upper() or "CONSULTANT"

    # access
    raw_access = (get("access") or "PUBLIC").upper()
    access_val = "PRIVATE" if raw_access == "PRIVATE" else "PUBLIC"

    item = ConsultantHSEObservation(
        # Header / general
        obs_ref=get("obs_ref"),
        date_raised=_get_date(form, "date_raised"),
        cluster=get("cluster"),
        directorate_cbu=get("directorate_cbu"),
        project_name=get("project_name"),
        project_no=get("project_no"),
        supervising_consultant=get("supervising_consultant"),
        contractor=get("contractor"),
        location_visited=get("location_visited"),
        observer=get("observer"),

        # 1) Observation
        observation_text=get("observation_text"),
        observation_sign_name=get("observation_sign_name"),
        observation_signature_data=get("observation_signature_data"),
        observation_sign_date=_get_date(form, "observation_sign_date"),

        # 2) Root cause
        root_cause=get("root_cause"),

        # 3) Corrective action
        corrective_action=get("corrective_action"),

        # 4) Preventive action
        preventive_action=get("preventive_action"),
        proposed_action_date=_get_date(form, "proposed_action_date"),
        contractor_sign_name=get("contractor_sign_name"),
        contractor_signature_data=get("contractor_signature_data"),
        contractor_sign_date=_get_date(form, "contractor_sign_date"),

        # Consultant approval
        approval_status=get("approval_status"),
        approval_comments=get("approval_comments"),
        approval_name=get("approval_name"),
        approval_signature_data=get("approval_signature_data"),
        approval_date=_get_date(form, "approval_date"),

        # 5) Follow-up & close-out
        followup_evidence=get("followup_evidence"),
        followup_status=get("followup_status"),
        followup_comments=get("followup_comments"),
        followup_name=get("followup_name"),
        followup_signature_data=get("followup_signature_data"),
        followup_date=_get_date(form, "followup_date"),

        # Workflow / audit
        is_closed=_get_bool(form, "is_closed", default=False),
        status=("CLOSED" if _get_bool(form, "is_closed", default=False) else "OPEN"),
        action_by=get_username_for_audit(request, db=db),

        # Access / provenance
        access=access_val,
        created_by_user_id=cur_id,
        created_by_role=cur_role,

        created_at=datetime.utcnow(),
    )

    db.add(item)
    db.commit()
    db.refresh(item)
    return RedirectResponse(request.url_for("con_hse_observation_index"), status_code=303)

@router.post("/consultant/hse/observations/{obs_id}", name="con_hse_observation_update")
async def con_hse_observation_update(obs_id: int, request: Request, db: Session = Depends(get_db)):
    """
    Update existing observation.
    - Keeps status in sync with is_closed
    - Allows changing access (Public/Private)
    - Stamps action_by with current user's name
    """
    item = db.query(ConsultantHSEObservation).get(obs_id)
    if not item:
        raise HTTPException(status_code=404, detail="Observation not found")

    form = await request.form()
    def get(name): return (form.get(name) or "").strip() or None

    # Header / general
    item.obs_ref = get("obs_ref")
    item.date_raised = _get_date(form, "date_raised")
    item.cluster = get("cluster")
    item.directorate_cbu = get("directorate_cbu")
    item.project_name = get("project_name")
    item.project_no = get("project_no")
    item.supervising_consultant = get("supervising_consultant")
    item.contractor = get("contractor")
    item.location_visited = get("location_visited")
    item.observer = get("observer")

    # 1) Observation
    item.observation_text = get("observation_text")
    item.observation_sign_name = get("observation_sign_name")
    item.observation_signature_data = get("observation_signature_data")
    item.observation_sign_date = _get_date(form, "observation_sign_date")

    # 2) Root cause
    item.root_cause = get("root_cause")

    # 3) Corrective action
    item.corrective_action = get("corrective_action")

    # 4) Preventive action
    item.preventive_action = get("preventive_action")
    item.proposed_action_date = _get_date(form, "proposed_action_date")
    item.contractor_sign_name = get("contractor_sign_name")
    item.contractor_signature_data = get("contractor_signature_data")
    item.contractor_sign_date = _get_date(form, "contractor_sign_date")

    # Consultant approval
    item.approval_status = get("approval_status")
    item.approval_comments = get("approval_comments")
    item.approval_name = get("approval_name")
    item.approval_signature_data = get("approval_signature_data")
    item.approval_date = _get_date(form, "approval_date")

    # 5) Follow-up & close-out
    item.followup_evidence = get("followup_evidence")
    item.followup_status = get("followup_status")
    item.followup_comments = get("followup_comments")
    item.followup_name = get("followup_name")
    item.followup_signature_data = get("followup_signature_data")
    item.followup_date = _get_date(form, "followup_date")

    # Access (Public/Private)
    raw_access = (get("access") or item.access or "PUBLIC").upper()
    item.access = "PRIVATE" if raw_access == "PRIVATE" else "PUBLIC"

    # Workflow / audit
    current_closed = bool(item.is_closed) if item.is_closed is not None else False
    item.is_closed = get_bool(form, "is_closed", default=current_closed)
    item.status = "CLOSED" if item.is_closed else "OPEN"
    item.action_by = get_username_for_audit(request, db=db)
    item.updated_at = datetime.utcnow()

    # Ensure provenance exists (for older rows)
    if not item.created_by_user_id:
        cur = get_user_safe_from_session(request) or {}
        item.created_by_user_id = cur.get("id")
        item.created_by_role = (cur.get("role") or "").upper() or "CONSULTANT"

    db.commit()
    db.refresh(item)
    return RedirectResponse(request.url_for("con_hse_observation_index"), status_code=303)

@router.get("/consultant/hse/observations/{obs_id}/export", name="con_hse_observation_export")
def con_hse_observation_export(obs_id: int, request: Request, db: Session = Depends(get_db)):
    item = db.query(ConsultantHSEObservation).get(obs_id)
    if not item:
        raise HTTPException(status_code=404, detail="Observation not found")

    # (Optional) access checks here if needed

    out_path = export_hse_observation_to_word(item)  # writes the file
    out = Path(out_path)
    return FileResponse(
        path=str(out),
        media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        filename=out.name,
    )


# -----------------------
# HSE ACCIDENT REPORT
# -----------------------

def _build_accident_row(x: ConsultantAccidentReport):
    """
    Helper to build the dict structure used by the templates
    (fu pill, intake date, days, access, action_by_name, etc.).
    """
    fu = (x.approval_status or "").upper()
    if fu == "APPROVED":
        fu_cls, fu_label = "bg-green-100 text-green-700", "Approved"
    elif fu in ("APPROVED_WITH_COMMENTS", "APPROVED WITH COMMENTS", "APPROVED_WITH_COMMENT"):
        fu_cls, fu_label = "bg-blue-100 text-blue-700", "Approved with comments"
    elif fu == "REJECTED":
        fu_cls, fu_label = "bg-red-100 text-red-700", "Rejected"
    else:
        fu_cls, fu_label = "bg-gray-100 text-gray-700", "Under Review"

    intake = x.date_of_incident or x.created_at
    if isinstance(intake, datetime):
        intake_str = intake.date().isoformat()
    else:
        intake_str = intake.isoformat() if intake else None

    return {
        "item": x,
        "fu_cls": fu_cls,
        "fu_label": fu_label,
        "comment": x.approval_comments or "",
        "intake_date": intake_str,
        "days_passed": x.days_passed,
        "action_by_name": x.action_by or "—",
        "access": (x.access or "PUBLIC").upper(),
        # optional: if you later join with users to get role
        "role": getattr(getattr(x, "user", None), "role", "CONSULTANT"),
    }


@router.get("/consultant/hse/accidents", response_class=HTMLResponse, name="con_accident_index")
def con_accident_index(
    request: Request,
    db: Session = Depends(get_db),
    user = Depends(get_current_consultant),
):
    me = request.session.get("user_id")

    q = db.query(ConsultantAccidentReport).order_by(ConsultantAccidentReport.created_at.desc())
    items = q.all()

    consultant_rows = []
    contractor_rows = []

    myname = (get_user_safe_from_session(request) or {}).get("name")

    for x in items:
        # Respect access=PRIVATE: only show to the person who created it
        if (x.access or "PUBLIC").upper() == "PRIVATE":
            # You might want to use user_id here instead of name, but keeping your pattern:
            if not myname or (x.action_by or "") != myname:
                continue

        fu = (x.approval_status or "").upper()
        if fu == "APPROVED":
            fu_cls, fu_label = "bg-green-100 text-green-700", "Approved"
        elif fu in ("APPROVED_WITH_COMMENTS", "APPROVED WITH COMMENTS", "APPROVED_WITH_COMMENT"):
            fu_cls, fu_label = "bg-blue-100 text-blue-700", "Approved with comments"
        elif fu == "REJECTED":
            fu_cls, fu_label = "bg-red-100 text-red-700", "Rejected"
        else:
            fu_cls, fu_label = "bg-gray-100 text-gray-700", "Under Review"

        intake = x.date_of_incident or x.created_at
        if isinstance(intake, datetime):
            intake_str = intake.date().isoformat()
        else:
            intake_str = intake.isoformat() if intake else None

        row = {
            "item": x,
            "fu_cls": fu_cls,
            "fu_label": fu_label,
            "comment": x.approval_comments or "",
            "intake_date": intake_str,
            "days_passed": x.days_passed,
            "action_by_name": x.action_by or "—",
            "access": (x.access or "PUBLIC").upper(),
            "role": (x.role or "CONSULTANT").upper(),
        }

        if row["role"] == "CONTRACTOR":
            contractor_rows.append(row)
        else:
            consultant_rows.append(row)

    return templates.TemplateResponse(
        "consultant/hse/accident_list.html",
        {
            "request": request,
            "consultant_rows": consultant_rows,
            "contractor_rows": contractor_rows,
            "role": "consultant",
        },
    )


@router.get("/consultant/hse/accidents/new", response_class=HTMLResponse, name="con_accident_new")
def con_accident_new(
    request: Request,
    user = Depends(get_current_consultant),
):
    """
    New accident form (consultant).
    """
    user_ctx = get_user_safe_from_session(request)
    return templates.TemplateResponse(
        "consultant/hse/accident_form.html",
        {
            "request": request,
            "role": "consultant",
            "item": None,
            "record": None,
            "user": user_ctx,
            "show_consultant_approval": True,  # 👈 important
        },
    )


@router.get("/consultant/hse/accidents/{acc_id}", response_class=HTMLResponse, name="con_accident_detail")
def con_accident_detail(
    acc_id: int,
    request: Request,
    db: Session = Depends(get_db),
    user = Depends(get_current_consultant),
):
    """
    Edit / view accident form (consultant).
    """
    item = db.query(ConsultantAccidentReport).get(acc_id)
    if not item:
        raise HTTPException(status_code=404, detail="Accident report not found")

    user_ctx = get_user_safe_from_session(request)
    return templates.TemplateResponse(
        "consultant/hse/accident_form.html",
        {
            "request": request,
            "role": "consultant",
            "item": item,
            "record": item,
            "user": user_ctx,
            "show_consultant_approval": True,  # 👈 here too
        },
    )


@router.post("/consultant/hse/accidents/new", name="con_accident_create")
async def con_accident_create(
    request: Request,
    db: Session = Depends(get_db),
    user = Depends(get_current_consultant),
):
    form = await request.form()

    # --- Build model instance ---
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

        # We keep legacy time_of_incident empty or you can still use it if needed
        time_of_incident=None,

        start_time=_get(form, "start_time"),
        end_time=_get(form, "end_time"),

        street=_get(form, "street"),
        district=_get(form, "district"),
        city=_get(form, "city"),

        # Optional free-text location (you can map a separate box to this, or leave as None)
        location=_get(form, "location"),

        # 3) Incident Type
        incident_type=_get(form, "incident_type"),
        incident_type_other=_get(form, "incident_type_other"),

        # 4) Description
        accident_description=_get(form, "accident_description"),

        # 5) Reason (Reasons textarea in the form)
        immediate_cause=_get(form, "reason"),

        # Legacy extra cause fields (unused in the current form but kept)
        underlying_cause=None,
        injury_nature=None,
        body_part_affected=None,
        property_damage=None,

        # 6) Work Impact
        impact=_get(form, "impact"),

        # 7) Human Losses — Person 1
        severity=_get(form, "severity1"),
        job_title=_get(form, "job_title1"),
        nationality=_get(form, "nationality1"),
        id_number=_get(form, "id_number1"),
        human_loss_name=_get(form, "human_loss_name1"),

        # Person 2
        severity_2=_get(form, "severity2"),
        job_title_2=_get(form, "job_title2"),
        nationality_2=_get(form, "nationality2"),
        id_number_2=_get(form, "id_number2"),
        human_loss_name_2=_get(form, "human_loss_name2"),

        # Person 3
        severity_3=_get(form, "severity3"),
        job_title_3=_get(form, "job_title3"),
        nationality_3=_get(form, "nationality3"),
        id_number_3=_get(form, "id_number3"),
        human_loss_name_3=_get(form, "human_loss_name3"),

        financial_losses=_get(form, "financial_losses"),
        control_measures=_get(form, "control_measures"),

        # 8) Involved Entities
        involved_civil_defense=_get_bool(form, "involved_civil_defense"),
        involved_red_crescent=_get_bool(form, "involved_red_crescent"),
        involved_police=_get_bool(form, "involved_police"),
        involved_traffic=_get_bool(form, "involved_traffic"),
        involved_other=_get(form, "involved_other"),

        # 9) Report Type
        report_type=_get(form, "report_type"),

        # 10) Reported by (Reporter / Contractor)
        reported_by_name=_get(form, "reported_by_name"),
        reported_by_signature_data=_get(form, "reported_by_signature_data"),
        reported_by_date=_get_date(form, "reported_by_date"),

        # 11) Consultant / HSSE Approval
        approval_status=_get(form, "approval_status"),
        approval_comments=_get(form, "approval_comments"),
        approval_name=_get(form, "approval_name"),
        approval_signature_data=_get(form, "approval_signature_data"),
        approval_date=_get_date(form, "approval_date"),



        # Access & status
        access=(_get(form, "access") or "PUBLIC").upper(),
        record_status="OPEN",
        status="OPEN",
        is_closed=False,
        closed_at=None,

        # Audit / ownership
        role=getattr(user, "role", "CONSULTANT"),
        action_by=get_username_for_audit(request, db=db),
        user_id=getattr(user, "id", None),

        created_at=datetime.utcnow(),
    )

    db.add(item)
    db.commit()
    db.refresh(item)

    return RedirectResponse(
        request.url_for("con_accident_index"),
        status_code=303,
    )


@router.post("/consultant/hse/accidents/{acc_id}/toggle", name="con_accident_toggle")
async def con_accident_toggle(
    acc_id: int,
    request: Request,
    db: Session = Depends(get_db),
    user = Depends(get_current_consultant),
):
    """
    Toggle accident OPEN/CLOSED (consultant only).
    """
    item = db.query(ConsultantAccidentReport).get(acc_id)
    if not item:
        raise HTTPException(status_code=404, detail="Accident report not found")

    new_closed = not bool(item.is_closed)
    item.is_closed = new_closed
    item.status = "CLOSED" if new_closed else "OPEN"
    item.closed_at = datetime.utcnow() if new_closed else None
    db.commit()

    return RedirectResponse(
        request.url_for("con_accident_index"),
        status_code=303,
    )

@router.post("/consultant/hse/accidents/{acc_id}", name="con_accident_update")
async def con_accident_update(
    acc_id: int,
    request: Request,
    db: Session = Depends(get_db),
    user = Depends(get_current_consultant),
):
    item = db.query(ConsultantAccidentReport).get(acc_id)
    if not item:
        raise HTTPException(status_code=404, detail="Accident report not found")

    form = await request.form()

    # 1) Site & Parties
    item.report_ref = _get(form, "report_ref")
    item.project_name = _get(form, "project_name")
    item.project_no = _get(form, "project_no")
    item.contractor = _get(form, "contractor")

    item.department = _get(form, "department")
    item.department_other = _get(form, "department_other")

    # 2) Date, time & location
    item.date_of_incident = _get_date(form, "date_of_incident")
    item.start_time = _get(form, "start_time")
    item.end_time = _get(form, "end_time")

    item.street = _get(form, "street")
    item.district = _get(form, "district")
    item.city = _get(form, "city")

    item.location = _get(form, "location")

    # 3) Incident type
    item.incident_type = _get(form, "incident_type")
    item.incident_type_other = _get(form, "incident_type_other")

    # 4) Description
    item.accident_description = _get(form, "accident_description")

    # 5) Reason
    item.immediate_cause = _get(form, "reason")

    # 6) Impact
    item.impact = _get(form, "impact")

    # 7) Human Losses — Person 1
    item.severity = _get(form, "severity1")
    item.job_title = _get(form, "job_title1")
    item.nationality = _get(form, "nationality1")
    item.id_number = _get(form, "id_number1")
    item.human_loss_name = _get(form, "human_loss_name1")

    # Person 2
    item.severity_2 = _get(form, "severity2")
    item.job_title_2 = _get(form, "job_title2")
    item.nationality_2 = _get(form, "nationality2")
    item.id_number_2 = _get(form, "id_number2")
    item.human_loss_name_2 = _get(form, "human_loss_name2")

    # Person 3
    item.severity_3 = _get(form, "severity3")
    item.job_title_3 = _get(form, "job_title3")
    item.nationality_3 = _get(form, "nationality3")
    item.id_number_3 = _get(form, "id_number3")
    item.human_loss_name_3 = _get(form, "human_loss_name3")

    item.financial_losses = _get(form, "financial_losses")
    item.control_measures = _get(form, "control_measures")

    # 8) Involved entities
    item.involved_civil_defense = _get_bool(form, "involved_civil_defense")
    item.involved_red_crescent = _get_bool(form, "involved_red_crescent")
    item.involved_police = _get_bool(form, "involved_police")
    item.involved_traffic = _get_bool(form, "involved_traffic")
    item.involved_other = _get(form, "involved_other")

    # 9) Report type
    item.report_type = _get(form, "report_type")

    # 10) Reporter
    item.reported_by_name = _get(form, "reported_by_name")
    item.reported_by_signature_data = _get(form, "reported_by_signature_data")
    item.reported_by_date = _get_date(form, "reported_by_date")

    # 11) Consultant / HSSE approval
    item.approval_status = _get(form, "approval_status")
    item.approval_comments = _get(form, "approval_comments")
    item.approval_name = _get(form, "approval_name")
    item.approval_signature_data = _get(form, "approval_signature_data")
    item.approval_date = _get_date(form, "approval_date")

    # Access (don’t overwrite with None so existing stays)
    new_access = _get(form, "access")
    if new_access:
        item.access = new_access.upper()

    # Don’t change is_closed/record_status here – that’s controlled by toggle
    item.action_by = get_username_for_audit(request, db=db)
    item.updated_at = datetime.utcnow()

    db.commit()
    db.refresh(item)

    return RedirectResponse(
        request.url_for("con_accident_index"),
        status_code=303,
    )


@router.get("/consultant/hse/accidents/{acc_id}/export", name="con_accident_export")
def con_accident_export(
    acc_id: int,
    db: Session = Depends(get_db),
    user = Depends(get_current_consultant),
):
    item = db.query(ConsultantAccidentReport).get(acc_id)
    if not item:
        raise HTTPException(status_code=404, detail="Accident report not found")

    out_path = export_accident_report_docx(item)
    return FileResponse(
        out_path,
        filename=f"Accident_Report_{item.report_ref or item.id}.docx",
        media_type=(
            "application/"
            "vnd.openxmlformats-officedocument.wordprocessingml.document"
        ),
    )