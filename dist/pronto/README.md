# pronto-Export — Version 2

Diese Dateien werden aus dem Repository generiert (`python py/main.py pronto`)
und sind für die Anwendung unter
<https://tools.wissenschaftliche-sammlungen.de/pronto/> bestimmt.
Bitte nicht von Hand bearbeiten — Änderungen gehen beim nächsten Build
verloren; Korrekturen gehören ins Google-Sheet bzw. in `config/columns.yaml`.

## Dateien

| Datei | Zweck |
|---|---|
| `data.csv` | die Einträge, mit deutschen Anzeige-Headern |
| `columns.json` | welche Spalte zu welcher Filtergruppe gehört |
| `definitions.csv` | Definitionen im bisherigen 3-Spalten-Format |
| `definitions.json` | dieselben Definitionen zweisprachig |

## Was sich gegenüber v1 geändert hat

**1. Die Typen sind von 4 auf 8 gewachsen.** „Digitale Anwendungen“ wurde aufgeteilt:

- **Digitale Anwendungen** → Terminologien, Datenmodelle, Tools, Datenmanagement-Systeme
- neu hinzugekommen: **Ethik**

**2. Es gibt eine neue Spalte `Description`** mit der englischen Beschreibung,
direkt hinter `Beschreibung`.

**3. Die Kontexte sind unverändert** (7 Stück, gleiche Bezeichnungen).

## Was das für den Code bedeutet

Die bisherige Zuordnung der Filtergruppen läuft über feste Spaltenindizes:

```js
// v1 — bricht mit diesen Daten
const isBinary = index >= 3 && index <= 16;
if (index >= 3 && index < 7)  groupedHeaders['Typ'].headers.push(header);
else if (index >= 7 && index <= 13) groupedHeaders['Kontext'].headers.push(header);
```

Weil eine Spalte dazugekommen ist und die Typen jetzt 8 statt 4 sind,
landen damit Kontexte in der Gruppe „Typ“. Statt die Zahlen anzupassen — was
beim nächsten neuen Typ wieder fällig wäre — lässt sich die Zuordnung aus
`columns.json` lesen:

```js
// v2 — die Gruppen kommen aus den Daten
const cfg = await (await fetch('columns.json')).json();
this.groupedHeaders = {
  'Typ':     { headers: cfg.groups['Typ'] },
  'Kontext': { headers: cfg.groups['Kontext'] }
};
const binary = new Set([...cfg.groups['Typ'], ...cfg.groups['Kontext']]);
this.headers.forEach(h => {
  this.columnConfig[h] = { isBinary: binary.has(h),
                           includeInSearch: !binary.has(h) };
});
```

## Zweite Empfehlung: die ID als Anker verwenden

Die Permalinks werden bisher aus einem Hash von Titel und URL gebildet:

```js
cardId(row) { return this.hashString((row[0]||'') + '|' + (row[2]||'')); }
```

Damit bricht jeder gespeicherte Link, sobald ein Titel korrigiert oder eine
URL aktualisiert wird — und beides passiert bei jeder Aktualisierung der
Matrix. Die erste Spalte enthält eine stabile, persistente ID (z. B. `JREAD3`),
die zugleich die w3id-URI des Eintrags bildet:

```
https://w3id.org/n4o-metadata/prov-matrix/JREAD3
```

Wenn `cardId` diese ID zurückgibt, bleiben Deep Links über Versionsgrenzen
hinweg gültig. Die IDs sind dafür gemacht: sie werden nie neu vergeben, und
Einträge, die aus der Matrix verschwinden, behalten ihre ID (sie sind im
RDF als `owl:deprecated` markiert, statt gelöscht zu werden).

Bisher wurde die ID-Spalte mit `slice(1)` verworfen. Sie ist in `data.csv`
weiterhin die erste Spalte; `columns.json` nennt sie unter `id_column`.

## Umfang

- 276 Einträge
- 20 Spalten (5 Textspalten, 8 Typen, 7 Kontexte)
- Markierung der Facetten weiterhin mit kleinem `x`

## Lizenz

Daten CC BY 4.0, Namensnennung: Mitglieder der TWG „Services and Tools for
Research Collections and Provenance Research“, NFDI4Objects.
