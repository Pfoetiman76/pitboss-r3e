# PitBoss R3E 0.5.15.1

Hotfix: PitBoss 0.5.15.0 startete nicht (Import-Fehler QRectF aus dem neuen Grafiken-Modul).

- QRectF-Import korrigiert (liegt in QtCore, nicht QtGui) - der Unterpunkt "Grafiken" im Reiter "Adaptive KI" funktioniert jetzt.
- Zusätzlicher Fehlerschutz: Sollte das Grafik-Modul künftig ein Problem haben, startet PitBoss trotzdem - es fehlt dann nur der Grafiken-Unterpunkt, alles andere läuft weiter.

Wichtig für das Update von 0.5.15.0: Da diese Version nicht startet, den Installer bitte MANUELL von der Releases-Seite herunterladen und installieren.
