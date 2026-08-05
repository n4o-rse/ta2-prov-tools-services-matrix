#!/usr/bin/env python3
"""Shared path constants for the ta2-prov-tools-services-matrix pipeline.

Every script resolves its paths through this module rather than recomputing
``Path(__file__)`` chains of its own, so moving a folder is a one-line change
here instead of an edit in five places.

Layout (all paths relative to the repository root):

    config/               input   columns.yaml, metadata.yaml
    data/raw/             input   the Excel export from the Google spreadsheet
    data/                 output  id_registry.csv, source_fingerprint.json
    dist/                 output  the published artefacts (csv, json, ttl, xlsx)
    dist/pronto/          output  the files the pronto front end consumes
    reports/              output  validation report, v1 diff, build log
    docs/                 output  the GitHub Pages site
    docs/downloads/       output  the published artefacts, served by Pages
    py/templates/         input   Jinja2 templates and the canonical stylesheet
    qmd/                  output  the quarto-live variant of the query page
    py/                   code    the pipeline
    v1/                   frozen  version 1 exactly as published (never rebuilt)
"""

from __future__ import annotations

from pathlib import Path

# --- roots -----------------------------------------------------------------
PY = Path(__file__).resolve().parent           # <repo>/py
ROOT = PY.parent                               # <repo>

# --- input -----------------------------------------------------------------
CONFIG = ROOT / "config"
COLUMNS = CONFIG / "columns.yaml"              # the column model, single source
CATALOG_META = CONFIG / "metadata.yaml"        # catalogue-level DCAT metadata
SHAPES = CONFIG / "shapes.ttl"                 # SHACL gate for the generated graph
RAW = ROOT / "data" / "raw"                    # the Excel export lives here
SOURCE_XLSX = RAW / "Matrix_Slg_V2.xlsx"

# --- registries (input *and* output: written by the build, then committed) --
DATA = ROOT / "data"
ID_REGISTRY = DATA / "id_registry.csv"         # every ID ever issued, incl. retired
FINGERPRINT = DATA / "source_fingerprint.json"  # last seen shape of the workbook

# --- generated outputs -----------------------------------------------------
DIST = ROOT / "dist"
GRAPH = DIST / "matrix-v2.ttl"                 # the DCAT/SKOS/PROV graph
PRONTO = DIST / "pronto"                       # data.csv + definitions.csv + README
XLSX_OUT = DIST / "xlsx"                       # the formatted workbook for the PDF
REPORTS = ROOT / "reports"
DOCS = ROOT / "docs"                           # GitHub Pages site
DOWNLOADS = DOCS / "downloads"                 # the artefacts the site offers
TEMPLATES = PY / "templates"                   # Jinja2 templates + the canonical CSS
QMD = ROOT / "qmd"                             # quarto-live notebook (generated)
QUERIES = CONFIG / "queries.yaml"              # the example SPARQL queries
V1 = ROOT / "v1"                               # frozen; nothing writes in here


def write_text(path: Path, text: str) -> None:
    """Write a text file with LF endings, whatever the platform.

    ``Path.write_text`` opens in text mode, and on Windows that turns every
    ``\n`` into ``\r\n``. The result is an artefact whose bytes depend on the
    machine that built it: the same input produced a 787 kB JSON on Linux and a
    803 kB one on Windows. That breaks the promise the whole pipeline rests on —
    that a rebuild changes a file only when something really changed — and it
    breaks it loudest in CI, where the check would report a difference that no
    edit caused.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="\n") as handle:
        handle.write(text)


def ensure_dirs() -> None:
    """Create every generated directory, so no step has to guard for itself."""
    for path in (DATA, DIST, PRONTO, XLSX_OUT, REPORTS, DOCS, DOWNLOADS):
        path.mkdir(parents=True, exist_ok=True)
