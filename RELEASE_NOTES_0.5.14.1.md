# PitBoss R3E 0.5.14.1

Hotfix für den Reiter "Adaptive KI" (0.5.14.0):

- **Leere Tabelle behoben**: Ein PySide6-TypeError (`QFont`-Konstruktor) brach die Tabellen-Aktualisierung nach den Spalten Strecke/Klasse ab - die Tabelle blieb praktisch leer. Die KI-Empfehlungen (alle 26 Strecke/Klasse-Kombinationen mit Daten) erscheinen jetzt vollständig.
- **Klassennamen behoben**: Im ausgelieferten Build (PyInstaller) lagen die Namensdateien unter `_internal`, weshalb nur "Klasse <ID>" statt der Klarnamen (z. B. "Mazda MX-5 Cup") angezeigt wurde. Gesucht wird jetzt neben der EXE, im `_MEIPASS`-Ordner und im Skript-Ordner.

Keine weiteren Änderungen. Alle Selbsttests und Unit-Tests grün.
