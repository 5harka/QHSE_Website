from __future__ import annotations

import os
from datetime import datetime
from pathlib import Path
from typing import Optional

from mailmerge import MailMerge
from docx import Document
from docx.shared import Inches
from PIL import Image

from app.models.forklift_checklist import ForkliftChecklist


# ----------------------------
# Paths
# ----------------------------
TEMPLATE_PATH = Path("app/files/hse/00_HSE_FM_002.01 - Forklift checklist.docx")
EXPORT_DIR = Path("app/files/exports")
EXPORT_DIR.mkdir(parents=True, exist_ok=True)

STATIC_ROOT = Path("app/static")

# ----------------------------
# Photo tokens (BSC standard)
# ----------------------------
TOKEN_BEFORE = "[[BEFORE_PHOTO]]"
TOKEN_AFTER = "[[AFTER_PHOTO]]"


def checkbox_for(choice: str | None, target: str) -> str:
    """BSC-style tickmarks for Word tables."""
    return "☒" if (choice or "").upper() == target.upper() else "☐"


def _abs_static_path(rel: str | None) -> Optional[Path]:
    """
    DB stores path relative to app/static:
      uploads/hse/<module>/<id>/<file>
    """
    if not rel:
        return None
    rel = str(rel).lstrip("/").strip()
    p = STATIC_ROOT / rel
    return p if p.exists() else None


def _calc_image_size_in(img_path: Path, max_width_in: float) -> tuple[float, float]:
    """
    Avoid python-docx DPI ZeroDivisionError by always passing BOTH width and height.
    Uses Pillow to keep aspect ratio.
    """
    with Image.open(img_path) as im:
        im.load()
        w_px, h_px = im.size

    if not w_px or not h_px:
        # fallback safe values
        return max_width_in, max_width_in * 0.75

    ratio = h_px / float(w_px)
    width_in = float(max_width_in)
    height_in = float(width_in * ratio)

    # Optional: clamp extremely tall images
    if height_in > 6.0:
        height_in = 6.0
        width_in = float(height_in / ratio) if ratio else max_width_in

    return width_in, height_in


def _replace_token_with_image(doc: Document, token: str, img_path: Path, max_width_in: float = 3.2) -> None:
    """
    Replace a token string in the document with an embedded image.
    Assumes the token is in its own paragraph/cell (same as BSC templates).
    """

    width_in, height_in = _calc_image_size_in(img_path, max_width_in=max_width_in)

    def _handle_paragraph(p):
        if token not in (p.text or ""):
            return
        # Clear existing runs (token placeholder)
        for r in p.runs:
            r.text = ""
        # Insert image
        run = p.add_run()
        run.add_picture(str(img_path), width=Inches(width_in), height=Inches(height_in))

    # Body paragraphs
    for p in doc.paragraphs:
        _handle_paragraph(p)

    # Table cells
    for t in doc.tables:
        for row in t.rows:
            for cell in row.cells:
                for p in cell.paragraphs:
                    _handle_paragraph(p)


def export_forklift_checklist_to_word(ck: ForkliftChecklist) -> str:
    if not TEMPLATE_PATH.exists():
        raise FileNotFoundError(f"Template not found: {TEMPLATE_PATH}")

    # Resolve images from DB paths (relative to app/static)
    before_img = _abs_static_path(getattr(ck, "before_photo_path", None))
    after_img = _abs_static_path(getattr(ck, "after_photo_path", None))

    # ----------------------------
    # 1) MailMerge pass (text + tokens)
    # ----------------------------
    with MailMerge(TEMPLATE_PATH) as doc:
        data = {
            # General
            "sector": ck.sector or "",
            "wds_cbu": ck.wds_cbu or "",
            "site": ck.site or "",
            "supervision": ck.supervision or "",
            "operator": ck.operator or "",
            "address": ck.address or "",
            "crew_total": str(ck.crew_total or ""),
            "inspection_date": ck.inspection_date.strftime("%Y-%m-%d") if ck.inspection_date else "",

            # Signoff
            "inspector_name": ck.inspector_name or "",
            "inspector_title": ck.inspector_title or "",
            "inspector_date": ck.inspector_date.strftime("%Y-%m-%d") if ck.inspector_date else "",

            "site_resp_name": ck.site_resp_name or "",
            "site_resp_title": ck.site_resp_title or "",
            "site_resp_date": ck.site_resp_date.strftime("%Y-%m-%d") if ck.site_resp_date else "",

            # Photo comments
            "before_photo_comment": getattr(ck, "before_photo_comment", "") or "",
            "after_photo_comment": getattr(ck, "after_photo_comment", "") or "",

            # Photo mergefields become tokens (BSC strategy)
            "before_photo": TOKEN_BEFORE if before_img else "",
            "after_photo": TOKEN_AFTER if after_img else "",
        }

        # Q1..Q16: YES/NO/NA tickboxes
        choices = [
            ck.q1, ck.q2, ck.q3, ck.q4, ck.q5, ck.q6, ck.q7, ck.q8,
            ck.q9, ck.q10, ck.q11, ck.q12, ck.q13, ck.q14, ck.q15, ck.q16,
        ]

        for i, ch in enumerate(choices, start=1):
            data[f"q{i}_yes"] = checkbox_for(ch, "YES")
            data[f"q{i}_no"] = checkbox_for(ch, "NO")
            data[f"q{i}_na"] = checkbox_for(ch, "NA")

        doc.merge(**data)

        out_path = EXPORT_DIR / f"Forklift_Checklist_{ck.id}_{datetime.now():%Y%m%d_%H%M%S}.docx"
        doc.write(out_path)

    # ----------------------------
    # 2) python-docx pass (replace tokens with images)
    # ----------------------------
    d = Document(str(out_path))

    if before_img:
        _replace_token_with_image(d, TOKEN_BEFORE, before_img, max_width_in=3.2)

    if after_img:
        _replace_token_with_image(d, TOKEN_AFTER, after_img, max_width_in=3.2)

    d.save(str(out_path))
    return str(out_path)
