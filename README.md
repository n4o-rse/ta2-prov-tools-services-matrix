# ta2-prov-tools-services-matrix

[![Build](https://github.com/n4o-rse/ta2-prov-tools-services-matrix/actions/workflows/build.yml/badge.svg)](https://github.com/n4o-rse/ta2-prov-tools-services-matrix/actions/workflows/build.yml)
[![DOI](https://img.shields.io/badge/DOI-10.5281%2Fzenodo.17151594-1682D4.svg)](https://doi.org/10.5281/zenodo.17151594)
[![Daten: CC BY 4.0](https://img.shields.io/badge/Daten-CC%20BY%204.0-blue.svg)](LICENSE-DATA)
[![Code: MIT](https://img.shields.io/badge/Code-MIT-green.svg)](LICENSE)

Ein Katalog von Diensten und Werkzeugen für Forschungssammlungen und
Provenienzforschung, zusammengetragen von der Temporary Working Group
„Services and Tools for Research Collections and Provenance Research“ in
NFDI4Objects.

Dieses Repository enthält die redaktionellen Daten und die Pipeline, die daraus
alle publizierten Formate erzeugt: Tabelle, JSON, RDF-Graph, den Export für das
Frontend und eine formatierte Excel-Arbeitsmappe als Vorlage für das PDF.

- **Version 2**, 275 Einträge, deutsch und englisch
- **Version 1** liegt unverändert in [`v1/`](v1/) und ist unter
  [10.5281/zenodo.17151595](https://doi.org/10.5281/zenodo.17151595) zitierbar
- Frontend: <https://tools.wissenschaftliche-sammlungen.de/pronto/>

## Bauen

```bash
pip install -r requirements.txt
python py/main.py
```

Ein Lauf, vier Phasen, in Abhängigkeitsreihenfolge. Jede Phase ist einzeln
aufrufbar (`python py/main.py rdf`), jedes Skript auch direkt
(`python py/build_rdf.py`).

| Phase | liest | schreibt |
|---|---|---|
| `data` | `data/raw/*.xlsx` | `dist/matrix-v2.csv`, `dist/matrix-v2.json`, `data/id_registry.csv`, `reports/` |
| `rdf` | `dist/matrix-v2.csv` | `dist/matrix-v2.ttl` (DCAT + SKOS + PROV, SHACL-geprüft) |
| `pronto` | `dist/matrix-v2.csv` | `dist/pronto/` (Frontend-Export + Migrationsdoku) |
| `xlsx` | `dist/matrix-v2.csv` | `dist/xlsx/` (formatierte Arbeitsmappe → PDF) |
| `docs` | alles davor + `config/queries.yaml` | `docs/` (Überblick, Filteransicht, SPARQL-Seite, Schema- und Modelldoku, Downloads), `qmd/` |

Nützliche Schalter: `--list`, `--dry-run`, `--verbose`, `--strict` (macht aus
Warnungen und SHACL-Verstößen Build-Fehler).

## Struktur

```
.
├── config/
│   ├── columns.yaml           Spaltenmodell: Slug ↔ Excel-Header ↔ Wikidata ↔ DCAT
│   ├── metadata.yaml          Katalog-Metadaten (DCAT), zweisprachig, mit DOIs
│   ├── shapes.ttl             SHACL-Gate für den erzeugten Graphen
│   └── queries.yaml           die Beispielabfragen (eine Quelle, drei Ausgaben)
├── data/
│   ├── raw/                   der Excel-Export aus dem Google-Sheet (Eingabe)
│   ├── id_registry.csv        jede je vergebene ID — auch zurückgezogene
│   └── source_fingerprint.json  Form des letzten Exports, für die Änderungsprüfung
├── py/
│   ├── main.py                einziger Einstiegspunkt (Phasen-Orchestrator)
│   ├── n4o_paths.py           Pfadkonstanten
│   ├── n4o_identifiers.py     der ID-Pool und die Platzhalter-Codes
│   ├── n4o_repro.py           byte-reproduzierbare .xlsx-Ausgabe
│   ├── build_data.py          Excel → CSV/JSON, Validierung, IDs, Reports
│   ├── build_rdf.py           CSV → Turtle
│   ├── build_pronto.py        CSV → Frontend-Export
│   ├── build_xlsx.py          CSV → formatierte Arbeitsmappe
│   ├── build_docs.py          → docs/index.html, docs/filter.html, downloads/
│   ├── build_sparql.py        queries.yaml → docs/sparql.html, *.rq, qmd/
│   ├── build_model_docs.py    → docs/schema.html, docs/model.html, beide als .md
│   └── templates/             Jinja2-Templates und das zentrale style.css
├── dist/                      generiert; die publizierten Artefakte
├── docs/                      generiert; die GitHub-Pages-Seite
│   └── lod/                   von der CI erzeugt; die Linked-Data-Ansicht
├── qmd/                       generiert; quarto-live-Fassung der Abfrageseite
├── reports/                   generiert; Build-Log, Validierung, v1-Diff, To-do
└── v1/                        eingefroren, exakt wie publiziert
```

`data/id_registry.csv` und `data/source_fingerprint.json` sind zwar erzeugt,
gehören aber ins Git: das Register ist die Autorität darüber, welche Codes je
vergeben wurden, und ohne den Fingerabdruck kann der Build nicht erkennen, dass
ein älterer Excel-Export eingespielt wurde. `reports/` dagegen steht in der
`.gitignore` — die Logs tragen Zeitstempel und wären nach jedem Lauf geändert.

## Der Workflow für eine Aktualisierung

1. Im Google-Spreadsheet redigieren. **Neue Einträge bekommen keine ID** — die
   ID-Spalte bleibt leer.
2. Als `.xlsx` exportieren und nach `data/raw/Matrix_Slg_V2.xlsx` legen.
3. `python py/main.py`
4. `reports/spreadsheet_todo.md` lesen. Dort stehen die vergebenen IDs zum
   Zurückkopieren ins Sheet und alles, was redaktionell aufzuräumen ist.
5. `reports/validation.md` und `reports/diff_v1_v2.md` prüfen, dann committen.

Die Pipeline ändert die Arbeitsmappe nie. Was sie beim Lesen normalisiert
(Leerzeichen, Zeilenumbrüche, ein großes `X`), steht vollständig in
`reports/build.log`.

## Identifier

Jeder Eintrag trägt einen sechsstelligen Code, der zugleich seine persistente
URI bildet:

```
https://w3id.org/n4o-metadata/prov-matrix/JREAD3
```

Die Codes stammen aus einem reproduzierbar erzeugten Pool
([`n4o-rse/idgenerator`](https://github.com/n4o-rse/idgenerator), dieselben
Seeds in `py/n4o_identifiers.py`). Die 224 Einträge aus Version 1 belegen die
Pool-Positionen 0–223 in Zeilenreihenfolge; neue Einträge bekommen die jeweils
nächste freie Position.

Drei Regeln, auf denen alles Weitere beruht:

- **Ein Code wird nie neu vergeben.** `data/id_registry.csv` führt Buch, auch
  über zurückgezogene Einträge. Diese Datei gehört ins Git.
- **Ein Code wandert nie.** Solange eine neu vergebene ID noch nicht im Sheet
  steht, erkennt der Build die Zeile an Bezeichnung + URL wieder und vergibt
  denselben Code erneut, statt einen neuen zu ziehen.
- **Zurückgezogene Einträge verschwinden nicht.** Sie stehen im Register als
  `deprecated` und im Graphen mit `owl:deprecated true` samt Erklärung — eine
  publizierte URI muss weiterhin auflösen.

## Das RDF-Modell

Der Graph folgt DCAT und ist bewusst so gebaut, dass ein Browser oder eine
SPARQL-Abfrage etwas anzuzeigen hat.

- **Katalog** — `dcat:Catalog` unter einer eigenen URI (in v1 ein Blank Node,
  weshalb nichts darauf verweisen konnte), mit Titel und Beschreibung `@de`/`@en`,
  Lizenz, Version, Verfasser*innen als IRIs, `dcat:resource` auf jeden Eintrag.
- **Einträge** — `dct:identifier`, `dct:title`, `dct:description` in beiden
  Sprachen, `dcat:landingPage`, `dct:isPartOf`.
- **Doppelte Typisierung** — `rdf:type` trägt die DCAT-Klasse
  (`dcat:Resource`, zusätzlich `dcat:Dataset` wo zutreffend), damit ein
  beliebiger DCAT-Client den Katalog versteht; `dct:type` zeigt auf den Begriff,
  der sagt, welcher der acht redaktionellen Typen gemeint ist. Kontexte hängen
  an `dcat:theme`.
- **Vokabular** — Typen und Kontexte als zwei `skos:ConceptScheme` mit
  `skos:prefLabel` und `skos:definition` in beiden Sprachen. Genau diese Schicht
  fehlte v1, weshalb jede Facette als nackter Code erschien.
- **Provenienz** — `prov:wasGeneratedBy` auf den Build, `prov:wasRevisionOf` auf
  den v1-DOI, `dct:isVersionOf` auf den Concept-DOI.

Begriffe werden über ihr Wikidata-Item identifiziert. Die fünf in v2 neu
hinzugekommenen Typen haben noch keines; sie bekommen eine provisorische URI im
eigenen Namensraum (`…/prov-matrix/term/X…`) und sind im Graphen mit
`adms:status "provisional"` markiert, damit sie niemand für ein Wikidata-Konzept
hält. Sobald die Q-IDs existieren, ist es je eine Zeile in `config/columns.yaml`.

`config/shapes.ttl` prüft, was der Katalog über sich selbst zusagt — bewusst
enger als DCAT-AP erlaubt. Der Punkt ist, einen Build zu erwischen, der still
aufgehört hat, Titel oder Links zu schreiben; genau so ist v1 verkümmert, ohne
dass etwas gemeldet hätte.

## Die Seite

`docs/` wird vollständig aus dem Repository erzeugt und läuft ohne Server:

- **Überblick** — Kennzahlen, beide Vokabulare mit Belegung, Downloads.
- **Filtern** — Volltextsuche plus Facetten für Typ und Kontext, komplett im
  Browser gegen `matrix-v2.json`. Der Filterzustand steht in der Adresszeile,
  ein Ergebnis ist also teilbar; jeder Eintrag hat über seine ID einen
  dauerhaften Anker.
- **CSV & JSON** — das Schema der Tabellen- und JSON-Ausgabe, Spalte für Spalte.
- **Datenmodell** — der RDF-Graph mit Mermaid-Diagramm, allen verwendeten
  Klassen und Prädikaten samt Vorkommen im aktuellen Graphen.
- **SPARQL** — neun Beispielabfragen, editierbar, ausgeführt von `rdflib` unter
  Pyodide gegen die statische Turtle-Datei. Kein Endpoint, kein Server; eine
  archivierte Kopie bleibt abfragbar, und nichts verlässt den Rechner.

Die Abfragen stehen in `config/queries.yaml` und werden **beim Bauen gegen den
echten Graphen ausgeführt. Eine Abfrage ohne Treffer lässt den Build
fehlschlagen.** Das ist kein Formalismus: SPARQL scheitert nicht an einer
vertippten IRI, es liefert nichts zurück — ein leeres Ergebnis ist also das
normale Symptom eines kaputten Graphen und nicht einer langweiligen Frage.

Beide Dokumentationsseiten werden **erzeugt**, nicht geschrieben — aus
`config/columns.yaml` und aus den Artefakten selbst. Dazu prüft der Build, dass
jedes Prädikat und jede Klasse des Graphen beschrieben ist und jede Beschreibung
noch etwas trifft. Wächst das Modell, ohne dass jemand die Doku nachzieht, sagt
es der Build; wird etwas entfernt, ebenso. Handgeschriebene Schema-Doku ist nach
der dritten Änderung falsch, und falsche Doku ist schlimmer als keine, weil man
ihr glaubt. Es gibt sie zusätzlich als Markdown unter
`docs/downloads/matrix-v2-{schema,model}.md`.

Unter `docs/lod/` liegt zusätzlich eine durchklickbare Linked-Data-Ansicht des
Graphen. Sie wird nicht von dieser Pipeline erzeugt, sondern von
`.github/workflows/lod.yml` mit dem SPARQL-Unicorn-Generator, sobald sich
`dist/matrix-v2.ttl` ändert — und **in das Repository committet**, nicht in
einen Deployment-Branch geschoben. GitHub Pages bedient sich damit aus genau
einem Verzeichnis, `main:/docs`, und alles Publizierte ist im Repository
nachlesbar und wird mit dem Zenodo-Release archiviert.

Lokal ansehen — die Seiten brauchen HTTP, über `file://` blockiert der Browser
das Laden der Daten:

```bash
python -m http.server -d docs 8000
```

## Lizenz

- Daten: **CC BY 4.0** — siehe [`LICENSE-DATA`](LICENSE-DATA)
- Code: **MIT** — siehe [`LICENSE`](LICENSE)

## Zitieren

Siehe [`CITATION.cff`](CITATION.cff). Alle Versionen:
[10.5281/zenodo.17151594](https://doi.org/10.5281/zenodo.17151594).

## Kontakt

Bei Fragen oder Ergänzungswünschen: a.berthold@smb.spk-berlin.de oder
gabriele.zoellner@hu-berlin.de