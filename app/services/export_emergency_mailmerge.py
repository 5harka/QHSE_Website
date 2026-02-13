# app/services/export_emergency_exits_mailmerge.py

from __future__ import annotations

from datetime import datetime, date
from pathlib import Path
from typing import Any, Optional

from mailmerge import MailMerge
from PIL import Image
from docx import Document
from docx.shared import Inches

from app.models.emergency_exits_checklist import EmergencyExitsChecklist

TEMPLATE_PATH = Path("app/files/hse/00_HSE_FM_002.01 - Emergency Exits Inspection checklist.docx")

EXPORT_DIR = Path("app/files/exports")
EXPORT_DIR.mkdir(parents=True, exist_ok=True)

STATIC_DIR = Path("app/static")


def _fmt(v: Any) -> str:
    """MailMerge expects strings. Convert dates/datetimes safely."""
    if v is None:
        return ""
    if isinstance(v, (datetime, date)):
        return v.strftime("%Y-%m-%d")
    return str(v)


def tick(val: Optional[str], target: str) -> str:
    """val is expected 'YES'/'NO'/'NA' (or None)."""
    return "☒" if (val or "").strip().upper() == target else "☐"


def _replace_token_with_image(
    doc: Document,
    token: str,
    image_path: Path,
    width_in: float = 3.5,
    max_height_in: float = 2.4,
) -> None:
    """
    Replace a token text (e.g. [[BEFORE_PHOTO]]) with an image.
    Avoid python-docx DPI quirks by always passing BOTH width + height.
    Height computed from pixel aspect ratio and capped.
    """
    if not image_path or not image_path.exists():
        return

    try:
        with Image.open(image_path) as im:
            px_w, px_h = im.size
        height_in = min(max_height_in, width_in * (px_h / px_w)) if (px_w and px_h) else max_height_in
    except Exception:
        height_in = max_height_in

    def handle_paragraph(p) -> bool:
        if token not in p.text:
            return False

        # remove token from runs
        for r in p.runs:
            if token in r.text:
                r.text = r.text.replace(token, "")

        run = p.add_run()
        run.add_picture(str(image_path), width=Inches(width_in), height=Inches(height_in))
        return True

    # tables first (photo boxes usually live there)
    for table in doc.tables:
        for row in table.rows:
            for cell in row.cells:
                for p in cell.paragraphs:
                    if handle_paragraph(p):
                        return

    # then normal paragraphs
    for p in doc.paragraphs:
        if handle_paragraph(p):
            return


def _inject_emergency_photos(docx_path: Path, rec: EmergencyExitsChecklist) -> None:
    doc = Document(str(docx_path))

    before_rel = getattr(rec, "before_photo_path", None)
    after_rel = getattr(rec, "after_photo_path", None)

    if before_rel:
        _replace_token_with_image(doc, "[[BEFORE_PHOTO]]", STATIC_DIR / before_rel, width_in=3.5)

    if after_rel:
        _replace_token_with_image(doc, "[[AFTER_PHOTO]]", STATIC_DIR / after_rel, width_in=3.5)

    doc.save(str(docx_path))


def export_emergency_exits_checklist_to_word(rec: EmergencyExitsChecklist) -> str:
    if not TEMPLATE_PATH.exists():
        raise FileNotFoundError(f"Template not found: {TEMPLATE_PATH}")

    with MailMerge(str(TEMPLATE_PATH)) as doc:
        data: dict[str, str] = {
            # Header / general info
            "sector": _fmt(getattr(rec, "sector", None)),
            "wds_cbu": _fmt(getattr(rec, "wds_cbu", None)),
            "site": _fmt(getattr(rec, "site", None)),
            "supervision": _fmt(getattr(rec, "supervision", None)),
            "operator": _fmt(getattr(rec, "operator", None)),
            "address": _fmt(getattr(rec, "address", None)),
            "crew_total": _fmt(getattr(rec, "crew_total", None)),
            "date": _fmt(getattr(rec, "date", None)),

            # Remarks
            "remarks": _fmt(getattr(rec, "remarks", None)),

            # Sign-off
            "inspector_name": _fmt(getattr(rec, "inspector_name", None)),
            "inspector_title": _fmt(getattr(rec, "inspector_title", None)),
            "inspector_date": _fmt(getattr(rec, "inspector_date", None)),

            "site_responsible_name": _fmt(getattr(rec, "site_responsible_name", None)),
            "site_responsible_title": _fmt(getattr(rec, "site_responsible_title", None)),
            "site_responsible_date": _fmt(getattr(rec, "site_responsible_date", None)),

            # Approval (only merges if your template has these fields)
            "approval_status": _fmt(getattr(rec, "approval_status", None) or getattr(rec, "status", None)),
            "approval_comments": _fmt(getattr(rec, "approval_comments", None)),
            "approval_name": _fmt(getattr(rec, "approval_name", None)),
            "approval_date": _fmt(getattr(rec, "approval_date", None)),
            "approval_signature_data": _fmt(getattr(rec, "approval_signature_data", None)),  # base64 string if you want it

            # Photo comments
            "before_photo_comment": _fmt(getattr(rec, "before_photo_comment", None)),
            "after_photo_comment": _fmt(getattr(rec, "after_photo_comment", None)),

            # Photo placeholders (tokens that we replace after merge)
            "before_photo": "[[BEFORE_PHOTO]]",
            "after_photo": "[[AFTER_PHOTO]]",
        }

        # q1..q17 -> q{i}_yes / q{i}_no / q{i}_na
        for i in range(1, 18):
            val = getattr(rec, f"q{i}", None)
            data[f"q{i}_yes"] = tick(val, "YES")
            data[f"q{i}_no"] = tick(val, "NO")
            data[f"q{i}_na"] = tick(val, "NA")

        # final safety: ensure all values are strings
        for k in list(data.keys()):
            data[k] = _fmt(data[k])

        doc.merge(**data)

        filename = f"Emergency_Exits_{rec.id}_{datetime.now():%Y%m%d_%H%M%S}.docx"
        out_path = EXPORT_DIR / filename
        doc.write(str(out_path))

    # Post-process: inject the actual photos (same as elevator pattern)
    _inject_emergency_photos(out_path, rec)

    return str(out_path)