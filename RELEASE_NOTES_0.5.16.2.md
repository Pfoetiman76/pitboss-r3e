# PitBoss R3E 0.5.16.2

## Adaptive KI: robustere Ordner-Suche

- FIX Reiter "Adaptive KI" fand auf manchen PCs nichts (z. B. beim Kollege-Setup): die automatische Suche kannte nur %USERPROFILE%\Documents bzw. "Eigene Dateien" - auf Windows-Rechnern mit OneDrive-Umleitung oder verschobenem Documents-Ordner (Registry "Personal") lag der R3E-Ordner woanders
- Die Suche liest jetzt zuerst den echten Windows-Dokumente-Ordner aus der Registry (User Shell Folders), zusätzlich OneDrive-/Dokumente-Varianten als Fallback
- Findet PitBoss nichts, zeigt die Info-Zeile jetzt die durchsuchten Pfade - leichter zu diagnostizieren
