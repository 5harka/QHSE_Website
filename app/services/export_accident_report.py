from pathlib import Path
from datetime import datetime

from mailmerge import MailMerge

from app.models.consultant_accident_report import ConsultantAccidentReport

# Path to the Accident Reporting Form template
TEMPLATE_PATH = Path(
    "app/files/hse/00_BS01_FM_010.01_02 Accident Reporting Form.docx"
)

# Where generated Word files will be stored
EXPORT_DIR = Path("app/files/exports")


def _fmt_date(d) -> str:
    if not d:
        return ""
    return d.strftime("%Y-%m-%d")


def _fmt_day(d) -> str:
    if not d:
        return ""
    # e.g. "Sunday", "Monday" etc.
    return d.strftime("%A")


def _box_from_choice(value: str | None, expected: str) -> str:
    """
    Returns ☒ if choice == expected, otherwise ☒ for others remains False.
    Case-insensitive.
    """
    if (value or "").upper() == expected.upper():
        return "☒"
    return "☐"


def _box_from_bool(flag: bool | None) -> str:
    return "☒" if flag else "☐"


def export_accident_report_docx(rec: ConsultantAccidentReport) -> str:
    """
    Create a Word document for the given accident report.

    The Word template must have merge fields matching the keys used
    in the 'data' dictionary below.
    """
    EXPORT_DIR.mkdir(parents=True, exist_ok=True)

    with MailMerge(TEMPLATE_PATH) as doc:
        # -----------------------------
        # Basic header / site details
        # -----------------------------
        data: dict[str, str] = {}

        # You can later add WSD/BU, Department, Supervision, Cluster, etc. when
        # you add them to the model + form. For now we keep them empty.
        data["water_services_department"] = ""      # optional, not in model yet
        data["business_unit"] = ""                  # optional
        data["department"] = ""                     # optional
        data["cluster"] = ""                        # optional
        data["cluster_other"] = ""                  # optional

        data["site_project_name"] = rec.project_name or ""
        data["project_no"] = rec.project_no or ""
        data["contractor_name"] = rec.contractor or ""
        data["supervision_consultant"] = ""         # not stored yet

        # Location
        data["street"] = rec.street or ""
        data["district"] = rec.district or ""
        data["city"] = rec.city or ""
        data["incident_location"] = rec.location or ""


        # Department checkboxes (O&M / Projects / Other)
        dept = (rec.department or "").upper()

        data["department_om"] = _box_from_choice(dept, "OM")
        data["department_projects"] = _box_from_choice(dept, "PROJECTS")
        data["department_other_box"] = _box_from_choice(dept, "OTHER")
        data["department_other_text"] = rec.department_other or ""

        # Date & time
        data["incident_date"] = _fmt_date(rec.date_of_incident)
        data["incident_day"] = _fmt_day(rec.date_of_incident)
        data["start_time"] = rec.start_time or ""
        data["end_time"] = rec.end_time or ""

        # -----------------------------
        # Incident type checkboxes
        # -----------------------------
        # We assume rec.incident_type in:
        #  BREAKDOWN / THEFT / FIRE / ALARM / COLLAPSE / SUFFOCATION /
        #  TRAFFIC / LEAKAGE / DEATH / INJURY / OTHER
        itype = (rec.incident_type or "").upper()

        data["incident_breakdown"] = _box_from_choice(itype, "BREAKDOWN")
        data["incident_theft"] = _box_from_choice(itype, "THEFT")
        data["incident_fire"] = _box_from_choice(itype, "FIRE")
        data["incident_alarm"] = _box_from_choice(itype, "ALARM")
        data["incident_collapse"] = _box_from_choice(itype, "COLLAPSE")
        data["incident_suffocation"] = _box_from_choice(itype, "SUFFOCATION")
        data["incident_traffic"] = _box_from_choice(itype, "TRAFFIC")
        data["incident_leakage"] = _box_from_choice(itype, "LEAKAGE")
        data["incident_death"] = _box_from_choice(itype, "DEATH")
        data["incident_injury"] = _box_from_choice(itype, "INJURY")
        data["incident_other_box"] = _box_from_choice(itype, "OTHER")
        data["incident_other_text"] = rec.incident_type_other or ""

        # -----------------------------
        # Narrative fields
        # -----------------------------
        data["description"] = rec.accident_description or ""
        data["reasons"] = rec.immediate_cause or ""
        data["impact"] = rec.impact or ""

        # -----------------------------
        # Human Losses (3 rows)
        # -----------------------------
        # Row 1
        data["severity1"] = rec.severity or ""
        data["job_title1"] = rec.job_title or ""
        data["nationality1"] = rec.nationality or ""
        data["id_number1"] = rec.id_number or ""
        data["human_loss_name1"] = rec.human_loss_name or ""

        # Row 2
        data["severity2"] = rec.severity_2 or ""
        data["job_title2"] = rec.job_title_2 or ""
        data["nationality2"] = rec.nationality_2 or ""
        data["id_number2"] = rec.id_number_2 or ""
        data["human_loss_name2"] = rec.human_loss_name_2 or ""

        # Row 3
        data["severity3"] = rec.severity_3 or ""
        data["job_title3"] = rec.job_title_3 or ""
        data["nationality3"] = rec.nationality_3 or ""
        data["id_number3"] = rec.id_number_3 or ""
        data["human_loss_name3"] = rec.human_loss_name_3 or ""

        # Extra human-loss section fields
        data["financial_losses"] = rec.financial_losses or ""
        data["control_measures"] = rec.control_measures or ""

        # -----------------------------
        # Involved entities checkboxes
        # -----------------------------
        data["inv_civil_defense"] = _box_from_bool(rec.involved_civil_defense)
        data["inv_red_crescent"] = _box_from_bool(rec.involved_red_crescent)
        data["inv_police"] = _box_from_bool(rec.involved_police)
        data["inv_traffic"] = _box_from_bool(rec.involved_traffic)
        data["inv_other_box"] = _box_from_bool(bool(rec.involved_other))
        data["inv_other_text"] = rec.involved_other or ""

        # -----------------------------
        # Report Type checkboxes
        # -----------------------------
        rtype = (rec.report_type or "").upper()
        data["report_type_final"] = _box_from_choice(rtype, "FINAL")
        data["report_type_initial"] = _box_from_choice(rtype, "INITIAL")

        # -----------------------------
        # Reporter & HSSE manager
        # -----------------------------
        # Reporter (bottom-right side in template)
        data["reporter_name"] = rec.reported_by_name or ""
        data["reporter_title"] = ""        # not stored yet
        data["reporter_mobile"] = ""       # not stored yet

        # HSSE Manager / Consultant
        data["hsse_name"] = rec.approval_name or ""
        data["hsse_title"] = ""            # not stored yet
        data["hsse_mobile"] = ""           # not stored yet

        # -----------------------------
        # Merge and export
        # -----------------------------
        doc.merge(**data)

        filename = f"Accident_Report_{rec.id}_{datetime.now():%Y%m%d_%H%M%S}.docx"
        out_path = EXPORT_DIR / filename
        doc.write(out_path)

    return str(out_path)
