# app/services/export_wir.py
from __future__ import annotations

import io
import os
import json
import base64
import re
from datetime import datetime, date
from types import SimpleNamespace
from pathlib import Path
from typing import Optional, Tuple

from openpyxl import load_workbook
from openpyxl.drawing.image import Image as XLImage
from openpyxl.styles import Alignment, Font
from openpyxl.utils.cell import coordinate_to_tuple, get_column_letter
from openpyxl.utils import range_boundaries  # ← NEW (for multi-cell ranges)

# One-cell anchor (pixel-precise)
from openpyxl.drawing.spreadsheet_drawing import AnchorMarker, OneCellAnchor
from openpyxl.drawing.xdr import XDRPositiveSize2D


# =========================
# Paths / Constants
# =========================
PROJECT_ROOT = Path(__file__).resolve().parents[2]

# Excel template (make sure this exists)
TEMPLATE_PATH = PROJECT_ROOT / "app/files/quality/PMF-012-QUA-013_02 Work Inspection Request WIR (General).xlsx"

# Checkbox icons (PNG)
CHECKED_ICON   = PROJECT_ROOT / "app/static/img/checkbox_checked.png"
UNCHECKED_ICON = PROJECT_ROOT / "app/static/img/checkbox_unchecked.png"

# Optional per-cell manual overrides file.
# You can edit this file live without changing code.
OVERRIDE_FILE = PROJECT_ROOT / "app/files/wir_overrides.json"

# Default overrides (used if the JSON file is missing). Tweak offx/offy/w/h by a few px as needed.
DEFAULT_OVERRIDES = {
    # Attachments row (tick appears left of the label cell)
    "C15": {"mode": "cell_offset", "base_cell": "B15", "offx": 90, "offy": 6, "w": 15, "h": 15},  # Location(s) Sketch
    "E15": {"mode": "cell_offset", "base_cell": "D15", "offx": 90, "offy": 6, "w": 15, "h": 15},  # Inspection Checklist
    "F15": {"mode": "cell_offset", "base_cell": "F15", "offx": 90, "offy": 6, "w": 15, "h": 15},  # Surveyor Field Sheet
    "C17": {"mode": "cell_offset", "base_cell": "B17", "offx": 90, "offy": 6, "w": 15, "h": 15},  # Approved Shop Drawing
    "E17": {"mode": "cell_offset", "base_cell": "D17", "offx": 90, "offy": 6, "w": 15, "h": 15},  # Test Reports
    "F17": {"mode": "cell_offset", "base_cell": "F17", "offx": 90, "offy": 6, "w": 15, "h": 15},  # Others (attachments)

    # Discipline row
    "C19": {"mode": "cell_offset", "base_cell": "C19", "offx": 95, "offy": 4, "w": 15, "h": 15},  # Civil
    "D19": {"mode": "cell_offset", "base_cell": "D19", "offx": 95, "offy": 4, "w": 15, "h": 15},  # Architectural
    "E19": {"mode": "cell_offset", "base_cell": "E19", "offx": 95, "offy": 4, "w": 15, "h": 15},  # Mechanical
    "F19": {"mode": "cell_offset", "base_cell": "F19", "offx": 95, "offy": 4, "w": 15, "h": 15},  # Electrical
    "G19": {"mode": "cell_offset", "base_cell": "G19", "offx": 95, "offy": 4, "w": 15, "h": 15},  # Others (discipline)

    # Witnessed Site Test
    "I42": {"mode": "cell_offset", "base_cell": "I42", "offx": 4, "offy": 4, "w": 15, "h": 15},  # Passed
    "I43": {"mode": "cell_offset", "base_cell": "I43", "offx": 4, "offy": 4, "w": 15, "h": 15},  # Failed
    "I44": {"mode": "cell_offset", "base_cell": "I44", "offx": 4, "offy": 4, "w": 15, "h": 15},  # N/A

    # Supervising Consultant approval
    "H36": {"mode": "cell_offset", "base_cell": "B49", "offx": 50, "offy": 9, "w": 15, "h": 15},  # Approved
    "I36": {"mode": "cell_offset", "base_cell": "D49", "offx": 15, "offy": 9, "w": 15, "h": 15},  # Approved w/ Comments
    "J36": {"mode": "cell_offset", "base_cell": "F49", "offx": 45, "offy": 9, "w": 15, "h": 15},  # Comply & Resubmit
    "K36": {"mode": "cell_offset", "base_cell": "I49", "offx": 8,  "offy": 9, "w": 15, "h": 15},  # Rejected
}

