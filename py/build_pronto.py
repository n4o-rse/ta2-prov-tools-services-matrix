#!/usr/bin/env python3
"""The front-end export for https://tools.wissenschaftliche-sammlungen.de/pronto/

pronto reads two CSVs with PapaParse. Version 1 of those files is consumed by
position: the ID column is dropped with ``slice(1)`` and the filter groups are
identified by fixed column indices (3-6 = types, 7-13 = contexts). Version 2
breaks both assumptions — there are eight types instead of four and an extra
English description column — so pronto has to change whatever this repository
emits. Rather than hide that, this step ships the migration notes next to the
data.

Three things are written to ``dist/pronto/``:

* ``data.csv`` — the entries in pronto's own shape, with the human-readable
  German headers it displays, and with the ID column kept.
* ``definitions.csv`` — the same three-column, header-less layout the current
  code parses (group, term, text), so the definitions tab keeps working
  unchanged, plus ``definitions.json`` with both languages.
* ``columns.json`` — which column belongs to which filter group, by name. This
  is the part that replaces the hard-coded index ranges: the next time a type is
  added, pronto reads it instead of being edited.
* ``README.md`` — what changed from v1 to v2 and what to do about it.

Standalone::

    python py/build_pronto.py
"""

from __future__ import annotations

import csv
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import build_data  # noqa: E402
import n4o_paths as paths  # noqa: E402


def read_entries() -> list[dict]:
    target = paths.DIST / "matrix-v2.csv"
    if not target.exists():
        raise SystemExit("dist/matrix-v2.csv is missing — run "
                         "`python py/build_data.py` first")
    with target.open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def write_data_csv(entries: list[dict], config: dict) -> tuple[Path, list[str]]:
    """pronto's table, with display headers and the ID kept in column 1."""
    types = build_data.active_terms(config, "types")
    contexts = build_data.active_terms(config, "contexts")

    header = ["ID", "Bezeichnung", "Beschreibung", "Description", "URL"]
    header += [entry["label"]["de"] for entry in types]
    header += [entry["label"]["de"] for entry in contexts]

    target = paths.PRONTO / "data.csv"
    with target.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle, quoting=csv.QUOTE_ALL, lineterminator="\n")
        writer.writerow(header)
        for row in entries:
            line = [row["id"], row["label"], row["description_de"],
                    row["description_en"], row["url"]]
            line += [row.get(entry["slug"], "") for entry in types]
            line += [row.get(entry["slug"], "") for entry in contexts]
            writer.writerow(line)
    return target, header


def write_columns_json(config: dict) -> Path:
    """The column map — what replaces the hard-coded index ranges."""
    types = build_data.active_terms(config, "types")
    contexts = build_data.active_terms(config, "contexts")
    payload = {
        "note": "Read the filter groups from here instead of using column "
                "indices. Adding a type in a future version then needs no "
                "change in the front end.",
        "id_column": "ID",
        "search_columns": ["Bezeichnung", "Beschreibung", "Description", "URL"],
        "groups": {
            "Typ": [entry["label"]["de"] for entry in types],
            "Kontext": [entry["label"]["de"] for entry in contexts],
        },
        "labels_en": {
            **{entry["label"]["de"]: entry["label"]["en"] for entry in types},
            **{entry["label"]["de"]: entry["label"]["en"] for entry in contexts},
        },
        "mark_value": "x",
    }
    target = paths.PRONTO / "columns.json"
    target.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n",
                      encoding="utf-8")
    return target


