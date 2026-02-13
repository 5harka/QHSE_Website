# app/services/export_hse_observation.py
from __future__ import annotations
from mailmerge import MailMerge
from datetime import datetime
from pathlib import Path
from app.models.consultant_hse_observation import ConsultantHSEObservation

TEMPLATE_PATH = Path("app/files/hse/PMF-017-HSE-012_02 HSE Observation Record.docx")
EXPORT_DIR = Path("app/files/exports")
EXPORT_DIR.mkdir(parents=True, exist_ok=True)

def _fmt(d):
    if not d: return ""
    if hasattr(d, "strftime"): return d.strftime("%Y-%m-%d")
    return str(d)

def _tick(status: str | None, target: str) -> str:
    s = (status or "").upper()
    return "☒" if s == target else "☐"

def export_hse_observation_to_word(item: ConsultantHSEObservation) -> str:
    if not TEMPLATE_PATH.exists():
        raise FileNotFoundError(f"Template not found: {TEMPLATE_PATH}")

    with MailMerge(TEMPLATE_PATH) as doc:
        data = {
            "obs_ref": item.obs_ref or "",
            "date_raised": _fmt(item.date_raised),
            "cluster": item.cluster or "",
            "directorate_cbu": item.directorate_cbu or "",
            "project_name": item.project_name or "",
            "project_no": item.project_no or "",
            "supervising_consultant": item.supervising_consultant or "",
            "contractor": item.contractor or "",
            "location_visited": item.location_visited or "",
            "observer": item.observer or "",

            "observation_text": item.observation_text or "",
            "observation_sign_name": item.observation_sign_name or "",
            "observation_sign_date": _fmt(item.observation_sign_date),

            "root_cause": item.root_cause or "",
            "corrective_action": item.corrective_action or "",
            "preventive_action": item.preventive_action or "",
            "proposed_action_date": _fmt(item.proposed_action_date),
            "contractor_sign_name": item.contractor_sign_name or "",

            # Consultant approval ticks
            "approval_status_tick_approved": _tick(item.approval_status, "APPROVED"),
            "approval_status_tick_awc": _tick(item.approval_status, "APPROVED_WITH_COMMENTS"),
            "approval_status_tick_rejected": _tick(item.approval_status, "REJECTED"),
            "approval_comments": item.approval_comments or "",
            "approval_name": item.approval_name or "",
            "approval_date": _fmt(item.approval_date),

            # Follow-up ticks
            "followup_evidence": item.followup_evidence or "",
            "followup_status_tick_approved": _tick(item.followup_status, "APPROVED"),
            "followup_status_tick_awc": _tick(item.followup_status, "APPROVED_WITH_COMMENTS"),
            "followup_status_tick_rejected": _tick(item.followup_status, "REJECTED"),
            "followup_comments": item.followup_comments or "",
            "followup_name": item.followup_name or "",
            "followup_date": _fmt(item.followup_date),
        }

        doc.merge(**data)
        filename = f"HSE_Observation_{item.id}_{datetime.now():%Y%m%d_%H%M%S}.docx"
        out_path = EXPORT_DIR / filename
        doc.write(out_path)

    return str(out_path)
