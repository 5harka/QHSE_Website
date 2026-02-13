from pathlib import Path
from datetime import datetime

from mailmerge import MailMerge
from PIL import Image
from docx import Document
from docx.shared import Inches

from app.models.compressed_gas_checklist import CompressedGasChecklist

TEMPLATE_PATH = Path("app/files/hse/00_HSE_FM_002.01 - Compressed Gas Checklist.docx")
EXPORT_DIR = Path("app/files/exports")
EXPORT_DIR.mkdir(parents=True, exist_ok=True)

STATIC_DIR = Path("app/static")


def _yna_box(value: str | None, target: str) -> str:
    if not value:
        return "☐"
    return "☒" if value.upper() == target.upper() else "☐"


def _replace_token_with_image(
    doc,
    token: str,
    image_path: Path,
    width_in: float = 3.5,
    max_height_in: float = 2.4,
) -> None:
    """
    Replace token text with an image.
    Avoid python-docx DPI bug by always passing BOTH width+height.
    Height is computed from pixel aspect ratio (not DPI) and capped.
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

    for table in doc.tables:
        for row in table.rows:
            for cell in row.cells:
                for p in cell.paragraphs:
                    if handle_paragraph(p):
                        return

    for p in doc.paragraphs:
        if handle_paragraph(p):
            return


def _inject_cgc_photos(docx_path: Path, rec: CompressedGasChecklist) -> None:
    """
    Word template must contain merge fields in the photo cells:
      - before_photo
      - after_photo
    We merge them as tokens then post-process and inject actual images.
    """
    doc = Document(str(docx_path))

    before_rel = getattr(rec, "before_photo_path", None)
    after_rel = getattr(rec, "after_photo_path", None)

    if before_rel:
        _replace_token_with_image(doc, "[[BEFORE_PHOTO]]", STATIC_DIR / before_rel, width_in=3.5)
    if after_rel:
        _replace_token_with_image(doc, "[[AFTER_PHOTO]]", STATIC_DIR / after_rel, width_in=3.5)

    doc.save(str(docx_path))


def export_compressed_gas_checklist_to_word(rec: CompressedGasChecklist) -> str:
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
            "date": rec.checklist_date.strftime("%Y-%m-%d") if rec.checklist_date else "",

            "inspector_name": rec.inspector_name or "",
            "inspector_title": rec.inspector_title or "",
            "inspector_date": rec.inspector_date.strftime("%Y-%m-%d") if rec.inspector_date else "",

            "site_resp_name": rec.site_resp_name or "",
            "site_resp_title": rec.site_resp_title or "",
            "site_resp_date": rec.site_resp_date.strftime("%Y-%m-%d") if rec.site_resp_date else "",

            # Photo comments (if your template has these fields)
            "before_photo_comment": getattr(rec, "before_photo_comment", "") or "",
            "after_photo_comment": getattr(rec, "after_photo_comment", "") or "",

            # Photo placeholders (must exist as merge fields in the Word template)
            "before_photo": "[[BEFORE_PHOTO]]",
            "after_photo": "[[AFTER_PHOTO]]",
        }

        for i in range(1, 17):
            val = getattr(rec, f"dw{i}", None)
            data[f"dw{i}_YES"] = _yna_box(val, "YES")
            data[f"dw{i}_NO"] = _yna_box(val, "NO")
            data[f"dw{i}_NA"] = _yna_box(val, "NA")

        for i in range(1, 14):
            val = getattr(rec, f"hs{i}", None)
            data[f"hs{i}_YES"] = _yna_box(val, "YES")
            data[f"hs{i}_NO"] = _yna_box(val, "NO")
            data[f"hs{i}_NA"] = _yna_box(val, "NA")

        doc.merge(**data)

        filename = f"Compressed_Gas_{rec.id}_{datetime.now():%Y%m%d_%H%M%S}.docx"
        out_path = EXPORT_DIR / filename
        doc.write(out_path)

    _inject_cgc_photos(out_path, rec)
    return str(out_path)
