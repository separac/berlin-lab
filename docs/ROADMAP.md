# Roadmap

**Stand:** 2026-12-02 (zweite Überarbeitung) · **Status:** Reihenfolge und Gates festgelegt, Termine bewusst offen

## Wie diese Datei gelesen wird

Die Roadmap nennt pro Meilenstein **Ziel, Gate, Abbruch- oder Rückfallregel, Aufwand und Aufgaben-IDs**. Die Aufgaben selbst stehen nur im [Backlog](BACKLOG.md) (D-022), die Versuchsdesigns in [Experimente](EXPERIMENTS.md), die Risiken in [Risiken](RISKS.md).

**Gates (D-019):** Jedes Gate ist so formuliert, dass eine fremde Person ohne Rückfrage „bestanden“ oder „nicht bestanden“ sagen kann. Die Zahlen sind **Startwerte**. Nach der ersten Baseline (Ende M0) dürfen sie einmal begründet angepasst werden, danach nur noch über einen Eintrag in DECISIONS.md.

**Referenzgeräte (D-024):** iPhone 16 Pro, iPad Air M3 und vorläufig der Mac mini M4 mit 16 GB als Desktop. „iPhone“ in einem Gate heißt iPhone 16 Pro. Das sind Mindestgeräte: Neuere Modelle müssen die Gates ebenfalls erfüllen, ältere bekommen eine dokumentierte reduzierte Qualität.

**Aufwand:** Schätzung in Hobby-Stunden, nicht in Kalenderwochen. Bei mehr als 50 % Überschreitung wird die Streichliste des Meilensteins angewendet, bevor weitergearbeitet wird (D-021).

## Abhängigkeiten und kritischer Pfad

```mermaid
graph LR
  B006[B-006 Grundgerüst] --> B007[B-007 Viewer]
  B002[B-002 Daten] --> B003[B-003 Inspektion]
  B003 --> B043[B-043 Georeferenz]
  B043 --> B028[B-028 3D Tiles]
  B028 --> B004[B-004 Referenzflug]
  B007 --> B004
  B009[B-009 Sonne] --> B007
  B049[B-049 iPhone-Zugriff] --> B004
  B003 --> B029[B-029 Delighting-Spike]
  B043 --> B044[B-044 Atlas-Spike]
  B009 --> B044
  B004 --> B030[B-030 Renderer-Vergleich]
  B044 --> B030
  B029 --> B024[B-024 Delighting]
  B032[B-032 Segmentierung] --> B024
  B034[B-034 Baumkronen] --> B035[B-035 Besonnungsatlas]
  B044 --> B035
  B035 --> B038[B-038 Stadt-Agent]
  B024 --> GATE2((Gate M2))
  B035 --> GATE2
```

**Kritischer Pfad zum Wow-Moment:** Daten → Inspektion → Georeferenz → 3D Tiles → Referenzflug, parallel dazu die beiden Kernhebel Delighting (B-029 → B-024) und Besonnungsatlas (B-044 → B-035). Alles andere ist verschiebbar.

**Parallel startbar ohne Daten:** B-006, B-009, B-042, B-049. Das Sonnenmodul und das Grundgerüst müssen nicht auf das Downloadportal warten (R-007). LoD2 kommt über den ATOM-Dienst und kann den Viewer füttern, bevor Mesh-Kacheln da sind.

## M0 — Durchstich (Walking Skeleton), ca. 35 bis 45 h

**Ziel:** Eine echte Berliner Kachel läuft einmal durch die ganze Kette, von der ZIP-Datei bis zum gemessenen Flug auf einem echten iPhone. Erst danach wird optimiert.

**Aufgaben:** B-006, B-002, B-050, B-051, B-052, B-054, B-055, B-057, B-058, B-059, B-060, B-061, B-062, B-063, B-064, B-066, B-067, B-068, B-069, B-070, B-071, B-065, B-003, B-005, B-043, B-028, B-007, B-008, B-009, B-049, B-004, B-029, B-042, B-045.

**Gate M0 (alle Punkte):**

