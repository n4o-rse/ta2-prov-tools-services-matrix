# Was im Google-Sheet nachzutragen ist

Automatisch erzeugt von `py/build_data.py`. Die Pipeline ändert das
Tabellenblatt nie selbst — alles hier ist ein Vorschlag an die
Redaktion. Nichts davon blockiert den Build.

## Inhaltliche Lücken

- `MZ5VWG` — **DocQuest** hat keine URL (Zeile 239). Der Eintrag wird ohne Link veröffentlicht.
- `V0UTIW` — **International Standard Name Identifier (ISNI)** hat keinen Kontext markiert (Zeile 261).
- `O601JD` — **Wissenschaftliche Kommunikationsinfrastruktur (WissKI)** hat keinen Kontext markiert (Zeile 266).

## Datenpflege

- 26 URL-Zellen haben führende oder folgende Leerzeichen. Die Pipeline entfernt sie, sauberer wäre es im Sheet (Details in `reports/build.log`).
- 34 Markierungen sind ein großes **X** statt **x**. Wird toleriert, aber uneinheitlich.

