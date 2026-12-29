# Serien-Anlernen (0.3.0)

**Ziel:** Viele Folgenkarten einer Serie ohne Tipparbeit pro Karte anlegen.

**Ablauf:** Serie wählen, Folgentitel einfügen (einer pro Zeile), Karten der Reihe nach auflegen.
Der Dialog zeigt die nächste Folge und springt nach jeder Karte weiter.

**Regeln**
- Der gewählte Leser spielt nichts, solange der Dialog auf Karten wartet. Andere Leser spielen normal.
- Jede Karte wird sofort gespeichert.
- Folgen, die in der Serie schon eine Karte haben, werden übersprungen.
- Schon vergebene Karte: überschreiben, andere Karte nehmen oder beenden.
- Zwei Minuten ohne Karte: weitermachen, Folge überspringen oder beenden.
- Die zuletzt gespeicherte Karte wird ignoriert, wenn sie noch einmal erkannt wird.

**Ansätze:** Gewählt ist der Live-Dialog. Verworfen: erst alle Karten auflegen, dann die Liste
einfügen. Das ist einfacher, aber eine vertauschte Karte verschiebt unbemerkt alle folgenden.

**Nicht enthalten:** Probehören, Anlernen von Playlist-Karten.
