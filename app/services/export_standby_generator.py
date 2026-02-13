# app/services/export_standby_generator.py

from pathlib import Path
from datetime import datetime

from mailmerge import MailMerge
from PIL import Image
from docx import Document
from docx.shared import Inches

from app.models.standby_generator_checklist import StandbyGeneratorChecklist

TEMPLATE_PATH = Path("app/files/hse/00_HSE_FM_002.01 - Standby Generator Checklist.docx")
# Later in app:
# TEMPLATE_PATH = Path("app/files/hse/00_HSE_FM_002.01 - Standby Generator Checklist.docx")

EXPORT_DIR = Path("app/files/exports")
EXPORT_DIR.mkdir(parents=True, exist_ok=True)

STATIC_DIR = Path("app/static")


def checkbox_for(choice: str | None, target: str) -> str:
    return "☒" if (choice or "").upper() == target.upper() else "☐"


def _replace_token_with_image(doc, token: str, image_path: Path, width_in: float = 3.5, max_height_in: float = 2.4) -> None:
    """
    Replace token text with an image.
    ✅ Avoid python-docx DPI bug by always passing BOTH width+height.
    Height computed from pixel aspect ratio (not DPI) and capped.
    """
    if not image_path or not image_path.exists():
        return

    try:
        with Image.open(image_path) as im:
            px_w, px_h = im.size
        if px_w and px_h:
            height_in = min(max_height_in, width_in * (px_h / px_w))
        else:
            height_in = max_height_in
    except Exception:
        height_in = max_height_in

    def handle_paragraph(p) -> bool:
        if token not in p.text:
            return False

        for r in p.runs:
            if token in r.text:
                r.text = r.text.replace(token, "")

        run = p.add_run()
        run.add_picture(str(image_path), width=Inches(width_in), height=Inches(height_in))
        return True

    # tables first
    for table in doc.tables:
        for row in table.rows:
            for cell in row.cells:
                for p in cell.paragraphs:
                    if handle_paragraph(p):
                        return

    for p in doc.paragraphs:
        if handle_paragraph(p):
            return


def _inject_sg_photos(docx_path: Path, rec: StandbyGeneratorChecklist) -> None:
    doc = Document(str(docx_path))

    before_rel = getattr(rec, "before_photo_path", None)
    after_rel = getattr(rec, "after_photo_path", None)

    if before_rel:
        _replace_token_with_image(doc, "[[BEFORE_PHOTO]]", STATIC_DIR / before_rel, width_in=3.5)
    if after_rel:
        _replace_token_with_image(doc, "[[AFTER_PHOTO]]", STATIC_DIR / after_rel, width_in=3.5)

    doc.save(str(docx_path))


def export_standby_generator_to_word(ck: StandbyGeneratorChecklist) -> str:
    if not TEMPLATE_PATH.exists():
        raise FileNotFoundError(f"Template not found: {TEMPLATE_PATH}")

    with MailMerge(TEMPLATE_PATH) as doc:
        data = {
            "sector": ck.sector or "",
            "wds_cbu": ck.wds_cbu or "",
            "site": ck.site or "",
            "supervision": ck.supervision or "",
            "address": ck.address or "",
            "crew_total": ck.crew_total or "",
            "inspection_date": ck.inspection_date.strftime("%Y-%m-%d") if ck.inspection_date else "",

            "inspector_name": ck.inspector_name or "",
            "inspector_title": ck.inspector_title or "",
            "inspector_date": ck.inspector_date.strftime("%Y-%m-%d") if ck.inspector_date else "",

            "site_resp_name": ck.site_resp_name or "",
            "site_resp_title": ck.site_resp_title or "",
            "site_resp_date": ck.site_resp_date.strftime("%Y-%m-%d") if ck.site_resp_date else "",

            # ✅ photo comments
            "before_photo_comment": ck.before_photo_comment or "",
            "after_photo_comment": ck.after_photo_comment or "",

            # ✅ photo placeholders (template will later place mergefields in photo boxes)
            "before_photo": "[[BEFORE_PHOTO]]",
            "after_photo": "[[AFTER_PHOTO]]",
        }

        for i in range(1, 16):
            val = getattr(ck, f"sg{i}")
            data[f"sg{i}_yes"] = checkbox_for(val, "YES")
            data[f"sg{i}_no"]  = checkbox_for(val, "NO")
            data[f"sg{i}_na"]  = checkbox_for(val, "NA")

        doc.merge(**data)
        out = EXPORT_DIR / f"Standby_Generator_{ck.id}_{datetime.now():%Y%m%d_%H%M%S}.docx"
        doc.write(out)

    # ✅ After mailmerge, inject the actual photos
    _inject_sg_photos(out, ck)

    return str(out)