# Erste Experimente und Messprotokoll

**Stand:** 2026-12-02 (überarbeitet) · **Status:** Geplant, kein Experiment durchgeführt

## Warum zuerst messen?

Wir kennen die tatsächliche 2025er Mesh-Auflösung noch nicht. Wir wissen auch nicht, welche Kompression und welche Darstellung auf unseren Geräten am besten funktionieren. Deshalb folgt die Architektur auf Messungen statt auf Wunschzahlen.

**Startgebiet:** Eine bis vier Testkacheln nahe Museumsinsel / Berlin-Mitte plus LoD2 desselben Gebiets.

## E0 – entfällt

Die Rechteprüfung ist kein Gate mehr (D-012).

## E1 – Rohkachel inventarisieren

**Frage:** Wie groß und detailreich sind die Berliner 2025er Daten tatsächlich?

**Schritte:**

1. Ein kleines Gebiet herunterladen.
2. ZIP, OBJ, MTL und Bilder auflisten.
3. Dreiecke, Mesh-Objekte, Materialzahl und Texturauflösungen messen.
4. Sichtprüfung: Gebäudefassaden, Dachlinien, Bäume, Nähte, Schatten, Unschärfen.
5. Geokoordinaten und Höhenbezug verifizieren.

**Ergebnis:** baseline.json/CSV mit Messwerten, Screenshots und dokumentiertem Material. Keine erfundenen Pixel-pro-Meter-Angaben.

## E2 – Datenvarianten A/B/C/D

Alle Varianten verwenden **denselben Ausschnitt, denselben Kameraflug und dieselbe Lichtkonfiguration**.

| Variante | Umsetzung | Ziel |
| --- | --- | --- |
| **A – Referenz** | Originalgeometrie/-texturen so unverändert wie möglich in lauffähiger Webverpackung | Bildqualitätsreferenz |
| **B – Optimiert** | Meshopt / glTF; KTX2 UASTC für hochwertige Nahsicht | Beste Qualität bei sinnvoller Größe |
| **C – Kompakt** | Vereinfachte LOD-Geometrie; KTX2 ETC1S / kleinere Texturen | Mobile Ladezeit und Bytebudget |
| ~~D – KI-verbessert~~ | Entfällt als eigene Variante; Upscaling nur noch als Nebentest für Hero-Orte (D-009 ersetzt) | |

Zusätzlich isolierte Teilversuche: Meshopt vs. Draco und UASTC vs. ETC1S; keine Vermischung von zu vielen Faktoren bei der ersten Messung.

**Bildqualität:** FLIP und LPIPS gegen Variante A an festen Kamerapositionen, automatisch per Playwright.

**Gemessen werden:** Asset-Bytes, Downloadzeiten, Decode-Zeit, GPU-/JS-Speicher soweit messbar, FPS/Frame-Zeiten, visuelle Artefakte und zeitlicher Verlauf des Nachladens.

**Gegen falsche Erkenntnisse:** Cache-Zustand und Bildauflösung dokumentieren; mehrere Läufe und feste Sichtpunkte verwenden.

## E3 – Echtes 3D-Tiles-Streaming

**Frage:** Lassen sich Kacheln mit mehreren Detailstufen flüssig nachladen?

**Schritte:**

1. Einen verfügbaren Tiler auf die Testdaten anwenden.
2. Tileset-Hierarchie und georeferenzierte Position prüfen.
3. Referenzflug mit Kamerawechseln, Nahsicht und 360°-Drehung ausführen.
4. Pop-in, Kachelzahl, LOD-Verlauf und Netzlast beobachten.
5. Lokal erzeugte Kacheln mit einem alternativen Tiler/Referenzergebnis vergleichen.

**Erfolg:** reproduzierbar flüssiger Flug ohne größere Blockaden; keine unkontrollierte Datenexplosion.

**Risiko:** Vereinfachtes Exportieren von Einzel-OBJ in GLB ist noch keine echte LOD-Hierarchie.

## E4 – Sonnenstand und glaubwürdige Schatten

**Frage:** Können wir Sonnenpositionen korrekt berechnen und Gebäudeverschattung verständlich zeigen?

**Schritte:**

1. Sonnenstand für Datum/Zeit/Ort mit einer überprüfbaren Bibliothek oder Formel berechnen.
2. Referenzdaten und Grenzfälle (Sommer/Winter, Auf-/Untergang, Zeitzone) testen.
3. LoD2-Gebäude der Testregion in gleicher Koordinatenbasis darstellen.
4. Schatten an vereinfachten Testformen und plausiblen Zeitpunkten prüfen.
5. Fotomesh-Texturen auf eingebrannte Beleuchtung prüfen; Analyse/Explore strikt kennzeichnen.

**Nicht behaupten:** exakte Balkon-Sonnenstunden ohne vollständige Hindernisse, Baumkronen, Fassaden und Prüfwerte.

