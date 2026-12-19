# PitBoss R3E 0.5.11.2

Live-Feedback aus dem ersten VR-Rennen mit 0.5.11.1 – drei Fixes.

## 1. TTS-Ansage beim echten Stopp
- **Behoben**: In 0.5.11.1 blieb die Ansage komplett stumm, weil das TTS-Gate nur das unzuverlässige R3E-Flag `in_pits` abfragte. Jetzt gleiche Erkennung wie das Pit-Overlay (`in_pits` ODER `pit_state` 2/3).
- Die Ansage kommt jetzt erst beim **echten Stopp** (du stehst in der Box oder fährst < 5 km/h in der Gasse) – nicht beim Drive-Through, nicht beim Rennstart.
- **Einmal pro Boxenbesuch.** Ohne Coach-Empfehlung trotzdem: „Boxenstopp: Motor ausschalten“.

## 2. „Platte Reifen“ waren Bremsplatten
RaceRooms `tire_flatspot` meldet eine **Bremsplatte** durch Blockieren, keinen platten Reifen. Alle Anzeigen umetikettiert: Overlay „REIFEN PLATT“ → „BREMSPLATTE“, Rahmen-Warnung „FLAT“ → „PLATTE“, Schadens-Overlay und Report entsprechend.

## 3. VR-Anordnen robuster
- Im Anordnen-Modus (F4) werden Tasten jetzt alle 25 ms statt 60 ms abgefragt – kurze Tastendriffe gehen nicht mehr verloren.
- **Taste gedrückt halten = kontinuierliche Bewegung** (nach 350 ms alle 70 ms ein Schritt). Leertaste (Overlay-Wechsel) wiederholt bewusst nicht.
