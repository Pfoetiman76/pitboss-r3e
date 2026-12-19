# Release 0.5.10

## Neu: Setup-Coach-Strategie auf der VR-Tafel

- `coach_strategy.py` (neu): pollt `r3e-coach-pitstop.json` des R3E Setup-Coach (ab Coach 1.0.0.1). Pfadsuche: Home -> %LOCALAPPDATA%\R3E-Setup-Coach -> App-Ordner; Alterspruefung ueber ts (20 s = Coach aus).
- `CoachStrategyWindow`: neues Overlay "Setup-Coach Strategie" (Menue: Overlays) mit Runde, Tankmenge, Reifenempfehlung, Verschleiss je Ecke, Verbrauch und Begruendungen. Der VR-Spiegel (Monitor 1:1) nimmt die Tafel automatisch mit in die VR.
- TTS: Das announce-Feld des Coach (z. B. "Motor ausschalten") wird je Strategie-Update einmal vorgelesen - nur wenn TTS verfuegbar und auto_read an.
- `test_coach_strategy.py` (neu): 12 Tests (pytest + Direktaufruf).
- APP_VERSION von 0.4.4.4 auf 0.5.10 korrigiert (stand seit v0.4.4.4 still).

## Voraussetzung
R3E Setup-Coach 1.0.0.1 oder neuer (JSON-Handoff) parallel laufen lassen - am besten mit Pitstop-Reiter offen.

## Tests
- `python coach_strategy.py` -> SELTEST OK (16 Pruefungen)
- `python test_coach_strategy.py` -> 12/12 OK

(Diese Datei dient zusaetzlich als Release-Trigger, da eine reine Branch-Anlegung per API kein Push-Event erzeugt.)
