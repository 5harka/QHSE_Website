# app/exports/export_electricity_rooms_checklist.py

from pathlib import Path
from datetime import datetime

from mailmerge import MailMerge
from PIL import Image
from docx import Document
from docx.shared import Inches

from app.models.electricity_rooms_checklist import ElectricityRoomsChecklist

TEMPLATE_PATH = Path(
    "app/files/hse/00_HSE_FM_002.01 - Electricity Rooms, Transformers and Generators Checklist.docx"
)
EXPORT_DIR = Path("app/files/exports")
EXPORT_DIR.mkdir(parents=True, exist_ok=True)

STATIC_DIR = Path("app/static")


def tick(val: str | None, target: str) -> str:
    # val is "YES"/"NO"/"NA"
    return "☒" if (val or "").upper() == target.upper() else "☐"


def _replace_token_with_image(
    doc: Document,
    token: str,
    image_path: Path,
    width_in: float = 3.5,
    max_height_in: float = 2.4,
) -> None:
    """
    Replace token text with an image. Avoid python-docx DPI bug by always passing BOTH width+height.
    Height is computed from pixel aspect ratio (not DPI) and capped to max_height_in.
    """
    if not image_path or not image_path.exists():
        return

    # Compute height from pixel aspect ratio (safe even if DPI=0)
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

        # Remove token from runs
        for r in p.runs:
            if token in r.text:
                r.text = r.text.replace(token, "")

        run = p.add_run()

        # ✅ Critical: pass BOTH width and height so python-docx never touches DPI
        run.add_picture(
            str(image_path),
            width=Inches(width_in),
            height=Inches(height_in),
        )
        return True

    # Tables first (photo boxes are usually in tables)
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


def _inject_ertg_photos(docx_path: Path, rec: ElectricityRoomsChecklist) -> None:
    """
    Template must contain merge fields inside the photo cells:
      - before_photo
      - after_photo

    At merge-time we set those fields to token strings:
      [[BEFORE_PHOTO]], [[AFTER_PHOTO]]
    Then we post-process the generated DOCX to replace tokens with the actual images.
    """
    doc = Document(str(docx_path))

    before_rel = getattr(rec, "before_photo_path", None)
    after_rel = getattr(rec, "after_photo_path", None)

    if before_rel:
        _replace_token_with_image(doc, "[[BEFORE_PHOTO]]", STATIC_DIR / before_rel, width_in=3.5)
    if after_rel:
        _replace_token_with_image(doc, "[[AFTER_PHOTO]]", STATIC_DIR / after_rel, width_in=3.5)

    doc.save(str(docx_path))


def export_electricity_rooms_checklist_to_word(rec: ElectricityRoomsChecklist) -> str:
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

            # ✅ photo comments
            "before_photo_comment": rec.before_photo_comment or "",
            "after_photo_comment": rec.after_photo_comment or "",

            # ✅ photo placeholders
            "before_photo": "[[BEFORE_PHOTO]]",
            "after_photo": "[[AFTER_PHOTO]]",
        }

        # os1–os18 → osN_YES / osN_NO / osN_NA (same style as BSC iN)
        for n in range(1, 19):
            val = getattr(rec, f"os{n}", None)
            data[f"os{n}_YES"] = tick(val, "YES")
            data[f"os{n}_NO"] = tick(val, "NO")
            data[f"os{n}_NA"] = tick(val, "NA")

        doc.merge(**data)

        filename = f"ERTG_{rec.id}_{datetime.now():%Y%m%d_%H%M%S}.docx"
        out_path = EXPORT_DIR / filename
        doc.write(out_path)

    # ✅ After mailmerge, inject the actual photos
    _inject_ertg_photos(out_path, rec)

    return str(out_path)
