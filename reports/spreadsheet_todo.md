# Was im Google-Sheet nachzutragen ist

Automatisch erzeugt von `py/build_data.py`. Die Pipeline ändert das
Tabellenblatt nie selbst — alles hier ist ein Vorschlag an die
Redaktion. Nichts davon blockiert den Build.

## IDs ins Sheet übertragen

Bequemer als einzeln: `reports/id_column.csv` enthält die komplette Spalte in Zeilenreihenfolge. Zelle A2 des Blatts **Matrix V2** anklicken und die 276 Werte in einem Rutsch einfügen.

## Definitionen ergänzen

- Blatt **Definitionen**: Zeile für **Terminologien** fehlt vollständig. Benötigt werden `Spaltenüberschrift` = `Terminologien`, `Colum Titel` = `Terminologies`, `Definition_de`, `Definition_en`, `Feldtyp` = `Boolean`.

## Schreibweisen vereinheitlichen

- `Recherche und Ressource` (Definitionen) und `Recherche und Ressourcen` (Matrix) meinen denselben Begriff. Verbindlich ist **Recherche und Ressourcen**.
- `Secret/Sacred Objects` (Definitionen) und `Secret / Sacred Objects` (Matrix) meinen denselben Begriff. Verbindlich ist **Secret/Sacred Objects**.
- `Naturkunde/Naturwissenschaft` (Definitionen) und `Naturkunde / Naturwissenschaft` (Matrix) meinen denselben Begriff. Verbindlich ist **Naturkunde/Naturwissenschaft**.

## Inhaltliche Lücken

- `SRM7R8` — **Biodiversity Heritage Library** hat ein Leerzeichen mitten in der URL (`https://www. biodiversitylibrary.org/`, Zeile 229). Die Zeile wird ohne Link veröffentlicht, bis das korrigiert ist.
- `MZ5VWG` — **DocQuest** hat keine gültige URL (Zelle enthält `?`, Zeile 239).
- `V0UTIW` — **International Standard Name Identifier (ISNI)** hat keinen Kontext markiert (Zeile 261).
- `O601JD` — **Wissenschaftliche Kommunikationsinfrastruktur (WissKI)** hat keinen Kontext markiert (Zeile 266).

## Mögliche Dubletten

- Gleiche URL bei WC3QKD, W3PG9C (Zeilen 83, 132): https://www.museen-brandenburg.de/themen/provenienzforschung/handreichung-kultur
- Gleiche Bezeichnung bei L5A6H9, MSRCHE (Zeilen 67, 267): museum-digital

## Datenpflege

- 26 URL-Zellen haben führende oder folgende Leerzeichen. Die Pipeline entfernt sie, sauberer wäre es im Sheet (Details in `reports/build.log`).
- 35 Markierungen sind ein großes **X** statt **x**. Wird toleriert, aber uneinheitlich.

