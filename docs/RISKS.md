# Risiken und Pre-Mortem

**Stand:** 2026-12-02 · **Status:** Erste Fassung, wird an jedem Gate neu bewertet

## Pre-Mortem

Methode nach Gary Klein: Wir nehmen an, es ist Dezember 2027 und Berlin Lab ist gescheitert. Wir fragen nicht *ob*, sondern *warum*. Die plausibelsten Antworten:

1. **Der Wow-Moment kam nie.** Das Delighting hinterließ Farbflecken und Schattenreste, das Fotomesh sah mit dem Sonnenregler schlechter aus als ohne. Ohne neu beleuchtbares Fotomesh war Berlin Lab ein weiterer 3D-Stadtviewer.
2. **Die Schatten stimmten nicht.** Mesh und LoD2 lagen Meter auseinander, weil Höhenbezug und Datenstände nicht zusammenpassten. Jeder Schatten fiel sichtbar neben das Gebäude.
3. **Das iPhone stürzte ab.** Safari beendete den Tab wegen Grafikspeicher, oder der Referenzflug blieb bei 30 bis 40 FPS. Mobil war die Hälfte der Zielplattformen.
4. **M2 hat das Projekt erstickt.** Neun AI-Aufgaben gleichzeitig, keine davon fertig, die Hobbyzeit verteilte sich, die Motivation ging.
5. **Die Arbeit aus M0 war für die Tonne.** Nach dem Renderer-Vergleich wurde gewechselt, und der Viewer musste neu gebaut werden.
6. **Die Daten waren nicht da.** Das Downloadportal war wochenlang in Wartung, die Laserscan-Daten fehlten oder waren zu alt.

Daraus folgen das Register unten und drei Planänderungen: frühe Spikes für die beiden Kernhebel (Delighting und Besonnungsatlas, D-020), messbare Gates mit Abbruchkriterien (D-019) und ein WIP-Limit (D-021).

## Risikoregister

Bewertung: Wahrscheinlichkeit (W) und Auswirkung (A) je 1 bis 3; Priorität = W × A. Frühindikator heißt: woran wir es zuerst merken.

| ID | Risiko | W | A | P | Gegenmaßnahme | Frühindikator | Prüfung in |
| --- | --- | --- | --- | --- | --- | --- | --- |
| R-001 | Delighting liefert Schattenreste, Farbsprünge an Atlas-Nähten oder läuft nicht auf MPS mit 16 GB | 3 | 3 | 9 | Mini-Spike mit Zeitrahmen in M0 (B-029), messbare Schwellen (E-AI-1), Rückfall laut D-013 | Schattenrest-Quotient nach dem Spike unter 0,7 | B-029, E-AI-1 |
| R-002 | Lage- oder Höhenversatz zwischen Fotomesh und LoD2 (Geoid rund 40 m, ETRS89 gegen WGS84, LoD2 zuletzt 2024 aktualisiert, Mesh 2025) | 3 | 3 | 9 | Eigene Transformationskette mit PROJ und Passpunkt-Prüfung (B-043, E-GEO) | Median-Versatz an Passpunkten über 0,5 m | B-043 |
| R-003 | iOS Safari: Tab-Absturz durch Grafikspeicher, 60 FPS nicht erreichbar | 2 | 3 | 6 | Referenzflug ab M0 auf echtem iPhone (B-049), Speicherbudget, dynamische Auflösung | Erster Absturz oder p95-Frame-Zeit über 20 ms | B-004, E5 |
| R-004 | Besonnungsatlas zu groß, zu ungenau oder in CesiumJS nicht sauber als Shader einzubinden | 2 | 3 | 6 | Atlas-Mini-Spike an einem Häuserblock in M1 statt erst in M2 (B-044); CesiumJS `CustomShader` prüfen | Atlasgröße über 20 % der Explore-Bytes oder Sonnenstunden-Fehler über 15 min | B-044, E-AI-4 |
| R-005 | Scope-Überlast in M2, Hobbyzeit zerfasert | 3 | 2 | 6 | WIP-Limit 2, Zeitrahmen pro Spike, Streichliste je Meilenstein (D-021) | Mehr als 2 Aufgaben seit über 2 Wochen offen | jedes Gate |
| R-006 | Renderer-Wechsel nach M1 verwirft Viewer-Code | 2 | 2 | 4 | ViewerAdapter dünn halten, Entscheidungsregel vorab festlegen (Gate M1) | Cesium-Aufrufe außerhalb des Adapters | B-007, B-030 |
| R-007 | Datenzugang: Downloadportal Berlin 3D war am 2026-12-02 wegen Wartung nicht erreichbar | 2 | 2 | 4 | LoD2 zuerst über den ATOM-Dienst holen und Viewer damit starten; Mesh aus dem TUM-Spiegel (717 Kacheln, D-039), Rohdaten der Innenstadt gesichert, LoD2 mit Luftbild-Dächern als Rückfall | Portal nach einer Woche weiter offline (eingetreten, Stand 2026-12-10) | B-002, B-068 |
| R-008 | Laserscan für Baumkronen fehlt, ist zu alt oder zu dünn | 2 | 2 | 4 | Verfügbarkeit früh prüfen (B-034); Rückfall: Kronen aus Baumkataster mit Höhenklassen, gekennzeichnet als grob. Seit D-031 läuft der Rückfall (Kataster plus Fotomesh-Kronen) | Kein Datensatz mit Jahrgang ab 2020 gefunden | B-034 |
| R-009 | Stadt-Agent nennt Zahlen, die kein Werkzeug geliefert hat | 2 | 2 | 4 | Automatische Prüfung: jede Zahl der Antwort muss in einem Tool-Ergebnis vorkommen (E-AI-5) | Ein Treffer im Testset | B-047 |
| R-010 | Kostendeckel aus D-018 gerissen | 1 | 2 | 2 | Prepaid ohne Auto-Aufladen, Kostenlog (B-042) | Cloud-Ausgaben über 50 % eines Deckels | B-042 |
| R-011 | Werkzeuge bewegen sich: Splat-Erweiterungen wechselten bereits einmal (`KHR_spz_gaussian_splats_compression` entfernt in CesiumJS 1.135), WebGPU-Unterstützung von 3DTilesRendererJS ist nicht bestätigt | 2 | 1 | 2 | Versionen im Manifest pinnen; vor B-030 und B-023 Stand prüfen | Release Notes nennen Breaking Change | B-030, B-023 |
| R-012 | Explore zeigt eingebrannte und berechnete Schatten gleichzeitig, wenn Delighting nur teilweise wirkt | 2 | 2 | 4 | Explore-Schatten nur mit Delighting-Variante aktivieren, sonst Kennzeichnung (D-006) | Sichtprüfung im Referenzflug | E-AI-1 |

## Pflege

- An jedem Gate: W und A neu schätzen, erledigte Risiken mit Datum schließen, neue ergänzen.
- Ein Risiko mit P ≥ 6 braucht eine Aufgabe im [Backlog](BACKLOG.md) oder eine begründete Annahme in [DECISIONS.md](DECISIONS.md).
