#!/usr/bin/env python3
"""The validated CSV -> a DCAT catalogue with a SKOS vocabulary and PROV lineage.

What v1 emitted was a list of ``rdf:type`` and ``dct:subject`` statements and
nothing else: no titles, no descriptions, no links, and a catalogue that was a
blank node. That is why the generated documentation pages came out empty — an
RDF browser can only show what the graph says, and the graph said almost
nothing. This step fixes that at the root.

Three layers, all written from the same source:

* **DCAT** — the catalogue and its resources, with bilingual titles and
  descriptions, landing pages, identifiers, licence and language. Types are
  written twice, on purpose: as an ``rdf:type`` DCAT class so a generic client
  understands the catalogue without knowing this project, and as
  ``dcterms:type`` pointing at the term, which says which of the eight
  editorial types it really is.
* **SKOS** — the types and contexts as two concept schemes, each concept with
  ``skos:prefLabel`` and ``skos:definition`` in German and English. Without
  this layer every facet in a browser or a query result is a bare code.
* **PROV** — how this file came to be, and that it is a revision of the
  version-1 release, tied to its Zenodo DOI.

Entries retired since v1 are emitted as well, marked ``owl:deprecated``. A
published w3id URI has to keep resolving to something that explains itself;
deleting the triples would turn a citable identifier into a 404 with no
explanation.

Standalone::

    python py/build_rdf.py
    python py/build_rdf.py --strict     # a SHACL violation fails the build
"""

from __future__ import annotations

import argparse
import csv
import re
import sys
from datetime import date
from pathlib import Path

import yaml
from rdflib import Graph, Literal, Namespace, URIRef
from rdflib.namespace import DCAT, DCTERMS, FOAF, OWL, PROV, RDF, RDFS, SKOS, XSD

sys.path.insert(0, str(Path(__file__).resolve().parent))
import build_data  # noqa: E402  (term_uri, config loading, the shared model)
import n4o_paths as paths  # noqa: E402

VCARD = Namespace("http://www.w3.org/2006/vcard/ns#")
ADMS = Namespace("http://www.w3.org/ns/adms#")

# rdflib ships DCAT as a closed vocabulary and its list predates DCAT 2, so
# dcat:version and dcat:resource are missing from it. Both are perfectly valid
# terms; taken from rdflib's DCAT they still serialise correctly but print a
# UserWarning on every run. Spelling them out keeps the output identical and the
# build quiet, which matters: a run that always prints warnings is a run whose
# warnings nobody reads.
DCAT_VERSION = URIRef("http://www.w3.org/ns/dcat#version")
DCAT_RESOURCE = URIRef("http://www.w3.org/ns/dcat#resource")


def usable_url(value: str) -> bool:
    """Whether a URL can be written into the graph as an IRI.

    A malformed URL is reported by build_data and the entry is published
    without a link, rather than the whole build stopping on one bad cell.
    """
    return value.startswith(("http://", "https://")) and not re.search(r"\s", value)


def slugify(text: str) -> str:
    """A URI-safe token for an agent name."""
    text = text.lower()
    for source, target in (("ä", "ae"), ("ö", "oe"), ("ü", "ue"), ("ß", "ss")):
        text = text.replace(source, target)
    return re.sub(r"[^a-z0-9]+", "-", text).strip("-")


def load_catalogue_metadata() -> dict:
    with paths.CATALOG_META.open(encoding="utf-8") as handle:
        return yaml.safe_load(handle)["catalogue"]


def read_entries() -> list[dict]:
    """Read back what build_data wrote, rather than the workbook.

    Reading the CSV instead of the spreadsheet is what keeps the graph and the
    published table in step: if they disagree, one of them was not rebuilt, and
    that shows up immediately rather than as a silent divergence.
    """
    target = paths.DIST / "matrix-v2.csv"
    if not target.exists():
        raise SystemExit(f"{target} is missing — run "
                         f"`python py/build_data.py` first "
                         f"(working directory: {Path.cwd()})")
    with (paths.DIST / "matrix-v2.csv").open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def read_registry() -> list[dict]:
    if not paths.ID_REGISTRY.exists():
        return []
    with paths.ID_REGISTRY.open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


