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

Entschieden:

- Ein Scan spielt genau eine Folge. Danach startet nichts automatisch.
- Eine Liste enthält nur Folgen einer Serie.
- Jeder Leser merkt sich pro Karte seine eigene Position. Das setzt die eigenen Ziele pro
  Lesegerät voraus, die deshalb zuerst kommen.
