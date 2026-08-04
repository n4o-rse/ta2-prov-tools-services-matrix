# Version 1 — eingefroren

Dieser Ordner enthält Version 1 des Katalogs **exakt so, wie sie publiziert
wurde**. Er wird nicht neu gebaut und nicht angepasst.

- Zenodo (Version 1): <https://doi.org/10.5281/zenodo.17151595>
- Zenodo (alle Versionen): <https://doi.org/10.5281/zenodo.17151594>
- Git-Tag: `v1.0.0`

Der Grund für das Einfrieren ist einfach: die Dateien sind zitiert. Sie durch
die v2-Pipeline laufen zu lassen würde sie mit hoher Wahrscheinlichkeit
verändern (andere Spaltennamen, andere Normalisierung, anderes RDF-Modell) und
damit den Bezug zwischen DOI und Inhalt kappen.

Was aus v1 weiterlebt, lebt an anderer Stelle weiter:

- die 224 Identifier stehen in `data/id_registry.csv` mit `first_version: v1`;
- der eine in v2 entfallene Eintrag (`QDSZAZ`) ist dort als `deprecated`
  geführt und im v2-Graphen mit `owl:deprecated true` erklärt;
- `reports/diff_v1_v2.md` sagt vollständig, was sich geändert hat.

Der Inhalt dieses Ordners entspricht dem Repository-Stand vom 20.06.2025:
`dist/`, `documents/`, `notebook/`, `src/` sowie die damalige `README.md` und
`CITATION.cff`.
