# PitBoss R3E 0.5.16.3

## Adaptive KI: klare Ursachen-Meldung statt Sammeltext

- Wenn keine Daten geladen werden, sagt die Info-Zeile jetzt die genaue Ursache:
  - "Keine aiadaptation.xml in: <Pfad>" - wenn ein (manueller) Ordner gesetzt ist, aber die Datei dort nicht liegt
  - "aiadaptation.xml gefunden, aber ohne Messdaten" - R3E schreibt erst nach Rennen gegen die KI Werte hinein
  - nur bei leerem Feld: die automatisch durchsuchten Pfade
- Reicht fuer Fern-Diagnose: die eine Zeile Info-Text genuegt
