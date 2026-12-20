# v0.5.14.0 - Adaptive KI

## Neu: Reiter "Adaptive KI" (neben Coach)

RaceRoom lernt für jede Streckenvariante × Fahrzeugklasse, wie schnell du bist (aiadaptation.xml im R3E-User-Ordner). PitBoss zeigt daraus live abgeleitet:

- **Empfohlene KI-Stärke (80-120)** pro Kombination - die Stärke, bei der die KI ungefähr so schnell fährt wie du. Interpoliert zwischen den gemessenen KI-Werten, sonst lineare Schätzung, begrenzt auf den In-Game-Slider.
- **Tabelle** aller Kombinationen mit Strecken-/Klassennamen, deinen Top-Bestzeiten, den gemessenen KI-Ø-Rundenzeiten pro Stärke und der Empfehlung.
- **Live-Markierung** der aktuell gefahrenen Kombination; Infobereich mit Bestzeit, Empfehlung und aktuell aktiver adaptiver KI-Stärke (aiadaptationskill.txt).
- **R3E-Ordner einstellbar**: Standard automatisch gesucht (Dokumente\My Games\SimBin\RaceRoom Racing Experience\UserData\<Profil>), per Feld oder Ordner-Dialog überschreibbar - auch für andere Profile/Installationen. Gespeichert in adaptive_ai.json (Documents\PitBoss R3E). "Neu laden" nach einem Rennen.

## Intern

- adaptive_ai.py NEU (Qt-frei, wie coach_strategy.py): Parser (robust), ID-Namensauflösung (Layouts aus SectorTrainer.json, Klassen aus assets/r3e_names.json, ergänzt um Renault Clio Cup 14240), Empfehlungs-Logik, Selftest (32 Prüfungen).
- test_adaptive_ai.py NEU: 10 Tests (pytest + Direktaufruf), alle grün; gegen eine echte aiadaptation.xml verifiziert (26 Kombinationen).
- main.py: Reiter mit Pfadzeile, Navi-Button "ADAPTIVE KI", in der einfachen Ansicht sichtbar, 2-Hz-Refresh gedrosselt auf 3 s, APP_VERSION 0.5.14.0.
- BENUTZERHANDBUCH.md: neuer Abschnitt 5a.
