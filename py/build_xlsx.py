#!/usr/bin/env python3
"""The formatted workbook — the one the printable PDF is exported from.

Separate from the source export on purpose. ``data/raw/`` holds what came out
of Google Sheets, warts and all, and stays untouched so a later run can tell
what the editorial team actually wrote. This step produces a clean, laid-out
copy: normalised values, frozen header, filter, sensible column widths and a
print setup that gives a readable PDF straight from Excel's export.

Saving goes through ``n4o_repro.save_workbook`` rather than ``wb.save`` — an
.xlsx is a ZIP archive carrying the clock in two places, so an unchanged
workbook otherwise shows up as modified on every rebuild, and a file that is
always modified is one whose diff nobody reads.

Standalone::

    python py/build_xlsx.py
"""

from __future__ import annotations

import csv
import sys
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.page import PageMargins

sys.path.insert(0, str(Path(__file__).resolve().parent))
import build_data  # noqa: E402
import n4o_paths as paths  # noqa: E402
import n4o_repro  # noqa: E402

# --- house style -----------------------------------------------------------
ACCENT = "1F4E66"          # header background
ACCENT_LIGHT = "E8EEF3"    # facet-column background
RULE = "D7DCE2"
HEADER_FONT = Font(bold=True, color="FFFFFF", size=10)
BODY_FONT = Font(size=10)
THIN = Side(style="thin", color=RULE)
BORDER = Border(left=THIN, right=THIN, top=THIN, bottom=THIN)

# Column widths in Excel units, by role. Descriptions carry most of the text,
# so they get the room; facet columns only ever hold a single "x".
WIDTH = {"id": 10, "label": 34, "description": 58, "url": 40, "facet": 5}


def read_entries() -> list[dict]:
    target = paths.DIST / "matrix-v2.csv"
    if not target.exists():
        raise SystemExit(f"{target} is missing — run "
                         f"`python py/build_data.py` first "
                         f"(working directory: {Path.cwd()})")
    with target.open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def style_header(sheet, columns: int) -> None:
    for index in range(1, columns + 1):
        cell = sheet.cell(row=1, column=index)
        cell.font = HEADER_FONT
        cell.fill = PatternFill("solid", fgColor=ACCENT)
        cell.alignment = Alignment(vertical="bottom", wrap_text=True)
        cell.border = BORDER
    sheet.row_dimensions[1].height = 58
    sheet.freeze_panes = "B2"          # header and the ID column stay visible


def setup_print(sheet, columns: int, title: str) -> None:
    """A3 landscape, fitted to one page wide, header repeated on every page."""
    sheet.page_setup.orientation = "landscape"
    sheet.page_setup.paperSize = sheet.PAPERSIZE_A3
    sheet.page_setup.fitToWidth = 1
    sheet.page_setup.fitToHeight = 0
    sheet.sheet_properties.pageSetUpPr.fitToPage = True
    sheet.print_title_rows = "1:1"
    sheet.print_area = f"A1:{get_column_letter(columns)}{sheet.max_row}"
    sheet.page_margins = PageMargins(left=0.4, right=0.4, top=0.6, bottom=0.6)
    sheet.oddHeaderprint = None
    sheet.oddFooter.left.text = title
    sheet.oddFooter.right.text = "Seite &P von &N"


def build_matrix_sheet(workbook: Workbook, entries: list[dict],
                       config: dict) -> None:
    sheet = workbook.active
    sheet.title = "Matrix"

    fields = config["fields"]
    types = build_data.active_terms(config, "types")
    contexts = build_data.active_terms(config, "contexts")

    header = ["ID", "Bezeichnung", "Beschreibung", "Description", "URL"]
    header += [entry["label"]["de"] for entry in types]
    header += [entry["label"]["de"] for entry in contexts]
    sheet.append(header)

    facet_start = len(fields) + 1
    for row in entries:
        line = [row["id"], row["label"], row["description_de"],
                row["description_en"], row["url"]]
        line += [row.get(entry["slug"], "") for entry in types]
        line += [row.get(entry["slug"], "") for entry in contexts]
        sheet.append(line)

    style_header(sheet, len(header))

    for index, field in enumerate(fields, start=1):
        role = field["role"]
        key = {"identifier": "id", "label": "label", "description": "description",
               "landing_page": "url"}.get(role, "label")
        sheet.column_dimensions[get_column_letter(index)].width = WIDTH[key]
    for index in range(facet_start, len(header) + 1):
        sheet.column_dimensions[get_column_letter(index)].width = WIDTH["facet"]

    for row_index in range(2, sheet.max_row + 1):
        for column_index in range(1, len(header) + 1):
            cell = sheet.cell(row=row_index, column=column_index)
            cell.font = BODY_FONT
            cell.border = BORDER
            if column_index >= facet_start:
                cell.alignment = Alignment(horizontal="center",
                                           vertical="center")
                cell.fill = PatternFill("solid", fgColor=ACCENT_LIGHT)
            else:
                cell.alignment = Alignment(vertical="top", wrap_text=True)

    sheet.auto_filter.ref = f"A1:{get_column_letter(len(header))}{sheet.max_row}"
    setup_print(sheet, len(header),
                "Matrix Tools und Services für Sammlungs- und Provenienzforschung")