# Signature overrides (same idea as checkboxes). You can move these into JSON under "signatures".
DEFAULT_SIGNATURE_OVERRIDES = {
    # Keys should match the signature target cells from your maps below.
    "G39": {"mode": "cell_offset", "base_cell": "G39", "offx": 0, "offy": 4, "w": 110, "h": 20},  # Inspector signature
    "G51": {"mode": "cell_offset", "base_cell": "G51", "offx": 6, "offy": 4, "w": 110, "h": 20},  # Consultant signature
}


# =========================
# Small utilities
# =========================
CENTER = Alignment(horizontal="center", vertical="center", wrap_text=True)
TOP_LEFT = Alignment(horizontal="left", vertical="top", wrap_text=True)  # ← NEW

def _px_to_emu(px: int) -> int:
    # 1 px ≈ 9525 EMU
    return int(px * 9525)

def _top_left_anchor(ws, addr: str) -> str:
    """If addr is in a merged range, return that range's top-left cell."""
    r, c = coordinate_to_tuple(addr)
    for m in ws.merged_cells.ranges:
        if m.min_row <= r <= m.max_row and m.min_col <= c <= m.max_col:
            return f"{get_column_letter(m.min_col)}{m.min_row}"
    return addr

def write_text(ws, addr: str, text: str, center: bool = False,
               preserve: bool = True, sep: str = " "):
    """
    Write `text` to `addr`.
    If preserve=True and the cell already has content, append using `sep`
    so labels like 'Name' stay and your value is added after.
    """
    anchor = _top_left_anchor(ws, addr)
    cell = ws[anchor]

    existing = cell.value if cell.value is not None else ""
    new_text = (text or "")

    if preserve and existing and new_text:
        if isinstance(existing, str) and existing.rstrip().endswith(":"):
            cell.value = f"{existing} {new_text}".strip()
        else:
            cell.value = f"{existing}{sep}{new_text}".strip()
    else:
        cell.value = new_text

    if center:
        cell.alignment = CENTER

# ---------- NEW: helpers for multi-cell blocks (wrap & auto row-height) ----------
def _column_pixels(ws, col_letter: str) -> int:
    w = ws.column_dimensions[col_letter].width
    return max(10, int(round((w * 7.0 + 5) if w is not None else 64)))

def _set_row_height_points(ws, row: int, points: float):
    ws.row_dimensions[row].height = float(points)

def _range_total_width_px(ws, min_col, max_col) -> int:
    total = 0
    for c in range(min_col, max_col + 1):
        total += _column_pixels(ws, get_column_letter(c))
    return total

def _estimate_needed_height_points(text: str, total_width_px: int, font_pt: int = 11) -> float:
    """
    Heuristic line wrapping:
    ~7 px per character at 11pt; line height ≈ 1.2 * font_pt (points)
    """
    if not text:
        return float(font_pt + 4)

    px_per_char = 7.0
    chars_per_line = max(1, int(total_width_px / px_per_char))

    lines = 0
    for para in str(text).splitlines() or [""]:
        if not para:
            lines += 1
            continue
        needed = (len(para) + chars_per_line - 1) // chars_per_line
        lines += max(1, needed)

    line_height_pt = 1.2 * font_pt
    padding_pt = 4.0
    return float(lines * line_height_pt + padding_pt)

def write_block(ws, range_addr: str, value: str, preserve: bool = True, sep: str = "\n", font_pt: int = 11):
    """
    Write into a multi-cell block (e.g., 'B22:I24'), keep the template label,
    enable wrapping + top alignment, and auto-grow row heights to fit text.
    """
    min_col, min_row, max_col, max_row = range_boundaries(range_addr)
    tl_addr = f"{get_column_letter(min_col)}{min_row}"

    tl_cell = ws[_top_left_anchor(ws, tl_addr)]
    existing = tl_cell.value if tl_cell.value is not None else ""
    new_text = value or ""
    if preserve and existing and new_text:
        if isinstance(existing, str) and existing.rstrip().endswith(":"):
            tl_cell.value = f"{existing} {new_text}".strip()
        else:
            tl_cell.value = f"{existing}{sep}{new_text}".strip()
    else:
        tl_cell.value = new_text

    tl_cell.alignment = TOP_LEFT

    # Auto-fit height across all rows in the block (heuristic)
    total_width_px = _range_total_width_px(ws, min_col, max_col)
    needed_height_pt = _estimate_needed_height_points(str(tl_cell.value or ""), total_width_px, font_pt=font_pt)

    rows_count = (max_row - min_row + 1)
    per_row_pt = max(12.0, needed_height_pt / rows_count)  # don’t go below ~one line
    for r in range(min_row, max_row + 1):
        _set_row_height_points(ws, r, per_row_pt)
