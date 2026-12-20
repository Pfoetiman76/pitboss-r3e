# Release Notes 0.5.12.0

## Setup-Coach-Handoff an Coach 1.1.0.2 angeglichen

- **Pflichtbox auf der Coach-Tafel**: PitBoss zeigt jetzt eine eigene Zeile
  "Pflichtbox", wenn der Setup-Coach einen Pflichtboxenstop meldet
  (neues Handoff-Feld `mandatory_pitstop`, Coach 1.1.0.2). Farblich
  hervorgehoben wie die Reifen-Empfehlung.
- **Sprit-Zeile wie im Coach-Pitstop-Reiter**: "Rest / Kapazität"
  (z. B. "12.4 / 120 l") statt nur Restmenge.
- Abwärtskompatibel: ältere Coach-Versionen ohne das Feld laufen unverändert.
- Tests: 14/14 grün (2 neue), Selftest 16 Prüfungen OK.
- main.py per Git-Blob-SHA verifiziert (581.794 Bytes, vollständig).
