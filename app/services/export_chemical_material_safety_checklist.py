from pathlib import Path
from datetime import datetime

from mailmerge import MailMerge
from PIL import Image
from docx import Document
from docx.shared import Inches

from app.models.chemical_material_safety_checklist import ChemicalMaterialSafetyChecklist

TEMPLATE_PATH = Path("app/files/hse/00_HSE_FM_002.01 - Chemical Material safety checklist.docx")
EXPORT_DIR = Path("app/files/exports")
EXPORT_DIR.mkdir(parents=True, exist_ok=True)

STATIC_DIR = Path("app/static")


def _yna_box(value: str | None, target: str) -> str:
    if not value:
        return "☐"
    return "☒" if value.upper() == target.upper() else "☐"


def _replace_token_with_image(
    doc: Document,
    token: str,
    image_path: Path,
    width_in: float = 3.5,
    max_height_in: float = 2.4,
) -> None:
    if not image_path or not image_path.exists():
        return

    # ✅ DPI-safe: use pixel aspect ratio, and pass BOTH width + height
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

    # tables first (most templates place photo boxes in tables)
    for table in doc.tables:
        for row in table.rows:
            for cell in row.cells:
                for p in cell.paragraphs:
                    if handle_paragraph(p):
                        return

    for p in doc.paragraphs:
        if handle_paragraph(p):
            return


def _inject_photos(docx_path: Path, rec: ChemicalMaterialSafetyChecklist) -> None:
    doc = Document(str(docx_path))

    before_rel = getattr(rec, "before_photo_path", None)
    after_rel = getattr(rec, "after_photo_path", None)

    if before_rel:
        _replace_token_with_image(doc, "[[BEFORE_PHOTO]]", STATIC_DIR / before_rel)
    if after_rel:
        _replace_token_with_image(doc, "[[AFTER_PHOTO]]", STATIC_DIR / after_rel)

    doc.save(str(docx_path))


def export_chemical_material_safety_checklist_to_word(rec: ChemicalMaterialSafetyChecklist) -> str:
    if not TEMPLATE_PATH.exists():
        raise FileNotFoundError(f"Template not found: {TEMPLATE_PATH}")

    with MailMerge(TEMPLATE_PATH) as doc:
        data = {
            # Header / general
            "sector": rec.sector or "",
            "wds_cbu": rec.wds_or_cbu or "",
            "site": rec.site or "",
            "supervision": rec.supervision or "",
            "operator": rec.operator or "",
            "address": rec.address or "",
            "crew_total": rec.crew_total or "",
            "date": rec.checklist_date.strftime("%Y-%m-%d") if rec.checklist_date else "",

            # Inspector sign-off
            "inspector_name": rec.inspector_name or "",
            "inspector_title": rec.inspector_title or "",
            "inspector_date": rec.inspector_date.strftime("%Y-%m-%d") if rec.inspector_date else "",

            # Site responsible
            "site_resp_name": rec.site_resp_name or "",
            "site_resp_title": rec.site_resp_title or "",
            "site_resp_date": rec.site_resp_date.strftime("%Y-%m-%d") if rec.site_resp_date else "",

            # ✅ photo comments
            "before_photo_comment": rec.before_photo_comment or "",
            "after_photo_comment": rec.after_photo_comment or "",

            # ✅ photo mergefields get tokens (BSC strategy)
            "before_photo": "[[BEFORE_PHOTO]]",
            "after_photo": "[[AFTER_PHOTO]]",
        }

        # Checklist items i1..i14 => iX_YES/NO/NA
        for i in range(1, 15):
            val = getattr(rec, f"i{i}", None)
            data[f"i{i}_YES"] = _yna_box(val, "YES")
            data[f"i{i}_NO"] = _yna_box(val, "NO")
            data[f"i{i}_NA"] = _yna_box(val, "NA")

        doc.merge(**data)

        filename = f"Chemical_Material_Safety_{rec.id}_{datetime.now():%Y%m%d_%H%M%S}.docx"
        out_path = EXPORT_DIR / filename
        doc.write(out_path)

    # ✅ post-process to embed real images (BSC pattern)
    _inject_photos(out_path, rec)

    return str(out_path)
