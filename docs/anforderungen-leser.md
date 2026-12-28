# Anforderungen: ESPHome-Software für den Hörspielbox-Leser

## Ziel
Der Leser meldet NFC-Karten an Home Assistant (`homeassistant.tag_scanned`) und piept, nachdem gesendet wurde. Die Integration `custom_components/hoerspielbox` bleibt unverändert.

## Zwei Varianten, gleiches Verhalten
| | Prototyp (jetzt) | Endgerät (später) |
|---|---|---|
| Board | AZ-Delivery ESP32-WROOM-32, Micro-USB | Elegoo ESP32, USB-C |
| Leser | RC522, SPI: CLK 18, MISO 19, MOSI 23, CS 5, RST 22 | PN532, I2C: SDA 21, SCL 22 |
| Summer | aktiv, GPIO25 | SFM-20B, GPIO25 |

- Gemeinsame Teile nur einmal definieren (ESPHome `packages`), je Variante eine YAML.
- Gerätename bleibt `hoerspielbox-leser` (Anzeigename "Hörspielbox Leser"). API-Schlüssel und Zugangsdaten aus der vorhandenen `secrets.yaml`, nichts davon ins Repo.

## Verhalten
1. Karte erkannt: warten, bis Home Assistant verbunden ist (`api.connected` mit `state_subscription_only: true`), höchstens 20 s.
2. Verbunden: Tag senden, danach ein kurzer Piepton (ca. 200 ms).
3. Nicht verbunden nach 20 s: nichts senden, kein Erfolgston.
4. Liegt die Karte weiter auf, wird nicht erneut gesendet.

## Zwei Betriebsarten, eine Firmware
- **Akku:** Strom nur, solange die Platte gedrückt ist. Jeder Druck ist ein Kaltstart, die Karte liegt dabei schon auf. Sie muss beim Start erkannt werden.
- **USB:** Dauerbetrieb, Karte nur auflegen.
- Kein Deep Sleep, keine LED, kein Abschalt-Timer.

## Startzeit
- Ziel: so kurz wie möglich, erwartet 3 bis 6 s vom Einschalten bis zum Ton.
- `wifi: fast_connect: true`, `power_save_mode: none`; optional `manual_ip`.

## Abnahme am Prototyp
- Karte auflegen, dann USB einstecken: Tag kommt in Home Assistant an, danach Ton. Zeit messen.
- Im Dauerbetrieb: zwei verschiedene Karten nacheinander funktionieren.
- Ohne erreichbares Home Assistant: kein Erfolgston.
- `esphome config` und `esphome compile` laufen für beide Varianten fehlerfrei.

## Vorhandener Batterie-Entwurf im Repo
`esphome/hoerspielbox-leser-batterie.yaml` setzt **andere Hardware** voraus (Deep Sleep, Taster an GPIO33, MOSFET für den PN532). Die neue Box trennt den Strom komplett über den Mikroschalter.

- Deep Sleep, Wake-Pin und MOSFET nicht übernehmen.
- Prüfen, was sich für eine schnellere Startzeit wiederverwenden lässt (`pending_tag`, `api.on_client_synced`, `api.outgoing_connection`).
- Den Abschnitt "Batteriebetrieb" im README an die neue Hardware anpassen. Vor dem Löschen der alten Datei nachfragen.
