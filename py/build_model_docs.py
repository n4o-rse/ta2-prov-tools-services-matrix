#!/usr/bin/env python3
"""Documentation of the published formats — generated, not written.

Two pages, each in two forms:

    docs/schema.html   + docs/downloads/matrix-v2-schema.md
    docs/model.html    + docs/downloads/matrix-v2-model.md

The first describes the tabular formats column by column, the second the RDF
model with a diagram. Both are built from ``config/columns.yaml`` and from the
artefacts themselves, so a column added to the spreadsheet appears in the
documentation on the next build. Hand-written schema documentation is correct
until the third change and wrong afterwards, and wrong documentation is worse
than none: it is believed.

The same principle as the query page applies here as well, one step further.
**Every predicate and class in the graph has to be described, and every
described one has to occur.** A predicate that turns up undocumented means the
model grew without anybody saying so; a described one that occurs nowhere means
the documentation is describing something that was removed. Both are reported,
and under ``--strict`` both fail the build.

The prose lives in Python rather than in a template, because each page is
rendered twice — as HTML for the site and as Markdown for the repository and
for anyone reading the files on GitHub. One source, two outputs, the same
arrangement as ``config/queries.yaml``.

Standalone::

    python py/build_model_docs.py
"""

from __future__ import annotations

import argparse
import csv
import html
import json
import re
import sys
from collections import Counter
from pathlib import Path

import yaml
from jinja2 import Environment, FileSystemLoader
from rdflib import Graph
from rdflib.namespace import RDF

sys.path.insert(0, str(Path(__file__).resolve().parent))
import build_data  # noqa: E402
import n4o_paths as paths  # noqa: E402

