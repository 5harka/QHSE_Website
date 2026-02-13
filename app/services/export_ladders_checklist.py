# app/export/export_ladders_checklist.py  (or wherever you keep it)
from pathlib import Path
from datetime import datetime

from mailmerge import MailMerge
from PIL import Image
from docx import Document
from docx.shared import Inches

from app.models.ladders_checklist import LaddersChecklist

TEMPLATE_PATH = Path("app/files/hse/00_HSE_FM_002.01 - Ladders Checklist.docx")
EXPORT_DIR = Path("app/files/exports")
EXPORT_DIR.mkdir(parents=True, exist_ok=True)

STATIC_DIR = Path("app/static")


def tick(val: str | None, target: str) -> str:
    return "☒" if (val or "").upper() == target.upper() else "☐"


def _replace_token_with_image(
    doc,
    token: str,
    image_path: Path,
    width_in: float = 3.5,
    max_height_in: float = 2.4,
) -> None:
    """
    Replace token text with an image.
    ✅ Avoid python-docx DPI bug by passing BOTH width + height (computed from pixel aspect ratio).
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

    # Tables first (photo boxes usually in tables)
    for table in doc.tables:
        for row in table.rows:
            for cell in row.cells:
                for p in cell.paragraphs:
                    if handle_paragraph(p):
                        return

    # Fallback: normal paragraphs
    for p in doc.paragraphs:
        if handle_paragraph(p):
            return


def _inject_ladders_photos(docx_path: Path, rec: LaddersChecklist) -> None:
    doc = Document(str(docx_path))

    before_rel = getattr(rec, "before_photo_path", None)
    after_rel = getattr(rec, "after_photo_path", None)

    if before_rel:
        _replace_token_with_image(doc, "[[BEFORE_PHOTO]]", STATIC_DIR / before_rel, width_in=3.5)
    if after_rel:
        _replace_token_with_image(doc, "[[AFTER_PHOTO]]", STATIC_DIR / after_rel, width_in=3.5)

    doc.save(str(docx_path))


def export_ladders_checklist_to_word(ck: LaddersChecklist) -> str:
    if not TEMPLATE_PATH.exists():
        raise FileNotFoundError(f"Template not found: {TEMPLATE_PATH}")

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

            # sign-offs
            "inspector_name": ck.inspector_name or "",
            "inspector_title": ck.inspector_title or "",
            "inspector_date": ck.inspector_date.strftime("%Y-%m-%d") if ck.inspector_date else "",
            "site_resp_name": ck.site_resp_name or "",
            "site_resp_title": ck.site_resp_title or "",
            "site_resp_date": ck.site_resp_date.strftime("%Y-%m-%d") if ck.site_resp_date else "",

            # photo comments
            "before_photo_comment": ck.before_photo_comment or "",
            "after_photo_comment": ck.after_photo_comment or "",

            # photo placeholders (tokens)
            "before_photo": "[[BEFORE_PHOTO]]",
            "after_photo": "[[AFTER_PHOTO]]",
        }

        # req1..req10 => req{i}_yes / req{i}_no / req{i}_na  (same structure you already use)
        for i in range(1, 11):
            val = getattr(ck, f"req{i}")
            data[f"req{i}_yes"] = tick(val, "YES")
            data[f"req{i}_no"] = tick(val, "NO")
            data[f"req{i}_na"] = tick(val, "NA")

        doc.merge(**data)

        out = EXPORT_DIR / f"Ladders_Checklist_{ck.id}_{datetime.now():%Y%m%d_%H%M%S}.docx"
        doc.write(out)

    # ✅ After mailmerge, inject real photos
    _inject_ladders_photos(out, ck)
    return str(out)
