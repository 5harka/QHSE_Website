# app/services/export_vehicle_safety_checklist.py
from __future__ import annotations

import os
from datetime import datetime
from pathlib import Path
from io import BytesIO

from mailmerge import MailMerge
from docx import Document
from docx.shared import Inches
from PIL import Image

from app.models.vehicle_safety_checklist import VehicleSafetyChecklist

# Use your real repo path in production
TEMPLATE_PATH = Path("app/files/hse/00_HSE_FM_002.01 - Safety Vehicles Checklist.docx")
EXPORT_DIR = Path("app/files/exports")
EXPORT_DIR.mkdir(parents=True, exist_ok=True)

STATIC_ROOT = Path("app/static")  # DB photo paths are relative to app/static


def checkbox_for(choice: str | None, target: str) -> str:
    return "☒" if (choice or "").upper() == target.upper() else "☐"


def _image_dims_for_box(abs_img_path: Path, box_w_in: float, box_h_in: float) -> tuple[Inches, Inches]:
    """
    BSC-style DPI safe: always insert with BOTH width and height.
    Keep aspect ratio within the target box.
    """
    with Image.open(abs_img_path) as im:
        im.load()
        w, h = im.size

    if not w or not h:
        # fallback: force box size
        return Inches(box_w_in), Inches(box_h_in)

    img_ratio = w / h
    box_ratio = box_w_in / box_h_in

    if img_ratio >= box_ratio:
        # fit width
        w_in = box_w_in
        h_in = w_in / img_ratio
    else:
        # fit height
        h_in = box_h_in
        w_in = h_in * img_ratio

    return Inches(w_in), Inches(h_in)


def _replace_token_with_image(doc: Document, token: str, abs_img_path: Path, box_w_in=3.0, box_h_in=2.0) -> None:
    """
    Replace token (e.g. [[BEFORE_PHOTO]]) with a real embedded image.
    Searches in paragraphs + table cells.
    """
    if not abs_img_path.exists():
        return

    w, h = _image_dims_for_box(abs_img_path, box_w_in, box_h_in)

    def handle_paragraph(p):
        if token not in p.text:
            return
        # remove token text by clearing runs that contain it
        for run in p.runs:
            if token in run.text:
                run.text = run.text.replace(token, "")
        # insert image at end of paragraph
        p.add_run().add_picture(str(abs_img_path), width=w, height=h)

    # paragraphs
    for p in doc.paragraphs:
        handle_paragraph(p)

    # tables
    for table in doc.tables:
        for row in table.rows:
            for cell in row.cells:
                for p in cell.paragraphs:
                    handle_paragraph(p)


def export_vehicle_safety_to_word(ck: VehicleSafetyChecklist) -> str:
    if not TEMPLATE_PATH.exists():
        raise FileNotFoundError(f"Template not found: {TEMPLATE_PATH}")

    # 1) MailMerge text fields + checkbox fields + photo tokens
    with MailMerge(TEMPLATE_PATH) as mm:
        data = {
            "sector": ck.sector or "",
            "wds_cbu": ck.wds_cbu or "",
            "site": ck.site or "",
            "supervision": ck.supervision or "",
            "operator": ck.operator or "",
            "address": ck.address or "",
            "vehicle_serial_number": ck.vehicle_serial_number or "",
            "vehicle_type": ck.vehicle_type or "",
            "inspection_date": ck.inspection_date.strftime("%Y-%m-%d") if ck.inspection_date else "",

            "inspector_name": ck.inspector_name or "",
            "inspector_title": ck.inspector_title or "",
            "inspector_date": ck.inspector_date.strftime("%Y-%m-%d") if ck.inspector_date else "",
            "site_resp_name": ck.site_resp_name or "",
            "site_resp_title": ck.site_resp_title or "",
            "site_resp_date": ck.site_resp_date.strftime("%Y-%m-%d") if ck.site_resp_date else "",

            # photo comments
            "before_photo_comment": ck.before_photo_comment or "",
            "after_photo_comment": ck.after_photo_comment or "",

            # photo placeholders (BSC tokens)
            "before_photo": "[[BEFORE_PHOTO]]",
            "after_photo": "[[AFTER_PHOTO]]",
        }

        for i in range(1, 47):
            val = getattr(ck, f"vs{i}")
            data[f"vs{i}_yes"] = checkbox_for(val, "YES")
            data[f"vs{i}_no"] = checkbox_for(val, "NO")
            data[f"vs{i}_na"] = checkbox_for(val, "NA")

        out = EXPORT_DIR / f"Vehicle_Safety_{ck.id}_{datetime.now():%Y%m%d_%H%M%S}.docx"
        mm.merge(**data)
        mm.write(out)

    # 2) Post-process: replace tokens with real images (BSC pattern)
    doc = Document(str(out))

    before_abs = (STATIC_ROOT / ck.before_photo_path) if ck.before_photo_path else None
    after_abs = (STATIC_ROOT / ck.after_photo_path) if ck.after_photo_path else None

    if before_abs:
        _replace_token_with_image(doc, "[[BEFORE_PHOTO]]", before_abs, box_w_in=3.0, box_h_in=2.0)
    else:
        _replace_token_with_image(doc, "[[BEFORE_PHOTO]]", Path("__missing__"))  # no-op but keeps flow

    if after_abs:
        _replace_token_with_image(doc, "[[AFTER_PHOTO]]", after_abs, box_w_in=3.0, box_h_in=2.0)
    else:
        _replace_token_with_image(doc, "[[AFTER_PHOTO]]", Path("__missing__"))

    doc.save(str(out))
    return str(out)