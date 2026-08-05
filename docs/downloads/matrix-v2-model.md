# Datenmodell der RDF-Ausgabe

Wie der Katalog als Graph modelliert ist: DCAT für die Struktur, SKOS für die Facetten, PROV für die Herkunft.

> Diese Datei wird von `py/build_model_docs.py` erzeugt. Änderungen hier gehen beim nächsten Build verloren.

## Grundidee

Der Graph ist ein DCAT-Katalog: ein `dcat:Catalog` unter einer eigenen URI, darunter 275 Einträge, dazu die beiden Facetten als SKOS-Begriffsschemata und die Herkunftsangaben in PROV. Insgesamt 4 672 Tripel.

```mermaid
flowchart LR
  CAT["dcat:Catalog<br/>w3id.org/n4o-metadata/prov-matrix/"]
  RES["dcat:Resource<br/>(+ dcat:Dataset)<br/>base:JREAD3 …"]
  TYP["skos:Concept<br/>Typ"]
  CTX["skos:Concept<br/>Kontext"]
  STY["skos:ConceptScheme<br/>Typen"]
  SCX["skos:ConceptScheme<br/>Kontexte"]
  ACT["prov:Activity<br/>der Build"]
  SRC["prov:Entity<br/>Tabelle"]
  V1["Zenodo DOI v1"]

  CAT -->|dcat:resource| RES
  CAT -->|dcat:dataset| RES
  RES -->|dct:isPartOf| CAT
  RES -->|dct:type| TYP
  RES -->|dcat:theme| CTX
  TYP -->|skos:inScheme| STY
  CTX -->|skos:inScheme| SCX
  CAT -->|prov:wasGeneratedBy| ACT
  ACT -->|prov:used| SRC
  CAT -->|prov:wasRevisionOf| V1
```

## Doppelte Typisierung

Jeder Eintrag wird zweimal typisiert, und das ist Absicht. `rdf:type` trägt die DCAT-Klasse, damit ein beliebiger DCAT-Client den Katalog versteht, ohne dieses Projekt zu kennen. `dct:type` zeigt auf den Wikidata-Begriff und sagt, welcher der acht redaktionellen Typen gemeint ist. Kontexte hängen an `dcat:theme`.

| Typ | rdf:type | dct:type |
|---|---|---|
| Netzwerke und Services | `dcat:Resource` | `wd:Q135493107` |
| Recherche und Ressourcen | `dcat:Dataset` | `wd:Q135493136` |
| Empfehlungen | `dcat:Resource` | `wd:Q17637604` |
| Terminologien | `dcat:Dataset` | `wd:Q1725664` |
| Datenmodelle | `dcat:Resource` | `wd:Q1172480` |
| Tools | `dcat:Resource` | `wd:Q107894005` |
| Datenmanagement-Systeme | `dcat:Resource` | `wd:Q122900864` |
| Ethik | `dcat:Resource` | `wd:Q9465` |

- `dcat:Dataset` ist zwar Unterklasse von `dcat:Resource`, aber ohne Inferenz zieht das niemand — deshalb steht bei jedem Eintrag beides.

## Ein Eintrag

So sieht ein vollständiger Eintrag aus:

```turtle
base:JREAD3 a dcat:Dataset, dcat:Resource ;
    dct:identifier "JREAD3" ;
    dct:title "Proveana"@de ;
    rdfs:label "Proveana"@de ;
    dct:description "Proveana ist die Datenbank …"@de,
                    "Proveana is the database …"@en ;
    dct:type wd:Q135493136 ;
    dcat:theme wd:Q105525662, wd:Q135493175 ;
    dcat:landingPage <https://www.proveana.de/de/start> ;
    dct:license <https://creativecommons.org/licenses/by/4.0/> ;
    dct:isPartOf base: .
```

## Verwendete Klassen

Die Zahl ist die Anzahl der Vorkommen im aktuellen Graphen; sie wird bei jedem Build neu gezählt.

| Klasse | wofür | Anzahl |
|---|---|---|
| `dcat:Catalog` | der Katalog selbst, unter einer eigenen URI | 1 |
| `dcat:Dataset` | zusätzlich für Einträge, deren Typ eine Datensammlung meint | 175 |
| `dcat:Resource` | ein Eintrag — jeder Eintrag trägt diese Klasse | 277 |
| `foaf:Organization` | der Herausgeber | 1 |
| `foaf:Person` | eine Verfasserin oder ein Verfasser | 11 |
| `prov:Activity` | der Build, der diese Datei erzeugt hat | 1 |
| `prov:Entity` | die redaktionelle Tabelle | 1 |
| `prov:SoftwareAgent` | die Pipeline | 1 |
| `skos:Concept` | ein Begriff einer der beiden Facetten | 16 |
| `skos:ConceptScheme` | die beiden Facetten: Typen und Kontexte | 2 |
| `vcard:Kind` | der Kontaktpunkt des Katalogs | 1 |

## Verwendete Prädikate

Vollständig — der Build meldet es, wenn im Graphen ein Prädikat auftaucht, das hier fehlt, oder wenn eines beschrieben ist, das nirgends mehr vorkommt.