# ---------------------------------------------------------------------------
# What every predicate in the graph means. The coverage check below compares
# this against the graph, so the table cannot quietly fall behind the model.
# ---------------------------------------------------------------------------
PREDICATES: dict[str, tuple[str, str]] = {
    # subject group, description
    "rdf:type": ("alle", "Klasse des Knotens; Einträge tragen immer "
                 "<code>dcat:Resource</code>, zusätzlich <code>dcat:Dataset</code>, "
                 "wo der Typ das vorsieht"),
    "dct:identifier": ("Eintrag, Begriff, Katalog",
                       "der sechsstellige Projektcode bzw. der Begriffs-Slug"),
    "dct:title": ("Eintrag, Katalog", "Bezeichnung, sprachmarkiert"),
    "rdfs:label": ("Eintrag, Begriff, Aktivität",
                   "dieselbe Bezeichnung nochmals als <code>rdfs:label</code>, "
                   "damit generische RDF-Browser etwas anzuzeigen haben"),
    "dct:description": ("Eintrag, Katalog, Quelle",
                        "Beschreibung, je einmal <code>@de</code> und "
                        "<code>@en</code>"),
    "dcat:landingPage": ("Eintrag, Katalog", "URL der Ressource"),
    "dct:type": ("Eintrag", "der redaktionelle Typ als SKOS-Begriff"),
    "dcat:theme": ("Eintrag", "der Entzugs- bzw. Sammlungskontext als SKOS-Begriff"),
    "dct:isPartOf": ("Eintrag", "Rückverweis auf den Katalog"),
    "dct:license": ("Eintrag, Katalog", "CC BY 4.0"),
    "dcat:resource": ("Katalog", "jeder Eintrag des Katalogs"),
    "dcat:dataset": ("Katalog",
                     "zusätzlich für die Einträge, die als "
                     "<code>dcat:Dataset</code> typisiert sind"),
    "owl:deprecated": ("zurückgezogener Eintrag, zurückgezogener Begriff",
                       "markiert, was publiziert war und nicht mehr Teil des "
                       "aktuellen Katalogs ist"),
    "adms:status": ("zurückgezogener Eintrag, Begriff",
                    "<code>withdrawn</code> für zurückgezogene Einträge, "
                    "<code>provisional</code> für Begriffe ohne Wikidata-Item"),
    "rdfs:comment": ("zurückgezogener Eintrag, Begriff, Person",
                     "Erklärung im Klartext, warum ein Knoten so aussieht, wie "
                     "er aussieht"),
    "dct:isReplacedBy": ("zurückgezogener Begriff",
                         "die Begriffe, die einen abgelösten ersetzen"),
    "skos:prefLabel": ("Begriff, Begriffsschema", "Vorzugsbezeichnung, zweisprachig"),
    "skos:definition": ("Begriff",
                        "die Definition aus dem Definitionsblatt der Tabelle"),
    "skos:inScheme": ("Begriff", "Zuordnung zu Typen bzw. Kontexten"),
    "skos:hasTopConcept": ("Begriffsschema", "die Begriffe des Schemas"),
    "skos:broadMatch": ("Begriff",
                        "Verweis auf den in v1 abgelösten, weiter gefassten Begriff"),
    "dcat:version": ("Katalog", "Version des Katalogs"),
    "dct:issued": ("Katalog", "Erstveröffentlichung"),
    "dct:modified": ("Katalog", "Stand dieser Fassung"),
    "dct:language": ("Katalog", "Sprachen des Katalogs"),
    "dcat:keyword": ("Katalog", "Schlagworte"),
    "dct:rights": ("Katalog", "Rechteangabe im Klartext"),
    "dct:publisher": ("Katalog", "NFDI4Objects"),
    "dct:creator": ("Katalog", "die Mitglieder der TWG, per ORCID wo vorhanden"),
    "dcat:contactPoint": ("Katalog", "Ansprechpartnerin als vCard"),
    "dct:provenance": ("Katalog",
                       "Hinweis zur Entstehung der englischen Beschreibungen"),
    "dct:isVersionOf": ("Katalog", "der Zenodo-Concept-DOI"),
    "dct:replaces": ("Katalog", "die abgelöste Version"),
    "prov:wasRevisionOf": ("Katalog", "der DOI der Vorgängerversion"),
    "prov:wasGeneratedBy": ("Katalog", "der Build, aus dem diese Datei stammt"),
    "prov:used": ("Aktivität", "die redaktionelle Tabelle als Eingabe"),
    "prov:wasAssociatedWith": ("Aktivität", "das Repository als Software-Agent"),
    "prov:endedAtTime": ("Aktivität",
                         "der Stand der Daten, nicht der Zeitpunkt des Laufs — "
                         "sonst wäre die Datei nach jedem Build verändert"),
    "foaf:name": ("Person, Organisation", "Name"),
    "foaf:givenName": ("Person", "Vorname"),
    "foaf:familyName": ("Person", "Nachname"),
    "foaf:mbox": ("Person", "E-Mail-Adresse"),
    "adms:identifier": ("Person", "Einrichtung"),
    "vcard:fn": ("Kontakt", "Name der Ansprechpartnerin"),
    "vcard:hasEmail": ("Kontakt", "E-Mail-Adresse"),
}

CLASSES: dict[str, str] = {
    "dcat:Catalog": "der Katalog selbst, unter einer eigenen URI",
    "dcat:Resource": "ein Eintrag — jeder Eintrag trägt diese Klasse",
    "dcat:Dataset": "zusätzlich für Einträge, deren Typ eine Datensammlung meint",
    "skos:ConceptScheme": "die beiden Facetten: Typen und Kontexte",
    "skos:Concept": "ein Begriff einer der beiden Facetten",
    "foaf:Person": "eine Verfasserin oder ein Verfasser",
    "foaf:Organization": "der Herausgeber",
    "vcard:Kind": "der Kontaktpunkt des Katalogs",
    "prov:Activity": "der Build, der diese Datei erzeugt hat",
    "prov:Entity": "die redaktionelle Tabelle",
    "prov:SoftwareAgent": "die Pipeline",
}

