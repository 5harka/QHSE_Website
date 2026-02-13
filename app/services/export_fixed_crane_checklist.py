from __future__ import annotations

import os
from datetime import datetime
from pathlib import Path
from typing import Optional

from mailmerge import MailMerge
from docx import Document
from docx.shared import Inches
from PIL import Image

from app.models.fixed_crane_checklist import FixedCraneChecklist

TEMPLATE_PATH = Path("app/files/hse/00_HSE_FM_002.01 - Fixed Cranes checklist.docx")
EXPORT_DIR = Path("app/files/exports")
EXPORT_DIR.mkdir(parents=True, exist_ok=True)

TOKEN_BEFORE = "[[BEFORE_PHOTO]]"
TOKEN_AFTER = "[[AFTER_PHOTO]]"


def checkbox_for(choice: str | None, target: str) -> str:
    if not choice:
        return "☐"
    return "☒" if choice.upper() == target.upper() else "☐"


def _abs_static_path(rel: Optional[str]) -> Optional[Path]:
    if not rel:
        return None
    p = Path("app/static") / rel
    return p if p.exists() else None


def _iter_paragraphs(doc: Document):
    for p in doc.paragraphs:
        yield p
    for table in doc.tables:
        for row in table.rows:
            for cell in row.cells:
                for p in cell.paragraphs:
                    yield p


def _replace_token_with_image(doc: Document, token: str, img_path: Path, max_width_in: float = 3.2):
    """
    Replace a token anywhere in doc paragraphs/tables with an embedded image.
    BSC-safe: insert with BOTH width and height to avoid python-docx DPI crash.
    """
    # compute aspect ratio with Pillow
    with Image.open(img_path) as im:
        im.load()
        w_px, h_px = im.size
    if not w_px or not h_px:
        return

    width_in = max_width_in
    height_in = max_width_in * (h_px / w_px)

    for p in _iter_paragraphs(doc):
        if token not in p.text:
            continue

        # Remove token text from all runs (safe + simple)
        for run in p.runs:
            if token in run.text:
                run.text = run.text.replace(token, "")

        # Insert image run
        r = p.add_run()
        r.add_picture(str(img_path), width=Inches(width_in), height=Inches(height_in))


def export_fixed_crane_checklist_to_word(checklist: FixedCraneChecklist) -> str:
    if not TEMPLATE_PATH.exists():
        raise FileNotFoundError(f"Template not found: {TEMPLATE_PATH}")

    before_img = _abs_static_path(getattr(checklist, "before_photo_path", None))
    after_img = _abs_static_path(getattr(checklist, "after_photo_path", None))

    with MailMerge(TEMPLATE_PATH) as doc:
        data = {
            # Header
            "sector": checklist.sector or "",
            "wds_cbu": checklist.wds_cbu or "",
            "site": checklist.site or "",
            "supervision": checklist.supervision or "",
            "operator": checklist.operator or "",
            "address": checklist.address or "",
            "crew_total": str(checklist.crew_total or ""),
            "inspection_date": checklist.inspection_date.strftime("%Y-%m-%d") if checklist.inspection_date else "",

            # Sign-off (text)
            "inspector_name": checklist.inspector_name or "",
            "inspector_title": checklist.inspector_title or "",
            "inspector_date": checklist.inspector_date.strftime("%Y-%m-%d") if checklist.inspector_date else "",

            "site_resp_name": checklist.site_resp_name or "",
            "site_resp_title": checklist.site_resp_title or "",
            "site_resp_date": checklist.site_resp_date.strftime("%Y-%m-%d") if checklist.site_resp_date else "",

            # Approval
            "approval_status": (checklist.approval_status or "") ,
            "approval_comments": checklist.approval_comments or "",
            "approval_name": checklist.approval_name or "",
            "approval_date": checklist.approval_date.strftime("%Y-%m-%d") if checklist.approval_date else "",

            # Photo comments
            "before_photo_comment": getattr(checklist, "before_photo_comment", "") or "",
            "after_photo_comment": getattr(checklist, "after_photo_comment", "") or "",

            # Photo tokens (BSC strategy)
            "before_photo": TOKEN_BEFORE if before_img else "",
            "after_photo": TOKEN_AFTER if after_img else "",
        }

        # Questions 1..8 YES/NO/NA checkboxes
        choices = [checklist.q1, checklist.q2, checklist.q3, checklist.q4, checklist.q5, checklist.q6, checklist.q7, checklist.q8]
        for i, ch in enumerate(choices, start=1):
            data[f"q{i}_yes"] = checkbox_for(ch, "YES")
            data[f"q{i}_no"]  = checkbox_for(ch, "NO")
            data[f"q{i}_na"]  = checkbox_for(ch, "NA")

        doc.merge(**data)

        filename = f"Fixed_Cranes_Checklist_{checklist.id}_{datetime.now():%Y%m%d_%H%M%S}.docx"
        out_path = EXPORT_DIR / filename
        doc.write(out_path)

    # Post-process with python-docx to embed real images
    d = Document(str(out_path))

    if before_img:
        _replace_token_with_image(d, TOKEN_BEFORE, before_img, max_width_in=3.2)
    if after_img:
        _replace_token_with_image(d, TOKEN_AFTER, after_img, max_width_in=3.2)  # <-- if you paste, fix args below
    # NOTE: Correct call:
    # _replace_token_with_image(d, TOKEN_AFTER, after_img, max_width_in=3.2)

    d.save(str(out_path))
    return str(out_path)
