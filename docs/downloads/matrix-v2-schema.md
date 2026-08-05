# Schema der Tabellen- und JSON-Ausgabe

Was in welcher Spalte steht — für alle, die `matrix-v2.csv` oder `matrix-v2.json` weiterverarbeiten.

> Diese Datei wird von `py/build_model_docs.py` erzeugt. Änderungen hier gehen beim nächsten Build verloren.

## Überblick

Beide Dateien enthalten dieselben 275 Einträge und werden im selben Schritt aus der redaktionellen Tabelle erzeugt. Die CSV ist flach und für Tabellenwerkzeuge gedacht, die JSON ist selbstbeschreibend und trägt die Begriffe mit Bezeichnung, URI und Definition bei sich.

| Datei | Format | Zeilen bzw. Einträge |
|---|---|---|
| `dist/matrix-v2.csv` | CSV, UTF-8, LF, alle Felder in Anführungszeichen | 275 |
| `dist/matrix-v2.json` | JSON, UTF-8, LF, eingerückt | 275 |
| `dist/matrix-v2.ttl` | RDF Turtle | 4 672 Tripel |

## CSV — Textspalten

Die Kopfzeile trägt Slugs statt der deutschen Überschriften der Tabelle, weil diese Datei von Programmen gelesen wird. Die lesbaren Varianten stehen in der Excel-Ausgabe und im pronto-Export.

| Spalte | in der Tabelle | Inhalt | Beispiel |
|---|---|---|---|
| `id` | ID | Text, 6 Zeichen, `^[A-Z][A-Z0-9]{5}$` | JREAD3 |
| `label` | Bezeichnung | Text | Proveana |
| `description_de` | Beschreibung | Text (de) | Proveana ist die Datenbank des Deutschen Zentrums Kulturgutv… |
| `description_en` | Description | Text (en) | Proveana is the database of the German Center for Lost Cultu… |
| `url` | URL | URL, kann leer sein | https://www.proveana.de/de/start |

## CSV — Facettenspalten

Danach folgen 8 Typ- und 7 Kontextspalten. Jede enthält `x`, wenn die Facette zutrifft, sonst nichts. Ein Eintrag kann mehrere Typen und mehrere Kontexte haben.

| Spalte | Bezeichnung | Facette | Werte |
|---|---|---|---|
| `netzwerke-services` | Netzwerke und Services | Typ | `x` oder leer |
| `recherche-ressourcen` | Recherche und Ressourcen | Typ | `x` oder leer |
| `empfehlungen` | Empfehlungen | Typ | `x` oder leer |
| `terminologien` | Terminologien | Typ | `x` oder leer |
| `datenmodelle` | Datenmodelle | Typ | `x` oder leer |
| `tools` | Tools | Typ | `x` oder leer |
| `datenmanagement-systeme` | Datenmanagement-Systeme | Typ | `x` oder leer |
| `ethik` | Ethik | Typ | `x` oder leer |
| `koloniale-kontexte` | Kultur- und Sammlungsgut aus kolonialen Kontexten | Kontext | `x` oder leer |
| `ns-entzug` | NS-verfolgungsbedingt entzogenes Kulturgut | Kontext | `x` oder leer |
| `sbz-ddr` | Kulturgutentziehungen in SBZ und DDR | Kontext | `x` oder leer |
| `kriegsbedingt-verlagert` | Kriegsbedingt verlagertes Kulturgut | Kontext | `x` oder leer |
| `human-remains` | Human Remains | Kontext | `x` oder leer |
| `secret-sacred` | Secret / Sacred Objects | Kontext | `x` oder leer |
| `naturkunde` | Naturkunde / Naturwissenschaft | Kontext | `x` oder leer |

## JSON — Aufbau

Drei Blöcke: `meta` mit Angaben zur Datei, `vocabulary` mit beiden Facetten samt Definitionen, und `entries`. Jeder Begriff steht beim Eintrag vollständig — Slug, Bezeichnung in beiden Sprachen, URI und ob er provisorisch ist. Ein Konsument, der nur die Booleschen Werte der CSV braucht, kann sie daraus ableiten; umgekehrt ginge es nicht.

```json
{
  "meta": {
    "version": 2,
    "entries": 275,
    "…": "…"
  },
  "vocabulary": {
    "types": [
      "…"
    ],
    "contexts": [
      "…"
    ]
  },
  "entries": [
    {
      "id": "JREAD3",
      "uri": "https://w3id.org/n4o-metadata/prov-matrix/JREAD3",
      "label": "Proveana",
      "description": {
        "de": "…",
        "en": "…"
      },
      "url": "https://www.proveana.de/de/start",
      "types": [
        {
          "slug": "recherche-ressourcen",
          "label": {
            "de": "Recherche und Ressourcen",
            "en": "Research and Resources"
          },
          "uri": "http://www.wikidata.org/entity/Q135493136",
          "provisional": false
        }
      ],
      "contexts": [
        "…"
      ]
    }
  ]
}
```

## Was sich ändern darf und was nicht

Die `id` eines Eintrags ist dauerhaft: sie wird nie neu vergeben und wandert nicht. Bezeichnung, Beschreibung und URL können sich zwischen Versionen ändern. Ein Eintrag, der aus der Matrix verschwindet, taucht in CSV und JSON nicht mehr auf, behält seine URI aber im Graphen — dort mit `owl:deprecated`.

- Als Schlüssel eignet sich ausschließlich `id`, nie Bezeichnung oder URL.
- Neue Facettenspalten können hinzukommen; die Reihenfolge der Spalten ist nicht garantiert, die Kopfzeile ist maßgeblich.

