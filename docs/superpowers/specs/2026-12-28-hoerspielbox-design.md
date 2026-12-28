# Hörspielbox – Design

**Zweck:** Kinder halten eine NFC-Karte an einen Leser, ein Echo spielt das passende Hörspiel.
Eltern pflegen alles in der Oberfläche von Home Assistant.

## Ansätze
- **A: Menü im Options Flow (gewählt).** Bleibt mit vielen Karten übersichtlich.
- B: Config Subentries. Jede Karte direkt sichtbar, aber lange Listen.

## Verhalten
- Ein Config Entry, ein gemeinsamer Ziel-Echo für alle Leser.
- Nur `tag_scanned`-Events der ausgewählten ESPHome-Geräte zählen.
- Entprellen: Dieselbe Karte wie beim letzten Scan wird ignoriert, solange zwischen zwei
  Erkennungen weniger als N Sekunden liegen (Standard 5, 0 = aus). Jede Erkennung verlängert
  das Fenster, damit eine wackelnde Karte nicht neu startet. Eine andere Karte wirkt sofort.
- Folgenkarte: `{folge}` in der Satzvorlage ersetzen, `media_player.play_media` mit
  `media_content_type: custom` auf dem Ziel-Echo.
- Echo-Karte: wechselt nur das Ziel. Laufendes bleibt unberührt.
- Unbekannte Karte: merken (höchstens 50, neueste zuerst), Benachrichtigung in HA.
- Kein Ziel, Echo fehlt oder nicht verfügbar, Aufruf schlägt fehl: Benachrichtigung statt Absturz.
- Ziel-Echo und unbekannte Karten liegen in einem `Store` und überstehen Neustarts.
- Echos werden über die ID der Entity Registry gespeichert, Umbenennen schadet daher nicht.
- Die select-Entity bietet alle aktiven `media_player` von `alexa_media` an.

## Pflege
- Config Flow: Lesegeräte, Entprellzeit.
- Options Flow: Unbekannte Karten, Serien, Folgenkarten, Echo-Karten, Einstellungen.
  Jede Änderung wird sofort gespeichert, danach erscheint wieder das Menü.
- Vorlagen müssen `{folge}` enthalten. Benutzte Serien sind nicht löschbar. Eine Karte hat
  genau eine Bedeutung.

## Grenzen
- Alexa Media Player meldet nicht, ob Alexa das Album gefunden hat.
- Nicht enthalten: Laufendes umziehen, Ansagen am Echo.
- Keine Zugangsdaten oder persönlichen Entity-IDs im Repo.
- Mindestversion Home Assistant 2026.10.

## Erweiterung 0.2

- Jeder Leser hat eigenes Ziel, eigene select-Entity und eigenes Entprellen. Dies ersetzt den
  gemeinsamen Ziel-Echo oben. Serien und Karten gelten für alle Leser.
- Playlist-Karte: eine Serie, mehrere Folgen, Modus „der Reihe nach“ oder „zufällig“. Ein Scan
  spielt genau eine Folge.
- Gespeichert wird je Leser und Karte der zuletzt gestartete Titel statt einer Nummer, damit
  Änderungen an der Liste die Position nicht verschieben. Fehlt der Titel, beginnt die Liste vorn.
- Daten aus 0.1 werden übernommen (Config Entry 1.2, Store Version 2).