| Prädikat | an | Bedeutung | Anzahl |
|---|---|---|---|
| `adms:identifier` | Person | Einrichtung | 4 |
| `adms:status` | zurückgezogener Eintrag, Begriff | `withdrawn` für zurückgezogene Einträge, `provisional` für Begriffe ohne Wikidata-Item | 2 |
| `dcat:contactPoint` | Katalog | Ansprechpartnerin als vCard | 1 |
| `dcat:dataset` | Katalog | zusätzlich für die Einträge, die als `dcat:Dataset` typisiert sind | 175 |
| `dcat:keyword` | Katalog | Schlagworte | 6 |
| `dcat:landingPage` | Eintrag, Katalog | URL der Ressource | 277 |
| `dcat:resource` | Katalog | jeder Eintrag des Katalogs | 275 |
| `dcat:theme` | Eintrag | der Entzugs- bzw. Sammlungskontext als SKOS-Begriff | 962 |
| `dcat:version` | Katalog | Version des Katalogs | 1 |
| `dct:creator` | Katalog | die Mitglieder der TWG, per ORCID wo vorhanden | 11 |
| `dct:description` | Eintrag, Katalog, Quelle | Beschreibung, je einmal `@de` und `@en` | 553 |
| `dct:identifier` | Eintrag, Begriff, Katalog | der sechsstellige Projektcode bzw. der Begriffs-Slug | 292 |
| `dct:isPartOf` | Eintrag | Rückverweis auf den Katalog | 277 |
| `dct:isReplacedBy` | zurückgezogener Begriff | die Begriffe, die einen abgelösten ersetzen | 4 |
| `dct:isVersionOf` | Katalog | der Zenodo-Concept-DOI | 1 |
| `dct:issued` | Katalog | Erstveröffentlichung | 1 |
| `dct:language` | Katalog | Sprachen des Katalogs | 2 |
| `dct:license` | Eintrag, Katalog | CC BY 4.0 | 276 |
| `dct:modified` | Katalog | Stand dieser Fassung | 1 |
| `dct:provenance` | Katalog | Hinweis zur Entstehung der englischen Beschreibungen | 2 |
| `dct:publisher` | Katalog | NFDI4Objects | 1 |
| `dct:replaces` | Katalog | die abgelöste Version | 1 |
| `dct:rights` | Katalog | Rechteangabe im Klartext | 1 |
| `dct:title` | Eintrag, Katalog | Bezeichnung, sprachmarkiert | 283 |
| `dct:type` | Eintrag | der redaktionelle Typ als SKOS-Begriff | 314 |
| `foaf:familyName` | Person | Nachname | 11 |
| `foaf:givenName` | Person | Vorname | 11 |
| `foaf:mbox` | Person | E-Mail-Adresse | 4 |
| `foaf:name` | Person, Organisation | Name | 12 |
| `owl:deprecated` | zurückgezogener Eintrag, zurückgezogener Begriff | markiert, was publiziert war und nicht mehr Teil des aktuellen Katalogs ist | 3 |
| `prov:endedAtTime` | Aktivität | der Stand der Daten, nicht der Zeitpunkt des Laufs — sonst wäre die Datei nach jedem Build verändert | 1 |
| `prov:used` | Aktivität | die redaktionelle Tabelle als Eingabe | 1 |
| `prov:wasAssociatedWith` | Aktivität | das Repository als Software-Agent | 1 |
| `prov:wasGeneratedBy` | Katalog | der Build, aus dem diese Datei stammt | 1 |
| `prov:wasRevisionOf` | Katalog | der DOI der Vorgängerversion | 1 |
| `rdf:type` | alle | Klasse des Knotens; Einträge tragen immer `dcat:Resource`, zusätzlich `dcat:Dataset`, wo der Typ das vorsieht | 487 |
| `rdfs:comment` | zurückgezogener Eintrag, Begriff, Person | Erklärung im Klartext, warum ein Knoten so aussieht, wie er aussieht | 6 |
| `rdfs:label` | Eintrag, Begriff, Aktivität | dieselbe Bezeichnung nochmals als `rdfs:label`, damit generische RDF-Browser etwas anzuzeigen haben | 308 |
| `skos:broadMatch` | Begriff | Verweis auf den in v1 abgelösten, weiter gefassten Begriff | 4 |
| `skos:definition` | Begriff | die Definition aus dem Definitionsblatt der Tabelle | 30 |
| `skos:hasTopConcept` | Begriffsschema | die Begriffe des Schemas | 15 |
| `skos:inScheme` | Begriff | Zuordnung zu Typen bzw. Kontexten | 15 |
| `skos:prefLabel` | Begriff, Begriffsschema | Vorzugsbezeichnung, zweisprachig | 36 |
| `vcard:fn` | Kontakt | Name der Ansprechpartnerin | 1 |
| `vcard:hasEmail` | Kontakt | E-Mail-Adresse | 1 |

## Zurückgezogene Einträge

Einträge, die einmal publiziert waren und nicht mehr Teil der Matrix sind, bleiben im Graphen: mit `owl:deprecated true`, `adms:status "withdrawn"` und einem `rdfs:comment`, der das erklärt. Eine persistente URI muss weiterhin auf etwas auflösen, das sich selbst erklärt — ein Verschwinden wäre ein 404 ohne Begründung.

- Dasselbe gilt für abgelöste Begriffe: der in v2 aufgeteilte Typ *Digitale Anwendungen* trägt `dct:isReplacedBy` auf seine vier Nachfolger.

## Validierung

Der Graph wird bei jedem Build gegen `config/shapes.ttl` geprüft. Die Shapes sind enger gefasst als DCAT-AP erlaubt, weil sie das prüfen sollen, was dieser Katalog über sich selbst zusagt. Lücken, die die Redaktion bewusst in Kauf nimmt — etwa ein Eintrag, dessen Link noch nicht bekannt ist — sind als `sh:Warning` deklariert: sie werden gemeldet, machen den Graphen aber nicht ungültig. Alles, was als Verstoß zählt, lässt den Build fehlschlagen.

- Der Graph ist ohne Endpoint abfragbar: siehe die [SPARQL-Seite](sparql.html).

