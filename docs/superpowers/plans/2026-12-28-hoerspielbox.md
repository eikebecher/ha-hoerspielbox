# Hörspielbox Implementation Plan

**Goal:** NFC-Karten starten Hörspiele auf dem gewählten Echo.
**Architecture:** `HoerspielboxManager` verarbeitet Scans und liest `entry.options` live, Laufzeitdaten
liegen in einem `Store`. Options Flow und select-Entity greifen auf den Manager zu.
**Tech Stack:** Home Assistant 2026.10+, Python 3.14, pytest-homeassistant-custom-component.
**Spec:** `docs/superpowers/specs/2026-12-28-hoerspielbox-design.md`

## Review Focus
- Echo wird in HA umbenannt: Karte funktioniert weiter.
- Karte flattert am Leser: Folge startet nicht neu.
- Geschweifte Klammern in Titel oder Vorlage: kein Fehler.
- Alexa Media Player fehlt oder lädt später: Hinweis statt Absturz, Ziel bleibt erhalten.
- Serie wird gelöscht, während Karten sie benutzen: wird verhindert.

### Task 1: Kartenlogik
Dateien: `const.py`, `manager.py`, `__init__.py`, `manifest.json`; Test `tests/test_manager.py`
- [x] Tests: Satzbau, Zuordnung, Leser-Filter, Entprellen, Echo-Wechsel, unbekannte Karten, Neustart, Fehlerfälle
- [x] Implementieren, Tests grün

### Task 2: select-Entity
Datei: `select.py`; Test `tests/test_select.py`
- [x] Tests: Optionen, Auswahl, Wechsel per Karte, gleiche Namen
- [x] Implementieren, Tests grün

### Task 3: Config Flow und Options Flow
Dateien: `config_flow.py`, `translations/{de,en}.json`; Tests `tests/test_config_flow.py`, `tests/test_translations.py`
- [x] Tests: Anlegen, Ändern, Löschen, Prüfungen, unbekannte Karten zuordnen und verwerfen
- [x] Implementieren, Tests grün

### Task 4: Beilagen
Dateien: `README.md`, `esphome/`, `hacs.json`, `brand/`, `LICENSE`, `.github/workflows/`
- [x] `esphome config`, `hassfest` und `ruff` ohne Fehler
