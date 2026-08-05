#!/usr/bin/env python3
"""Excel workbook -> validated CSV + JSON, with a full audit trail.

This is the step everything else reads. It deliberately does four things that a
plain conversion script would not:

* **It never edits the workbook.** The Google spreadsheet stays the editorial
  source of record. Normalisations (an upper-case "X", a stray space in a URL)
  are applied on read and every one of them is listed in the reports, so the
  editorial team can decide whether to fix the sheet or leave it to the
  pipeline. Nothing is silently swallowed.
* **It owns the identifiers.** A new row is added with an *empty* ID cell; the
  build draws the next free code from the project pool and records it in
  ``data/id_registry.csv``. Until the code is pasted back into the sheet the
  row is recognised by a content key, so a rebuild reissues the same code
  instead of minting a new one. Retired codes stay in the registry and are
  never handed out again.
* **It watches the shape of the workbook.** A new column, a renamed header or a
  vanished sheet is an error, not a surprise three steps later. The previous
  shape is remembered in ``data/source_fingerprint.json``, so a rebuild after a
  fresh export reports what changed in the export itself.
* **It writes back a to-do list.** ``reports/spreadsheet_todo.md`` collects
  everything that should be corrected in the Google sheet — issued IDs,
  inconsistent headers, missing definitions — in one place.

Standalone::

    python py/build_data.py
    python py/build_data.py --strict     # warnings become failures too
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import sys
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path

import openpyxl
import re
import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))
import n4o_identifiers as identifiers  # noqa: E402
import n4o_paths as paths  # noqa: E402

# The frozen v1 data, used for the version diff. Read-only, never rebuilt.
V1_CSV = paths.V1 / "dist" / "Matrix_v1.csv"

# Set once per run, so the paste instructions can name the sheet.
config_sheet_name = "Matrix"


# ---------------------------------------------------------------------------
# Logging: everything printed also lands in reports/build.log
# ---------------------------------------------------------------------------
class Log:
    """A tee to stdout and a log file, with counters for the summary.

    Written by hand rather than with ``logging`` because the log is a build
    report meant to be read by a person: it wants section headings and running
    counts, not levelled records.
    """

    def __init__(self, path: Path, name: str) -> None:
        self.path = path
        self.lines: list[str] = []
        self.counts: Counter[str] = Counter()
        self.todo: list[tuple[str, str]] = []      # (section, markdown line)
        started = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
        self.lines.append(f"# {name}\n\nStarted {started}\n")

    def section(self, title: str) -> None:
        self._emit("")
        self._emit(f"== {title} " + "=" * max(0, 60 - len(title)))

    def info(self, message: str) -> None:
        self._emit(f"   {message}")

    def issue(self, level: str, code: str, message: str) -> None:
        """Record a validation finding. `level` is ERROR, WARN or FIX."""
        self.counts[level] += 1
        self.counts[f"{level}:{code}"] += 1
        self._emit(f"   {level:<5} [{code}] {message}")

    def task(self, section: str, line: str) -> None:
        """Record something the editorial team should fix in the spreadsheet."""
        self.todo.append((section, line))

    def _emit(self, line: str) -> None:
        print(line)
        self.lines.append(line)

    def write(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        finished = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
        body = "\n".join(self.lines)
        paths.write_text(self.path, f"{body}\n\nFinished {finished}\n")


# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------
def load_config() -> dict:
    with paths.COLUMNS.open(encoding="utf-8") as handle:
        return yaml.safe_load(handle)


def term_uri(entry: dict, namespaces: dict) -> str:
    """Where a type or context term lives.

    A term with a Wikidata item is that item. A term without one gets a
    provisional URI in this repository's own namespace, so a consumer can tell
    the two apart without consulting the configuration.
    """
    if entry.get("wikidata"):
        return namespaces["wd"] + entry["wikidata"]
    return namespaces["term"] + identifiers.placeholder(entry["slug"])


def is_provisional(entry: dict) -> bool:
    return not entry.get("wikidata")


def active_terms(config: dict, kind: str) -> list[dict]:
    return [entry for entry in config[kind] if not entry.get("retired_in")]


# ---------------------------------------------------------------------------
# Reading the workbook
# ---------------------------------------------------------------------------
def clean(value, config: dict) -> str:
    """Normalise one cell to a plain string."""
    if value is None:
        return ""
    text = str(value)
    if config["cleaning"].get("collapse_newlines"):
        text = " ".join(text.split("\n"))
    if config["cleaning"].get("strip_whitespace"):
        text = " ".join(text.split())
    return text


def header_key(text: str) -> str:
    """A comparison key for a column header.

    The spreadsheet writes the same term differently on different sheets, and a
    correction in one of them must not break the build: "Secret / Sacred
    Objects" and "Secret/Sacred Objects" are the same column. Spacing around
    separators is therefore ignored when matching, while the configured spelling
    remains the one that is published.
    """
    text = " ".join(str(text).split())
    for separator in ("/", "-", "\u2013"):
        text = separator.join(part.strip() for part in text.split(separator))
    return text.casefold()


def match_key(label: str, url: str) -> str:
    """A content key for a row whose ID cell is still empty.

    Short-lived by design: it identifies the row only until the issued code has
    been pasted back into the spreadsheet, after which the ID itself is the key.
    """
    return hashlib.sha256(f"{label}|{url}".encode("utf-8")).hexdigest()[:16]


def read_workbook(config: dict, log: Log) -> tuple[list[dict], dict]:
    """Read the matrix sheet into rows keyed by slug, reporting as it goes."""
    log.section("Source workbook")
    workbook = openpyxl.load_workbook(paths.SOURCE_XLSX, data_only=True)
    log.info(f"file    {paths.SOURCE_XLSX.relative_to(paths.ROOT)}")
    log.info(f"sheets  {', '.join(workbook.sheetnames)}")

    for ignored in config["source"].get("ignore_sheets", []):
        if ignored in workbook.sheetnames:
            log.issue("FIX", "ignored-sheet",
                      f"sheet {ignored!r} present in the export and skipped")
            log.task("Aufräumen",
                     f"Blatt **{ignored}** löschen — es ist eine Altkopie und "
                     f"wird von der Pipeline ignoriert.")

    sheet_name = config["source"]["sheets"]["matrix"]
    if sheet_name not in workbook.sheetnames:
        raise SystemExit(f"matrix sheet {sheet_name!r} not found in the workbook")
    sheet = workbook[sheet_name]

    rows = list(sheet.iter_rows(values_only=True))
    headers = [clean(cell, config) for cell in rows[0]]
    headers = [header for header in headers if header]
    log.info(f"matrix  {sheet_name!r}: {len(rows) - 1} rows, {len(headers)} columns")

    # --- map headers to slugs -------------------------------------------
    expected: dict[str, str] = {}               # header key -> configured header
    for field in config["fields"]:
        expected[header_key(field["xlsx"])] = field["xlsx"]
    for kind in ("types", "contexts"):
        for entry in active_terms(config, kind):
            # Either spelling in the workbook maps to the same column.
            for spelling in (entry["xlsx"], entry.get("xlsx_definitions")):
                if spelling:
                    expected[header_key(spelling)] = entry["xlsx"]

    log.section("Column model")
    seen = {header_key(header): header for header in headers}
    unknown = [header for key, header in seen.items() if key not in expected]
    missing = [name for key, name in expected.items()
               if key not in seen and name not in
               {expected[k] for k in seen if k in expected}]
    for header in unknown:
        log.issue("ERROR", "unknown-column",
                  f"column {header!r} is in the workbook but not in columns.yaml")
    for header in missing:
        log.issue("ERROR", "missing-column",
                  f"column {header!r} is in columns.yaml but not in the workbook")
    if not unknown and not missing:
        log.info(f"all {len(headers)} columns matched columns.yaml")

    # Position by configured header, so the rest of the step never has to know
    # which of the accepted spellings the workbook happened to use.
    index_of = {}
    for position, header in enumerate(headers):
        name = expected.get(header_key(header))
        if name:
            index_of[name] = position

    # --- read the data rows ---------------------------------------------
    log.section("Rows")
    accepted_marks = set(config["cleaning"]["mark_values"])
    records: list[dict] = []
    fixes: Counter[str] = Counter()
    marks_uppercased = 0

    for row_number, row in enumerate(rows[1:], start=2):
        record: dict = {"_row": row_number, "types": [], "contexts": []}
        for field in config["fields"]:
            position = index_of.get(field["xlsx"])
            original = row[position] if position is not None else None
            value = clean(original, config)
            if original is not None and value != str(original):
                fixes[field["slug"]] += 1
            record[field["slug"]] = value

        # An entirely empty row is padding from the spreadsheet, not an entry.
        if not any(record[field["slug"]] for field in config["fields"]):
            continue

        for field in config["fields"]:
            if field.get("required") and not record[field["slug"]]:
                log.issue("ERROR", "missing-field",
                          f"row {row_number}: {field['slug']} is empty "
                          f"({record['label'][:40] or 'no label'})")

        # What the workbook itself carries, kept so the report can list every
        # identifier that still has to be pasted back into the sheet — not only
        # the ones minted in this run.
        record["_sheet_id"] = record["id"]
        record["_raw_id"] = record["id"]
        record["_key"] = match_key(record["label"], record["url"])

        for kind in ("types", "contexts"):
            for entry in active_terms(config, kind):
                position = index_of.get(entry["xlsx"])
                if position is None:
                    continue
                mark = clean(row[position], config)
                if not mark:
                    continue
                if mark not in accepted_marks:
                    log.issue("ERROR", "unknown-mark",
                              f"row {row_number}: {entry['slug']} contains "
                              f"{mark!r}, expected one of {sorted(accepted_marks)}")
                    continue
                if mark != "x":
                    marks_uppercased += 1
                record[kind].append(entry["slug"])

        records.append(record)

    log.info(f"{len(records)} data rows read")
    for slug, count in sorted(fixes.items()):
        log.issue("FIX", "normalised",
                  f"{count} cell(s) in {slug} had leading/trailing whitespace "
                  f"or embedded line breaks removed on read")
    if marks_uppercased:
        log.issue("FIX", "mark-case",
                  f"{marks_uppercased} facet cell(s) marked with an upper-case "
                  f"'X' read as 'x'")
    if fixes.get("url"):
        log.task("Datenpflege",
                 f"{fixes['url']} URL-Zellen haben führende oder folgende "
                 f"Leerzeichen. Die Pipeline entfernt sie, sauberer wäre es im "
                 f"Sheet (Details in `reports/build.log`).")
    if marks_uppercased:
        log.task("Datenpflege",
                 f"{marks_uppercased} Markierungen sind ein großes **X** statt "
                 f"**x**. Wird toleriert, aber uneinheitlich.")

    return records, {"headers": headers, "sheet": sheet_name, "rows": len(records)}


# ---------------------------------------------------------------------------
# The definitions sheet
# ---------------------------------------------------------------------------
def read_definitions(config: dict, log: Log,
                     matrix_headers: list[str] | None = None) -> dict[str, dict]:
    """Read the per-term definitions, matched to the slugs of columns.yaml.

    Returns ``slug -> {de, en}``. Terms with no row on the definitions sheet are
    reported as a task rather than an error, because the sheet is editorial
    content: the build should say what is missing, not refuse to run.
    """
    log.section("Definitions")
    workbook = openpyxl.load_workbook(paths.SOURCE_XLSX, data_only=True)
    sheet = workbook[config["source"]["sheets"]["definitions"]]

    rows = list(sheet.iter_rows(values_only=True))
    header = [clean(cell, config) for cell in rows[0]]
    column = {name: index for index, name in enumerate(header) if name}

    by_header: dict[str, dict] = {}
    for row in rows[1:]:
        name = clean(row[column["Spaltenüberschrift"]], config) if row else ""
        if not name:
            continue
        by_header[name] = {
            "de": clean(row[column.get("Definition_de", 1)], config),
            "en": clean(row[column.get("Definition_en", 3)], config),
        }

    definitions: dict[str, dict] = {}
    for kind in ("types", "contexts"):
        for entry in active_terms(config, kind):
            # The two sheets spell some terms differently; try both.
            for candidate in (entry["xlsx"], entry.get("xlsx_definitions")):
                if candidate and candidate in by_header:
                    definitions[entry["slug"]] = by_header[candidate]
                    break
            else:
                log.issue("WARN", "missing-definition",
                          f"no definition for {entry['slug']} "
                          f"({entry['label']['de']})")
                log.task(
                    "Definitionen ergänzen",
                    f"Blatt **{config['source']['sheets']['definitions']}**: "
                    f"Zeile für **{entry['label']['de']}** fehlt vollständig. "
                    f"Benötigt werden `Spaltenüberschrift` = "
                    f"`{entry['xlsx']}`, `Colum Titel` = "
                    f"`{entry['label']['en']}`, `Definition_de`, "
                    f"`Definition_en`, `Feldtyp` = `Boolean`.")

    log.info(f"{len(definitions)} of "
             f"{len(active_terms(config, 'types')) + len(active_terms(config, 'contexts'))} "
             f"terms have a definition")

    # Headers that disagree between the two sheets: harmless for the build,
    # because the slug is the key and the matching ignores spacing, but worth
    # straightening out once. Compared against what the sheets actually contain
    # rather than against the configuration — otherwise the report keeps naming
    # a spelling the editorial team has already corrected.
    if matrix_headers is not None:
        in_matrix = {header_key(header): header for header in matrix_headers}
        for kind in ("types", "contexts"):
            for entry in active_terms(config, kind):
                here = in_matrix.get(header_key(entry["xlsx"]))
                # The definitions sheet may also use a genuinely different
                # wording (singular vs plural), which spacing-insensitive
                # matching cannot bridge, so the configured alternative counts
                # as a candidate too.
                candidates = {header_key(entry["xlsx"])}
                if entry.get("xlsx_definitions"):
                    candidates.add(header_key(entry["xlsx_definitions"]))
                there = next((name for name in by_header
                              if header_key(name) in candidates), None)
                if here and there and here != there:
                    log.issue("WARN", "header-drift",
                              f"{entry['slug']}: matrix says {here!r}, "
                              f"definitions say {there!r}")
                    log.task("Schreibweisen vereinheitlichen",
                             f"`{there}` (Definitionen) und `{here}` (Matrix) "
                             f"meinen denselben Begriff. Verbindlich ist "
                             f"**{entry['label']['de']}**.")
    return definitions


def check_vocabulary_alignment(config: dict, log: Log) -> None:
    """Compare the term mappings in the sheet with the ones in columns.yaml.

    Both now carry the same statements — a Wikidata item and a DCAT class per
    term. That is duplication, and duplication drifts. The modelling decision
    stays in the configuration, because it is not editorial content and has to
    survive a spreadsheet being re-sorted; the sheet is the place where the
    working group records and discusses it. Checking one against the other means
    an edit in either is noticed on the next build instead of being silently
    ignored, which is what would happen otherwise: the pipeline never reads
    those two columns.
    """
    log.section("Vocabulary alignment")
    workbook = openpyxl.load_workbook(paths.SOURCE_XLSX, data_only=True)
    sheet = workbook[config["source"]["sheets"]["definitions"]]

    rows = list(sheet.iter_rows(values_only=True))
    header = [clean(cell, config) for cell in rows[0]]
    column = {name: index for index, name in enumerate(header) if name}
    for required in ("Spaltenüberschrift", "ID (Wikidata)", "DCAT-ID"):
        if required not in column:
            log.info(f"column {required!r} not in the definitions sheet — "
                     f"skipping the comparison")
            return

    def cell(row, name):
        value = clean(row[column[name]], config)
        return "" if value in ("-", "TODO") else value

    in_sheet = {clean(row[column["Spaltenüberschrift"]], config): row
                for row in rows[1:] if row and row[column["Spaltenüberschrift"]]}
    by_key = {header_key(name): name for name in in_sheet}

    checked = mismatches = 0

    def compare(what: str, sheet_value: str, config_value: str, term: str) -> None:
        nonlocal checked, mismatches
        if not sheet_value:
            return                       # still TODO in the sheet: not a conflict
        checked += 1
        if sheet_value == config_value:
            return
        mismatches += 1
        log.issue("WARN", "mapping-drift",
                  f"{term}: sheet says {what} = {sheet_value!r}, "
                  f"columns.yaml says {config_value!r}")
        log.task("Abweichungen Sheet ↔ Konfiguration",
                 f"**{term}**: im Blatt "
                 f"{config['source']['sheets']['definitions']} steht "
                 f"{what} = `{sheet_value}`, in `config/columns.yaml` "
                 f"`{config_value}`. Eine der beiden Angaben muss angepasst "
                 f"werden — publiziert wird die aus der Konfiguration.")

    # --- the text fields: which DCAT property carries them ---------------
    for field in config["fields"]:
        row = in_sheet.get(by_key.get(header_key(field["xlsx"]), ""))
        if row is not None:
            compare("DCAT-ID", cell(row, "DCAT-ID"), field["dcat"], field["xlsx"])

    # --- the two facets: which property connects them --------------------
    for kind, sheet_row in (("types", "type"), ("contexts", "category")):
        row = in_sheet.get(sheet_row)
        if row is not None:
            compare("DCAT-ID", cell(row, "DCAT-ID"),
                    config["facets"][kind]["term_property"], sheet_row)

    # --- the terms themselves --------------------------------------------
    for kind in ("types", "contexts"):
        for entry in active_terms(config, kind):
            name = by_key.get(header_key(entry["xlsx"]))
            if not name:
                continue                 # already reported as a missing definition
            row = in_sheet[name]
            item = cell(row, "ID (Wikidata)")
            # The sheet writes the prefixed form, the configuration the bare
            # Q-number; comparing them raw would report a difference every time.
            item = item[3:] if item.startswith("wd:") else item
            compare("Wikidata", item, entry.get("wikidata") or "", name)
            if kind == "types":
                compare("DCAT-ID", cell(row, "DCAT-ID"),
                        entry.get("dcat_class") or "", name)
            else:
                compare("DCAT-ID", cell(row, "DCAT-ID"),
                        config["facets"]["contexts"]["term_property"], name)

    # --- terms in the sheet that the configuration does not know ---------
    known = {header_key(entry["xlsx"])
             for kind in ("types", "contexts") for entry in config[kind]}
    known |= {header_key(field["xlsx"]) for field in config["fields"]}
    known |= {header_key(name) for name in ("type", "category")}
    for name in in_sheet:
        if header_key(name) not in known:
            log.issue("WARN", "unknown-term",
                      f"the definitions sheet describes {name!r}, which is not "
                      f"in columns.yaml and therefore not published")

    log.info(f"{checked} mapping(s) compared, {mismatches} mismatch(es)")


# ---------------------------------------------------------------------------
# Fingerprint: what changed in the export since last time
# ---------------------------------------------------------------------------
def check_source(shape: dict, log: Log, pending: int | None = None) -> None:
    """Compare the shape of this export with the one recorded previously.

    Also watches for an export that has gone *backwards*. Downloading a
    spreadsheet twice leaves two files in the download folder, and reaching for
    the older one is easy; the build then quietly rebuilds an earlier state and
    everything still looks green.

    The signal is the count of rows whose identifier is not yet in the sheet.
    That number falls as the identifiers are pasted back and rises only when an
    older export reintroduces rows that had already been filled in. Counting the
    settled rows instead — the first attempt at this — misfired the moment an
    entry was legitimately deleted, because then the total drops for a reason
    that has nothing to do with the export being stale.
    """
    log.section("Change check against the previous export")
    digest = hashlib.sha256(paths.SOURCE_XLSX.read_bytes()).hexdigest()
    current = {"sha256": digest, "sheet": shape["sheet"],
               "rows": shape["rows"], "headers": shape["headers"],
               "pending_ids": pending}

    if not paths.FINGERPRINT.exists():
        log.info("no previous fingerprint recorded — this is the first run")
    else:
        previous = json.loads(paths.FINGERPRINT.read_text(encoding="utf-8"))
        if previous.get("sha256") == digest:
            log.info("workbook is byte-identical to the previous run")
        else:
            log.info("workbook has changed since the previous run:")
            delta = current["rows"] - previous.get("rows", 0)
            log.info(f"rows {previous.get('rows')} -> {current['rows']} ({delta:+d})")
            added = [h for h in current["headers"]
                     if h not in previous.get("headers", [])]
            removed = [h for h in previous.get("headers", [])
                       if h not in current["headers"]]
            for header in added:
                log.issue("WARN", "column-added", f"new column {header!r}")
            for header in removed:
                log.issue("WARN", "column-removed", f"column {header!r} is gone")
            if not added and not removed:
                log.info("column set unchanged; only cell values differ")
            before = previous.get("pending_ids")
            if before is not None and pending is not None and pending > before:
                log.issue("WARN", "older-export",
                          f"{pending} rows are missing their final ID, but the "
                          f"previous run had only {before}. This export looks "
                          f"OLDER than the last one — check that "
                          f"{paths.SOURCE_XLSX.name} is the newest download "
                          f"and not a leftover copy.")

    paths.FINGERPRINT.parent.mkdir(parents=True, exist_ok=True)
    paths.write_text(paths.FINGERPRINT,
                     json.dumps(current, indent=2, ensure_ascii=False) + "\n")


# ---------------------------------------------------------------------------
# Identifiers
# ---------------------------------------------------------------------------
REGISTRY_COLUMNS = ["id", "pool_index", "hex_code", "match_key", "label", "url",
                    "first_version", "status", "legacy_id"]


def load_registry() -> dict[str, dict]:
    if not paths.ID_REGISTRY.exists():
        return {}
    with paths.ID_REGISTRY.open(encoding="utf-8", newline="") as handle:
        return {row["id"]: row for row in csv.DictReader(handle)}


def assign_identifiers(records: list[dict], config: dict,
                       log: Log) -> dict[str, dict]:
    """Give every row a pool ID and maintain the registry.

    Three cases, in this order:

    1. the row already carries a pool code — it keeps it, always;
    2. the row carries something else, or nothing, but the registry knows which
       code was issued for it before — that code is reused, so a rebuild never
       moves an identifier;
    3. genuinely new — the next free pool position is drawn.
    """
    log.section("Identifiers")
    registry = load_registry()
    policy = config["identifiers"]
    provisional = re.compile(policy.get("provisional_pattern", r"^$"))

    reserved = set(registry)
    reserved |= {r["_raw_id"] for r in records if identifiers.is_pool_id(r["_raw_id"])}

    # What a previous run issued, keyed both by the code it replaced and by the
    # content key used while the ID cell was still empty.
    by_legacy = {row["legacy_id"]: row["id"]
                 for row in registry.values() if row.get("legacy_id")}
    by_key = {row["match_key"]: row["id"]
              for row in registry.values() if row.get("match_key")}
    # Fallbacks for the window between issuing a code and pasting it into the
    # sheet: during it the row is recognised by its content, so correcting a
    # title or a URL would otherwise look like a brand-new entry and draw a
    # second code. Label and URL are each unique enough on their own to bridge
    # a correction to the other one.
    by_label = {row["label"]: row["id"] for row in registry.values()
                if row["label"] and row["status"] == "active"}
    by_url = {row["url"]: row["id"] for row in registry.values()
              if row["url"] and row["status"] == "active"}

    conforming = [r for r in records if identifiers.is_pool_id(r["_raw_id"])]
    log.info(f"{len(conforming)} of {len(records)} rows arrived with a pool ID")

    empty = [r for r in records if not r["_raw_id"]]
    # A provisional handle is a deliberate placeholder from the spreadsheet and
    # is treated as an identity, not as a mistake; anything else that is not a
    # pool code came from somewhere unknown and is reported as such.
    handles = [r for r in records
               if r["_raw_id"] and not identifiers.is_pool_id(r["_raw_id"])
               and provisional.match(r["_raw_id"])]
    foreign = [r for r in records
               if r["_raw_id"] and not identifiers.is_pool_id(r["_raw_id"])
               and not provisional.match(r["_raw_id"])]
    if handles:
        log.info(f"{len(handles)} row(s) carry a provisional handle from the "
                 f"spreadsheet")
        for code, count in Counter(r["_raw_id"] for r in handles).items():
            if count > 1:
                log.issue("ERROR", "duplicate-handle",
                          f"provisional handle {code} used on {count} rows — "
                          f"each new row needs its own")

    def adopt(record: dict, code: str, previous: str) -> None:
        if previous:
            record["legacy_id"] = previous
        record["_raw_id"] = code
        reserved.add(code)

    # --- case 2: known from a previous run -------------------------------
    resolved = 0
    for record in list(handles):
        code = by_legacy.get(record["_raw_id"])
        if code:
            adopt(record, code, record["_raw_id"])
            handles.remove(record)
            resolved += 1
    for record in list(foreign):
        code = (by_legacy.get(record["_raw_id"])
                or by_key.get(record["_key"])
                or by_label.get(record["label"])
                or by_url.get(record["url"]))
        if code:
            adopt(record, code, record["_raw_id"])
            foreign.remove(record)
            resolved += 1
    for record in list(empty):
        code = (by_key.get(record["_key"])
                or by_label.get(record["label"])
                or by_url.get(record["url"]))
        if code and code not in {r["_raw_id"] for r in records if r["_raw_id"]}:
            adopt(record, code, "")
            empty.remove(record)
            resolved += 1
    if resolved:
        log.info(f"{resolved} ID(s) resolved from the registry "
                 f"(issued in an earlier run)")

    # --- case 3: mint --------------------------------------------------
    issued: list[tuple[dict, str]] = []

    if foreign:
        log.issue("WARN", "foreign-id",
                  f"{len(foreign)} ID(s) are not in the pool and cannot be "
                  f"reproduced: {', '.join(r['_raw_id'] for r in foreign[:5])}"
                  + (" …" if len(foreign) > 5 else ""))
        if policy["reassign_nonconforming"]:
            for record, code in zip(foreign,
                                    identifiers.next_free(reserved, len(foreign))):
                previous = record["_raw_id"]
                adopt(record, code, previous)
                issued.append((record, previous))
                log.info(f"reassigned {previous} -> {code} "
                         f"(pool #{identifiers.position_of(code)}) — "
                         f"{record['label'][:48]}")
        else:
            log.issue("ERROR", "foreign-id-kept",
                      "reassign_nonconforming is false, so these IDs are used "
                      "as they are; the pool no longer describes the series")

    if handles:
        for record, code in zip(handles,
                                identifiers.next_free(reserved, len(handles))):
            previous = record["_raw_id"]
            adopt(record, code, previous)
            issued.append((record, previous))
            log.info(f"issued {code} (pool #{identifiers.position_of(code)}) "
                     f"for handle {previous} — {record['label'][:44]}")

    if empty:
        if not policy.get("mint_for_empty"):
            for record in empty:
                log.issue("ERROR", "missing-id",
                          f"row {record['_row']}: no ID and minting is disabled")
        else:
            for record, code in zip(empty,
                                    identifiers.next_free(reserved, len(empty))):
                adopt(record, code, "")
                issued.append((record, ""))
                log.info(f"issued {code} (pool #{identifiers.position_of(code)}) "
                         f"for row {record['_row']} — {record['label'][:48]}")

    for record in records:
        record["id"] = record["_raw_id"]

    for code, count in Counter(r["id"] for r in records).items():
        if count > 1:
            log.issue("ERROR", "duplicate-id", f"ID {code} used {count} times")
    for record in records:
        # Belt and braces: nothing downstream may ever mint a URI from a
        # placeholder, so this is an error rather than a warning even though the
        # branches above should make it unreachable.
        if not identifiers.is_pool_id(record["id"]):
            log.issue("ERROR", "unresolved-id",
                      f"row {record['_row']} still carries {record['id']!r}, "
                      f"which is not a project code")

    # Everything whose identifier is not yet in the spreadsheet, whether it was
    # minted just now or in an earlier run. Listing only the freshly minted ones
    # meant the list was empty on every rebuild, i.e. exactly when somebody sat
    # down to do the pasting.
    pending = [r for r in records if r["id"] != r["_sheet_id"]]
    if pending:
        log.task("IDs ins Sheet übertragen",
                 f"{len(pending)} Zeile(n) tragen im Sheet noch nicht ihre "
                 f"endgültige ID. Bitte in die Spalte **ID** des Blatts "
                 f"**{config['source']['sheets']['matrix']}** eintragen "
                 f"(auch in `data/id_registry.csv` nachschlagbar).")
        with_handle = [r for r in pending if r["_sheet_id"]]
        if with_handle:
            log.task("IDs ins Sheet übertragen",
                     "Die Zuordnung hängt am Platzhalter in der ID-Zelle und "
                     "bleibt erhalten, egal was sich an Bezeichnung oder URL "
                     "ändert. Das Eintragen ist also nicht dringend — nur "
                     "irgendwann fällig, damit im Sheet dieselbe ID steht wie "
                     "in RDF, Reports und Frontend.")
        else:
            log.task("IDs ins Sheet übertragen",
                     "Diese Zeilen haben eine leere ID-Zelle; der Build erkennt "
                     "sie an Bezeichnung oder URL wieder. Ändern sich beide "
                     "gleichzeitig, geht die Zuordnung verloren. Neue Zeilen "
                     f"bekommen deshalb besser einen Platzhalter aus der "
                     f"{policy.get('provisional_series', 3000)}er-Reihe.")
        for record in sorted(pending, key=lambda r: r["_row"]):
            was = f"`{record['_sheet_id']}`" if record["_sheet_id"] else "*leer*"
            log.task("__ids__",
                     f"| {record['_row']} | `{record['id']}` | {was} | "
                     f"{record['label']} |")

    # --- update the registry --------------------------------------------
    active = {record["id"] for record in records}
    for record in records:
        existing = registry.get(record["id"], {})
        position = identifiers.position_of(record["id"])
        registry[record["id"]] = {
            "id": record["id"],
            "pool_index": "" if position is None else str(position),
            "hex_code": identifiers.hex_code(record["id"]),
            "match_key": record["_key"],
            "label": record["label"],
            "url": record["url"],
            "first_version": existing.get("first_version")
                             or ("v1" if position is not None and position < 224
                                 else "v2"),
            "status": "active",
            "legacy_id": record.get("legacy_id", existing.get("legacy_id", "")),
        }

    retired = [code for code in registry if code not in active]
    for code in retired:
        if registry[code]["status"] != "deprecated":
            log.issue("WARN", "retired-id",
                      f"{code} ({registry[code]['label'][:40]}) is no longer in "
                      f"the workbook — marked deprecated, the URI stays resolvable")
        registry[code]["status"] = "deprecated"

    log.info(f"registry: {len(active)} active, {len(retired)} deprecated")
    return registry


def seed_registry_from_v1(log: Log) -> None:
    """First run only: enter the v1 entries so retired ones can be detected.

    Without this the build cannot tell "removed in v2" from "never existed", and
    a published URI would quietly disappear from the registry.
    """
    if paths.ID_REGISTRY.exists() or not V1_CSV.exists():
        return
    log.info(f"seeding the registry from {V1_CSV.relative_to(paths.ROOT)}")
    rows = {}
    with V1_CSV.open(encoding="utf-8", newline="") as handle:
        for row in csv.DictReader(handle):
            label = " ".join(row.get("Bezeichnung", "").split())
            url = " ".join(row.get("URL", "").split())
            position = identifiers.position_of(row["ID"])
            rows[row["ID"]] = {
                "id": row["ID"],
                "pool_index": "" if position is None else str(position),
                "hex_code": identifiers.hex_code(row["ID"]),
                "match_key": match_key(label, url),
                "label": label,
                "url": url,
                "first_version": "v1",
                "status": "active",
                "legacy_id": "",
            }
    write_registry(rows)
    log.info(f"{len(rows)} v1 entries seeded")


def write_registry(registry: dict[str, dict]) -> None:
    paths.ID_REGISTRY.parent.mkdir(parents=True, exist_ok=True)
    ordered = sorted(registry.values(),
                     key=lambda row: (row["pool_index"] == "",
                                      int(row["pool_index"] or 0), row["id"]))
    with paths.ID_REGISTRY.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=REGISTRY_COLUMNS,
                                lineterminator="\n")
        writer.writeheader()
        writer.writerows(ordered)


# ---------------------------------------------------------------------------
# Content checks
# ---------------------------------------------------------------------------
def check_content(records: list[dict], config: dict, log: Log) -> None:
    log.section("Content checks")

    for record in records:
        if not record["types"]:
            log.issue("ERROR", "no-type",
                      f"{record['id']} ({record['label'][:40]}) has no type")
        if not record["contexts"]:
            log.issue("WARN", "no-context",
                      f"{record['id']} ({record['label'][:40]}) has no context")
            log.task("Inhaltliche Lücken",
                     f"`{record['id']}` — **{record['label']}** hat keinen "
                     f"Kontext markiert (Zeile {record['_row']}).")
        url = record["url"]
        if not url:
            log.issue("WARN", "no-url",
                      f"{record['id']} ({record['label'][:40]}) has no URL")
            log.task("Inhaltliche Lücken",
                     f"`{record['id']}` — **{record['label']}** hat keine URL "
                     f"(Zeile {record['_row']}). Der Eintrag wird ohne Link "
                     f"veröffentlicht.")
        if url and " " in url:
            # A space inside a URL is not something the pipeline may guess away:
            # removing it could invent a different, working address.
            log.issue("WARN", "url-space",
                      f"{record['id']}: URL contains a space: {url[:60]}")
            log.task("Inhaltliche Lücken",
                     f"`{record['id']}` — **{record['label']}** hat ein "
                     f"Leerzeichen mitten in der URL (`{url[:60]}`, "
                     f"Zeile {record['_row']}). Die Zeile wird ohne Link "
                     f"veröffentlicht, bis das korrigiert ist.")
        elif url and not url.startswith(("http://", "https://")):
            log.issue("WARN", "url-scheme",
                      f"{record['id']}: URL does not start with http(s): {url[:60]}")
            log.task("Inhaltliche Lücken",
                     f"`{record['id']}` — **{record['label']}** hat keine "
                     f"gültige URL (Zelle enthält `{url[:40]}`, "
                     f"Zeile {record['_row']}).")

    for key, code, german in (("url", "duplicate-url", "URL"),
                              ("label", "duplicate-label", "Bezeichnung")):
        groups = defaultdict(list)
        for record in records:
            if record[key]:
                groups[record[key]].append(record)
        for value, group in groups.items():
            if len(group) > 1:
                codes = ", ".join(r["id"] for r in group)
                log.issue("WARN", code,
                          f"{codes} share the same {key}: {value[:60]}")
                log.task("Mögliche Dubletten",
                         f"Gleiche {german} bei {codes} "
                         f"(Zeilen {', '.join(str(r['_row']) for r in group)}): "
                         f"{value[:80]}")

    log.info("distribution by type:")
    for entry in active_terms(config, "types"):
        count = sum(1 for r in records if entry["slug"] in r["types"])
        log.info(f"  {entry['slug']:<26} {count:>4}")
    log.info("distribution by context:")
    for entry in active_terms(config, "contexts"):
        count = sum(1 for r in records if entry["slug"] in r["contexts"])
        log.info(f"  {entry['slug']:<26} {count:>4}")


# ---------------------------------------------------------------------------
# Outputs
# ---------------------------------------------------------------------------
def write_csv(records: list[dict], config: dict, log: Log) -> Path:
    """The canonical flat CSV: one column per field, one per facet term.

    Slug headers rather than the German prose headers of the workbook, because
    this file is read by machines; the human-readable variants are generated for
    pronto and for the formatted workbook from the same data.
    """
    facets = [(kind, entry) for kind in ("types", "contexts")
              for entry in active_terms(config, kind)]
    header = [field["slug"] for field in config["fields"]] + \
             [entry["slug"] for _, entry in facets]

    target = paths.DIST / "matrix-v2.csv"
    with target.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle, quoting=csv.QUOTE_ALL, lineterminator="\n")
        writer.writerow(header)
        for record in records:
            row = [record[field["slug"]] for field in config["fields"]]
            row += ["x" if entry["slug"] in record[kind] else ""
                    for kind, entry in facets]
            writer.writerow(row)
    log.info(f"wrote {target.relative_to(paths.ROOT)} "
             f"({len(records)} rows, {len(header)} columns)")
    return target


def write_json(records: list[dict], config: dict, definitions: dict,
               log: Log) -> Path:
    """Self-describing JSON: the terms carry their labels, URIs and definitions.

    v1 shipped two JSON files, one with booleans and one with URIs, which meant
    two things to keep in step. One structure carrying both is less to get
    wrong, and a consumer that only wants the booleans can still derive them.
    """
    namespaces = config["namespaces"]
    lookup = {entry["slug"]: entry
              for kind in ("types", "contexts") for entry in config[kind]}

    def term(slug: str) -> dict:
        entry = lookup[slug]
        return {
            "slug": slug,
            "label": entry["label"],
            "uri": term_uri(entry, namespaces),
            "provisional": is_provisional(entry),
        }

    payload = {
        "meta": {
            "version": config["version"],
            "generated_by": "py/build_data.py",
            "namespace": namespaces["base"],
            "entries": len(records),
        },
        "vocabulary": {
            kind: [dict(term(entry["slug"]),
                        definition=definitions.get(entry["slug"], {}))
                   for entry in active_terms(config, kind)]
            for kind in ("types", "contexts")
        },
        "entries": [
            {
                "id": record["id"],
                "uri": namespaces["base"] + record["id"],
                "label": record["label"],
                "description": {"de": record["description_de"],
                                "en": record["description_en"]},
                "url": record["url"],
                "types": [term(slug) for slug in record["types"]],
                "contexts": [term(slug) for slug in record["contexts"]],
            }
            for record in records
        ],
    }

    target = paths.DIST / "matrix-v2.json"
    paths.write_text(target, json.dumps(payload, indent=2, ensure_ascii=False) + "\n")
    log.info(f"wrote {target.relative_to(paths.ROOT)}")
    return target


# ---------------------------------------------------------------------------
# The version diff
# ---------------------------------------------------------------------------
def write_diff(records: list[dict], config: dict, log: Log) -> None:
    """Report what changed between the published v1 and this build."""
    log.section("Diff against v1")
    if not V1_CSV.exists():
        log.issue("WARN", "no-v1", f"{V1_CSV} not found — skipping the diff")
        return

    with V1_CSV.open(encoding="utf-8", newline="") as handle:
        v1_rows = {row["ID"]: row for row in csv.DictReader(handle)}

    by_id = {record["id"]: record for record in records}
    legacy = {r.get("legacy_id"): r for r in records if r.get("legacy_id")}

    kept = sorted(set(v1_rows) & set(by_id))
    added = sorted(set(by_id) - set(v1_rows))
    removed = sorted(set(v1_rows) - set(by_id))

    changed_label, changed_url, changed_text = [], [], []
    for code in kept:
        old, new = v1_rows[code], by_id[code]
        if " ".join(old["Bezeichnung"].split()) != new["label"]:
            changed_label.append((code, old["Bezeichnung"], new["label"]))
        if " ".join(old["URL"].split()) != new["url"]:
            changed_url.append((code, old["URL"], new["url"]))
        if " ".join(old["Beschreibung"].split()) != new["description_de"]:
            changed_text.append(code)

    lines = ["# Version diff: v1 -> v2", "",
             f"v1: {len(v1_rows)} entries · v2: {len(records)} entries", "",
             "## Entries", "",
             f"- unchanged identifiers: {len(kept)}",
             f"- added in v2: {len(added)}",
             f"- no longer in the workbook: {len(removed)}", ""]

    if removed:
        lines += ["### Removed", "",
                  "Published in v1 and absent from the v2 workbook. Marked",
                  "`deprecated` in the registry rather than deleted, because the",
                  "URIs are persistent and citable, and emitted in the graph with",
                  "`owl:deprecated true`.", ""]
        for code in removed:
            lines.append(f"- `{code}` — {v1_rows[code]['Bezeichnung']} "
                         f"(<{v1_rows[code]['URL'].strip()}>)")
        lines.append("")

    if legacy:
        lines += ["### Reassigned identifiers", "",
                  "Entries added in the v2 workbook carried codes that were not",
                  "drawn from the project pool. They were reassigned to the next",
                  "free pool positions; the previous code is kept in",
                  "`data/id_registry.csv` as `legacy_id`.", "",
                  "| previous | issued | entry |", "|---|---|---|"]
        for old_code, record in sorted(legacy.items()):
            lines.append(f"| `{old_code}` | `{record['id']}` | {record['label']} |")
        lines.append("")

    lines += ["## Changed content", "",
              f"- label changed: {len(changed_label)}",
              f"- URL changed: {len(changed_url)}",
              f"- German description changed: {len(changed_text)}", ""]
    for code, old, new in changed_label:
        lines.append(f"- `{code}` label: {old.strip()!r} -> {new!r}")
    for code, old, new in changed_url:
        lines.append(f"- `{code}` URL: {old.strip()} -> {new}")
    lines.append("")

    # --- the vocabulary -------------------------------------------------
    lines += ["## Vocabulary", "",
              "| type | change | Wikidata |", "|---|---|---|"]
    for entry in config["types"]:
        if entry.get("since") == "v2":
            item = entry["wikidata"] or "**missing** — provisional URI minted"
            lines.append(f"| {entry['label']['de']} | added in v2 | {item} |")
    for entry in config["types"]:
        if entry.get("retired_in"):
            successors = ", ".join(entry.get("superseded_by", []))
            lines.append(f"| {entry['label']['de']} | retired, split into "
                         f"{successors} | — |")
    lines += ["",
              "Types without a Wikidata item are published under a provisional",
              "URI in the repository's own `term:` namespace and flagged",
              "`provisional` in the JSON, so no consumer can mistake them for a",
              "Wikidata concept.", ""]

    target = paths.REPORTS / "diff_v1_v2.md"
    paths.write_text(target, "\n".join(lines) + "\n")
    log.info(f"kept {len(kept)}, added {len(added)}, removed {len(removed)}")
    log.info(f"wrote {target.relative_to(paths.ROOT)}")


# ---------------------------------------------------------------------------
# Reports for people
# ---------------------------------------------------------------------------
def write_validation_report(log: Log, records: list[dict]) -> None:
    counts = log.counts
    lines = ["# Validation report", "",
             f"{len(records)} entries read from "
             f"`{paths.SOURCE_XLSX.relative_to(paths.ROOT)}`.", "",
             f"- errors: **{counts['ERROR']}**",
             f"- warnings: {counts['WARN']}",
             f"- normalisation findings: {counts['FIX']} "
             f"(each covers several cells — see the log)", "",
             "## Findings by code", "", "| level | code | count |", "|---|---|---|"]
    for key in sorted(k for k in counts if ":" in k):
        level, code = key.split(":", 1)
        lines.append(f"| {level} | {code} | {counts[key]} |")
    lines += ["", "Every individual finding is in `reports/build.log`; what needs",
              "fixing in the spreadsheet is in `reports/spreadsheet_todo.md`.", ""]
    paths.write_text(paths.REPORTS / "validation.md", "\n".join(lines) + "\n")


def write_id_column(records: list[dict], log: Log) -> None:
    """The whole ID column, in sheet order, ready to paste in one go.

    Typing 53 six-character codes by hand is where transcription errors come
    from, and a mistyped identifier is the one error this pipeline cannot catch:
    it looks like a perfectly valid code for a different entry. One column,
    pasted once, removes the opportunity.

    Row order is the row order of the workbook, so the first line belongs in the
    first data row. Rows already carrying their final ID are included, which is
    what makes the paste safe: the column is complete, not a patch.
    """
    ordered = sorted(records, key=lambda record: record["_row"])
    first, last = ordered[0]["_row"], ordered[-1]["_row"]

    target = paths.REPORTS / "id_column.csv"
    with target.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle, lineterminator="\n")
        writer.writerow(["ID"])
        for record in ordered:
            writer.writerow([record["id"]])

    # A gap would silently shift every following row by one, so a workbook whose
    # data rows are not contiguous is worth saying out loud rather than pasting.
    contiguous = [record["_row"] for record in ordered] == list(range(first, last + 1))
    log.info(f"wrote {target.relative_to(paths.ROOT)} "
             f"({len(ordered)} IDs, rows {first}-{last})")
    if not contiguous:
        log.issue("WARN", "row-gaps",
                  "the data rows are not contiguous — paste the ID column "
                  "carefully, or remove the empty rows from the sheet first")
    # The paste hint belongs to the section about identifiers still missing from
    # the sheet, so it is written only while that section exists. Offering it
    # when everything is already in place reads like unfinished work.
    elif any(record["id"] != record["_sheet_id"] for record in ordered):
        log.task("IDs ins Sheet übertragen",
                 f"Bequemer als einzeln: `reports/id_column.csv` enthält die "
                 f"komplette Spalte in Zeilenreihenfolge. Zelle A{first} des "
                 f"Blatts **{config_sheet_name}** anklicken und die "
                 f"{len(ordered)} Werte in einem Rutsch einfügen.")


def write_todo_report(log: Log) -> None:
    """One page for the editorial team: what to change in the Google sheet."""
    sections: dict[str, list[str]] = defaultdict(list)
    for section, line in log.todo:
        sections[section].append(line)

    lines = ["# Was im Google-Sheet nachzutragen ist", "",
             "Automatisch erzeugt von `py/build_data.py`. Die Pipeline ändert das",
             "Tabellenblatt nie selbst — alles hier ist ein Vorschlag an die",
             "Redaktion. Nichts davon blockiert den Build.", ""]

    order = ["IDs ins Sheet übertragen", "Definitionen ergänzen",
             "Schreibweisen vereinheitlichen", "Inhaltliche Lücken",
             "Mögliche Dubletten", "Datenpflege", "Aufräumen"]
    for section in order:
        if section == "IDs ins Sheet übertragen":
            body = sections.get(section, [])
            ids = sections.get("__ids__", [])
            if not body and not ids:
                continue
            lines += [f"## {section}", ""] + body + [""]
            if ids:
                lines += ["| Zeile | ID eintragen | steht dort jetzt | Bezeichnung |",
                          "|---|---|---|---|"] + ids + [""]
            continue
        if sections.get(section):
            lines += [f"## {section}", ""]
            lines += [f"- {line}" for line in sections[section]]
            lines.append("")

    leftover = [s for s in sections if s not in order and s != "__ids__"]
    for section in leftover:
        lines += [f"## {section}", ""] + [f"- {l}" for l in sections[section]] + [""]

    if len(lines) == 5:
        lines.append("Nichts zu tun — das Blatt ist sauber.\n")

    paths.write_text(paths.REPORTS / "spreadsheet_todo.md",
                     "\n".join(lines) + "\n")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--strict", action="store_true",
                        help="treat warnings as failures as well")
    args = parser.parse_args()

    paths.ensure_dirs()
    log = Log(paths.REPORTS / "build.log", "build_data — workbook to CSV/JSON")
    config = load_config()

    seed_registry_from_v1(log)
    records, shape = read_workbook(config, log)
    definitions = read_definitions(config, log, shape["headers"])
    check_vocabulary_alignment(config, log)
    registry = assign_identifiers(records, config, log)
    pending = sum(1 for record in records
                  if record["id"] != record["_sheet_id"])
    check_source(shape, log, pending)
    check_content(records, config, log)

    log.section("Outputs")
    write_csv(records, config, log)
    write_json(records, config, definitions, log)
    write_registry(registry)
    log.info(f"wrote {paths.ID_REGISTRY.relative_to(paths.ROOT)}")
    write_diff(records, config, log)

    log.section("Summary")
    log.info(f"{len(records)} entries, {log.counts['ERROR']} error(s), "
             f"{log.counts['WARN']} warning(s), {log.counts['FIX']} fix(es)")
    global config_sheet_name
    config_sheet_name = config["source"]["sheets"]["matrix"]
    write_id_column(records, log)
    write_validation_report(log, records)
    write_todo_report(log)
    log.info(f"wrote {(paths.REPORTS / 'spreadsheet_todo.md').relative_to(paths.ROOT)}")
    log.write()

    failed = log.counts["ERROR"] or (args.strict and log.counts["WARN"])
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