def build_definitions_sheet(workbook: Workbook, config: dict,
                            definitions: dict) -> None:
    sheet = workbook.create_sheet("Definitionen")
    sheet.append(["Gruppe", "Begriff", "Term", "Definition (de)",
                  "Definition (en)"])

    for group, entries in (("Typen", build_data.active_terms(config, "types")),
                           ("Kontexte",
                            build_data.active_terms(config, "contexts"))):
        for entry in entries:
            definition = definitions.get(entry["slug"], {})
            sheet.append([group, entry["label"]["de"], entry["label"]["en"],
                          definition.get("de", ""), definition.get("en", "")])

    style_header(sheet, 5)
    for column, width in zip("ABCDE", (12, 34, 34, 70, 70)):
        sheet.column_dimensions[column].width = width
    for row_index in range(2, sheet.max_row + 1):
        for column_index in range(1, 6):
            cell = sheet.cell(row=row_index, column=column_index)
            cell.font = BODY_FONT
            cell.border = BORDER
            cell.alignment = Alignment(vertical="top", wrap_text=True)
    setup_print(sheet, 5, "Definitionen")


def build_metadata_sheet(workbook: Workbook, meta: dict,
                         entries: list[dict]) -> None:
    sheet = workbook.create_sheet("Metadaten")
    sheet.append(["Feld", "Wert"])

    creators = ", ".join(f"{person['given']} {person['family']}"
                         for person in meta["creators"])
    rows = [
        ("Titel (de)", meta["title"]["de"]),
        ("Titel (en)", meta["title"]["en"]),
        ("Version", meta["version"]),
        ("Stand", meta["modified"]),
        ("Einträge", str(len(entries))),
        ("Lizenz", f"{meta['rights']} ({meta['license']})"),
        ("Herausgeber", meta["publisher"]["name"]),
        ("Kontakt", f"{meta['contact']['name']}, {meta['contact']['email']}"),
        ("Verfasser*innen", creators),
        ("DOI (alle Versionen)", meta.get("doi_concept") or ""),
        ("DOI (Version 1)", meta.get("doi_v1") or ""),
        ("DOI (Version 2)", meta.get("doi_v2") or "— noch nicht vergeben —"),
        ("Repository", meta["landing_page"]),
        ("Beschreibung (de)", " ".join(meta["description"]["de"].split())),
        ("Beschreibung (en)", " ".join(meta["description"]["en"].split())),
        ("Hinweis", " ".join(meta["provenance_note"]["de"].split())),
    ]
    for label, value in rows:
        sheet.append([label, value])

    style_header(sheet, 2)
    sheet.column_dimensions["A"].width = 24
    sheet.column_dimensions["B"].width = 110
    for row_index in range(2, sheet.max_row + 1):
        for column_index in (1, 2):
            cell = sheet.cell(row=row_index, column=column_index)
            cell.font = BODY_FONT
            cell.border = BORDER
            cell.alignment = Alignment(vertical="top", wrap_text=True)
        sheet.cell(row=row_index, column=1).font = Font(size=10, bold=True)
    setup_print(sheet, 2, "Metadaten")


def main() -> int:
    paths.ensure_dirs()
    config = build_data.load_config()
    entries = read_entries()

    log = build_data.Log(paths.REPORTS / "xlsx.log",
                         "build_xlsx — the formatted workbook")
    definitions = build_data.read_definitions(config, log)

    import build_rdf                       # for the catalogue metadata only
    meta = build_rdf.load_catalogue_metadata()

    log.section("Workbook")
    workbook = Workbook()
    build_matrix_sheet(workbook, entries, config)
    build_definitions_sheet(workbook, config, definitions)
    build_metadata_sheet(workbook, meta, entries)

    target = paths.XLSX_OUT / "Matrix_Tools_Services_Provenienzforschung_v2.xlsx"
    n4o_repro.save_workbook(workbook, target)
    log.info(f"wrote {target.relative_to(paths.ROOT)} "
             f"({len(entries)} entries, {len(workbook.sheetnames)} sheets)")
    log.info("PDF: in Excel öffnen und über „Exportieren -> PDF“ speichern; "
             "Seiteneinrichtung (A3 quer, Wiederholungszeile) ist gesetzt")
    log.write()
    return 0


if __name__ == "__main__":
    sys.exit(main())