1. Fotomesh und LoD2 derselben Kachel im Viewer; Median-Versatz an mindestens 5 Passpunkten ≤ 0,5 m horizontal und vertikal (E-GEO).
2. SolarCore weicht über ein Jahr in Stundenschritten höchstens 0,01° in Azimut und Höhe von pvlib (NREL SPA) ab (E4).
3. Referenzflug läuft auf Desktop, iPad und iPhone ohne Tab-Absturz; Frame-Zeiten, Bytes und Ladezeit liegen als JSON in `benchmarks/`. Die Werte sind die Baseline, ein FPS-Ziel gilt hier noch nicht.
4. `3d-tiles-validator` und `gltf-validator` melden für die erzeugten Kacheln 0 Fehler.
5. Delighting-Spike hat ein Ergebnis mit Zahlen (Schattenrest-Quotient, siehe E-AI-1), egal ob positiv.

**Abbruch / Rückfall:** Liegt der Versatz über 2 m und ist die Ursache nach 4 h nicht gefunden, läuft M0 mit LoD2 allein weiter, und die Georeferenz wird eigene Aufgabe in M1. Läuft das iPhone gar nicht, wird vor M1 eine Speicheranalyse eingeschoben.

**Streichliste:** B-008 auf eine Minimal-UI reduzieren; Touch-Feinschliff aus B-007 nach M1.

## M1 — Renderer, Pipeline, Atlas-Spike, ca. 45 bis 60 h

**Ziel:** Technische Basis entscheiden, Pipeline reproduzierbar machen und den zweiten Kernhebel früh prüfen.

**Aufgaben:** B-044, B-030, B-011, B-012, B-013, B-015, B-016, B-031, B-010.

**Gate M1 (alle Punkte):**

1. Atlas-Spike für einen Häuserblock: Sonnenstunden pro Tag weichen im Median höchstens 15 min von direktem Raytracing ab; Atlasgröße ≤ 20 % der Explore-Bytes des Blocks; Auswertung im Shader kostet auf dem iPhone ≤ 1 ms GPU-Zeit pro Frame (E-AI-4).
2. Renderer entschieden nach der Regel in B-030 und als Update von D-005 eingetragen.
3. Optimierte Variante B gegen Referenz A: mittlerer FLIP-Wert ≤ 0,05 an den festen Kamerapositionen bei ≤ 40 % der Bytes von A (E2).
4. Referenzflug auf dem iPhone: Frame-Zeit p50 ≤ 16,7 ms, p95 ≤ 20 ms, kein Frame über 100 ms nach der ersten nutzbaren Szene (PERFORMANCE.md).
5. Pipeline erzeugt aus derselben Eingabe zweimal dieselben Prüfsummen (Reproduzierbarkeit).

**Abbruch / Rückfall:** Verfehlt der Atlas Punkt 1 deutlich (Fehler über 45 min oder Größe über 50 %), wird D-014 neu entschieden: Live-Shadow-Map nur für Analyse auf Desktop und Tablet, Atlas nur für Sonnenstunden-Abfragen. Verfehlt das iPhone Punkt 4, gilt für Smartphones offiziell eine reduzierte Qualitätsstufe (D-004).

**Streichliste:** B-031 als Messung statt Budget; Draco-Vergleich in B-012 entfällt.

**Kosten:** lokal auf dem Mac mini M4 (D-018).

## M2 — AI-Kern, ca. 80 bis 120 h

**Ziel:** Das Fotomesh reagiert auf die Uhrzeit, und Besonnung ist berechnet statt geschätzt.

**Aufgaben (in dieser Reihenfolge, höchstens zwei gleichzeitig):** B-032, B-048, B-024, B-034, B-018, B-035, B-019, B-046; danach optional B-033, B-036, B-017.

**Gate M2 (alle Punkte):**

1. Delighting an einer ganzen Kachel: Schattenrest-Quotient ≥ 0,85, Farbsprung an Atlas-Nähten Median ΔE2000 ≤ 3, Blindvergleich mit mindestens 5 Personen, mindestens 4 bevorzugen das Relighting (E-AI-1).
2. Segmentierung: IoU Baum ≥ 0,7 und Dach ≥ 0,8, Fenster Präzision ≥ 0,8 auf der handgelabelten Stichprobe (E-AI-2, B-048).
3. Besonnungsatlas für die ganze Testkachel mit Baumkronen; Schattenkante an mindestens 3 datierten eigenen Fotos ≤ 1 m Abweichung (B-019).
4. Referenzflug mit Atlas und Delighting erfüllt weiter Gate M1, Punkt 4.

**Abbruch / Rückfall:** Delighting unter 0,7 nach dem Zeitrahmen aus B-024 (16 h) und einem Cloud-Lauf im Deckel: Rückfall laut D-013 (Originaltexturen, gekennzeichnet). Das Projekt läuft dann mit dem Atlas als Wow-Kern weiter.

