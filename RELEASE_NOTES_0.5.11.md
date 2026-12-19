# Release 0.5.11 (Fix)

## 0.5.10 war defekt
Die Installationsdatei 0.5.10 enthielt eine bei ~64 KB abgeschnittene main.py: Die App startete nicht (kein Fenster, kein Log, Exit-Code 0), weil die Main-Klasse und der Programmstart im Build fehlten. Ursache war ein Abbruch beim Datei-Transfer beim Push von PR #130, dessen Ende zufällig mitten in einem Kommentar lag und dadurch syntaktisch gültig blieb.

## 0.5.11
- main.py vollständig (578.612 Bytes, per Git-Blob-SHA verifiziert)
- Inhalt: 0.4.4.4-Stand + Setup-Coach-Handoff (VR-Tafel mit Tank-/Reifen-Empfehlung, TTS-Ansage "Motor ausschalten" bei der Boxeneinfahrt, Menüeintrag "Setup-Coach Strategie")
- Diese Datei dient zusätzlich als Release-Trigger.
