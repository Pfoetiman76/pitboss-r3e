# PitBoss R3E 0.5.16.4

## Adaptive KI: Datei auch ohne .xml-Endung

- FIX Bei manchen R3E-Installationen heißt die Datei nur "aiadaptation" (ohne .xml-Endung) - PitBoss fand sie bisher nicht, der Reiter blieb leer
- Gesucht und geladen wird jetzt aiadaptation.xml ODER aiadaptation (ohne Endung), überall: Auto-Suche, Pfad-Auflösung, manueller Ordner