MERMAID = """flowchart LR
  CAT["dcat:Catalog<br/>w3id.org/n4o-metadata/prov-matrix/"]
  RES["dcat:Resource<br/>(+ dcat:Dataset)<br/>base:JREAD3 …"]
  TYP["skos:Concept<br/>Typ"]
  CTX["skos:Concept<br/>Kontext"]
  STY["skos:ConceptScheme<br/>Typen"]
  SCX["skos:ConceptScheme<br/>Kontexte"]
  ACT["prov:Activity<br/>der Build"]
  SRC["prov:Entity<br/>Tabelle"]
  V1["Zenodo DOI v1"]

  CAT -->|"dcat:resource<br/>(+ dcat:dataset)"| RES
  RES -.->|dct:isPartOf| CAT
  RES -->|dct:type| TYP
  RES -->|dcat:theme| CTX
  TYP -->|skos:inScheme| STY
  CTX -->|skos:inScheme| SCX
  CAT -->|prov:wasGeneratedBy| ACT
  ACT -->|prov:used| SRC
  CAT -->|prov:wasRevisionOf| V1
"""


# ---------------------------------------------------------------------------
def load_graph() -> Graph:
    if not paths.GRAPH.exists():
        raise SystemExit(f"{paths.GRAPH} is missing — run "
                         f"`python py/build_rdf.py` first "
                         f"(working directory: {Path.cwd()})")
    return Graph().parse(paths.GRAPH, format="turtle")


def used_terms(graph: Graph) -> tuple[Counter, Counter]:
    short = graph.namespace_manager.normalizeUri
    predicates = Counter(short(p) for _, p, _ in graph)
    classes = Counter(short(o) for _, _, o in graph.triples((None, RDF.type, None)))
    return predicates, classes


def check_coverage(predicates: Counter, classes: Counter, log) -> None:
    """The documentation gate: description and graph have to agree."""
    for label, used, documented in (("predicate", predicates, PREDICATES),
                                    ("class", classes, CLASSES)):
        for name in sorted(set(used) - set(documented)):
            log.issue("WARN", "undocumented",
                      f"{label} {name} occurs {used[name]}× in the graph but is "
                      f"not described in py/build_model_docs.py")
        for name in sorted(set(documented) - set(used)):
            log.issue("WARN", "stale-doc",
                      f"{label} {name} is described but occurs nowhere in the "
                      f"graph — the model changed and the documentation did not")
    log.info(f"{len(predicates)} predicate(s) and {len(classes)} class(es) in "
             f"the graph, all described"
             if not (set(predicates) - set(PREDICATES) or
                     set(classes) - set(CLASSES))
             else f"{len(predicates)} predicate(s), {len(classes)} class(es)")