**Streichliste:** B-033, B-036 und B-017 wandern nach M4 oder „Später“.

**Kosten:** Cloud-GPU nur falls Delighting lokal nicht läuft, Deckel 50 € (D-018).

## M3 — Stadt-Agent und Leitfragen, ca. 30 bis 50 h

**Ziel:** Die MVP-Leitfragen 1 und 2 (Sonne und Schatten, D-017) sind vollständig beantwortbar und erzeugen einen Wow-Moment.

**Aufgaben:** B-038, B-047, B-039, B-040, B-026, B-022.

**Gate M3 (alle Punkte):**

1. Testset mit 20 Fragen (B-047): mindestens 18 Antworten landen mit dem Kameraflug höchstens 50 m vom erwarteten Ort, 20 von 20 nennen ihre Quelle, 0 Zahlen in Antworten, die in keinem Tool-Ergebnis stehen.
2. Drei Personen, die das Projekt nicht kennen, beantworten je eine Leitfrage ohne Erklärung in unter 2 Minuten.
3. Claude-API-Kosten im Testbetrieb im Monatslimit aus D-018.

**Abbruch / Rückfall:** Erreicht der Agent Punkt 1 nicht, bleibt die klassische Bedienung (Klick-Steckbrief, Zeitregler) der MVP, und der Agent wird als „Beta“ gekennzeichnet.

**Streichliste:** B-039 auf Besonnung und Baujahr reduzieren.

## M4 — Showcase, ca. 40 bis 60 h

**Ziel:** Vorführbare Demo und erklärbare Fallstudie.

**Aufgaben:** B-023, B-053, B-027, B-025, B-041; dazu Domain und Browsertests unter B-010.

**Gate M4:** Ein externer Besucher nutzt den Showcase ohne persönliche Erklärung; die Fallstudie belegt jede Zahl mit einer Datei in `benchmarks/`. Veröffentlichung wird separat entschieden (O-006).

**Streichliste:** B-025 (Zeitreise) nach „Später“.

## Später

Weitere Leitfragen und Layer (Hitze, Grün, Gebäudegeschichte, Solarpotenzial), Lärm, Starkregen, Radverkehr (SimRa), neuronales Upscaling auf dem Desktop, weitere Stadtgebiete. Aufgaben dazu werden erst nach dem MVP angelegt (B-020).

## Reihenfolgeregel

**Kein großer Feature-Ausbau vor einer funktionierenden, gemessenen Streamingbasis.** Ein flüssiger kleiner Ausschnitt sagt mehr als eine langsame Demo von ganz Berlin.


## Visual-Quality-Pilot (Stand 2026-12-17)

**Ziel:** Sichtbare Qualität mit vorhandenen Daten getrennt vom produktiven Stand verbessern.

**Aufgaben:** B-074 → B-075 → B-076 (D-044).

**Gate:** Feste Kamera und Sonne; Vergleich mit heutiger Kachel, Ultra und geänderter
Geometrie; Fassadenvergleich auf identischer Geometrie. Kein Rollout ohne sichtbaren
Gewinn, vollständige Abdeckung und gemessene Leistung auf den Zielgeräten.


## Stadtgenerator-Pilot (Stand 2026-12-18)

**Aufgaben:** B-077 → B-078 (D-045).

**Gate:** Reale Gebäudehöhe, gegliederte Fassade, Dachaufbauten und gleiche Kamera.
Eine belegte Straßenfront sichtbar besser als das Fotomesh, dann mehrere Blöcke
mit gemessener Bildzeit und Kachelbudget. Der erste Generator besteht das visuelle
Gate nicht; keine flächige Erzeugung.


## Gemessene Fassaden (Stand 2026-12-24)

**Aufgaben:** B-079 (D-046), aufbauend auf B-078; dazu Bäume (B-081), Kachelgröße (B-083),
der Sonnentipp in jedem Gebiet (B-084), das Wasser (B-085),
Laubschatten (B-086), Farben ohne Blaustich (B-087), halber Speicher (B-088),
günstigere Schattenwerfer (B-089) und ein Dunstband am Horizont (B-090).

**Gate:** Bildrate auf iPhone und Mac mini nicht schlechter als mit den heutigen Kacheln
(offen), eine zweite Gegend geprüft (erledigt: zehn Kacheln in Mitte). Dann Stapellauf Innenstadt mit `--facades` und KTX2 (B-091).