# ---------------------------------------------------------------------------
def bind_namespaces(graph: Graph, base: Namespace, term: Namespace) -> None:
    graph.bind("base", base)
    graph.bind("term", term)
    graph.bind("dcat", DCAT)
    graph.bind("dct", DCTERMS)
    graph.bind("skos", SKOS)
    graph.bind("prov", PROV)
    graph.bind("foaf", FOAF)
    graph.bind("owl", OWL)
    graph.bind("adms", ADMS)
    graph.bind("vcard", VCARD)
    graph.bind("wd", "http://www.wikidata.org/entity/")


def add_vocabulary(graph: Graph, config: dict, definitions: dict,
                   base: Namespace) -> dict[str, URIRef]:
    """Two SKOS schemes, one per facet, and every term declared in one of them.

    Terms that have a Wikidata item are identified *by* that item; the triples
    added here are labels and a scheme membership, not a redefinition of the
    Wikidata concept. Terms without one are published under a provisional URI in
    this repository's namespace and additionally flagged, so a consumer can tell
    a settled term from a placeholder without reading the configuration.
    """
    namespaces = config["namespaces"]
    uris: dict[str, URIRef] = {}

    for kind in ("types", "contexts"):
        facet = config["facets"][kind]
        scheme = URIRef(base + f"scheme/{facet['scheme_slug']}")
        graph.add((scheme, RDF.type, SKOS.ConceptScheme))
        for language, label in facet["scheme_label"].items():
            graph.add((scheme, SKOS.prefLabel, Literal(label, lang=language)))
            graph.add((scheme, DCTERMS.title, Literal(label, lang=language)))

        for entry in build_data.active_terms(config, kind):
            uri = URIRef(build_data.term_uri(entry, namespaces))
            uris[entry["slug"]] = uri
            graph.add((uri, RDF.type, SKOS.Concept))
            graph.add((uri, SKOS.inScheme, scheme))
            graph.add((scheme, SKOS.hasTopConcept, uri))
            graph.add((uri, DCTERMS.identifier, Literal(entry["slug"])))
            for language, label in entry["label"].items():
                graph.add((uri, SKOS.prefLabel, Literal(label, lang=language)))
                graph.add((uri, RDFS.label, Literal(label, lang=language)))
            for language, text in definitions.get(entry["slug"], {}).items():
                if text:
                    graph.add((uri, SKOS.definition, Literal(text, lang=language)))
            if build_data.is_provisional(entry):
                # Said in the graph, not only in the config: a query can filter
                # provisional terms out without a lookup table.
                graph.add((uri, ADMS.status, Literal("provisional")))
                graph.add((uri, RDFS.comment, Literal(
                    "Provisional term: no Wikidata item has been minted for this "
                    "type yet. The URI will be replaced once one exists.",
                    lang="en")))
            if entry.get("supersedes"):
                for old in entry["supersedes"]:
                    previous = next((e for e in config["types"]
                                     if e["slug"] == old), None)
                    if previous:
                        graph.add((uri, SKOS.broadMatch, URIRef(
                            build_data.term_uri(previous, namespaces))))

    # The retired v1 type stays in the graph so that v1 statements referring to
    # it remain interpretable, marked as no longer in use.
    for entry in config["types"]:
        if not entry.get("retired_in"):
            continue
        uri = URIRef(build_data.term_uri(entry, namespaces))
        graph.add((uri, RDF.type, SKOS.Concept))
        graph.add((uri, OWL.deprecated, Literal(True)))
        for language, label in entry["label"].items():
            graph.add((uri, SKOS.prefLabel, Literal(label, lang=language)))
        for successor in entry.get("superseded_by", []):
            if successor in uris:
                graph.add((uri, DCTERMS.isReplacedBy, uris[successor]))
    return uris


