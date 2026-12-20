# PitBoss R3E 0.5.15.0

Der Reiter "Adaptive KI" bekommt Unterpunkte wie der Coach:

- **Tabelle**: bisherige Übersicht aller Strecke/Klasse-Kombinationen unverändert.
- **Grafiken** (neu): visuelle Auswertung der KI-Adaption - Statistik-Karten (Kombinationen, fair ableitbar, schneller als alle gemessenen KI-Werte, Ø-Empfehlung), sortiertes Balkendiagramm der empfohlenen KI-Stärken (grün = fair interpoliert, gelb/rot = Schätzung, rote Linie = Spiel-Max 120) sowie eine Detailansicht pro Kombination: "KI-Stärke vs. Ø-Rundenzeit" mit deinen gemessenen KI-Punkten und deiner Bestzeit als Linie + "Deine Top-10-Rundenzeiten". Tooltips zeigen genaue Werte.

Technik: Charts werden direkt mit QPainter gezeichnet (kein QtCharts, keine neue Abhängigkeit), aktualisiert im 3-Sekunden-Takt wie die Tabelle.