# ---------------------------------------------------------------------------
# Page content. Sections are plain data so that the same structure renders to
# HTML and to Markdown.
# ---------------------------------------------------------------------------
def schema_sections(config: dict, entries: list[dict], graph_meta: dict) -> list[dict]:
    fields = config["fields"]
    types = build_data.active_terms(config, "types")
    contexts = build_data.active_terms(config, "contexts")
    sample = entries[0] if entries else {}

    field_rows = []
    for field in fields:
        beispiel = (sample.get(field["slug"], "") or "")[:60]
        field_rows.append([
            f"`{field['slug']}`", field["xlsx"],
            {"identifier": "Text, 6 Zeichen, `^[A-Z][A-Z0-9]{5}$`",
             "label": "Text",
             "description": f"Text ({field.get('lang', '')})",
             "landing_page": "URL, kann leer sein"}.get(field["role"], "Text"),
            beispiel + ("…" if len(sample.get(field["slug"], "")) > 60 else ""),
        ])

    facet_rows = [[f"`{entry['slug']}`", entry["label"]["de"],
                   "Typ" if kind == "types" else "Kontext",
                   f"`x` oder leer"]
                  for kind, terms in (("types", types), ("contexts", contexts))
                  for entry in terms]

    json_example = json.dumps({
        "meta": {"version": 2, "entries": len(entries), "…": "…"},
        "vocabulary": {"types": ["…"], "contexts": ["…"]},
        "entries": [{
            "id": "JREAD3",
            "uri": "https://w3id.org/n4o-metadata/prov-matrix/JREAD3",
            "label": "Proveana",
            "description": {"de": "…", "en": "…"},
            "url": "https://www.proveana.de/de/start",
            "types": [{"slug": "recherche-ressourcen",
                       "label": {"de": "Recherche und Ressourcen",
                                 "en": "Research and Resources"},
                       "uri": "http://www.wikidata.org/entity/Q135493136",
                       "provisional": False}],
            "contexts": ["…"],
        }],
    }, indent=2, ensure_ascii=False)

    return [
        {"id": "ueberblick", "title": "Überblick",
         "intro": f"Beide Dateien enthalten dieselben {len(entries)} Einträge und "
                  f"werden im selben Schritt aus der redaktionellen Tabelle "
                  f"erzeugt. Die CSV ist flach und für Tabellenwerkzeuge gedacht, "
                  f"die JSON ist selbstbeschreibend und trägt die Begriffe mit "
                  f"Bezeichnung, URI und Definition bei sich.",
         "table": {"head": ["Datei", "Format", "Zeilen bzw. Einträge"],
                   "rows": [["`dist/matrix-v2.csv`", "CSV, UTF-8, LF, alle Felder "
                             "in Anführungszeichen", str(len(entries))],
                            ["`dist/matrix-v2.json`", "JSON, UTF-8, LF, eingerückt",
                             str(len(entries))],
                            ["`dist/matrix-v2.ttl`", "RDF Turtle",
                             f"{graph_meta['triples']} Tripel"]]}},
        {"id": "csv-text", "title": "CSV — Textspalten",
         "intro": "Die Kopfzeile trägt Slugs statt der deutschen Überschriften "
                  "der Tabelle, weil diese Datei von Programmen gelesen wird. Die "
                  "lesbaren Varianten stehen in der Excel-Ausgabe und im "
                  "pronto-Export.",
         "table": {"head": ["Spalte", "in der Tabelle", "Inhalt", "Beispiel"],
                   "rows": field_rows}},
        {"id": "csv-facetten", "title": "CSV — Facettenspalten",
         "intro": f"Danach folgen {len(types)} Typ- und {len(contexts)} "
                  f"Kontextspalten. Jede enthält <code>x</code>, wenn die Facette "
                  f"zutrifft, sonst nichts. Ein Eintrag kann mehrere Typen und "
                  f"mehrere Kontexte haben.",
         "table": {"head": ["Spalte", "Bezeichnung", "Facette", "Werte"],
                   "rows": facet_rows}},
        {"id": "json", "title": "JSON — Aufbau",
         "intro": "Drei Blöcke: <code>meta</code> mit Angaben zur Datei, "
                  "<code>vocabulary</code> mit beiden Facetten samt Definitionen, "
                  "und <code>entries</code>. Jeder Begriff steht beim Eintrag "
                  "vollständig — Slug, Bezeichnung in beiden Sprachen, URI und "
                  "ob er provisorisch ist. Ein Konsument, der nur die Booleschen "
                  "Werte der CSV braucht, kann sie daraus ableiten; umgekehrt "
                  "ginge es nicht.",
         "code": {"lang": "json", "text": json_example}},
        {"id": "stabilitaet", "title": "Was sich ändern darf und was nicht",
         "intro": "Die <code>id</code> eines Eintrags ist dauerhaft: sie wird nie "
                  "neu vergeben und wandert nicht. Bezeichnung, Beschreibung und "
                  "URL können sich zwischen Versionen ändern. Ein Eintrag, der aus "
                  "der Matrix verschwindet, taucht in CSV und JSON nicht mehr auf, "
                  "behält seine URI aber im Graphen — dort mit "
                  "<code>owl:deprecated</code>.",
         "notes": ["Als Schlüssel eignet sich ausschließlich `id`, nie Bezeichnung "
                   "oder URL.",
                   "Neue Facettenspalten können hinzukommen; die Reihenfolge der "
                   "Spalten ist nicht garantiert, die Kopfzeile ist maßgeblich."]},
    ]


