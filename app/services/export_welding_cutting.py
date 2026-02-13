# app/services/export_welding_cutting.py

from pathlib import Path
from datetime import datetime
from mailmerge import MailMerge
from PIL import Image
from docx import Document
from docx.shared import Inches

from app.models.welding_cutting_checklist import WeldingCuttingChecklist

TEMPLATE_PATH = Path("app/files/hse/00_HSE_FM_002.01 - Welding and Cutting Checklist.docx")
EXPORT_DIR = Path("app/files/exports")
EXPORT_DIR.mkdir(parents=True, exist_ok=True)

STATIC_DIR = Path("app/static")


def tick(val, target):
    return "☒" if (val or "").upper() == target else "☐"


def _replace_token_with_image(doc, token: str, image_path: Path, width_in: float = 3.5, max_height_in: float = 2.4) -> None:
    if not image_path or not image_path.exists():
        return

    # compute height from pixel aspect ratio (DPI-safe)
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

        # remove token from runs
        for r in p.runs:
            if token in r.text:
                r.text = r.text.replace(token, "")

        run = p.add_run()
        run.add_picture(str(image_path), width=Inches(width_in), height=Inches(height_in))
        return True

    # tables first (photo boxes usually inside tables)
    for table in doc.tables:
        for row in table.rows:
            for cell in row.cells:
                for p in cell.paragraphs:
                    if handle_paragraph(p):
                        return

    # fallback: outside tables
    for p in doc.paragraphs:
        if handle_paragraph(p):
            return


def _inject_weld_photos(docx_path: Path, rec: WeldingCuttingChecklist) -> None:
    doc = Document(str(docx_path))

    before_rel = getattr(rec, "before_photo_path", None)
    after_rel = getattr(rec, "after_photo_path", None)

    if before_rel:
        _replace_token_with_image(doc, "[[BEFORE_PHOTO]]", STATIC_DIR / before_rel, width_in=3.5)
    if after_rel:
        _replace_token_with_image(doc, "[[AFTER_PHOTO]]", STATIC_DIR / after_rel, width_in=3.5)

    doc.save(str(docx_path))


def export_welding_cutting_to_word(rec: WeldingCuttingChecklist) -> str:
    if not TEMPLATE_PATH.exists():
        raise FileNotFoundError(f"Template not found: {TEMPLATE_PATH}")

    with MailMerge(TEMPLATE_PATH) as doc:
        data = {
            "sector": rec.sector or "",
            "wds_cbu": rec.wds_cbu or "",
            "site": rec.site or "",
            "supervision": rec.supervision or "",
            "operator": rec.operator or "",
            "address": rec.address or "",
            "crew_total": rec.crew_total or "",
            "inspection_date": rec.inspection_date.strftime("%Y-%m-%d") if rec.inspection_date else "",

            # sign-offs
            "inspector_name": rec.inspector_name or "",
            "inspector_title": rec.inspector_title or "",
            "inspector_date": rec.inspector_date.strftime("%Y-%m-%d") if rec.inspector_date else "",
            "site_resp_name": rec.site_resp_name or "",
            "site_resp_title": rec.site_resp_title or "",
            "site_resp_date": rec.site_resp_date.strftime("%Y-%m-%d") if rec.site_resp_date else "",

            # photo comments
            "before_photo_comment": rec.before_photo_comment or "",
            "after_photo_comment": rec.after_photo_comment or "",

            # photo placeholders (tokens)
            "before_photo": "[[BEFORE_PHOTO]]",
            "after_photo": "[[AFTER_PHOTO]]",
        }

        # Prior working (18)
        for i in range(1, 19):
            val = getattr(rec, f"pw{i}")
            data[f"pw{i}_yes"] = tick(val, "YES")
            data[f"pw{i}_no"] = tick(val, "NO")
            data[f"pw{i}_na"] = tick(val, "NA")

        # During working (3)
        for i in range(1, 4):
            val = getattr(rec, f"dw{i}")
            data[f"dw{i}_yes"] = tick(val, "YES")
            data[f"dw{i}_no"] = tick(val, "NO")
            data[f"dw{i}_na"] = tick(val, "NA")

        # At working end (3)
        for i in range(1, 4):
            val = getattr(rec, f"end{i}")
            data[f"end{i}_yes"] = tick(val, "YES")
            data[f"end{i}_no"] = tick(val, "NO")
            data[f"end{i}_na"] = tick(val, "NA")

        doc.merge(**data)
        out_path = EXPORT_DIR / f"Welding_Cutting_{rec.id}_{datetime.now():%Y%m%d_%H%M%S}.docx"
        doc.write(out_path)

    _inject_weld_photos(out_path, rec)
    return str(out_path)