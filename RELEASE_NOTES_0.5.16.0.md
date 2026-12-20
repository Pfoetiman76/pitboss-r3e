# Release Notes 0.5.16.0

- **Reifendruck in kPa** wie im Spiel: Reifen-HUD (Fußzeile je Rad) und Session-Report zeigen kPa statt bar
- **Bremsplatten-Warnung entdramatisiert:** R3E meldet tire_flatspot schon bei harmlosem Blockieren. Ein Reifen gilt erst ab deutlichem Gripverlust (grip_fract ≥ 0.25) als beschädigt — erst dann erscheinen "Reifenschaden – sofort Box" im Schadens-Panel und die rote BREMSPLATTE-Warnung im Reifen-HUD. Darunter wird nur "leicht" angezeigt
- APP_VERSION 0.5.16.0 (enthält außerdem Titel-Hinweis "AI modified" und den PayPal-Spende-Menüeintrag aus den bisher unveröffentlichten PRs)