def model_sections(config: dict, predicates: Counter, classes: Counter,
                   graph_meta: dict) -> list[dict]:
    predicate_rows = [[f"`{name}`", PREDICATES[name][0], PREDICATES[name][1],
                       str(predicates[name])]
                      for name in sorted(PREDICATES) if name in predicates]
    class_rows = [[f"`{name}`", CLASSES[name], str(classes[name])]
                  for name in sorted(CLASSES) if name in classes]

    types = build_data.active_terms(config, "types")
    typing_rows = [[entry["label"]["de"],
                    f"`{entry['dcat_class']}`",
                    f"`wd:{entry['wikidata']}`" if entry.get("wikidata")
                    else "provisorisch"]
                   for entry in types]

    turtle_example = """base:JREAD3 a dcat:Dataset, dcat:Resource ;
    dct:identifier "JREAD3" ;
    dct:title "Proveana"@de ;
    rdfs:label "Proveana"@de ;
    dct:description "Proveana ist die Datenbank …"@de,
                    "Proveana is the database …"@en ;
    dct:type wd:Q135493136 ;
    dcat:theme wd:Q105525662, wd:Q135493175 ;
    dcat:landingPage <https://www.proveana.de/de/start> ;
    dct:license <https://creativecommons.org/licenses/by/4.0/> ;
    dct:isPartOf base: ."""

    return [
        {"id": "grundidee", "title": "Grundidee",
         "intro": f"Der Graph ist ein DCAT-Katalog: ein <code>dcat:Catalog</code> "
                  f"unter einer eigenen URI, darunter {graph_meta['entries']} "
                  f"Einträge, dazu die beiden Facetten als SKOS-Begriffsschemata "
                  f"und die Herkunftsangaben in PROV. Insgesamt "
                  f"{graph_meta['triples']} Tripel.",
         "mermaid": MERMAID},
        {"id": "doppelte-typisierung", "title": "Doppelte Typisierung",
         "intro": "Jeder Eintrag wird zweimal typisiert, und das ist Absicht. "
                  "<code>rdf:type</code> trägt die DCAT-Klasse, damit ein "
                  "beliebiger DCAT-Client den Katalog versteht, ohne dieses "
                  "Projekt zu kennen. <code>dct:type</code> zeigt auf den "
                  "Wikidata-Begriff und sagt, welcher der acht redaktionellen "
                  "Typen gemeint ist. Kontexte hängen an <code>dcat:theme</code>.",
         "table": {"head": ["Typ", "rdf:type", "dct:type"], "rows": typing_rows},
         "notes": ["`dcat:Dataset` ist zwar Unterklasse von `dcat:Resource`, aber "
                   "ohne Inferenz zieht das niemand — deshalb steht bei jedem "
                   "Eintrag beides."]},
        {"id": "beispiel", "title": "Ein Eintrag",
         "intro": "So sieht ein vollständiger Eintrag aus:",
         "code": {"lang": "turtle", "text": turtle_example}},
        {"id": "klassen", "title": "Verwendete Klassen",
         "intro": "Die Zahl ist die Anzahl der Vorkommen im aktuellen Graphen; sie "
                  "wird bei jedem Build neu gezählt.",
         "table": {"head": ["Klasse", "wofür", "Anzahl"], "rows": class_rows}},
        {"id": "praedikate", "title": "Verwendete Prädikate",
         "intro": "Vollständig — der Build meldet es, wenn im Graphen ein "
                  "Prädikat auftaucht, das hier fehlt, oder wenn eines "
                  "beschrieben ist, das nirgends mehr vorkommt.",
         "table": {"head": ["Prädikat", "an", "Bedeutung", "Anzahl"],
                   "rows": predicate_rows}},
        {"id": "zurueckgezogen", "title": "Zurückgezogene Einträge",
         "intro": "Einträge, die einmal publiziert waren und nicht mehr Teil der "
                  "Matrix sind, bleiben im Graphen: mit "
                  "<code>owl:deprecated true</code>, "
                  "<code>adms:status \"withdrawn\"</code> und einem "
                  "<code>rdfs:comment</code>, der das erklärt. Eine persistente "
                  "URI muss weiterhin auf etwas auflösen, das sich selbst "
                  "erklärt — ein Verschwinden wäre ein 404 ohne Begründung.",
         "notes": ["Dasselbe gilt für abgelöste Begriffe: der in v2 aufgeteilte "
                   "Typ *Digitale Anwendungen* trägt `dct:isReplacedBy` auf seine "
                   "vier Nachfolger."]},
        {"id": "validierung", "title": "Validierung",
         "intro": "Der Graph wird bei jedem Build gegen "
                  "<code>config/shapes.ttl</code> geprüft. Die Shapes sind enger "
                  "gefasst als DCAT-AP erlaubt, weil sie das prüfen sollen, was "
                  "dieser Katalog über sich selbst zusagt. Lücken, die die "
                  "Redaktion bewusst in Kauf nimmt — etwa ein Eintrag, dessen Link "
                  "noch nicht bekannt ist — sind als <code>sh:Warning</code> "
                  "deklariert: sie werden gemeldet, machen den Graphen aber nicht "
                  "ungültig. Alles, was als Verstoß zählt, lässt den Build "
                  "fehlschlagen.",
         "notes": ["Der Graph ist ohne Endpoint abfragbar: siehe die "
                   "[SPARQL-Seite](sparql.html)."]},
    ]


