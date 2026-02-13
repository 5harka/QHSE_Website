"""
Chlorine Building Checklist (CBCL) — Word export helper.

Pattern matches the Building Safety Checklist (BSC) export:
- Uses MailMerge to fill merge fields
- Uses token replacement + python-docx to inject before/after photos into the template

Template requirements
---------------------
Your DOCX template should contain merge fields:
- sector, wds_cbu, site, supervision, operator, address, crew_total, checklist_date
- inspector_name, inspector_title, inspector_date
- site_resp_name, site_resp_title, site_resp_date
- before_photo_comment, after_photo_comment
- before_photo, after_photo   (these are set to token strings then replaced with images)

Checkbox fields (YES/NO/NA):
- i1_YES / i1_NO / i1_NA  ... up to i31_*
- ppe1_* ... ppe12_*
- fa1_* ... fa3_*
"""

from __future__ import annotations

import os
from datetime import date, datetime
from pathlib import Path
from typing import Optional

from docx import Document
from docx.shared import Inches
from mailmerge import MailMerge

# Import your SQLAlchemy model type for type hints (optional)
# from app.models.hse import ChlorineBuildingChecklist
# If your project structure differs, adjust the import.
try:
    from app.models.hse.chlorine_building_checklist import ChlorineBuildingChecklist  # type: ignore
except Exception:  # pragma: no cover
    ChlorineBuildingChecklist = object  # type: ignore


# -----------------------------
# Paths (match your BSC pattern)
# -----------------------------
APP_DIR = Path("app")
STATIC_DIR = APP_DIR / "static"
EXPORT_DIR = STATIC_DIR / "exports" / "hse"

# Default template path in the project (adjust if you store templates elsewhere)
DEFAULT_TEMPLATE_PATH = APP_DIR / "files" / "hse" / "00_HSE_FM_002.01 - Chlorine Building Checklist.docx"


def _safe_text(v: object | None) -> str:
    return "" if v is None else str(v)


def _fmt_date(d: date | datetime | None) -> str:
    if not d:
        return ""
    if isinstance(d, datetime):
        d = d.date()
    return d.strftime("%Y-%m-%d")


def _yna_box(value: str | None, target: str) -> str:
    """Return ☒ / ☐ for YES / NO / NA."""
    if not value:
        return "☐"
    return "☒" if value.upper() == target.upper() else "☐"


def _replace_token_with_image(
    doc: Document,
    token: str,
    image_path: Path,
    *,
    width_in: float = 3.5,
) -> None:
    """
    Find a token string inside document paragraphs/tables and replace it with an image.
    Works even if the token is split across multiple runs by collapsing the paragraph.
    """
    if not image_path.exists():
        return

    def _process_paragraph(paragraph):
        full_text = "".join(run.text for run in paragraph.runs)
        if token not in full_text:
            return

        # Clear runs
        for run in paragraph.runs:
            run.text = ""

        # Rebuild: left text + image + right text
        left, right = full_text.split(token, 1)
        if left:
            paragraph.add_run(left)

        run_img = paragraph.add_run()
        run_img.add_picture(str(image_path), width=Inches(width_in))

        if right:
            paragraph.add_run(right)

    # Normal paragraphs
    for p in doc.paragraphs:
        _process_paragraph(p)

    # Tables
    for tbl in doc.tables:
        for row in tbl.rows:
            for cell in row.cells:
                for p in cell.paragraphs:
                    _process_paragraph(p)


def _inject_cbcl_photos(docx_path: Path, rec: ChlorineBuildingChecklist) -> None:
    """
    Insert before/after photos into the two photo boxes.

    At merge-time, we set before_photo/after_photo fields to token strings
    ([[BEFORE_PHOTO]], [[AFTER_PHOTO]]), then post-process the generated DOCX to
    replace tokens with the actual images saved under app/static/<relative_path>.
    """
    doc = Document(str(docx_path))

    before_rel = getattr(rec, "before_photo_path", None)
    after_rel = getattr(rec, "after_photo_path", None)

    if before_rel:
        _replace_token_with_image(doc, "[[BEFORE_PHOTO]]", STATIC_DIR / before_rel, width_in=3.5)
    if after_rel:
        _replace_token_with_image(doc, "[[AFTER_PHOTO]]", STATIC_DIR / after_rel, width_in=3.5)

    doc.save(str(docx_path))


