# app/services/export_monthly_hse_report.py

import os
from datetime import datetime
from typing import Dict, List

from openpyxl import load_workbook
from openpyxl.cell import MergedCell


# Excel month columns based on your template
MONTH_TO_COL: Dict[str, str] = {
    "jan": "I",
    "feb": "J",
    "mar": "K",
    "apr": "M",   # L is skipped
    "may": "N",
    "jun": "O",
    "jul": "Q",   # P is skipped
    "aug": "R",
    "sep": "S",
    "oct": "U",   # T is skipped
    "nov": "V",
    "dec": "W",
    "total_avg": "Y",
}

# Lagging indicators (A1..A16): start at row 14, every 2 rows
LAGGING_START_ROW = 14
LAGGING_STEP = 2  # 14, 16, 18, ...

# Leading indicators (B1..B6): start at row 52, every 2 rows
LEADING_START_ROW = 52
LEADING_STEP = 2  # 52, 54, 56, ...


def _lagging_code_to_row(code: str) -> int | None:
    """
    A1 -> row 14
    A2 -> row 16
    ...
    A16 -> row 14 + 15*2
    """
    if not code.startswith("A"):
        return None
    try:
        idx = int(code[1:]) - 1  # zero-based index
    except ValueError:
        return None
    return LAGGING_START_ROW + idx * LAGGING_STEP


def _leading_code_to_row(code: str) -> int | None:
    """
    B1 -> row 52
    B2 -> row 54
    ...
    """
    if not code.startswith("B"):
        return None
    try:
        idx = int(code[1:]) - 1
    except ValueError:
        return None
    return LEADING_START_ROW + idx * LEADING_STEP


def write_safe(ws, cell_ref: str, value):
    """
    Write to a cell, but if that cell is part of a merged range,
    write to the top-left cell of that merged range instead.
    This avoids: AttributeError: 'MergedCell' object attribute 'value' is read-only
    """
    cell = ws[cell_ref]
    if isinstance(cell, MergedCell):
        # find the merged range that contains this cell
        for mr in ws.merged_cells.ranges:
            if cell.coordinate in mr:
                tl = ws.cell(row=mr.min_row, column=mr.min_col)
                tl.value = value
                return
        # if somehow not found, just skip
        return
    else:
        cell.value = value


def export_monthly_hse_report_to_excel(
    header,
    indicators: List,
    template_path: str,
    out_dir: str = "tmp",
) -> str:
    """
    Fills the provided Excel template with:
      - header info (top of sheet)
      - monthly indicator rows (lagging A1..A16 and leading B1..B6)
    and saves it to out_dir.
    Returns the output path.
    """
    if not os.path.exists(out_dir):
        os.makedirs(out_dir, exist_ok=True)

    wb = load_workbook(template_path)
    ws = wb.active  # adjust if your sheet name is specific

    # ------------------------------------------------------------------
    # HEADER FIELDS (based on your exact cell mapping)
    # ------------------------------------------------------------------
    # operational sector: F3
    write_safe(ws, "F3", header.operational_sector or "")
    # cbu / general administration of water service: R3
    write_safe(ws, "R3", header.cbu_or_wsa or "")
    # Month: V3
    write_safe(ws, "V3", header.month or "")
    # Year: Y3
    write_safe(ws, "Y3", header.year or "")

    # Contractor: we'll store in F4 (F3 is already used above)
    write_safe(ws, "F4", header.contractor or "")
    # Contractor Number: F5
    write_safe(ws, "F5", header.contractor_number or "")
    # Project Name: F6
    write_safe(ws, "F6", header.project_name or "")
    # Project Site: F7
    write_safe(ws, "F7", header.project_site or "")
    # Duration: K7
    write_safe(ws, "K7", header.duration or "")

    # 1) Project Manager: U4
    write_safe(ws, "U4", header.project_manager_name or "")
    # 1) Means of Communication: U5
    write_safe(ws, "U5", header.project_manager_comm or "")
    # 1) Phone: Y5
    write_safe(ws, "Y5", header.project_manager_phone or "")

    # 2) NWC Project Manager: U6
    write_safe(ws, "U6", header.nwc_pm_name or "")
    # 2) Means of Communication: U7
    write_safe(ws, "U7", header.nwc_pm_comm or "")
    # 2) Phone: Y7
    write_safe(ws, "Y7", header.nwc_pm_phone or "")

    # ------------------------------------------------------------------
    # INDICATORS (rows of monthly numbers)
    # ------------------------------------------------------------------
    indicators_by_code = {i.code: i for i in indicators}

    for code, ind in indicators_by_code.items():
        # pick the right row based on code prefix
        if code.startswith("A"):
            row = _lagging_code_to_row(code)
        elif code.startswith("B"):
            row = _leading_code_to_row(code)
        else:
            row = None

        if not row:
            continue

        # write each month/value
        for month_key, col_letter in MONTH_TO_COL.items():
            value = getattr(ind, month_key, None)
            cell = f"{col_letter}{row}"
            write_safe(ws, cell, value if value not in (None, "") else None)

    # ------------------------------------------------------------------
    # SAVE
    # ------------------------------------------------------------------
    ts = datetime.utcnow().strftime("%Y%m%d%H%M%S")
    out_path = os.path.join(out_dir, f"monthly_hse_report_{header.id}_{ts}.xlsx")
    wb.save(out_path)
    return out_path