# ---------------------------------------------------------------------------
# Rendering
# ---------------------------------------------------------------------------
def to_markdown(title: str, intro: str, sections: list[dict]) -> str:
    def plain(text: str) -> str:
        return (text.replace("<code>", "`").replace("</code>", "`")
                    .replace("&mdash;", "—"))

    lines = [f"# {title}", "", plain(intro), "",
             "> Diese Datei wird von `py/build_model_docs.py` erzeugt. "
             "Änderungen hier gehen beim nächsten Build verloren.", ""]
    for section in sections:
        lines += [f"## {section['title']}", "", plain(section["intro"]), ""]
        if section.get("mermaid"):
            lines += ["```mermaid", section["mermaid"].rstrip(), "```", ""]
        if section.get("table"):
            head = section["table"]["head"]
            lines.append("| " + " | ".join(head) + " |")
            lines.append("|" + "|".join(["---"] * len(head)) + "|")
            for row in section["table"]["rows"]:
                cells = [str(c).replace("|", "\\|").replace("<code>", "`")
                         .replace("</code>", "`") for c in row]
                lines.append("| " + " | ".join(cells) + " |")
            lines.append("")
        if section.get("code"):
            lines += [f"```{section['code']['lang']}",
                      section["code"]["text"].rstrip(), "```", ""]
        for note in section.get("notes", []):
            lines += [f"- {note}"]
        if section.get("notes"):
            lines.append("")
    return "\n".join(lines) + "\n"


def cell_html(text: str) -> str:
    """Escape a table cell, then restore the two bits of markup it may carry.

    Cells are written in the Markdown idiom (backticks for code) because the
    same structure is rendered to Markdown as well; here they become
    ``<code>``. Escaping first and restoring afterwards means a stray ``<`` in a
    spreadsheet value cannot end the markup.
    """
    escaped = html.escape(text)
    escaped = escaped.replace("&lt;code&gt;", "<code>").replace("&lt;/code&gt;",
                                                               "</code>")
    escaped = re.sub(r"`([^`]*)`", r"<code>\1</code>", escaped)
    # Notes may carry a Markdown link, which has to survive into the HTML page.
    return re.sub(r"\[([^\]]+)\]\(([^)]+)\)", r'<a href="\2">\1</a>', escaped)


