from datetime import datetime
from pathlib import Path
from mailmerge import MailMerge
from docx import Document
from docx.shared import Inches
from PIL import Image

from app.models.machinery_equipment_checklist import MachineryEquipmentChecklist

TEMPLATE_PATH = Path("app/files/hse/00_HSE_FM_002.01 - Machinery and Equipment Checklist.docx")
EXPORT_DIR = Path("app/files/exports"); EXPORT_DIR.mkdir(parents=True, exist_ok=True)

TOKEN_BEFORE = "[[BEFORE_PHOTO]]"
TOKEN_AFTER  = "[[AFTER_PHOTO]]"

def checkbox_for(choice: str | None, target: str) -> str:
    return "☒" if (choice or "").upper() == target.upper() else "☐"

def _abs_static(rel_path: str | None) -> Path | None:
    if not rel_path:
        return None
    p = Path("app/static") / rel_path
    return p if p.exists() else None

def _replace_token_with_image(doc: Document, token: str, image_path: Path, width_in: float = 2.6):
    """
    BSC-pattern:
    - template contains token in a cell/paragraph
    - replace token with embedded image
    - DPI bug safe: add_picture with BOTH width and height
    """
    # Compute aspect ratio using Pillow
    with Image.open(image_path) as im:
        w, h = im.size
    if not w or not h:
        return

    width = Inches(width_in)
    height = Inches(width_in * (h / w))  # keep aspect ratio, but sets BOTH dims

    def handle_paragraph(par):
        if token not in par.text:
            return False
        # Remove all runs
        for r in par.runs:
            r.text = r.text.replace(token, "")
        # If token was the only thing, paragraph may be empty; add picture run
        run = par.add_run()
        run.add_picture(str(image_path), width=width, height=height)
        return True

    # paragraphs
    for p in doc.paragraphs:
        handle_paragraph(p)

    # tables (most common placement)
    for t in doc.tables:
        for row in t.rows:
            for cell in row.cells:
                for p in cell.paragraphs:
                    handle_paragraph(p)

def export_machinery_equipment_to_word(ck: MachineryEquipmentChecklist) -> str:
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
            "checklist_date": ck.checklist_date.strftime("%Y-%m-%d") if getattr(ck, "checklist_date", None) else "",

            "inspector_name": ck.inspector_name or "",
            "inspector_title": ck.inspector_title or "",
            "inspector_date": ck.inspector_date.strftime("%Y-%m-%d") if ck.inspector_date else "",

            "site_resp_name": ck.site_resp_name or "",
            "site_resp_title": ck.site_resp_title or "",
            "site_resp_date": ck.site_resp_date.strftime("%Y-%m-%d") if ck.site_resp_date else "",

            # ✅ photo comments
            "before_photo_comment": getattr(ck, "before_photo_comment", "") or "",
            "after_photo_comment": getattr(ck, "after_photo_comment", "") or "",

            # ✅ photo mergefields receive TOKENS (BSC pattern)
            "before_photo": TOKEN_BEFORE,
            "after_photo": TOKEN_AFTER,
        }

        # req1..req16 tick fields
        for i in range(1, 17):
            ch = getattr(ck, f"req{i}")
            data[f"req{i}_yes"] = checkbox_for(ch, "YES")
            data[f"req{i}_no"]  = checkbox_for(ch, "NO")
            data[f"req{i}_na"]  = checkbox_for(ch, "NA")

        doc.merge(**data)

        out = EXPORT_DIR / f"Machinery_Equipment_{ck.id}_{datetime.now():%Y%m%d_%H%M%S}.docx"
        doc.write(out)

    # ✅ post-process: replace tokens with images (embedded)
    d = Document(out)

    before_abs = _abs_static(getattr(ck, "before_photo_path", None))
    after_abs  = _abs_static(getattr(ck, "after_photo_path", None))

    if before_abs:
        _replace_token_with_image(d, TOKEN_BEFORE, before_abs, width_in=2.6)
    else:
        # remove token if no image
        _replace_token_with_image(d, TOKEN_BEFORE, Path(__file__))  # no-op replacement
        # Better: just strip tokens (optional)

    if after_abs:
        _replace_token_with_image(d, TOKEN_AFTER, after_abs, width_in=2.6)

    # Strip any leftover tokens cleanly
    for p in d.paragraphs:
        if TOKEN_BEFORE in p.text:
            for r in p.runs: r.text = r.text.replace(TOKEN_BEFORE, "")
        if TOKEN_AFTER in p.text:
            for r in p.runs: r.text = r.text.replace(TOKEN_AFTER, "")
    for t in d.tables:
        for row in t.rows:
            for cell in row.cells:
                for p in cell.paragraphs:
                    if TOKEN_BEFORE in p.text:
                        for r in p.runs: r.text = r.text.replace(TOKEN_BEFORE, "")
                    if TOKEN_AFTER in p.text:
                        for r in p.runs: r.text = r.text.replace(TOKEN_AFTER, "")

    d.save(out)
    return str(out)