def export_chlorine_building_checklist_to_word(
    rec: ChlorineBuildingChecklist,
    *,
    template_path: Path | None = None,
) -> str:
    """
    Export one ChlorineBuildingChecklist record to a filled Word document.

    Returns:
        Absolute path to the generated docx file.
    """
    tpl = template_path or DEFAULT_TEMPLATE_PATH
    if not tpl.exists():
        raise FileNotFoundError(f"CBCL template not found: {tpl}")

    EXPORT_DIR.mkdir(parents=True, exist_ok=True)

    ts = datetime.utcnow().strftime("%Y%m%d_%H%M%S")
    out_name = f"CBCL_{getattr(rec, 'id', 'record')}_{ts}.docx"
    out_path = EXPORT_DIR / out_name

    # -------------------------
    # Build merge fields payload
    # -------------------------
    data: dict[str, str] = {
        # General
        "sector": _safe_text(getattr(rec, "sector", None)),
        "wds_cbu": _safe_text(getattr(rec, "wds_cbu", None)),
        "site": _safe_text(getattr(rec, "site", None)),
        "supervision": _safe_text(getattr(rec, "supervision", None)),
        "operator": _safe_text(getattr(rec, "operator", None)),
        "address": _safe_text(getattr(rec, "address", None)),
        "crew_total": _safe_text(getattr(rec, "crew_total", None)),
        "checklist_date": _fmt_date(getattr(rec, "checklist_date", None)),

        # Sign-off
        "inspector_name": _safe_text(getattr(rec, "inspector_name", None)),
        "inspector_title": _safe_text(getattr(rec, "inspector_title", None)),
        "inspector_date": _fmt_date(getattr(rec, "inspector_date", None)),
        "site_resp_name": _safe_text(getattr(rec, "site_resp_name", None)),
        "site_resp_title": _safe_text(getattr(rec, "site_resp_title", None)),
        "site_resp_date": _fmt_date(getattr(rec, "site_resp_date", None)),

        # Photo comments
        "before_photo_comment": _safe_text(getattr(rec, "before_photo_comment", None)),
        "after_photo_comment": _safe_text(getattr(rec, "after_photo_comment", None)),
    }

    # Photo tokens (only insert tokens if there is a photo path)
    before_rel = getattr(rec, "before_photo_path", None)
    after_rel = getattr(rec, "after_photo_path", None)
    data["before_photo"] = "[[BEFORE_PHOTO]]" if before_rel else ""
    data["after_photo"] = "[[AFTER_PHOTO]]" if after_rel else ""

    # Chlorine Room: i1..i31
    for i in range(1, 32):
        val = getattr(rec, f"i{i}", None)
        data[f"i{i}_YES"] = _yna_box(val, "YES")
        data[f"i{i}_NO"] = _yna_box(val, "NO")
        data[f"i{i}_NA"] = _yna_box(val, "NA")

    # PPE: ppe1..ppe12
    for i in range(1, 13):
        val = getattr(rec, f"ppe{i}", None)
        data[f"ppe{i}_YES"] = _yna_box(val, "YES")
        data[f"ppe{i}_NO"] = _yna_box(val, "NO")
        data[f"ppe{i}_NA"] = _yna_box(val, "NA")

    # First Aid: fa1..fa3
    for i in range(1, 4):
        val = getattr(rec, f"fa{i}", None)
        data[f"fa{i}_YES"] = _yna_box(val, "YES")
        data[f"fa{i}_NO"] = _yna_box(val, "NO")
        data[f"fa{i}_NA"] = _yna_box(val, "NA")

    # -------------
    # Merge + write
    # -------------
    with MailMerge(str(tpl)) as document:
        document.merge(**data)
        document.write(str(out_path))

    # -------------
    # Inject photos
    # -------------
    _inject_cbcl_photos(out_path, rec)

    return str(out_path.resolve())