# -------------------------------------------------------------------------------

def _add_image_one_cell_anchor(
    ws,
    img_path: str,
    base_col_zero_idx: int,
    base_row_zero_idx: int,
    off_x_px: int,
    off_y_px: int,
    width_px: int,
    height_px: int,
):
    if not img_path or not os.path.exists(str(img_path)):
        return
    img = XLImage(str(img_path))
    img.width = width_px
    img.height = height_px

    marker = AnchorMarker(
        col=base_col_zero_idx,
        colOff=_px_to_emu(off_x_px),
        row=base_row_zero_idx,
        rowOff=_px_to_emu(off_y_px),
    )
    img.anchor = OneCellAnchor(
        _from=marker,
        ext=XDRPositiveSize2D(cx=_px_to_emu(width_px), cy=_px_to_emu(height_px)),
    )
    ws.add_image(img)

# --- Signature helpers ---
_DATA_URL_RE = re.compile(r"^data:(?P<mime>[\w/\-+.]+);base64,(?P<b64>.+)$", re.IGNORECASE)

def _image_from_data_url(data_url: str) -> Optional[XLImage]:
    if not data_url:
        return None
    m = _DATA_URL_RE.match(data_url.strip())
    if not m:
        return None
    try:
        raw = base64.b64decode(m.group("b64"))
        bio = io.BytesIO(raw)
        return XLImage(bio)
    except Exception:
        return None

def _image_from_path(path: str) -> Optional[XLImage]:
    try:
        return XLImage(path)
    except Exception:
        return None

def _iso(d: Optional[date]) -> str:
    return d.isoformat() if d else ""