def escape_rows(sections: list[dict]) -> list[dict]:
    """Escape table cells for HTML, leaving the authored prose alone.

    Cell contents are data — term labels, example values from the spreadsheet —
    and may contain characters that would otherwise end the markup. The intros
    are written here and deliberately contain a little HTML.
    """
    out = []
    for section in sections:
        section = dict(section)
        if section.get("table"):
            table = dict(section["table"])
            table["rows"] = [[cell_html(str(cell)) for cell in row]
                             for row in table["rows"]]
            section["table"] = table
        if section.get("code"):
            code = dict(section["code"])
            code["text"] = html.escape(code["text"])
            section["code"] = code
        if section.get("notes"):
            section["notes"] = [cell_html(note) for note in section["notes"]]
        out.append(section)
    return out


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--strict", action="store_true",
                        help="an undocumented or stale term fails the build")
    args = parser.parse_args()

    paths.ensure_dirs()
    config = build_data.load_config()
    with paths.CATALOG_META.open(encoding="utf-8") as handle:
        meta = yaml.safe_load(handle)["catalogue"]

    log = build_data.Log(paths.REPORTS / "model_docs.log",
                         "build_model_docs — schema and model documentation")

    with (paths.DIST / "matrix-v2.csv").open(encoding="utf-8", newline="") as handle:
        entries = list(csv.DictReader(handle))
    graph = load_graph()
    predicates, classes = used_terms(graph)
    graph_meta = {"triples": f"{len(graph):,}".replace(",", "\u202f"),
                  "entries": len(entries)}

    log.section("Coverage")
    check_coverage(predicates, classes, log)

    environment = Environment(loader=FileSystemLoader(str(paths.TEMPLATES)),
                              autoescape=False)
    template = environment.get_template("document.html.j2")
    site = {"title": meta["title"]["de"], "version": meta["version"],
            "landing_page": meta["landing_page"]}
    nav = [{"href": "index.html", "label": "Überblick"},
           {"href": "filter.html", "label": "Filtern"},
           {"href": "sparql.html", "label": "SPARQL"},
           {"href": "schema.html", "label": "CSV & JSON"},
           {"href": "model.html", "label": "Datenmodell"},
           {"href": "lod/", "label": "LOD-Browser"}]

    pages = [
        ("schema", "Schema der Tabellen- und JSON-Ausgabe",
         "Was in welcher Spalte steht — für alle, die "
         "<code>matrix-v2.csv</code> oder <code>matrix-v2.json</code> "
         "weiterverarbeiten.",
         schema_sections(config, entries, graph_meta),
         "matrix-v2-schema.md"),
        ("model", "Datenmodell der RDF-Ausgabe",
         "Wie der Katalog als Graph modelliert ist: DCAT für die Struktur, "
         "SKOS für die Facetten, PROV für die Herkunft.",
         model_sections(config, predicates, classes, graph_meta),
         "matrix-v2-model.md"),
    ]

    log.section("Outputs")
    for slug, title, intro, sections, markdown_name in pages:
        paths.write_text(
            paths.DOCS / f"{slug}.html",
            template.render(site=site, title=title, intro=intro,
                            sections=escape_rows(sections), badge="Dokumentation",
                            nav=[dict(link, active=(link["href"] == f"{slug}.html"))
                                 for link in nav],
                            has_mermaid=any(s.get("mermaid") for s in sections)))
        log.info(f"wrote docs/{slug}.html")
        paths.write_text(paths.DOWNLOADS / markdown_name,
                         to_markdown(title, intro, sections))
        log.info(f"wrote docs/downloads/{markdown_name}")

    log.write()
    failed = args.strict and (log.counts["WARN"] > 0)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