def add_catalogue(graph: Graph, meta: dict, config: dict,
                  base: Namespace) -> URIRef:
    catalogue = URIRef(meta["uri"])
    graph.add((catalogue, RDF.type, DCAT.Catalog))

    for language, text in meta["title"].items():
        graph.add((catalogue, DCTERMS.title, Literal(text, lang=language)))
    for language, text in meta["description"].items():
        graph.add((catalogue, DCTERMS.description,
                   Literal(" ".join(text.split()), lang=language)))

    graph.add((catalogue, DCAT_VERSION, Literal(meta["version"])))
    graph.add((catalogue, DCTERMS.issued,
               Literal(meta["issued"], datatype=XSD.date)))
    graph.add((catalogue, DCTERMS.modified,
               Literal(meta["modified"], datatype=XSD.date)))
    graph.add((catalogue, DCTERMS.license, URIRef(meta["license"])))
    graph.add((catalogue, DCTERMS.rights, Literal(meta["rights"])))
    graph.add((catalogue, DCAT.landingPage, URIRef(meta["landing_page"])))
    for language in meta["language"]:
        graph.add((catalogue, DCTERMS.language, Literal(language)))
    for keyword in meta["keywords"]:
        graph.add((catalogue, DCAT.keyword, Literal(keyword)))
    for language, text in meta["provenance_note"].items():
        graph.add((catalogue, DCTERMS.provenance,
                   Literal(" ".join(text.split()), lang=language)))

    # Versioning. The concept DOI always resolves to the newest release; the
    # version DOI pins v1, which is what this release revises.
    if meta.get("doi_concept"):
        graph.add((catalogue, DCTERMS.isVersionOf, URIRef(meta["doi_concept"])))
    if meta.get("doi_v1"):
        graph.add((catalogue, PROV.wasRevisionOf, URIRef(meta["doi_v1"])))
        graph.add((catalogue, DCTERMS.replaces, URIRef(meta["doi_v1"])))
    if meta.get("doi_v2"):
        graph.add((catalogue, DCTERMS.identifier, Literal(meta["doi_v2"])))

    publisher = URIRef(meta["publisher"]["homepage"])
    graph.add((catalogue, DCTERMS.publisher, publisher))
    graph.add((publisher, RDF.type, FOAF.Organization))
    graph.add((publisher, FOAF.name, Literal(meta["publisher"]["name"])))

    # Contact point as a vCard, which is what DCAT-AP expects.
    contact = URIRef(base + f"agent/{slugify(meta['contact']['name'])}")
    graph.add((catalogue, DCAT.contactPoint, contact))
    graph.add((contact, RDF.type, VCARD.Kind))
    graph.add((contact, VCARD.fn, Literal(meta["contact"]["name"])))
    graph.add((contact, VCARD.hasEmail,
               URIRef("mailto:" + meta["contact"]["email"])))

    # Creators get URIs — their ORCID where there is one, otherwise a URI in
    # this namespace. No blank nodes: they make the Turtle output differ between
    # runs and cannot be linked to from anywhere.
    for person in meta["creators"]:
        name = f"{person['given']} {person['family']}"
        uri = URIRef(person["orcid"]) if person.get("orcid") \
            else URIRef(base + f"agent/{slugify(name)}")
        graph.add((catalogue, DCTERMS.creator, uri))
        graph.add((uri, RDF.type, FOAF.Person))
        graph.add((uri, FOAF.name, Literal(name)))
        graph.add((uri, FOAF.givenName, Literal(person["given"])))
        graph.add((uri, FOAF.familyName, Literal(person["family"])))
        if person.get("affiliation"):
            graph.add((uri, ADMS.identifier, Literal(person["affiliation"])))
            graph.add((uri, RDFS.comment, Literal(person["affiliation"])))
        if person.get("email"):
            graph.add((uri, FOAF.mbox, URIRef("mailto:" + person["email"])))
    return catalogue


