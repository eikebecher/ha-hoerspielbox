# Backlog

Ideen für spätere Versionen. Noch nicht eingeplant oder entworfen.

## Eigener Ziel-Echo pro Lesegerät

Mehrere Leser, z. B. einer pro Kinderzimmer, spielen auf unterschiedlichen Echos.

- Heute teilen sich alle Leser ein Ziel.
- Jeder Leser braucht ein eigenes gespeichertes Ziel und eine eigene select-Entity.
- Eine Echo-Karte ändert nur das Ziel des Lesers, an den sie gehalten wird.
- Serien und Karten gelten weiter für alle Leser.
- Das Entprellen muss pro Leser gelten, damit sich zwei Zimmer nicht beeinflussen.
- Das bisherige gemeinsame Ziel wird beim Update für jeden Leser übernommen.

## Zufalls- und Playlist-Karten

Eine Karte steht für eine Liste von Folgen statt für eine einzelne.

- **Zufall:** Jeder Scan spielt eine zufällige Folge der Liste, möglichst nicht zweimal
  hintereinander dieselbe.
- **Feste Reihenfolge:** Jeder Scan spielt die nächste Folge, nach der letzten geht es von vorn
  los. Die Position übersteht einen Neustart.

Offen:

- Soll nach dem Ende einer Folge automatisch die nächste starten? Dafür müsste die Integration
  das Ende zuverlässig erkennen. Ob Alexa Media Player das hergibt, ist zu prüfen.
- Darf eine Liste Folgen aus mehreren Serien mischen?
- Mit eigenen Zielen pro Leser: eine Position pro Karte oder pro Karte und Leser?
