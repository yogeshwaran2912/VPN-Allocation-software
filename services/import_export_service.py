"""Excel import (Candidate Details worksheet) and Excel report export.

Imported rows go to the historical_records table for review only; they are
never turned into allocations automatically.
"""
import hashlib
import json
import re
from dataclasses import dataclass
from datetime import date, datetime, time
from pathlib import Path

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from services import date_utils
from services.report_service import DATE_COLUMNS, REPORT_COLUMNS, allocation_row

# Normalised header text -> field. Matching is exact after normalisation.
HEADER_ALIASES = {
    "foundation_name": ["foundation name", "foundation", "candidate name", "student name", "name"],
    "course": ["course", "course name"],
    "timing": ["timing", "timings", "time", "shift", "batch timing"],
    "starting_date": ["starting date", "start date", "starting"],
    "ending_date": ["exam/ending date", "exam/end date", "exam date", "ending date",
                    "end date", "exam"],
    "phone": ["phone number", "phone", "phone no", "mobile number", "mobile",
              "mobile no", "contact number", "contact"],
    "gmail": ["gmail id", "gmail", "email", "email id", "mail id", "e-mail"],
}
FIELD_LABELS = {
    "foundation_name": "Foundation Name",
    "course": "Course",
    "timing": "Timing",
    "starting_date": "Starting Date",
    "ending_date": "Exam / Ending Date",
    "phone": "Phone number",
    "gmail": "Gmail ID",
}
# Gmail ID is new and absent from the old sheet, so it is not counted as missing.
REQUIRED_HISTORICAL_FIELDS = ["foundation_name", "course", "timing",
                              "starting_date", "ending_date", "phone"]
DATE_FORMATS = ["%d-%m-%Y", "%d/%m/%Y", "%d.%m.%Y", "%Y-%m-%d", "%d-%b-%Y",
                "%d %b %Y", "%d %B %Y", "%d-%m-%y", "%d/%m/%y"]


def normalise_header(value):
    text = str(value or "").lower().replace("\n", " ")
    text = re.sub(r"\s*/\s*", "/", text)
    text = re.sub(r"\s+", " ", text).strip().rstrip(".:").strip()
    return text


@dataclass
class ImportResult:
    sheet_name: str
    header_row: int
    columns_found: dict
    total_rows: int
    inserted: int
    duplicates: int
    incomplete: int


def find_candidate_sheet(workbook):
    for ws in workbook.worksheets:
        if normalise_header(ws.title) == "candidate details":
            return ws
    for ws in workbook.worksheets:
        title = normalise_header(ws.title)
        if "candidate" in title and "detail" in title:
            return ws
    raise ValueError(
        "No 'Candidate Details' worksheet was found. Sheets in this workbook: "
        + ", ".join(ws.title for ws in workbook.worksheets)
    )


def _find_header(ws, max_scan=30):
    alias_lookup = {alias: field for field, aliases in HEADER_ALIASES.items() for alias in aliases}
    for row_idx, row in enumerate(ws.iter_rows(min_row=1, max_row=max_scan, values_only=True), 1):
        mapping = {}
        for col_idx, value in enumerate(row):
            field = alias_lookup.get(normalise_header(value))
            if field and field not in mapping:
                mapping[field] = col_idx
        if len(mapping) >= 3:
            return row_idx, mapping
    raise ValueError(
        "Could not find the header row (expected columns such as Foundation Name, "
        "Course, Timing, Starting Date, Exam / Ending Date, Phone number)."
    )


def _clean_text(value):
    if value is None:
        return ""
    if isinstance(value, datetime):
        return value.strftime("%Y-%m-%d %H:%M") if value.time() != time(0) else value.strftime("%Y-%m-%d")
    if isinstance(value, date):
        return value.strftime("%Y-%m-%d")
    if isinstance(value, time):
        return value.strftime("%I:%M %p")
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value).strip()


def _parse_date(value):
    """Return an ISO date string, or None if the value is not a clear date."""
    if isinstance(value, datetime):
        return value.date().isoformat()
    if isinstance(value, date):
        return value.isoformat()
    text = _clean_text(value)
    for fmt in DATE_FORMATS:
        try:
            return datetime.strptime(text, fmt).date().isoformat()
        except ValueError:
            continue
    return None