## E5 – Mobile Performance

**Frage:** Funktioniert die Pipeline auf iPhone/iPad tatsächlich mit 60 FPS als Ziel?

**Schritte:**

1. Gleiches Testszenario auf Desktop, Tablet, Smartphone.
2. LOD-Schwellen, Pixelratio, Cache und Schattenprofile variieren.
3. Beobachten, ob GPU-Speicher, hohe Pixeldichte oder CPU-Decode limitieren.
4. Adaptive Qualität mit stabilen Wechselpunkten testen.
5. Ergebnisse in Markdown + maschinenlesbarer Tabelle festhalten.

**Erfolg:** nachweisbare stabile Wiedergabe auf definierten Zielgeräten, ohne gravierende Bildfehler. Ältere Geräte erhalten eine dokumentierte reduzierte Qualität.

## E6 – Gaussian Splatting für Hero-Orte (M4)

Nach funktionierender Mesh-Pipeline: 3 bis 5 Orte aus eigenen Aufnahmen als Splats, gleicher Kameraflug wie Mesh. Prüfen, ob Splats Bäume und komplizierte Oberflächen messbar lebendiger machen.

Separat evaluieren: GPU-Last, Speicher, Bewegungsqualität, Schattenfähigkeit, Cross-Browser-Support und hybride Kombination mit LoD2. **Keine Annahme, dass Splats automatisch genauer, kleiner oder schneller sind.**

## AI-Experimente (Details in [AI-Strategie](AI_STRATEGY.md))

### E-AI-1 – Delighting

**Frage:** Lassen sich eingebrannte Schatten so aus den Fototexturen entfernen, dass das Mesh mit dem Sonnenregler glaubwürdig wirkt?

**Schritte:** Mini-Spike an fünf Texturen (M0); dann ganze Kachel mit Intrinsic-Image-Modell, gestützt durch Sonnenrichtung zum Flugzeitpunkt und LoD2-Schattenmasken; Relighting zu drei Tageszeiten.

**Erfolg:** Keine sichtbaren Schattenreste aus dem Bildflug, keine Farbsprünge an Atlas-Nähten, Testpersonen bevorzugen das Relighting gegenüber dem Original.

### E-AI-2 – Mesh-Segmentierung

**Frage:** Wie zuverlässig lassen sich Dach, Fassade, Fenster, Baum, Straße und Wasser pro Dreieck bestimmen?

**Schritte:** Kachel aus 50 bis 200 Blickwinkeln rendern, textgesteuert segmentieren, per Mehrheitsentscheid zurückprojizieren; Stichprobe von Hand prüfen.

**Erfolg:** Genauigkeit pro Klasse gemessen; Bäume und Fenster gut genug für Ersatz und Besonnung.

### E-AI-3 – Perzeptuelle Byte-Verteilung

**Frage:** Wie viele Bytes spart eine Verteilung nach Saliency und Klasse bei gleicher FLIP-Qualität?

**Schritte:** Variante B gegen B mit saliency-gesteuerter Texturauflösung und LOD; gleicher Referenzflug.

### E-AI-4 – Besonnungsatlas

**Frage:** Liefert ein vorberechneter Atlas korrekte Schatten und Sonnenstunden bei 60 FPS auf dem iPhone?

**Schritte:** Raytracing über LoD2 plus Kronen für die Testkachel; Kodierung wählen; Shader-Auswertung; Vergleich mit Live-Shadow-Map und Fotos zu bekannten Zeitpunkten.

**Erfolg:** Schattenkanten an Testgebäuden plausibel, Atlasgröße pro Kachel im Budget, Frame-Zeit besser als Live-Schatten.

### E-AI-5 – Stadt-Agent

**Frage:** Beantwortet der Agent die gewählten Leitfragen richtig und steuert die Ansicht sinnvoll?

**Schritte:** Worker mit Claude-API und fünf Tools; 20 Testfragen; Antworten gegen die Werkzeugergebnisse prüfen.

**Erfolg:** Jede Antwort nennt ihre Quelle, keine selbst erfundenen Zahlen, Kameraflug landet am richtigen Ort.

## Standardformat für einen Versuch

    ID:
    Datum:
    Hypothese:
    Datenquelle + Datenstand:
    Gebiet + Koordinaten:
    Git-Commit:
    Pipeline-Version + Kompressionsoptionen:
    Device / OS / Browser:
    Netzwerkprofil / Cache-Zustand:
    Kameraablauf / Sonnendatum:
    Rohdaten-Bytes:
    Asset-Bytes + GPU-Speicher:
    Startzeit / Ladezeit / FPS / Frame-Zeiten:
    Visuelle Befunde:
    Ergebnis: bestätigt / widerlegt / offen
    Entscheidung + nächster Versuch:

Experimentwerte kommen in den Ordner `benchmarks/`; Rohassets bleiben außerhalb von Git.
