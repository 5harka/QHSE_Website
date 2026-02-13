import os
from datetime import datetime
from io import BytesIO
from pathlib import Path

from mailmerge import MailMerge
from PIL import Image, UnidentifiedImageError
from docx import Document
from docx.shared import Inches

from app.models.warehouse_safety_checklist import WarehouseSafetyChecklist


TEMPLATE_PATH = Path("app/files/hse/00_HSE_FM_002.01 - Warehouse Safety checklist.docx")

EXPORT_DIR = Path("app/files/exports")
EXPORT_DIR.mkdir(parents=True, exist_ok=True)

STATIC_ROOT = Path("app/static")  # DB stores relative paths under this root


def _checkbox_for(choice: str | None, target: str) -> str:
    return "☒" if (choice or "").upper() == target.upper() else "☐"


def _safe_date(d) -> str:
    return d.strftime("%Y-%m-%d") if d else ""


def _iter_all_paragraphs(doc: Document):
    # top-level paragraphs
    for p in doc.paragraphs:
        yield p
    # table paragraphs
    for t in doc.tables:
        for row in t.rows:
            for cell in row.cells:
                for p in cell.paragraphs:
                    yield p


def _replace_token_with_image(doc: Document, token: str, image_abs: Path | None):
    """
    Replace token text (e.g. [[BEFORE_PHOTO]]) with an inline image.
    Must set BOTH width and height (DPI-safe), BSC-style.
    """
    for p in _iter_all_paragraphs(doc):
        if token not in p.text:
            continue

        # Remove token from runs (can span runs)
        # Easiest BSC-style: rebuild paragraph text without token, then add image run.
        full = p.text.replace(token, "").strip()

        # Clear runs
        for r in p.runs:
            r.text = ""

        # Put remaining text back (if any)
        if full:
            p.add_run(full + " ")

        # If no image, stop here (token removed)
        if not image_abs or not image_abs.exists():
            continue

        # Open image and compute scaled width+height (both set)
        try:
            raw = image_abs.read_bytes()
            im = Image.open(BytesIO(raw))
            im.load()
        except (UnidentifiedImageError, OSError):
            continue

        px_w, px_h = im.size
        if not px_w or not px_h:
            continue

        # Choose a fixed max box (tweak if your template boxes are different)
        max_w_in = 3.2
        max_h_in = 2.2

        ratio = px_w / px_h
        # Fit to box, preserve aspect
        w_in = min(max_w_in, max_h_in * ratio)
        h_in = min(max_h_in, max_w_in / ratio)

        run = p.add_run()
        run.add_picture(str(image_abs), width=Inches(w_in), height=Inches(h_in))


def export_warehouse_safety_to_word(ck: WarehouseSafetyChecklist) -> str:
    if not TEMPLATE_PATH.exists():
        raise FileNotFoundError(f"Template not found: {TEMPLATE_PATH}")

    ts = datetime.utcnow().strftime("%Y%m%d_%H%M%S")
    out_name = f"warehouse_safety_{ck.id}_{ts}.docx"
    out_path = EXPORT_DIR / out_name

    # -------------------------
    # 1) MailMerge text fields + token placeholders (BSC)
    # -------------------------
    with MailMerge(str(TEMPLATE_PATH)) as doc:
        data: dict[str, str] = {
            "sector": ck.sector or "",
            "wds_cbu": ck.wds_cbu or "",
            "site": ck.site or "",
            "supervision": ck.supervision or "",
            "operator": ck.operator or "",
            "address": ck.address or "",
            "crew_total": ck.crew_total or "",
            "inspection_date": _safe_date(ck.inspection_date),

            "inspector_name": ck.inspector_name or "",
            "inspector_title": ck.inspector_title or "",
            "inspector_date": _safe_date(ck.inspector_date),

            "site_resp_name": ck.site_resp_name or "",
            "site_resp_title": ck.site_resp_title or "",
            "site_resp_date": _safe_date(ck.site_resp_date),

            # Photo comments
            "before_photo_comment": ck.before_photo_comment or "",
            "after_photo_comment": ck.after_photo_comment or "",

            # Photo tokens (Word mergefields: before_photo / after_photo)
            "before_photo": "[[BEFORE_PHOTO]]",
            "after_photo": "[[AFTER_PHOTO]]",
        }

        # ✅ BSC-style tick fields (use UPPERCASE keys in Word template)
        # wh1_YES, wh1_NO, wh1_NA ... wh26_YES/NO/NA
        for i in range(1, 27):
            val = getattr(ck, f"wh{i}", None)
            data[f"wh{i}_YES"] = _checkbox_for(val, "YES")
            data[f"wh{i}_NO"] = _checkbox_for(val, "NO")
            data[f"wh{i}_NA"] = _checkbox_for(val, "NA")

        doc.merge(**data)
        doc.write(str(out_path))

    # -------------------------
    # 2) Post-process tokens -> real embedded images (BSC)
    # -------------------------
    docx = Document(str(out_path))

    before_abs = (STATIC_ROOT / ck.before_photo_path) if getattr(ck, "before_photo_path", None) else None
    after_abs = (STATIC_ROOT / ck.after_photo_path) if getattr(ck, "after_photo_path", None) else None

    _replace_token_with_image(docx, "[[BEFORE_PHOTO]]", before_abs)
    _replace_token_with_image(docx, "[[AFTER_PHOTO]]", after_abs)

    docx.save(str(out_path))
    return str(out_path)