def read_candidate_details(path):
    """Return (sheet_name, header_row, mapping, records) without touching the DB."""
    wb = load_workbook(path, data_only=True, read_only=True)
    try:
        ws = find_candidate_sheet(wb)
        header_row, mapping = _find_header(ws)
        records = []
        for row_idx, row in enumerate(
            ws.iter_rows(min_row=header_row + 1, values_only=True), start=header_row + 1
        ):
            raw = {field: (row[col] if col < len(row) else None) for field, col in mapping.items()}
            if all(_clean_text(v) == "" for v in raw.values()):
                continue
            record = {field: _clean_text(raw.get(field)) for field in HEADER_ALIASES}
            record["source_row"] = row_idx
            record["starting_date_iso"] = _parse_date(raw.get("starting_date"))
            record["ending_date_iso"] = _parse_date(raw.get("ending_date"))
            missing = [FIELD_LABELS[f] for f in REQUIRED_HISTORICAL_FIELDS if not record[f]]
            record["missing_fields"] = ", ".join(missing)
            records.append(record)
        return ws.title, header_row, mapping, records
    finally:
        wb.close()


def import_candidate_details(db, path):
    path = Path(path)
    sheet_name, header_row, mapping, records = read_candidate_details(path)
    inserted = duplicates = incomplete = 0
    now = date_utils.now_timestamp()
    with db.transaction() as conn:
        for rec in records:
            content = {f: rec[f] for f in HEADER_ALIASES}
            digest = hashlib.sha1(
                json.dumps([sheet_name, content], sort_keys=True).encode("utf-8")
            ).hexdigest()
            cur = conn.execute(
                """
                INSERT OR IGNORE INTO historical_records (
                    record_hash, source_file, source_sheet, source_row, foundation_name,
                    course, timing, starting_date_raw, starting_date, ending_date_raw,
                    ending_date, phone, gmail, missing_fields, imported_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    digest, path.name, sheet_name, rec["source_row"], rec["foundation_name"],
                    rec["course"], rec["timing"], rec["starting_date"], rec["starting_date_iso"],
                    rec["ending_date"], rec["ending_date_iso"], rec["phone"], rec["gmail"],
                    rec["missing_fields"], now,
                ),
            )
            if cur.rowcount:
                inserted += 1
                if rec["missing_fields"]:
                    incomplete += 1
            else:
                duplicates += 1
    columns_found = {FIELD_LABELS[f]: get_column_letter(c + 1) for f, c in mapping.items()}
    return ImportResult(sheet_name, header_row, columns_found, len(records),
                        inserted, duplicates, incomplete)


def list_historical_records(db, incomplete_only=False, text=None):
    sql = "SELECT * FROM historical_records WHERE 1 = 1"
    params = []
    if incomplete_only:
        sql += " AND missing_fields != ''"
    if text and text.strip():
        like = f"%{text.strip()}%"
        sql += " AND (foundation_name LIKE ? OR phone LIKE ? OR course LIKE ?)"
        params += [like, like, like]
    sql += " ORDER BY source_file, source_sheet, source_row"
    with db.read() as conn:
        return [dict(r) for r in conn.execute(sql, params).fetchall()]


# ----------------------------------------------------------------------- export
HEADER_FILL = PatternFill("solid", fgColor="1E63D6")
HEADER_FONT = Font(bold=True, color="FFFFFF")


def export_allocations_to_excel(allocations, path, report_name="Allocation Report",
                                filters_description="", now=None):
    now = now or datetime.now()
    wb = Workbook()
    ws = wb.active
    ws.title = "Report"
    ws.append(REPORT_COLUMNS)
    for cell in ws[1]:
        cell.fill = HEADER_FILL
        cell.font = HEADER_FONT
        cell.alignment = Alignment(vertical="center")

    date_cols = {i + 1 for i, name in enumerate(REPORT_COLUMNS) if name in DATE_COLUMNS}
    phone_col = REPORT_COLUMNS.index("Phone Number") + 1
    for allocation in allocations:
        ws.append(allocation_row(allocation, now))
        r = ws.max_row
        for c in date_cols:
            ws.cell(r, c).number_format = "DD-MMM-YYYY"
        ws.cell(r, phone_col).number_format = "@"

    for i, name in enumerate(REPORT_COLUMNS, start=1):
        width = max([len(name)] + [len(str(ws.cell(r, i).value or "")) for r in range(2, ws.max_row + 1)])
        ws.column_dimensions[get_column_letter(i)].width = min(max(width + 2, 12), 45)
    ws.freeze_panes = "A2"
    ws.auto_filter.ref = ws.dimensions

    info = wb.create_sheet("Report Info")
    info.append(["Report", report_name])
    info.append(["Generated", now.strftime("%d-%b-%Y %I:%M %p")])
    info.append(["Filters", filters_description or "None"])
    info.append(["Total rows", len(allocations)])
    info.column_dimensions["A"].width = 14
    info.column_dimensions["B"].width = 70
    for row in info.iter_rows(min_col=1, max_col=1):
        row[0].font = Font(bold=True)

    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temp_path = path.parent / f"{path.name}.tmp"
    try:
        wb.save(temp_path)
        temp_path.replace(path)
    except Exception:
        if temp_path.exists():
            try:
                temp_path.unlink()
            except OSError:
                pass
        raise
    return path

