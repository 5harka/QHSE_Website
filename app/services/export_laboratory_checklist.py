from pathlib import Path
from datetime import datetime
from mailmerge import MailMerge
from PIL import Image
from docx import Document
from docx.shared import Inches

from app.models.laboratory_checklist import LaboratoryChecklist

TEMPLATE_PATH = Path("app/files/hse/00_HSE_FM_002.01 - Laboratory Safety Checklist.docx")
EXPORT_DIR = Path("app/files/exports")
EXPORT_DIR.mkdir(parents=True, exist_ok=True)

STATIC_DIR = Path("app/static")


def checkbox_for(choice: str | None, target: str) -> str:
    return "☒" if (choice or "").upper() == target.upper() else "☐"


def _replace_token_with_image(
    doc,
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
        run.add_picture(str(image_path), width=Inches(width_in), height=Inches(height_in))
        return True

    # Tables first (photo boxes are in tables)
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


def _inject_laboratory_photos(docx_path: Path, rec: LaboratoryChecklist) -> None:
    doc = Document(str(docx_path))

    before_rel = getattr(rec, "before_photo_path", None)
    after_rel = getattr(rec, "after_photo_path", None)

    if before_rel:
        _replace_token_with_image(doc, "[[BEFORE_PHOTO]]", STATIC_DIR / before_rel, width_in=3.5)
    if after_rel:
        _replace_token_with_image(doc, "[[AFTER_PHOTO]]", STATIC_DIR / after_rel, width_in=3.5)

    doc.save(str(docx_path))


def export_laboratory_checklist_to_word(ck: LaboratoryChecklist) -> str:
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

        # pw1..pw13
        for i in range(1, 14):
            ch = getattr(ck, f"pw{i}")
            data[f"pw{i}_yes"] = checkbox_for(ch, "YES")
            data[f"pw{i}_no"]  = checkbox_for(ch, "NO")
            data[f"pw{i}_na"]  = checkbox_for(ch, "NA")

        # dw1..dw7
        for i in range(1, 8):
            ch = getattr(ck, f"dw{i}")
            data[f"dw{i}_yes"] = checkbox_for(ch, "YES")
            data[f"dw{i}_no"]  = checkbox_for(ch, "NO")
            data[f"dw{i}_na"]  = checkbox_for(ch, "NA")

        # end1..end12
        for i in range(1, 13):
            ch = getattr(ck, f"end{i}")
            data[f"end{i}_yes"] = checkbox_for(ch, "YES")
            data[f"end{i}_no"]  = checkbox_for(ch, "NO")
            data[f"end{i}_na"]  = checkbox_for(ch, "NA")

        doc.merge(**data)
        out = EXPORT_DIR / f"Laboratory_Safety_Checklist_{ck.id}_{datetime.now():%Y%m%d_%H%M%S}.docx"
        doc.write(out)

    # ✅ Post-process to embed photos
    _inject_laboratory_photos(out, ck)

    return str(out)
