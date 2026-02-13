# app/services/export_fire_alarm_equipment_checklist.py

from mailmerge import MailMerge
from datetime import datetime
from pathlib import Path
from docx import Document
from docx.shared import Inches
from PIL import Image

from app.models.fire_alarm_equipment_checklist import FireAlarmEquipmentChecklist

TEMPLATE_PATH = Path("app/files/hse/00_HSE_FM_002.01 - Fire Alarm Equipment Inspection Checklist.docx")
EXPORT_DIR = Path("app/files/exports")
EXPORT_DIR.mkdir(parents=True, exist_ok=True)
STATIC_ROOT = Path("app/static")


def yna_boxes(value: str, prefix: str):
    """
    Map YES/NO/NA -> three merge fields:
      {prefix}_yes, {prefix}_no, {prefix}_na
    with '☒' for selected, '☐' for others.
    """
    return {
        f"{prefix}_yes": "☒" if value == "YES" else "☐",
        f"{prefix}_no": "☒" if value == "NO" else "☐",
        f"{prefix}_na": "☒" if value == "NA" else "☐",
    }


def _replace_token_with_image(doc: Document, token: str, image_path: Path, max_width_inches=5.8):
    """
    ✅ BSC pattern:
    - Find token like [[BEFORE_PHOTO]]
    - Replace it with an inline image
    - MUST provide BOTH width and height to avoid python-docx DPI ZeroDivisionError
    """
    if not image_path or not image_path.exists():
        return

    # Pillow size -> aspect ratio
    with Image.open(image_path) as im:
        w_px, h_px = im.size
        if not w_px or not h_px:
            return
        aspect = h_px / float(w_px)

    width_in = float(max_width_inches)
    height_in = width_in * aspect

    for para in doc.paragraphs:
        if token in para.text:
            # clear runs and rebuild
            for run in para.runs:
                run.text = run.text.replace(token, "")

            # add image run
            run = para.add_run()
            run.add_picture(str(image_path), width=Inches(width_in), height=Inches(height_in))
            return

    # also search table cells
    for table in doc.tables:
        for row in table.rows:
            for cell in row.cells:
                for para in cell.paragraphs:
                    if token in para.text:
                        for run in para.runs:
                            run.text = run.text.replace(token, "")
                        run = para.add_run()
                        run.add_picture(str(image_path), width=Inches(width_in), height=Inches(height_in))
                        return


def export_fire_alarm_equipment_checklist_to_word(rec: FireAlarmEquipmentChecklist) -> str:
    doc = MailMerge(str(TEMPLATE_PATH))

    data = {
        "sector": rec.sector or "",
        "wds_cbu": rec.wds_cbu or "",
        "site": rec.site or "",
        "supervision": rec.supervision or "",
        "operator": rec.operator or "",
        "address": rec.address or "",
        "crew_total": rec.crew_total or "",
        "checklist_date": rec.checklist_date.strftime("%Y-%m-%d") if rec.checklist_date else "",

        "inspector_name": rec.inspector_name or "",
        "inspector_title": rec.inspector_title or "",
        "inspector_date": rec.inspector_date.strftime("%Y-%m-%d") if rec.inspector_date else "",

        "site_resp_name": rec.site_resp_name or "",
        "site_resp_title": rec.site_resp_title or "",
        "site_resp_date": rec.site_resp_date.strftime("%Y-%m-%d") if rec.site_resp_date else "",

        # ✅ Photo comment fields (BSC)
        "before_photo_comment": rec.before_photo_comment or "",
        "after_photo_comment": rec.after_photo_comment or "",

        # ✅ Photo mergefields must be present in the Word template
        "before_photo": "[[BEFORE_PHOTO]]",
        "after_photo": "[[AFTER_PHOTO]]",
    }

    groups = {
        "fe": [rec.fe1, rec.fe2, rec.fe3, rec.fe4, rec.fe5, rec.fe6, rec.fe7],
        "fb": [rec.fb1, rec.fb2, rec.fb3],
        "fh": [rec.fh1, rec.fh2, rec.fh3, rec.fh4, rec.fh5],
        "fc": [rec.fc1, rec.fc2, rec.fc3, rec.fc4, rec.fc5],
        "ss": [rec.ss1, rec.ss2, rec.ss3, rec.ss4, rec.ss5, rec.ss6],
        "fa": [rec.fa1, rec.fa2, rec.fa3, rec.fa4],
    }

    for prefix, values in groups.items():
        for i, val in enumerate(values, start=1):
            data.update(yna_boxes(val or "", f"{prefix}{i}"))

    doc.merge(**data)

    filename = f"FireAlarmChecklist_{rec.id}_{datetime.now():%Y%m%d_%H%M%S}.docx"
    out_path = EXPORT_DIR / filename
    doc.write(out_path)

    # ✅ Post-process tokens -> real images (BSC)
    word_doc = Document(str(out_path))

    before_abs = (STATIC_ROOT / rec.before_photo_path) if getattr(rec, "before_photo_path", None) else None
    after_abs = (STATIC_ROOT / rec.after_photo_path) if getattr(rec, "after_photo_path", None) else None

    if before_abs:
        _replace_token_with_image(word_doc, "[[BEFORE_PHOTO]]", Path(before_abs))
    if after_abs:
        _replace_token_with_image(word_doc, "[[AFTER_PHOTO]]", Path(after_abs))

    word_doc.save(str(out_path))

    return str(out_path)