def add_provenance(graph: Graph, catalogue: URIRef, meta: dict,
                   base: Namespace, config: dict) -> None:
    """How this file was made — enough to rebuild it, not a change log."""
    activity = URIRef(base + "activity/build")
    software = URIRef(meta["landing_page"])
    workbook = URIRef(base + "source/workbook")

    graph.add((catalogue, PROV.wasGeneratedBy, activity))
    graph.add((activity, RDF.type, PROV.Activity))
    graph.add((activity, RDFS.label, Literal(
        "Build of the matrix catalogue from the editorial spreadsheet", lang="en")))
    graph.add((activity, PROV.used, workbook))
    graph.add((activity, PROV.wasAssociatedWith, software))
    # The build date, not the run timestamp: a rebuild on another day must not
    # rewrite the file when nothing else changed.
    graph.add((activity, PROV.endedAtTime,
               Literal(meta["modified"], datatype=XSD.date)))

    graph.add((workbook, RDF.type, PROV.Entity))
    graph.add((workbook, RDFS.label, Literal(
        Path(config["source"]["workbook"]).name)))
    graph.add((workbook, DCTERMS.description, Literal(
        "Editorial spreadsheet maintained by the TWG, exported from Google "
        "Sheets and read by py/build_data.py.", lang="en")))

    graph.add((software, RDF.type, PROV.SoftwareAgent))
    graph.add((software, RDFS.label, Literal("ta2-prov-tools-services-matrix")))


def add_entries(graph: Graph, entries: list[dict], config: dict,
                catalogue: URIRef, base: Namespace,
                terms: dict[str, URIRef], meta: dict) -> None:
    dcat_class = {"dcat:Resource": DCAT.Resource, "dcat:Dataset": DCAT.Dataset}
    by_slug = {entry["slug"]: entry
               for kind in ("types", "contexts") for entry in config[kind]}

    for row in entries:
        subject = URIRef(base + row["id"])
        graph.add((catalogue, DCAT_RESOURCE, subject))
        graph.add((subject, DCTERMS.isPartOf, catalogue))
        graph.add((subject, DCTERMS.identifier, Literal(row["id"])))
        graph.add((subject, DCTERMS.title, Literal(row["label"], lang="de")))
        graph.add((subject, RDFS.label, Literal(row["label"], lang="de")))
        if row["description_de"]:
            graph.add((subject, DCTERMS.description,
                       Literal(row["description_de"], lang="de")))
        if row["description_en"]:
            graph.add((subject, DCTERMS.description,
                       Literal(row["description_en"], lang="en")))
        if usable_url(row["url"]):
            graph.add((subject, DCAT.landingPage, URIRef(row["url"])))
        graph.add((subject, DCTERMS.license, URIRef(meta["license"])))

        # Always dcat:Resource, plus the narrower class where the type maps to
        # one. dcat:Dataset is a subclass of dcat:Resource, but nothing in a
        # plain graph performs that inference: a validator or a query looking
        # for dcat:Resource would silently skip every dataset entry.
        graph.add((subject, RDF.type, DCAT.Resource))
        typed = False
        for entry in build_data.active_terms(config, "types"):
            if row.get(entry["slug"]) != "x":
                continue
            # Double typing: the DCAT class for generic clients, the term for
            # what the editorial team actually meant.
            klass = dcat_class.get(entry.get("dcat_class"), DCAT.Resource)
            if klass != DCAT.Resource:
                graph.add((subject, RDF.type, klass))
            graph.add((subject, DCTERMS.type, terms[entry["slug"]]))
            if klass == DCAT.Dataset:
                graph.add((catalogue, DCAT.dataset, subject))
            typed = True
        if not typed:
            print(f"   WARN  {row['id']} has no type — published as a plain "
                  f"dcat:Resource")

        for entry in build_data.active_terms(config, "contexts"):
            if row.get(entry["slug"]) == "x":
                graph.add((subject, DCAT.theme, terms[entry["slug"]]))

        assert by_slug  # the lookup is kept for future per-term annotations


def add_retired(graph: Graph, registry: list[dict], catalogue: URIRef,
                base: Namespace) -> int:
    """Keep published-but-withdrawn URIs resolvable and self-explaining."""
    count = 0
    for row in registry:
        if row["status"] != "deprecated":
            continue
        subject = URIRef(base + row["id"])
        graph.add((subject, RDF.type, DCAT.Resource))
        graph.add((subject, OWL.deprecated, Literal(True)))
        graph.add((subject, ADMS.status, Literal("withdrawn")))
        graph.add((subject, DCTERMS.identifier, Literal(row["id"])))
        graph.add((subject, DCTERMS.title, Literal(row["label"], lang="de")))
        graph.add((subject, DCTERMS.isPartOf, catalogue))
        graph.add((subject, RDFS.comment, Literal(
            "Published in version 1 and withdrawn in version 2. The identifier "
            "is kept so the URI keeps resolving; the entry is no longer part of "
            "the current catalogue.", lang="en")))
        if usable_url(row["url"]):
            graph.add((subject, DCAT.landingPage, URIRef(row["url"])))
        count += 1
    return count


