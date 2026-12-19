# PitBoss R3E 0.5.11.1

Hotfix auf 0.5.11.

## Behoben
- **TTS-Dauerschleife im Rennen behoben**: Bis 0.5.11 wiederholte PitBoss die Ansage „Boxenstopp: Motor ausschalten“ im Sekundentakt, sobald der Setup-Coach Tanken oder Reifenwechsel empfahl (die Ansage hing an jedem 1-Hz-Update des Coach). Jetzt spricht PitBoss nur noch beim **Einfahren in die Boxengasse** – genau einmal pro Boxenbesuch, beim nächsten Stopp wieder.
- Außerhalb der Boxengasse bleibt es still; die Strategie-Tafel (VR + Monitor) läuft unverändert weiter.

## Technisch
- `CoachStrategyWindow`: Ansage nur bei `in_pits`, Flag `_announced_pit` pro Boxenbesuch, Reset beim Verlassen.
- Versionsnummer wieder vierstellig: **0.5.11.1**.
- main.py per Git-Blob-SHA verifiziert (lokal == GitHub).
