from pathlib import Path
from datetime import datetime
from io import BytesIO

from mailmerge import MailMerge
from docx import Document
from docx.shared import Inches
from PIL import Image

from app.models.construction_project_checklist import ConstructionProjectChecklist

TEMPLATE_PATH = Path("app/files/hse/00_HSE_FM_002.01 - Construction Project Check List.docx")
EXPORT_DIR = Path("app/files/exports")
EXPORT_DIR.mkdir(parents=True, exist_ok=True)

STATIC_ROOT = Path("app/static")

BEFORE_TOKEN = "[[BEFORE_PHOTO]]"
AFTER_TOKEN = "[[AFTER_PHOTO]]"


def _yna_box(value: str | None, target: str) -> str:
    if not value:
        return "☐"
    return "☒" if value.upper() == target.upper() else "☐"


def _img_size_inches(image_abs_path: Path, max_width_in: float = 5.8, max_height_in: float = 3.6) -> tuple[Inches, Inches]:
    """
    BSC-style: compute (width,height) in Inches using pixel aspect ratio,
    and ALWAYS return both width and height to avoid python-docx DPI crash.
    """
    with Image.open(image_abs_path) as im:
        w_px, h_px = im.size

    if not w_px or not h_px:
        return Inches(max_width_in), Inches(max_height_in)

    aspect = h_px / w_px
    w_in = max_width_in
    h_in = w_in * aspect

    if h_in > max_height_in:
        h_in = max_height_in
        w_in = h_in / aspect

    if w_in <= 0:
        w_in = max_width_in
    if h_in <= 0:
        h_in = max_height_in

    return Inches(w_in), Inches(h_in)


def _replace_token_in_paragraph(paragraph, token: str, image_abs_path: Path | None):
    if token not in paragraph.text:
        return

    # remove token text across runs
    for run in paragraph.runs:
        if token in run.text:
            run.text = run.text.replace(token, "")

            if image_abs_path and image_abs_path.exists():
                w, h = _img_size_inches(image_abs_path)
                run.add_picture(str(image_abs_path), width=w, height=h)
            return


def _replace_tokens_with_images(doc_path: Path, before_abs: Path | None, after_abs: Path | None) -> None:
    doc = Document(str(doc_path))

    # paragraphs
    for p in doc.paragraphs:
        _replace_token_in_paragraph(p, BEFORE_TOKEN, before_abs)
        _replace_token_in_paragraph(p, AFTER_TOKEN, after_abs)

    # tables (cells contain paragraphs)
    for t in doc.tables:
        for row in t.rows:
            for cell in row.cells:
                for p in cell.paragraphs:
                    _replace_token_in_paragraph(p, BEFORE_TOKEN, before_abs)
                    _replace_token_in_paragraph(p, AFTER_TOKEN, after_abs)

    doc.save(str(doc_path))


def export_construction_project_checklist_to_word(rec: ConstructionProjectChecklist) -> str:
    if not TEMPLATE_PATH.exists():
        raise FileNotFoundError(f"Template not found: {TEMPLATE_PATH}")

    # resolve image abs paths from DB relative paths
    before_abs = (STATIC_ROOT / rec.before_photo_path) if getattr(rec, "before_photo_path", None) else None
    after_abs = (STATIC_ROOT / rec.after_photo_path) if getattr(rec, "after_photo_path", None) else None

    bases = (
        [f"gr{i}" for i in range(1, 5)]
        + [f"hk{i}" for i in range(1, 9)]
        + [f"sr{i}" for i in range(1, 4)]
        + [f"fp{i}" for i in range(1, 5)]
        + [f"fs{i}" for i in range(1, 5)]
        + [f"es{i}" for i in range(1, 9)]
        + [f"ppe{i}" for i in range(1, 11)]
        + [f"ht{i}" for i in range(1, 4)]
        + [f"ld{i}" for i in range(1, 6)]
        + [f"sc{i}" for i in range(1, 10)]
        + [f"hv{i}" for i in range(1, 6)]
        + [f"hc{i}" for i in range(1, 7)]
        + [f"wc{i}" for i in range(1, 9)]
    )

    with MailMerge(TEMPLATE_PATH) as doc:
        data = {
            "sector": rec.sector or "",
            "wds_cbu": rec.wds_cbu or "",
            "site": rec.site or "",
            "supervision": rec.supervision or "",
            "contractor": rec.contractor or "",
            "address": rec.address or "",
            "crew_total": rec.crew_total or "",
            "date": rec.checklist_date.strftime("%Y-%m-%d") if rec.checklist_date else "",

            "inspector_name": rec.inspector_name or "",
            "inspector_title": rec.inspector_title or "",
            "inspector_date": rec.inspector_date.strftime("%Y-%m-%d") if rec.inspector_date else "",

            "site_resp_name": rec.site_resp_name or "",
            "site_resp_title": rec.site_resp_title or "",
            "site_resp_date": rec.site_resp_date.strftime("%Y-%m-%d") if rec.site_resp_date else "",

            # ✅ photo comment mergefields (BSC)
            "before_photo_comment": getattr(rec, "before_photo_comment", "") or "",
            "after_photo_comment": getattr(rec, "after_photo_comment", "") or "",

            # ✅ photo placeholders (BSC token strategy)
            "before_photo": BEFORE_TOKEN,
            "after_photo": AFTER_TOKEN,
        }

        for base in bases:
            val = getattr(rec, base, None)
            data[f"{base}_YES"] = _yna_box(val, "YES")
            data[f"{base}_NO"] = _yna_box(val, "NO")
            data[f"{base}_NA"] = _yna_box(val, "NA")

        doc.merge(**data)

        filename = f"Construction_Project_{rec.id}_{datetime.now():%Y%m%d_%H%M%S}.docx"
        out_path = EXPORT_DIR / filename
        doc.write(out_path)

    # ✅ post-process: embed images (DPI safe: width+height)
    _replace_tokens_with_images(out_path, before_abs, after_abs)

    return str(out_path)