# =========================
# Overrides loading (checkbox + signature)
# =========================
def _load_overrides() -> dict:
    if OVERRIDE_FILE.exists():
        try:
            data = json.loads(OVERRIDE_FILE.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                return data
        except Exception:
            pass
    return DEFAULT_OVERRIDES

def _load_signature_overrides() -> dict:
    if OVERRIDE_FILE.exists():
        try:
            data = json.loads(OVERRIDE_FILE.read_text(encoding="utf-8"))
            sigs = data.get("signatures", {})
            merged = dict(DEFAULT_SIGNATURE_OVERRIDES)
            if isinstance(sigs, dict):
                merged.update(sigs)
            return merged
        except Exception:
            return DEFAULT_SIGNATURE_OVERRIDES
    return DEFAULT_SIGNATURE_OVERRIDES

OVERRIDE_MAP = _load_overrides()
SIGNATURE_OVERRIDES = _load_signature_overrides()


# =========================
# Checkbox placement
# =========================
def place_checkbox_icon(ws, right_cell: str, ticked: bool, icon_px: int = 18, offx_default: int = 6, offy_default: int = 6):
    """
    Primary entry point used by the builder.
    1) If a manual override exists for `right_cell`, use it (base_cell + pixel offsets).
    2) Fallback: place in the same cell with a small margin (top-left).
    """
    icon_path = CHECKED_ICON if ticked else UNCHECKED_ICON

    # --- (1) Manual override?
    override = OVERRIDE_MAP.get(right_cell)
    if override and override.get("mode") == "cell_offset":
        base = override.get("base_cell", right_cell)
        br1, bc1 = coordinate_to_tuple(base)
        br0, bc0 = br1 - 1, bc1 - 1
        ox = int(override.get("offx", offx_default))
        oy = int(override.get("offy", offy_default))
        w = int(override.get("w", icon_px))
        h = int(override.get("h", icon_px))
        _add_image_one_cell_anchor(
            ws,
            str(icon_path),
            base_col_zero_idx=bc0,
            base_row_zero_idx=br0,
            off_x_px=ox,
            off_y_px=oy,
            width_px=w,
            height_px=h,
        )
        return

    # --- (2) Fallback: put icon inside `right_cell` top-left corner
    r1, c1 = coordinate_to_tuple(right_cell)
    _add_image_one_cell_anchor(
        ws,
        str(icon_path),
        base_col_zero_idx=c1 - 1,
        base_row_zero_idx=r1 - 1,
        off_x_px=offx_default,
        off_y_px=offy_default,
        width_px=icon_px,
        height_px=icon_px,
    )


# =========================
# Signature placement (mapped like checkboxes)
# =========================
def _place_signature_mapped(ws, addr: str, source: Optional[str]) -> None:
    """
    Place a signature image with manual pixel offsets if configured for `addr`.
    Fallback: anchor to `addr` and scale by width.
    """
    if not source:
        return

    # Build XLImage (data URL or path)
    img = _image_from_data_url(source)
    if img is None:
        img = _image_from_path(source)
    if img is None:
        return

    ov = SIGNATURE_OVERRIDES.get(addr)

    if ov and ov.get("mode") == "cell_offset":
        base = ov.get("base_cell", addr)
        r1, c1 = coordinate_to_tuple(base)
        r0, c0 = r1 - 1, c1 - 1
        w = int(ov.get("w", 180))
        h = int(ov.get("h", 60))
        offx = int(ov.get("offx", 6))
        offy = int(ov.get("offy", 6))

        img.width = w
        img.height = h
        marker = AnchorMarker(col=c0, colOff=_px_to_emu(offx), row=r0, rowOff=_px_to_emu(offy))
        img.anchor = OneCellAnchor(_from=marker, ext=XDRPositiveSize2D(cx=_px_to_emu(w), cy=_px_to_emu(h)))
        ws.add_image(img)
        return

    # Fallback: simple width scaling and anchor to top-left of merged region
    try:
        target_width_px = 220
        if getattr(img, "width", None) and img.width:
            scale = target_width_px / float(img.width)
            img.width = int(img.width * scale)
            img.height = int(img.height * scale)
    except Exception:
        pass

    img.anchor = _top_left_anchor(ws, addr)
    ws.add_image(img)


# =========================
# Cell mappings (addresses)
# =========================
def _maps() -> SimpleNamespace:
    gen_map = {
        "mir_ser_no":       "C7",
        "date_submitted":   "C8",
        "cluster":          "C9",
        "project_name":     "C10",
        "consultant":       "C11",
        "contractor_name":  "C12",
        "method_statement": "D20",
        "itp_no":           "H20",
        # NOTE: description/works_quantity are now written via write_block on ranges
        "description":      "B22",  # kept for reference; not used directly
        "works_quantity":   "B26",  # kept for reference; not used directly
    }

    attach_map = {
        "location":     "C15",
        "checklist":    "E15",
        "surveyor":     "F15",
        "shop_drawing": "C17",
        "test_reports": "E17",
        "others":       "F17",
    }

    disc_map = {
        "civil":        "C19",
        "architectural":"D19",
        "mechanical":   "E19",
        "electrical":   "F19",
        "others_tick":  "G19",
    }

    inspector_map = {
        # NOTE: inspector comments now written via write_block on B35:I38
        "comments":       "B35",  # kept for reference
        "name":           "C39",
        "position":       "E39",
        "date":           "I39",
        "signature_cell": "G39",
    }

    test_map = {
        # NOTE: notes now written via write_block on B41:H44
        "notes":         "B41",  # kept for reference
        "result_passed": "I42",
        "result_failed": "I43",
        "result_na":     "I44",
    }

    sup_map = {
        # NOTE: comments now written via write_block on B46:I48
        "comments":        "B46",  # kept for reference
        "approved":        "H36",
        "approved_wc":     "I36",
        "comply_resubmit": "J36",
        "rejected":        "K36",
    }

    consultant_map = {
        "name":           "C51",
        "position":       "E51",
        "date":           "I51",
        "signature_cell": "G51",
    }

    # If you want to write the free-text for "Others (Specify)" discipline
    others_text_cell = None  # e.g., "L9" if you have one

    return SimpleNamespace(
        gen_map=gen_map,
        attach_map=attach_map,
        disc_map=disc_map,
        inspector_map=inspector_map,
        test_map=test_map,
        sup_map=sup_map,
        consultant_map=consultant_map,
        others_text_cell=others_text_cell,
    )


# =========================
# Main builder
# =========================
def build_wir_review_xlsx(wir, review) -> Tuple[io.BytesIO, str]:
    """
    Export WIR + review to XLSX while preserving the template's
    column widths, row heights, and zoom (openpyxl-only; no XML surgery).
    """
    if not TEMPLATE_PATH.exists():
        raise FileNotFoundError(f"Template not found: {TEMPLATE_PATH}")

    if not CHECKED_ICON.exists() or not UNCHECKED_ICON.exists():
        raise FileNotFoundError(
            f"Checkbox icon(s) not found:\n - {CHECKED_ICON}\n - {UNCHECKED_ICON}"
        )

    wb = load_workbook(str(TEMPLATE_PATH))
    ws = wb.active  # use named sheet if needed

    # --- Cache template metrics (only explicit values)
    def_col_w  = ws.sheet_format.defaultColWidth
    def_row_h  = ws.sheet_format.defaultRowHeight
    base_col_w = ws.sheet_format.baseColWidth
    zoom       = ws.sheet_view.zoomScale
    zoom_norm  = ws.sheet_view.zoomScaleNormal
    show_grid  = ws.sheet_view.showGridLines

    explicit_cols = {k: v.width for k, v in ws.column_dimensions.items() if v.width is not None}
    explicit_rows = {r: d.height for r, d in ws.row_dimensions.items() if d.height is not None}

    # --- Write content
    M = _maps()

    # Part A: General info (keep labels; append values)
    write_text(ws, M.gen_map["mir_ser_no"],       getattr(wir, "mir_ser_no", "") or "")
    write_text(ws, M.gen_map["date_submitted"],   _iso(getattr(wir, "date_submitted", None)))
    write_text(ws, M.gen_map["cluster"],          getattr(wir, "cluster", "") or "")
    write_text(ws, M.gen_map["project_name"],     getattr(wir, "project_name", "") or "")
    write_text(ws, M.gen_map["consultant"],       getattr(wir, "consultant", "") or "")
    write_text(ws, M.gen_map["contractor_name"],  getattr(wir, "contractor_name", "") or "")
    write_text(ws, M.gen_map["method_statement"], getattr(wir, "method_statement_no", "") or "")
    write_text(ws, M.gen_map["itp_no"],           getattr(wir, "itp_no", "") or "")

    # --- Multi-line blocks (wrap, preserve label, auto row-height)
    write_block(ws, "B22:I24", getattr(wir, "description_of_works", "") or "", preserve=True, sep="\n", font_pt=11)
    write_block(ws, "B26:I27", getattr(wir, "works_quantity", "") or "", preserve=True, sep="\n", font_pt=11)

    # Attachments (True if path present)
    place_checkbox_icon(ws, M.attach_map["location"],      bool(getattr(wir, "attachment_location", None)))
    place_checkbox_icon(ws, M.attach_map["checklist"],     bool(getattr(wir, "attachment_checklist", None)))
    place_checkbox_icon(ws, M.attach_map["surveyor"],      bool(getattr(wir, "attachment_surveyor", None)))
    place_checkbox_icon(ws, M.attach_map["shop_drawing"],  bool(getattr(wir, "attachment_shop_drawing", None)))
    place_checkbox_icon(ws, M.attach_map["test_reports"],  bool(getattr(wir, "attachment_test_reports", None)))
    place_checkbox_icon(ws, M.attach_map["others"],        bool(getattr(wir, "attachment_others", None)))

    # Disciplines
    place_checkbox_icon(ws, M.disc_map["civil"],         bool(getattr(wir, "discipline_civil", False)))
    place_checkbox_icon(ws, M.disc_map["architectural"], bool(getattr(wir, "discipline_architectural", False)))
    place_checkbox_icon(ws, M.disc_map["mechanical"],    bool(getattr(wir, "discipline_mechanical", False)))
    place_checkbox_icon(ws, M.disc_map["electrical"],    bool(getattr(wir, "discipline_electrical", False)))
    others_text = getattr(wir, "discipline_others", None)
    place_checkbox_icon(ws, M.disc_map["others_tick"],   bool(others_text))
    if others_text and M.others_text_cell:
        write_text(ws, M.others_text_cell, str(others_text))

    # Part B: Inspector
    rv = review or type("x", (), {})()
    write_block(ws, "B35:I38", getattr(rv, "inspector_comments", "") or "", preserve=True, sep="\n", font_pt=11)
    write_text(ws, M.inspector_map["name"],     getattr(rv, "inspector_name", "") or "")
    write_text(ws, M.inspector_map["position"], getattr(rv, "inspector_position", "") or "")
    write_text(ws, M.inspector_map["date"],     _iso(getattr(rv, "inspector_date", None)))
    _place_signature_mapped(ws, M.inspector_map["signature_cell"], getattr(rv, "inspector_signature_url", None))

    # Part C: Test result
    test_result = (getattr(rv, "test_result", None) or "").upper()
    write_block(ws, "B41:H44", getattr(rv, "test_result_notes", "") or "", preserve=True, sep="\n", font_pt=11)
    place_checkbox_icon(ws, M.test_map["result_passed"], test_result == "PASSED", icon_px=15, offx_default=4, offy_default=4)
    place_checkbox_icon(ws, M.test_map["result_failed"], test_result == "FAILED", icon_px=15, offx_default=4, offy_default=4)
    place_checkbox_icon(ws, M.test_map["result_na"],     test_result == "NA",     icon_px=15, offx_default=4, offy_default=4)

    # Part D: Supervising consultant
    sup_state = (getattr(rv, "supervising_approval", None) or "").upper()
    write_block(ws, "B46:I48", getattr(rv, "supervising_comments", "") or "", preserve=True, sep="\n", font_pt=11)
    place_checkbox_icon(ws, M.sup_map["approved"],        sup_state == "APPROVED",                     icon_px=15, offx_default=4, offy_default=4)
    place_checkbox_icon(ws, M.sup_map["approved_wc"],     sup_state == "APPROVED_WITH_COMMENTS",       icon_px=15, offx_default=4, offy_default=4)
    place_checkbox_icon(ws, M.sup_map["comply_resubmit"], sup_state == "COMPLY_COMMENTS_AND_RESUBMIT", icon_px=15, offx_default=4, offy_default=4)
    place_checkbox_icon(ws, M.sup_map["rejected"],        sup_state == "REJECTED",                     icon_px=15, offx_default=4, offy_default=4)

    # Part E: Consultant sign-off
    write_text(ws, M.consultant_map["name"],     getattr(rv, "consultant_name", "") or "")
    write_text(ws, M.consultant_map["position"], getattr(rv, "consultant_position", "") or "")
    write_text(ws, M.consultant_map["date"],     _iso(getattr(rv, "consultant_date", None)))
    _place_signature_mapped(ws, M.consultant_map["signature_cell"], getattr(rv, "consultant_signature_url", None))

    # --- Re-apply template metrics safely (floats only; no None assignments)
    if def_col_w is not None:
        ws.sheet_format.defaultColWidth = float(def_col_w)
    if base_col_w is not None:
        ws.sheet_format.baseColWidth = int(base_col_w)
    if def_row_h is not None:
        ws.sheet_format.defaultRowHeight = float(def_row_h)

    if zoom is not None:
        ws.sheet_view.zoomScale = int(zoom)
    if zoom_norm is not None:
        ws.sheet_view.zoomScaleNormal = int(zoom_norm)
    if show_grid is not None:
        ws.sheet_view.showGridLines = bool(show_grid)

    # Clear any non-template explicit widths/heights so defaults apply
    for key in list(ws.column_dimensions.keys()):
        if key not in explicit_cols:
            try:
                del ws.column_dimensions[key]
            except Exception:
                pass
    for rkey in list(ws.row_dimensions.keys()):
        if rkey not in explicit_rows:
            try:
                del ws.row_dimensions[rkey]
            except Exception:
                pass

    # Apply explicit template widths/heights
    for letter, width in explicit_cols.items():
        ws.column_dimensions[letter].width = float(width)
    for r, height in explicit_rows.items():
        ws.row_dimensions[r].height = float(height)

    # --- Save to bytes
    stream = io.BytesIO()
    wb.save(stream)
    stream.seek(0)

    ts = datetime.utcnow().strftime("%Y%m%d_%H%M%S")
    safe_mir = (getattr(wir, "mir_ser_no", None) or "WIR").replace("/", "_").replace("\\", "_").replace(" ", "_")
    filename = f"WIR_{safe_mir}_{ts}.xlsx"
    return stream, filename
