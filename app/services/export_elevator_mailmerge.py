from pathlib import Path
from datetime import datetime, date
from mailmerge import MailMerge
from PIL import Image
from docx import Document
from docx.shared import Inches

from app.models.elevator_safety_checklist import ElevatorSafetyChecklist

TEMPLATE_PATH = Path("app/files/hse/00_HSE_FM_002.01 - Elevator Safety checklist.docx")
EXPORT_DIR = Path("app/files/exports")
EXPORT_DIR.mkdir(parents=True, exist_ok=True)

STATIC_DIR = Path("app/static")

def tick(val, target):
    # val is "YES"/"NO"/"NA"
    return "☒" if (val or "").upper() == target else "☐"

def _replace_token_with_image(doc, token: str, image_path: Path, width_in: float = 3.5, max_height_in: float = 2.4) -> None:
    """
    Replace token text with an image. Avoid python-docx DPI bug by always passing BOTH width+height.
    Height is computed from pixel aspect ratio (not DPI) and capped.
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

    # tables first (photo boxes usually live there)
    for table in doc.tables:
        for row in table.rows:
            for cell in row.cells:
                for p in cell.paragraphs:
                    if handle_paragraph(p):
                        return

    for p in doc.paragraphs:
        if handle_paragraph(p):
            return

def _inject_esc_photos(docx_path: Path, rec: ElevatorSafetyChecklist) -> None:
    doc = Document(str(docx_path))

    before_rel = getattr(rec, "before_photo_path", None)
    after_rel = getattr(rec, "after_photo_path", None)

    if before_rel:
        _replace_token_with_image(doc, "[[BEFORE_PHOTO]]", STATIC_DIR / before_rel, width_in=3.5)
    if after_rel:
        _replace_token_with_image(doc, "[[AFTER_PHOTO]]", STATIC_DIR / after_rel, width_in=3.5)

    doc.save(str(docx_path))

def export_elevator_safety_checklist_to_word(rec: ElevatorSafetyChecklist) -> str:
    if not TEMPLATE_PATH.exists():
        raise FileNotFoundError(f"Template not found: {TEMPLATE_PATH}")

    with MailMerge(TEMPLATE_PATH) as doc:
        data = {
            # Header
            "sector": rec.sector or "",
            "wds_cbu": rec.wds_cbu or "",
            "site": rec.site or "",
            "supervision": rec.supervision or "",
            "operator": rec.operator or "",
            "address": rec.address or "",
            "crew_total": rec.crew_total or "",
            "date": rec.checklist_date.strftime("%Y-%m-%d") if rec.checklist_date else "",

            # Remarks
            "remarks": rec.remarks or "",

            # Sign-off
            "inspector_name": rec.inspector_name or "",
            "inspector_title": rec.inspector_title or "",
            "inspector_date": rec.inspector_date.strftime("%Y-%m-%d") if rec.inspector_date else "",

            "site_responsible_name": rec.site_responsible_name or "",
            "site_responsible_title": rec.site_responsible_title or "",
            "site_responsible_date": rec.site_responsible_date.strftime("%Y-%m-%d") if rec.site_responsible_date else "",

            # Approval (if your template includes them)
            "approval_status": rec.approval_status or "",
            "approval_comments": rec.approval_comments or "",
            "approval_name": rec.approval_name or "",
            "approval_date": rec.approval_date.strftime("%Y-%m-%d") if rec.approval_date else "",

            # Photo comments
            "before_photo_comment": rec.before_photo_comment or "",
            "after_photo_comment": rec.after_photo_comment or "",

            # Photo placeholders (tokens)
            "before_photo": "[[BEFORE_PHOTO]]",
            "after_photo": "[[AFTER_PHOTO]]",
        }

        # Map q1..q11 to three checkbox fields each (BSC strategy)
        for n in range(1, 12):
            val = getattr(rec, f"q{n}")
            data[f"q{n}_yes"] = tick(val, "YES")
            data[f"q{n}_no"] = tick(val, "NO")
            data[f"q{n}_na"] = tick(val, "NA")

        doc.merge(**data)
        filename = f"ESC_{rec.id}_{datetime.now():%Y%m%d_%H%M%S}.docx"
        out_path = EXPORT_DIR / filename
        doc.write(out_path)

    # Inject real images post-merge (BSC pattern)
    _inject_esc_photos(out_path, rec)
    return str(out_path)