# ---------------------------------------------------------------------------
def validate(graph: Graph, log) -> bool:
    """Run the SHACL gate, if pyshacl and a shapes file are available.

    A violation always fails the build. That is a change from the earlier
    behaviour, and it is possible now that the shapes distinguish severities: a
    gap the editorial team knowingly accepts — an entry whose link is not yet
    known — is declared ``sh:Warning`` in the shapes and reported without
    blocking, so anything still counted as a violation genuinely is one. A gate
    that only warns is a gate that gets ignored.
    """
    if not paths.SHAPES.exists():
        log.info(f"no shapes file at {paths.SHAPES.relative_to(paths.ROOT)} "
                 f"— skipping validation")
        return True
    try:
        from pyshacl import validate as shacl_validate
    except ImportError:
        log.issue("WARN", "no-pyshacl",
                  "pyshacl is not installed — the graph was written without "
                  "being validated (pip install -r requirements.txt)")
        return True

    shapes = Graph().parse(paths.SHAPES, format="turtle")
    # allow_warnings makes pyshacl follow the SHACL definition of conformance:
    # only sh:Violation results make a graph non-conforming. Without it every
    # sh:Warning fails the gate too, which makes severities pointless.
    conforms, _, text = shacl_validate(graph, shacl_graph=shapes,
                                       advanced=True, inference="none",
                                       allow_warnings=True)
    # Only the focus node and the message: the full pyshacl report repeats the
    # shape graph for every violation and would bury the two lines that matter.
    findings = []
    focus = None
    for line in text.splitlines():
        stripped = line.strip()
        if stripped.startswith("Focus Node:"):
            focus = stripped.split(":", 1)[1].strip()
        elif stripped.startswith("Message:") and focus:
            findings.append((focus, stripped.split(":", 1)[1].strip()))
            focus = None
    if conforms:
        log.info(f"SHACL: conforms ({paths.SHAPES.name})")
        if findings:
            log.issue("WARN", "shacl-warning",
                      f"{len(findings)} accepted gap(s) — reported, not blocking")
            # pyshacl does not promise an order, and an unordered report makes
            # two otherwise identical logs look different.
            for node, message in sorted(findings):
                log.info(f"  {node} — {message}")
        return True

    log.issue("ERROR", "shacl", f"{len(findings)} violation(s)")
    for node, message in sorted(findings):
        log.info(f"  {node} — {message}")
    return False


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--strict", action="store_true",
                        help="accepted for consistency with the other steps; a "
                             "SHACL violation fails the build either way")
    args = parser.parse_args()

    paths.ensure_dirs()
    config = build_data.load_config()
    meta = load_catalogue_metadata()
    entries = read_entries()
    registry = read_registry()

    log = build_data.Log(paths.REPORTS / "rdf.log", "build_rdf — CSV to Turtle")
    log.section("Graph")

    base = Namespace(config["namespaces"]["base"])
    term = Namespace(config["namespaces"]["term"])
    graph = Graph()
    bind_namespaces(graph, base, term)

    # The definitions come from the workbook, which is also where the terms are
    # curated; reading them here keeps the SKOS layer in step with the sheet.
    definitions = build_data.read_definitions(config, log)

    terms = add_vocabulary(graph, config, definitions, base)
    catalogue = add_catalogue(graph, meta, config, base)
    add_provenance(graph, catalogue, meta, base, config)
    add_entries(graph, entries, config, catalogue, base, terms, meta)
    retired = add_retired(graph, registry, catalogue, base)

    log.info(f"{len(entries)} entries, {len(terms)} vocabulary terms, "
             f"{retired} withdrawn entr(y|ies)")
    log.info(f"{len(graph)} triples")

    log.section("Validation")
    ok = validate(graph, log)

    graph.serialize(destination=paths.GRAPH, format="turtle", encoding="utf-8")
    log.section("Output")
    log.info(f"wrote {paths.GRAPH.relative_to(paths.ROOT)}")
    log.write()
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
