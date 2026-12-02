# Erste Experimente und Messprotokoll

**Stand:** 2026-12-02 · **Status:** Geplant, kein Experiment durchgeführt

## Warum zuerst messen?

Wir kennen die tatsächliche 2025er Mesh-Auflösung noch nicht. Wir wissen auch nicht, welche Kompression und welche Darstellung auf unseren Geräten am besten funktionieren. Deshalb folgt die Architektur auf Messungen statt auf Wunschzahlen.

**Startgebiet:** Eine rechtlich zugängliche Testkachel nahe Museumsinsel / Berlin-Mitte. Alternativ ein anderes Berliner Gebiet oder ein freies Beispielasset, falls der Meshzugang nicht zulässig oder verfügbar ist.

## E0 – Quelle und Rechte prüfen

**Frage:** Können wir das Berliner Fotomesh lokal bearbeiten, eine Ableitung bauen und später online veröffentlichen?

**Schritte:**

1. Offizielles Downloadportal und zugehörige Bedingungen aufrufen.
2. Exakte Rechte für Bearbeitung, externe Dienste, Weitergabe und öffentliches CDN notieren.
3. Datenstand, Koordinaten und Downloadzugang dokumentieren.
4. Falls ungeklärt: LoD2 als sichere Open-Data-Basis nutzen; keine fremden Mesh-Daten publizieren.

**Nachweis:** überprüftes Quellen- und Lizenzmanifest in docs; Entscheidung über Datenverwendung.

**Stop-Kriterium:** Fehlende Veröffentlichungserlaubnis für den gewünschten Pfad; zunächst nur zulässige Daten verarbeiten.

## E1 – Rohkachel inventarisieren

**Frage:** Wie groß und detailreich sind die Berliner 2025er Daten tatsächlich?

**Schritte:**

1. Ein kleines Gebiet herunterladen (nach Lizenzfreigabe).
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
| **D – KI-verbessert** | Selektives Offline-Upscaling problematischer Texturen, dann erneut komprimieren | Erkennbarer Qualitätsgewinn |

Zusätzlich isolierte Teilversuche: Meshopt vs. Draco und UASTC vs. ETC1S; keine Vermischung von zu vielen Faktoren bei der ersten Messung.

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

## E6 – Gaussian Splatting (geparkt)

**Noch kein MVP-Experiment.** Erst nach funktionierender Mesh-Pipeline untersuchen, ob Splats/hybride Darstellung die Szene messbar lebendiger machen, insbesondere Bäume und komplizierte Oberflächen.

Separat evaluieren: Recht auf Datentransformation, GPU-Last, Speicher, Bewegungsqualität, Schattenfähigkeit, Cross-Browser-Support und hybride Kombination mit LoD2. **Keine Annahme, dass Splats automatisch genauer, kleiner oder schneller sind.**

## Standardformat für einen Versuch

    ID:
    Datum:
    Hypothese:
    Datenquelle + Lizenz:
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

Experimentwerte kommen später in einen versionierten Ordner (z. B. benchmarks/), ohne Rohassets mit ungeklärten Rechten mitzucommitten.
