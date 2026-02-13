# export_mobile_cranes_checklist.py

from __future__ import annotations

from datetime import datetime
from io import BytesIO
from pathlib import Path
from typing import Optional

from mailmerge import MailMerge
from docx import Document
from docx.shared import Inches
from PIL import Image

from app.models.mobile_cranes_checklist import MobileCranesChecklist

TEMPLATE_PATH = Path("app/files/hse/00_HSE_FM_002.01 - Mobile Cranes Checklist.docx")
EXPORT_DIR = Path("app/files/exports"); EXPORT_DIR.mkdir(parents=True, exist_ok=True)

STATIC_ROOT = Path("app/static")

def checkbox_for(choice: str | None, target: str) -> str:
    return "☒" if (choice or "").upper() == target.upper() else "☐"

def _abs_static(rel: Optional[str]) -> Optional[Path]:
    if not rel:
        return None
    p = STATIC_ROOT / rel
    return p if p.exists() else None

def _safe_picture_dims(img_path: Path, max_w_in: float = 3.2, max_h_in: float = 2.0) -> tuple[Inches, Inches]:
    """
    BSC-style: ALWAYS pass BOTH width and height to avoid python-docx DPI / ZeroDivision issues.
    Compute aspect-ratio based fit inside (max_w_in, max_h_in).
    """
    with Image.open(img_path) as im:
        im.load()
        w_px, h_px = im.size

    if not w_px or not h_px:
        return Inches(max_w_in), Inches(max_h_in)

    aspect = w_px / h_px

    # Fit inside the box
    w = max_w_in
    h = w / aspect
    if h > max_h_in:
        h = max_h_in
        w = h * aspect

    # Guard
    if w <= 0:
        w = max_w_in
    if h <= 0:
        h = max_h_in

    return Inches(w), Inches(h)

def _replace_token_with_image(doc: Document, token: str, img_path: Path, max_w_in: float = 3.2, max_h_in: float = 2.0) -> None:
    """
    Replace token text (e.g., [[BEFORE_PHOTO]]) anywhere in doc with an embedded image.
    """
    w, h = _safe_picture_dims(img_path, max_w_in=max_w_in, max_h_in=max_h_in)

    def handle_paragraph(par):
        if token not in par.text:
            return
        # Remove token runs
        for run in list(par.runs):
            if token in run.text:
                run.text = run.text.replace(token, "")
        # Insert picture at end of paragraph
        run = par.add_run()
        run.add_picture(str(img_path), width=w, height=h)

    # paragraphs
    for p in doc.paragraphs:
        handle_paragraph(p)

    # tables
    for t in doc.tables:
        for row in t.rows:
            for cell in row.cells:
                for p in cell.paragraphs:
                    handle_paragraph(p)

def export_mobile_cranes_to_word(ck: MobileCranesChecklist) -> str:
    if not TEMPLATE_PATH.exists():
        raise FileNotFoundError(f"Template not found: {TEMPLATE_PATH}")

    # Decide tokens only if images exist
    before_abs = _abs_static(getattr(ck, "before_photo_path", None))
    after_abs = _abs_static(getattr(ck, "after_photo_path", None))

    before_token = "[[BEFORE_PHOTO]]" if before_abs else ""
    after_token = "[[AFTER_PHOTO]]" if after_abs else ""

    # 1) MailMerge text fields + checkboxes + tokens
    tmp = EXPORT_DIR / f"_tmp_Mobile_Cranes_{ck.id}_{datetime.now():%Y%m%d_%H%M%S}.docx"
    with MailMerge(TEMPLATE_PATH) as doc:
        data = {
            "sector": ck.sector or "",
            "wds_cbu": ck.wds_cbu or "",
            "site": ck.site or "",
            "supervision": ck.supervision or "",
            "operator": ck.operator or "",
            "address": ck.address or "",
            "crew_total": str(ck.crew_total or ""),
            "inspection_date": ck.inspection_date.strftime("%Y-%m-%d") if ck.inspection_date else "",

            "inspector_name": ck.inspector_name or "",
            "inspector_title": ck.inspector_title or "",
            "inspector_date": ck.inspector_date.strftime("%Y-%m-%d") if ck.inspector_date else "",

            "site_resp_name": ck.site_resp_name or "",
            "site_resp_title": ck.site_resp_title or "",
            "site_resp_date": ck.site_resp_date.strftime("%Y-%m-%d") if ck.site_resp_date else "",

            # ✅ photo mergefields get TOKENS
            "before_photo": before_token,
            "after_photo": after_token,
            "before_photo_comment": (getattr(ck, "before_photo_comment", None) or ""),
            "after_photo_comment": (getattr(ck, "after_photo_comment", None) or ""),
        }

        # Section A mc1..mc17 => mc1_yes/mc1_no/mc1_na etc (same as your current file)
        for i in range(1, 18):
            val = getattr(ck, f"mc{i}")
            data[f"mc{i}_yes"] = checkbox_for(val, "YES")
            data[f"mc{i}_no"]  = checkbox_for(val, "NO")
            data[f"mc{i}_na"]  = checkbox_for(val, "NA")

        # Section B pb1..pb9
        for i in range(1, 10):
            val = getattr(ck, f"pb{i}")
            data[f"pb{i}_yes"] = checkbox_for(val, "YES")
            data[f"pb{i}_no"]  = checkbox_for(val, "NO")
            data[f"pb{i}_na"]  = checkbox_for(val, "NA")

        doc.merge(**data)
        doc.write(tmp)

    # 2) Post-process with python-docx to embed images (BSC pattern)
    out = EXPORT_DIR / f"Mobile_Cranes_{ck.id}_{datetime.now():%Y%m%d_%H%M%S}.docx"
    d = Document(tmp)

    if before_abs:
        _replace_token_with_image(d, "[[BEFORE_PHOTO]]", before_abs)
    if after_abs:
        _replace_token_with_image(d, "[[AFTER_PHOTO]]", after_abs)

    d.save(out)

    try:
        tmp.unlink(missing_ok=True)
    except Exception:
        pass

    return str(out)
