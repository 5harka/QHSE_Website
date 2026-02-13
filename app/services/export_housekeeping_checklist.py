from pathlib import Path
from datetime import datetime
from mailmerge import MailMerge
from PIL import Image
from docx import Document
from docx.shared import Inches

from app.models.housekeeping_checklist import HousekeepingChecklist

# ✅ Update this to your Housekeeping template filename
TEMPLATE_PATH = Path("app/files/hse/00_HSE_FM_002.01 - Housekeeping Checklist.docx")

EXPORT_DIR = Path("app/files/exports")
EXPORT_DIR.mkdir(parents=True, exist_ok=True)

STATIC_DIR = Path("app/static")


def tick(val, target):
    return "☒" if (val or "").upper() == target else "☐"


def _replace_token_with_image(
    doc,
    token: str,
    image_path: Path,
    width_in: float = 3.5,
    max_height_in: float = 2.4,
) -> None:
    """
    ✅ BSC pattern:
    Replace token text with an image.
    Avoid python-docx DPI bug by ALWAYS passing BOTH width + height.
    Height computed from pixel aspect ratio (safe even if DPI=0).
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

        for r in p.runs:
            if token in r.text:
                r.text = r.text.replace(token, "")

        run = p.add_run()
        run.add_picture(str(image_path), width=Inches(width_in), height=Inches(height_in))
        return True

    # Tables first (photo boxes are usually tables)
    for table in doc.tables:
        for row in table.rows:
            for cell in row.cells:
                for p in cell.paragraphs:
                    if handle_paragraph(p):
                        return

    # Fallback: paragraphs outside tables
    for p in doc.paragraphs:
        if handle_paragraph(p):
            return


def _inject_housekeeping_photos(docx_path: Path, rec: HousekeepingChecklist) -> None:
    doc = Document(str(docx_path))

    before_rel = getattr(rec, "before_photo_path", None)
    after_rel = getattr(rec, "after_photo_path", None)

    if before_rel:
        _replace_token_with_image(doc, "[[BEFORE_PHOTO]]", STATIC_DIR / before_rel, width_in=3.5)
    if after_rel:
        _replace_token_with_image(doc, "[[AFTER_PHOTO]]", STATIC_DIR / after_rel, width_in=3.5)

    doc.save(str(docx_path))


def export_housekeeping_checklist_to_word(rec: HousekeepingChecklist) -> str:
    if not TEMPLATE_PATH.exists():
        raise FileNotFoundError(f"Template not found: {TEMPLATE_PATH}")

    with MailMerge(TEMPLATE_PATH) as doc:
        data = {
            # General (match your form names)
            "sector": rec.sector or "",
            "wds_cbu": rec.wds_cbu or "",
            "site": rec.site or "",
            "supervision": rec.supervision or "",
            "operator": rec.operator or "",
            "address": rec.address or "",
            "crew_total": str(rec.crew_total or ""),
            "date": rec.inspection_date.strftime("%Y-%m-%d") if rec.inspection_date else "",

            # Sign-offs
            "inspector_name": rec.inspector_name or "",
            "inspector_title": rec.inspector_title or "",
            "inspector_date": rec.inspector_date.strftime("%Y-%m-%d") if rec.inspector_date else "",

            "site_resp_name": rec.site_resp_name or "",
            "site_resp_title": rec.site_resp_title or "",
            "site_resp_date": rec.site_resp_date.strftime("%Y-%m-%d") if rec.site_resp_date else "",

            # Photo comments
            "before_photo_comment": rec.before_photo_comment or "",
            "after_photo_comment": rec.after_photo_comment or "",

            # Photo placeholders (tokens)
            "before_photo": "[[BEFORE_PHOTO]]",
            "after_photo": "[[AFTER_PHOTO]]",
        }

        # ✅ Housekeeping q1..q11 -> q{n}_YES/_NO/_NA (same as BSC i{n}_YES/_NO/_NA)
        for n in range(1, 12):
            val = getattr(rec, f"q{n}", None)
            data[f"q{n}_YES"] = tick(val, "YES")
            data[f"q{n}_NO"] = tick(val, "NO")
            data[f"q{n}_NA"] = tick(val, "NA")

        doc.merge(**data)

        filename = f"HOUSEKEEPING_{rec.id}_{datetime.now():%Y%m%d_%H%M%S}.docx"
        out_path = EXPORT_DIR / filename
        doc.write(out_path)

    # ✅ inject real images after merge
    _inject_housekeeping_photos(out_path, rec)
    return str(out_path)
