# Hörspielbox für Home Assistant

Kinder halten eine NFC-Karte an einen Leser, und ein Echo spielt das passende Hörspiel von
Amazon Music. Eine zweite Kartensorte legt fest, welcher Echo spielt.

*English: scan an NFC card to play an audio drama on an Amazon Echo. The user interface is
available in German and English.*

## Voraussetzungen

- Home Assistant 2026.10 oder neuer
- [Alexa Media Player](https://github.com/alandtse/alexa_media_player), eingerichtet
- ESP32, PN532-Modul und NFC-Karten oder -Aufkleber
- Amazon Music auf dem Alexa-Konto

Prüfe zuerst, ob dein Satz funktioniert. Unter **Entwicklerwerkzeuge > Aktionen**:

```yaml
action: media_player.play_media
target:
  entity_id: media_player.dein_echo
data:
  media_content_type: custom
  media_content_id: spiele Blaze und die Monstermaschinen das Album FOLGENTITEL
```

## Leser bauen

### Verdrahtung

| PN532 | ESP32 |
|---|---|
| VCC | 3V3 |
| GND | GND |
| SDA | GPIO21 |
| SCL | GPIO22 |

Stelle das PN532-Modul auf **I2C**. Beim verbreiteten roten Modul (V3) heißt das: Schalter 1
auf ON, Schalter 2 auf OFF. Maßgeblich ist der Aufdruck auf deinem Modul. Trenne vorher die
Stromversorgung.

### ESPHome

1. Übernimm [`esphome/hoerspielbox-leser.yaml`](esphome/hoerspielbox-leser.yaml).
2. Trage deine Werte in `secrets.yaml` ein, Vorlage:
   [`esphome/secrets.example.yaml`](esphome/secrets.example.yaml).
3. Spiele die Firmware auf und füge das gefundene Gerät in Home Assistant hinzu.

Findet das Protokoll kein I2C-Gerät unter `0x24`, prüfe SDA, SCL und die Schalter.

## Integration installieren

**Über HACS oder den Marketplace** (Nachfolger von HACS ab Home Assistant 2026.11):

1. Füge die Adresse dieses Repositorys als benutzerdefiniertes Repository vom Typ
   **Integration** hinzu. Der Marketplace braucht dafür eine Verbindung zu GitHub.
2. Installiere **Hörspielbox** und starte Home Assistant neu.

**Von Hand:** Kopiere `custom_components/hoerspielbox` nach `/config/custom_components/` und
starte Home Assistant neu.

Danach: **Einstellungen > Geräte & Dienste > Integration hinzufügen > Hörspielbox**, und
wähle deine Lesegeräte.

## Einrichten

Alles Weitere steht unter **Hörspielbox > Konfigurieren**. Jede Änderung gilt sofort.

1. **Serien:** Name und Satzvorlage anlegen. `{folge}` wird durch den Folgentitel ersetzt.
   Beispiele:
   - `spiele Blaze und die Monstermaschinen das Album {folge}`
   - `spiele Paw Patrol das Album {folge}`
2. **Karte scannen:** Halte eine neue Karte an den Leser. Es erscheint eine Benachrichtigung.
3. **Unbekannte Karten zuordnen:** Wähle die Karte und ihre Verwendung.

| Kartenart | Wirkung |
|---|---|
| Folgenkarte | Spielt immer dieselbe Folge. |
| Playlist-Karte | Spielt pro Scan eine Folge aus einer Liste, der Reihe nach oder zufällig. |
| Echo-Karte | Wählt den Echo für den Leser, an den sie gehalten wird. |

## Verhalten

- Jeder Leser hat einen eigenen Ziel-Echo, z. B. für mehrere Kinderzimmer. Er bleibt auch nach
  einem Neustart gewählt und lässt sich auch über die Entität **Ziel-Echo** des Lesers wählen.
- Serien und Karten gelten für alle Leser.
- Eine Echo-Karte wechselt nur das Ziel. Was gerade läuft, läuft auf dem alten Echo weiter.
- Dieselbe Karte wird nach der letzten Erkennung 5 Sekunden ignoriert (einstellbar, 0 = aus).
  Danach startet sie die Folge erneut. Eine andere Karte wirkt sofort.
- **Playlist der Reihe nach:** Jeder Leser merkt sich seine eigene Position, auch nach einem
  Neustart. Nach der letzten Folge geht es von vorn los. Konnte eine Folge nicht gestartet
  werden, wird sie nicht übersprungen.
- **Playlist zufällig:** Dieselbe Folge kommt nicht zweimal hintereinander.
- Nach dem Ende einer Folge startet nichts automatisch.
- Scans nicht ausgewählter Geräte werden ignoriert.
- Gemerkt werden die letzten 50 unbekannten Karten.

## Fehlersuche

| Problem | Ursache und Lösung |
|---|---|
| Alexa spielt das falsche oder gar kein Album | Passe Satzvorlage oder Folgentitel an. Alexa Media Player meldet nicht, ob Alexa etwas gefunden hat, daher erscheint kein Fehler. |
| Karte bewirkt nichts | Prüfe unter **Lesegeräte und Entprellzeit**, ob der Leser ausgewählt ist. |
| „Der Echo … ist gerade nicht verfügbar“ | Prüfe das Gerät und die Anmeldung von Alexa Media Player. |

## Update von 0.1

Serien, Karten und unbekannte Karten bleiben erhalten. Der bisherige Ziel-Echo gilt zunächst für
alle Leser. Die bisherige Entität gehört danach zum ersten Leser und behält ihre Entity-ID.
Ein Zurückwechseln auf 0.1 ist nicht vorgesehen, erstelle vorher ein Backup.

## Entwicklung

```bash
python3.14 -m venv .venv && . .venv/bin/activate
pip install -r requirements_test.txt ruff
pytest && ruff check .
```

HACS und der Marketplace verlangen ein öffentliches Repository mit Beschreibung und Topics.

## Lizenz

MIT, siehe [LICENSE](LICENSE). Kein Produkt von Amazon oder Home Assistant.
