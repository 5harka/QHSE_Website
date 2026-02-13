from mailmerge import MailMerge
from datetime import datetime
import os
from pathlib import Path
from app.models.consultant_hsse_evaluation import ConsultantHSSEEvaluation
from app.db.session import get_db

TEMPLATE_PATH = Path("app/files/hse/00_BS01_FM_025.01_02 Periodic Evaluation of Contractor HSSE Performance.docx")
EXPORT_DIR = Path("app/files/exports")
EXPORT_DIR.mkdir(parents=True, exist_ok=True)

def checkbox_for(score, val):
    return "☒" if score == val else "☐"

def export_hsse_evaluation_to_word(evaluation: ConsultantHSSEEvaluation) -> str:
    """Generate a filled Word document from a ConsultantHSSEEvaluation record."""
    if not TEMPLATE_PATH.exists():
        raise FileNotFoundError(f"Template not found: {TEMPLATE_PATH}")

    with MailMerge(TEMPLATE_PATH) as doc:
        data = {
            "contract_no": evaluation.contract_no or "",
            "contractor_name": evaluation.contractor_name or "",
            "project_name": evaluation.project_name or "",
            "site_name": evaluation.site_name or "",
            "cluster": evaluation.cluster or "",
            "evaluation_period": evaluation.evaluation_period or "",
            "total_employees": str(evaluation.total_employees or ""),
            "remarks": evaluation.remarks or "",
            "evaluator_name": evaluation.evaluator_name or "",
            "sign_date": (
                evaluation.created_at.strftime("%Y-%m-%d")
                if evaluation.created_at else ""
            ),
            "total_score": str(evaluation.total_score or ""),
        }

        # Satisfactory tickboxes
        if evaluation.satisfactory is True:
            data["sat_yes"], data["sat_no"] = "☒", "☐"
        elif evaluation.satisfactory is False:
            data["sat_yes"], data["sat_no"] = "☐", "☒"
        else:
            data["sat_yes"], data["sat_no"] = "☐", "☐"

        # Questions tickboxes
        scores = [
            evaluation.q1_score, evaluation.q2_score, evaluation.q3_score,
            evaluation.q4_score, evaluation.q5_score, evaluation.q6_score,
            evaluation.q7_score, evaluation.q8_score, evaluation.q9_score, evaluation.q10_score
        ]
        for i, s in enumerate(scores, start=1):
            data[f"q{i}_0"] = checkbox_for(s, 0)
            data[f"q{i}_5"] = checkbox_for(s, 5)
            data[f"q{i}_10"] = checkbox_for(s, 10)

        # Merge and save
        doc.merge(**data)
        filename = f"HSSE_Evaluation_{evaluation.id}_{datetime.now():%Y%m%d_%H%M%S}.docx"
        out_path = EXPORT_DIR / filename
        doc.write(out_path)

    return str(out_path)