def write_definitions(config: dict, definitions: dict) -> tuple[Path, Path]:
    """Both shapes: the header-less CSV pronto parses today, and JSON with EN."""
    groups = [("Typen", build_data.active_terms(config, "types")),
              ("Kontexte", build_data.active_terms(config, "contexts"))]

    csv_target = paths.PRONTO / "definitions.csv"
    with csv_target.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle, quoting=csv.QUOTE_MINIMAL,
                            lineterminator="\n")
        for group, entries in groups:
            for position, entry in enumerate(entries):
                writer.writerow([
                    group if position == 0 else "",   # group named once, as in v1
                    entry["label"]["de"],
                    definitions.get(entry["slug"], {}).get("de", ""),
                ])

    json_target = paths.PRONTO / "definitions.json"
    json_target.write_text(json.dumps({
        group: [{
            "term": {"de": entry["label"]["de"], "en": entry["label"]["en"]},
            "definition": definitions.get(entry["slug"], {}),
        } for entry in entries]
        for group, entries in groups
    }, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return csv_target, json_target


def write_readme(config: dict, header: list[str], entries: list[dict]) -> Path:
    """Migration notes, generated so they cannot drift from the data."""
    types = build_data.active_terms(config, "types")
    contexts = build_data.active_terms(config, "contexts")
    retired = [entry for entry in config["types"] if entry.get("retired_in")]

    old_types = ["Netzwerke und Services", "Digitale Anwendungen",
                 "Empfehlungen", "Recherche und Ressourcen"]

    lines = [
        "# pronto-Export — Version 2",
        "",
        "Diese Dateien werden aus dem Repository generiert "
        "(`python py/main.py pronto`)",
        "und sind für die Anwendung unter",
        "<https://tools.wissenschaftliche-sammlungen.de/pronto/> bestimmt.",
        "Bitte nicht von Hand bearbeiten — Änderungen gehen beim nächsten Build",
        "verloren; Korrekturen gehören ins Google-Sheet bzw. in "
        "`config/columns.yaml`.",
        "",
        "## Dateien",
        "",
        "| Datei | Zweck |",
        "|---|---|",
        "| `data.csv` | die Einträge, mit deutschen Anzeige-Headern |",
        "| `columns.json` | welche Spalte zu welcher Filtergruppe gehört |",
        "| `definitions.csv` | Definitionen im bisherigen 3-Spalten-Format |",
        "| `definitions.json` | dieselben Definitionen zweisprachig |",
        "",
        "## Was sich gegenüber v1 geändert hat",
        "",
        "**1. Die Typen sind von 4 auf "
        f"{len(types)} gewachsen.** „Digitale Anwendungen“ wurde aufgeteilt:",
        "",
    ]
    for entry in retired:
        successors = ", ".join(
            next(t["label"]["de"] for t in types if t["slug"] == slug)
            for slug in entry.get("superseded_by", [])
            if any(t["slug"] == slug for t in types))
        lines.append(f"- **{entry['label']['de']}** → {successors}")
    new_types = [entry for entry in types if entry.get("since") == "v2"
                 and not entry.get("supersedes")]
    for entry in new_types:
        lines.append(f"- neu hinzugekommen: **{entry['label']['de']}**")

    lines += [
        "",
        "**2. Es gibt eine neue Spalte `Description`** mit der englischen "
        "Beschreibung,",
        "direkt hinter `Beschreibung`.",
        "",
        "**3. Die Kontexte sind unverändert** "
        f"({len(contexts)} Stück, gleiche Bezeichnungen).",
        "",
        "## Was das für den Code bedeutet",
        "",
        "Die bisherige Zuordnung der Filtergruppen läuft über feste "
        "Spaltenindizes:",
        "",
        "```js",
        "// v1 — bricht mit diesen Daten",
        "const isBinary = index >= 3 && index <= 16;",
        "if (index >= 3 && index < 7)  groupedHeaders['Typ'].headers.push(header);",
        "else if (index >= 7 && index <= 13) "
        "groupedHeaders['Kontext'].headers.push(header);",
        "```",
        "",
        "Weil eine Spalte dazugekommen ist und die Typen jetzt "
        f"{len(types)} statt 4 sind,",
        "landen damit Kontexte in der Gruppe „Typ“. Statt die Zahlen "
        "anzupassen — was",
        "beim nächsten neuen Typ wieder fällig wäre — lässt sich die Zuordnung "
        "aus",
        "`columns.json` lesen:",
        "",
        "```js",
        "// v2 — die Gruppen kommen aus den Daten",
        "const cfg = await (await fetch('columns.json')).json();",
        "this.groupedHeaders = {",
        "  'Typ':     { headers: cfg.groups['Typ'] },",
        "  'Kontext': { headers: cfg.groups['Kontext'] }",
        "};",
        "const binary = new Set([...cfg.groups['Typ'], ...cfg.groups['Kontext']]);",
        "this.headers.forEach(h => {",
        "  this.columnConfig[h] = { isBinary: binary.has(h),",
        "                           includeInSearch: !binary.has(h) };",
        "});",
        "```",
        "",
        "## Zweite Empfehlung: die ID als Anker verwenden",
        "",
        "Die Permalinks werden bisher aus einem Hash von Titel und URL gebildet:",
        "",
        "```js",
        "cardId(row) { return this.hashString((row[0]||'') + '|' + (row[2]||'')); }",
        "```",
        "",
        "Damit bricht jeder gespeicherte Link, sobald ein Titel korrigiert oder "
        "eine",
        "URL aktualisiert wird — und beides passiert bei jeder Aktualisierung "
        "der",
        "Matrix. Die erste Spalte enthält eine stabile, persistente ID "
        "(z. B. `JREAD3`),",
        "die zugleich die w3id-URI des Eintrags bildet:",
        "",
        "```",
        "https://w3id.org/n4o-metadata/prov-matrix/JREAD3",
        "```",
        "",
        "Wenn `cardId` diese ID zurückgibt, bleiben Deep Links über "
        "Versionsgrenzen",
        "hinweg gültig. Die IDs sind dafür gemacht: sie werden nie neu vergeben, "
        "und",
        "Einträge, die aus der Matrix verschwinden, behalten ihre ID "
        "(sie sind im",
        "RDF als `owl:deprecated` markiert, statt gelöscht zu werden).",
        "",
        "Bisher wurde die ID-Spalte mit `slice(1)` verworfen. Sie ist in "
        "`data.csv`",
        "weiterhin die erste Spalte; `columns.json` nennt sie unter "
        "`id_column`.",
        "",
        "## Umfang",
        "",
        f"- {len(entries)} Einträge",
        f"- {len(header)} Spalten "
        f"(5 Textspalten, {len(types)} Typen, {len(contexts)} Kontexte)",
        "- Markierung der Facetten weiterhin mit kleinem `x`",
        "",
        "## Lizenz",
        "",
        "Daten CC BY 4.0, Namensnennung: Mitglieder der TWG „Services and Tools "
        "for",
        "Research Collections and Provenance Research“, NFDI4Objects.",
        "",
    ]
    target = paths.PRONTO / "README.md"
    target.write_text("\n".join(lines), encoding="utf-8")
    return target


def main() -> int:
    paths.ensure_dirs()
    config = build_data.load_config()
    entries = read_entries()

    log = build_data.Log(paths.REPORTS / "pronto.log",
                         "build_pronto — the front-end export")
    log.section("Definitions")
    definitions = build_data.read_definitions(config, log)

    log.section("Outputs")
    data_csv, header = write_data_csv(entries, config)
    columns = write_columns_json(config)
    definitions_csv, definitions_json = write_definitions(config, definitions)
    readme = write_readme(config, header, entries)

    for target in (data_csv, columns, definitions_csv, definitions_json, readme):
        log.info(f"wrote {target.relative_to(paths.ROOT)}")
    log.info(f"{len(entries)} entries, {len(header)} columns")
    log.write()
    return 0


if __name__ == "__main__":
    sys.exit(main())
