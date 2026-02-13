# app/services/export_excavation_mailmerge.py
from __future__ import annotations

from pathlib import Path
from datetime import date
from typing import Dict, Any

from mailmerge import MailMerge
from app.models.excavation_trenches_checklist import ExcavationTrenchesChecklist

PROJECT_ROOT = Path(__file__).resolve().parents[2]
TEMPLATE_PATH = PROJECT_ROOT / "app/files/hse/00_HSE_FM_002.01 - Excavation Trenches Inspection.docx"
OUTPUT_DIR = PROJECT_ROOT / "app/files/out"

OUTPUT_DIR.mkdir(parents=True, exist_ok=True)


def _fmt_date(d: date | None) -> str:
    return d.strftime("%Y-%m-%d") if d else ""


def _yes_no_na(value: str | None) -> Dict[str, str]:
    """
    Given stored 'YES' / 'NO' / 'NA', return the 3 mailmerge flags.
    We'll map to 'X' in the selected cell and blank in the others.
    """
    v = (value or "").upper()
    return {
        "yes": "X" if v == "YES" else "",
        "no": "X" if v == "NO" else "",
        "na": "X" if v == "NA" else "",
    }


def export_excavation_trenches_checklist_to_word(
    record: ExcavationTrenchesChecklist,
) -> str:
    if not TEMPLATE_PATH.exists():
        raise FileNotFoundError(f"Template not found: {TEMPLATE_PATH}")

    with MailMerge(TEMPLATE_PATH) as doc:
        data: Dict[str, Any] = {}

        # Header
        data["sector"] = record.sector or ""
        data["wds_cbu"] = record.wds_cbu or ""
        data["project_name"] = record.project_name or ""
        data["supervision"] = record.supervision or ""
        data["contractor"] = record.contractor or ""
        data["contract_no"] = record.contract_no or ""
        data["city"] = record.city or ""
        data["district"] = record.district or ""
        data["street"] = record.street or ""
        data["line_no"] = record.line_no or ""
        data["trench_no"] = record.trench_no or ""
        data["trench_length"] = record.trench_length or ""
        data["trench_width"] = record.trench_width or ""

        # 53 questions
        for i in range(1, 54):
            val = getattr(record, f"q{i}")
            flags = _yes_no_na(val)
            data[f"q{i}_yes"] = flags["yes"]
            data[f"q{i}_no"] = flags["no"]
            data[f"q{i}_na"] = flags["na"]

        data["remarks"] = record.remarks or ""

        # Sign-off
        data["inspector_name"] = record.inspector_name or ""
        data["inspector_title"] = record.inspector_title or ""
        data["inspector_date"] = _fmt_date(record.inspector_date)

        data["contractor_pm_name"] = record.contractor_pm_name or ""
        data["contractor_pm_title"] = record.contractor_pm_title or ""
        data["contractor_pm_date"] = _fmt_date(record.contractor_pm_date)

        data["consultant_pm_name"] = record.consultant_pm_name or ""
        data["consultant_pm_title"] = record.consultant_pm_title or ""
        data["consultant_pm_date"] = _fmt_date(record.consultant_pm_date)

        data["nwc_pm_name"] = record.nwc_pm_name or ""
        data["nwc_pm_title"] = record.nwc_pm_title or ""
        data["nwc_pm_date"] = _fmt_date(record.nwc_pm_date)

        doc.merge(**data)

        out_name = f"Excavation_Trenches_Checklist_{record.id or 'new'}.docx"
        out_path = OUTPUT_DIR / out_name
        doc.write(out_path)

    return str(out_path)
