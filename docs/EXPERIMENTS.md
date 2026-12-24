# Experimente und Messprotokoll

**Stand:** 2026-12-02 (zweite Überarbeitung) · **Status:** Geplant, kein Experiment durchgeführt

## Warum zuerst messen?

Wir kennen die tatsächliche 2025er Mesh-Auflösung noch nicht. Wir wissen auch nicht, welche Kompression und welche Darstellung auf unseren Geräten am besten funktionieren. Deshalb folgt die Architektur auf Messungen statt auf Wunschzahlen.

**Aufbau jedes Experiments:** Frage, Methode, Schwelle (aus dem Gate der [Roadmap](ROADMAP.md)), Prüfwerkzeuge, zugehörige Aufgaben. Die Aufgaben selbst stehen nur im [Backlog](BACKLOG.md).

**Startgebiet:** Eine bis vier Testkacheln nahe Museumsinsel / Berlin-Mitte plus LoD2 desselben Gebiets.

## E0 – entfällt

Die Rechteprüfung ist kein Gate mehr (D-012). Die ID bleibt reserviert.

## E1 – Rohkachel inventarisieren

**Frage:** Wie groß und detailreich sind die Berliner 2025er Daten tatsächlich?

**Methode:** ZIP, OBJ, MTL und Bilder auflisten; Dreiecke, Mesh-Objekte, Materialzahl und Texturauflösungen messen; Bodenauflösung der Textur aus Texturpixeln pro Quadratmeter Dachfläche schätzen; Sichtprüfung von Fassaden, Dachlinien, Bäumen, Nähten, Schatten und Unschärfe.

**Schwelle:** Keine, das ist die Baseline. Keine erfundenen Pixel-pro-Meter-Angaben.

**Prüfwerkzeuge:** Python mit trimesh oder Open3D, Pillow für Texturgrößen, `gdalinfo` für eventuelle Begleitdateien.

**Aufgaben:** B-002, B-003, B-005.

## E-GEO – Georeferenz und Höhenbezug

**Frage:** Liegen Fotomesh und LoD2 nach unserer Transformation auf denselben Punkten?

**Hintergrund:** Die Berliner Daten liegen erwartbar in ETRS89 / UTM 33N (EPSG:25833) mit Normalhöhen im DHHN2016. 3D-Renderer erwarten Ellipsoidhöhen in WGS84. In Berlin liegt das Quasigeoid rund 40 m über dem Ellipsoid; ohne Umrechnung schwebt oder versinkt die Stadt. ETRS89 und WGS84 unterscheiden sich durch die Kontinentaldrift heute um knapp einen Meter. Für die gegenseitige Lage von Mesh und LoD2 ist das egal, solange beide denselben Weg gehen; für Geocoder-Treffer und OSM-Daten nicht.

**Methode:**

1. CRS und Höhenbezug jeder Quelle aus Metadaten und Dateien bestätigen (B-003), nicht annehmen.
2. Eine einzige Transformationskette in PROJ festlegen (D-023), mit dem GCG2016-Quasigeoid des BKG als Grid; Grid-Datei und PROJ-Version ins Manifest.
3. Mindestens 5 Passpunkte wählen, die in beiden Modellen eindeutig sind (Dachfirste, Gebäudeecken, Turmspitzen), dazu amtliche Koordinaten aus ALKIS oder Geoportal.
4. Versatz Mesh gegen LoD2 und beide gegen die amtlichen Punkte messen, horizontal und vertikal getrennt.
5. Datenstand vergleichen: Der LoD2-Datensatz wurde laut Portal zuletzt am 22.04.2024 aktualisiert, das Mesh stammt aus 2025. Neubauten oder Abrisse dazwischen werden als Abweichung markiert, nicht als Transformationsfehler.

**Schwelle (Gate M0):** Median-Versatz ≤ 0,5 m horizontal und vertikal. Über 2 m: Rückfallregel der Roadmap.

**Prüfwerkzeuge:** `projinfo`, `cs2cs` oder pyproj, `projsync` für das Grid; Ergebnis in `benchmarks/georef.json`.

**Aufgaben:** B-043, B-018.

## E2 – Datenvarianten A/B/C

Alle Varianten verwenden **denselben Ausschnitt, denselben Kameraflug und dieselbe Lichtkonfiguration**.

| Variante | Umsetzung | Ziel |
| --- | --- | --- |
| **A – Referenz** | Originalgeometrie/-texturen so unverändert wie möglich in lauffähiger Webverpackung | Bildqualitätsreferenz |
| **B – Optimiert** | Meshopt / glTF; KTX2 UASTC für hochwertige Nahsicht | Beste Qualität bei sinnvoller Größe |
| **C – Kompakt** | Vereinfachte LOD-Geometrie; KTX2 ETC1S / kleinere Texturen | Mobile Ladezeit und Bytebudget |
| ~~D – KI-verbessert~~ | Entfällt; Upscaling nur noch Nebentest für Hero-Orte (D-009 ersetzt) | |

**Methode:** Je ein Faktor pro Teilversuch (Meshopt gegen Draco, UASTC gegen ETC1S). Mindestens 3 Läufe pro Variante, Cache-Zustand und Bildauflösung festhalten. FLIP und LPIPS gegen A an festen Kamerapositionen, automatisch per Playwright.

**Schwelle (Gate M1):** B erreicht mittleren FLIP ≤ 0,05 bei ≤ 40 % der Bytes von A. C hat keine Schwelle für Bildqualität, sondern dient als Untergrenze für Smartphones.

**Prüfwerkzeuge:** gltfpack, glTF Transform (`inspect`), `ktx info`, NVIDIA FLIP, LPIPS, Spector.js für Draw Calls.

**Aufgaben:** B-012, B-013, B-015.

## E3 – Echtes 3D-Tiles-Streaming

**Frage:** Lassen sich Kacheln mit mehreren Detailstufen flüssig nachladen?

**Methode:** Tiler auf die Testdaten anwenden; Tileset-Hierarchie, geometricError und Position prüfen; Referenzflug mit Kamerawechseln, Nahsicht und 360°-Drehung; Pop-in, Kachelzahl, LOD-Verlauf und Netzlast protokollieren; Ergebnis mit einem zweiten Tiler vergleichen (O-002).

**Schwelle:** Validatoren 0 Fehler; kein Frame über 100 ms nach der ersten nutzbaren Szene; übertragene Bytes im Flug höchstens doppelt so hoch wie die Summe der sichtbaren Kacheln der höchsten Stufe.

**Prüfwerkzeuge:** `3d-tiles-validator`, `gltf-validator`, Netzwerk-Panel, Tileset-Statistik des Renderers.

**Risiko:** Einzel-OBJ nach GLB zu exportieren ist noch keine LOD-Hierarchie.

**Aufgaben:** B-028, B-011.

## E4 – Sonnenstand und Schatten

**Frage:** Stimmen Sonnenstand und Gebäudeschatten?

**Methode:**

1. SolarCore gegen pvlib (Algorithmus NREL SPA) für den Standort Museumsinsel, ein Jahr in Stundenschritten, inklusive Zeitumstellung und Auf-/Untergang.
2. Die Sonnenrichtung im Renderer wird aus SolarCore gesetzt, nicht aus der eingebauten Sonnenberechnung des Renderers; die Übereinstimmung wird einmal getestet.
3. Analytischer Test: Quader bekannter Höhe auf ebenem Grund, Schattenlänge = Höhe / tan(Sonnenhöhe).
4. Realer Test: mindestens drei eigene Fotos mit Zeitstempel (EXIF), Schattenkante im Modell gegen Foto.
5. Fotomesh-Texturen auf eingebrannte Beleuchtung prüfen; Analyse und Explore strikt kennzeichnen.

**Schwellen:** SolarCore ≤ 0,01° (Gate M0); Renderer-Sonnenrichtung ≤ 0,1° von SolarCore; analytischer Schatten ≤ 0,25 m oder 1 Atlas-Texel; Fotos ≤ 1 m (Gate M2).

**Nicht behaupten:** exakte Balkon-Sonnenstunden ohne vollständige Hindernisse, Baumkronen, Fassaden und Prüfwerte.

**Aufgaben:** B-009, B-019.

## E5 – Mobile Performance

**Frage:** Hält die Pipeline auf iPhone und iPad das Frame-Budget?

**Methode:** Gleiches Szenario auf allen Referenzgeräten; LOD-Schwellen, Pixel-Ratio und Cache variieren; Engpass bestimmen (GPU-Speicher, Pixeldichte, CPU-Decode); adaptive Qualität mit Hysterese testen. Stromsparmodus und thermischen Zustand notieren, 120-Hz-Displays getrennt auswerten.

**Schwelle (Gate M1):** p50 ≤ 16,7 ms, p95 ≤ 20 ms, kein Frame über 100 ms nach der ersten nutzbaren Szene, kein Tab-Absturz in 5 Läufen.

**Prüfwerkzeuge:** Safari Web Inspector (Timelines) über Kabel, Chrome DevTools Performance, eigene Frame-Zeit-Instrumentierung im Viewer.

**Aufgaben:** B-004, B-049, B-016.

## E6 – Gaussian Splatting für Hero-Orte (M4)

Nach funktionierender Mesh-Pipeline: 3 bis 5 Orte aus eigenen Aufnahmen als Splats, gleicher Kameraflug wie Mesh. Format laut CesiumJS 1.148: glTF mit `KHR_gaussian_splatting` und `KHR_gaussian_splatting_compression_spz_2`; die ältere Erweiterung `KHR_spz_gaussian_splats_compression` wurde in CesiumJS 1.135 entfernt. Cesium kündigt Splats als Teil des vorgeschlagenen 3D Tiles 2.0 an, das Format kann sich also noch bewegen (R-011).

**Schwelle:** Frame-Budget aus E5 bleibt eingehalten; mindestens 4 von 5 Personen bevorzugen die Splat-Ansicht am Hero-Ort.

**Vorgezogener Technik-Test (B-053, D-029):** Splats aus dem entschatteten Mesh für 200 × 200 m, LoD2-Schatten über eine Höhenkarte im Splat-Shader. Ergebnis in `benchmarks/splats-tum-3912_58200.json`: Schatten und Licht passen zum Mesh, kein Gewinn an Fotodetail, in SwiftShader 5× teurer pro Bild.

**Aufgaben:** B-023.

## AI-Experimente (Details in [AI-Strategie](AI_STRATEGY.md))

### E-AI-1 – Delighting

**Frage:** Lassen sich eingebrannte Schatten so aus den Fototexturen entfernen, dass das Mesh mit dem Sonnenregler glaubwürdig wirkt?

**Methode:** Mini-Spike an fünf Texturen (M0), dann ganze Kachel. Sonnenrichtung zum Flugzeitpunkt und LoD2-Schattenmasken liefern, wo Schatten sein müssen. Relighting zu drei Tageszeiten.

**Messgrößen:**

- **Schattenrest-Quotient:** mittlere Helligkeit derselben Materialklasse im Schatten geteilt durch die im Licht, gemessen in der Albedo. Vor dem Delighting typischerweise deutlich unter 1, Ziel nahe 1.
- **Nahtfehler:** ΔE2000 zwischen benachbarten Pixeln über Atlas-Nähte.
- **Blindvergleich:** Original gegen Relighting, Reihenfolge zufällig.

**Schwellen:** Spike (M0) liefert die Zahlen ohne Schwelle. Gate M2: Quotient ≥ 0,85, Nahtfehler Median ≤ 3, mindestens 4 von 5 Personen bevorzugen das Relighting. Abbruch unter 0,7 nach Zeitrahmen.

**Aufgaben:** B-029, B-024, B-046.

### E-AI-2 – Mesh-Segmentierung

**Frage:** Wie zuverlässig lassen sich Dach, Fassade, Fenster, Baum, Straße und Wasser pro Dreieck bestimmen?

**Methode:** Kachel aus 50 bis 200 Blickwinkeln rendern, textgesteuert segmentieren, per Mehrheitsentscheid zurückprojizieren; gegen die handgelabelte Stichprobe prüfen.

**Schwellen (Gate M2):** IoU Baum ≥ 0,7, Dach ≥ 0,8; Fenster Präzision ≥ 0,8 bei Recall ≥ 0,6.

**Aufgaben:** B-032, B-048.

### E-AI-3 – Perzeptuelle Byte-Verteilung

**Frage:** Wie viele Bytes spart eine Verteilung nach Saliency und Klasse bei gleicher FLIP-Qualität?

**Methode:** Variante B gegen B mit saliency-gesteuerter Texturauflösung und LOD; gleicher Referenzflug.

**Schwelle:** mindestens 20 % weniger Bytes bei FLIP-Differenz ≤ 0,01; sonst wird der Hebel nicht weiterverfolgt.

**Aufgaben:** B-036.

### E-AI-4 – Besonnungsatlas

**Frage:** Liefert ein vorberechneter Atlas korrekte Schatten und Sonnenstunden bei 60 FPS auf dem iPhone?

**Methode:** Erst ein Häuserblock (M1), dann die ganze Kachel mit Baumkronen (M2). Offline-Raycasting über LoD2, Kodierung wählen (z. B. Horizontprofil pro Texel), Auswertung im Shader. Referenz ist direktes Raytracing derselben Geometrie für 4 Stichtage (Sonnenwenden, Tag-und-Nacht-Gleichen).

**Schwellen (Gate M1):** Sonnenstunden pro Tag Median-Fehler ≤ 15 min gegen direktes Raytracing; Atlasgröße ≤ 20 % der Explore-Bytes; Shader ≤ 1 ms GPU-Zeit pro Frame auf dem iPhone. Gate M2: zusätzlich Fotovergleich aus E4.

**Gegenprobe:** Rangfolge der Dachflächen nach Jahresbesonnung gegen den Berliner Solaratlas (Umweltatlas); erwartet wird eine deutlich positive Rangkorrelation, nicht gleiche Absolutwerte.

**Aufgaben:** B-044, B-035, B-019.

### E-AI-5 – Stadt-Agent

**Frage:** Beantwortet der Agent die Leitfragen richtig und steuert die Ansicht sinnvoll?

**Methode:** Worker mit Claude-API und fünf Tools; Testset mit 20 Fragen und erwarteten Antworten; automatische Auswertung.

**Schwellen (Gate M3):** mindestens 18 von 20 Kameraflügen höchstens 50 m vom erwarteten Ort; 20 von 20 Antworten mit Quelle; 0 Zahlen, die in keinem Tool-Ergebnis vorkommen.

**Aufgaben:** B-038, B-047.

### E-AI-6 – KI-Hochskalierung der Fototexturen

**Frage:** Wirken die Nahtexturen mit einem Super-Resolution-Modell glaubwürdig schärfer als das Original, ohne störende erfundene Details?

**Methode:** Die Atlanten der feinsten Texturstufe (B-054) gehen durch Real-ESRGAN (realesr-general-x4v3), werden auf das Doppelte zurückgerechnet und ersetzen die Textur in einer Kopie der Kacheln. Vergleich an festen Kamerapunkten gegen dieselbe Ansicht mit Originalauflösung, dazu Laufzeit und Speicher.

**Schwelle:** Kein Gate. Weiterverfolgen nur, wenn Caspar im Vorher/Nachher an mindestens zwei von drei Punkten die KI-Variante vorzieht und keine sichtbaren Nähte oder Fantasiemuster stören.

**Aufgaben:** B-055.

### E-AI-7 – KI-Detail aus gerenderten Ansichten

**Frage:** Bringt ein generatives Bildmodell glaubwürdiges Detail in die Textur, wenn es gerenderte Ansichten bearbeitet und das Ergebnis über die Geometrie zurückgebacken wird, und welches Modell trifft die Balance zwischen Detail und Treue besser (SeedVR2 oder FLUX.2 Klein)?

**Methode:** `bl-detail views` rendert einen Block (rund 120 × 115 m) aus 105 Ansichten mit Tiefenkarte; die Ansichten gehen auf dem Mac mini durch beide Modelle; `bl-detail bake` backt jede Variante und eine Referenz ohne KI in denselben neuen Atlas. Vergleich an festen Ansichten (`bl-detail compare`) und im Viewer per A/B, dazu Laufzeit, Speicher und Abdeckung.

**Schwelle:** Kein Gate. Weiterverfolgen, wenn Caspar die KI-Variante an mindestens zwei von drei Ansichten der Referenz vorzieht und Erfundenes nicht stört.

**Aufgaben:** B-057.

### E-AI-8 – Hybrid-Geometrie mit modellierten Bäumen

**Frage:** Wirkt derselbe Block schärfer und glaubwürdiger, wenn ebene Wände und Dächer aus LoD2 kommen, das Fotomesh nur Säulen und Vorbauten liefert und Bäume als Modelle aus Luftbild und Mesh-Höhe neu entstehen?

**Methode:** `bl-hybrid canopy`, `shell`, `bake` (Original-Ansichten und FLUX.2-Ansichten aus E-AI-7) und `bl-tree-models` für den Block Alte Nationalgalerie; Vergleich im Viewer per A/B gegen „KI FLUX.2“ auf dem Fotomesh an festen Kamerapunkten, dazu Flächenzahlen, Laufzeit und Kachelgröße.

**Schwelle:** Kein Gate. Weiterverfolgen, wenn Caspar Gebäude oder Bäume des Hybrids an mindestens zwei von drei Ansichten vorzieht.

**Aufgaben:** B-058.

### E-AI-9 – Laserscan 2025 als Messschicht (Phase A)

**Frage:** Werden Bäume und Dächer glaubwürdiger, wenn Gelände, Stamm, Kronenansatz, Astverteilung und Dachaufbauten aus dem unbelaubten Laserscan 2025 kommen statt aus Fotomesh und Annahmen, und trägt das ohne Anpassung auf drei sehr unterschiedlichen Blöcken?

**Methode:** `bl-als`, `bl-hybrid canopy/shell --als`, `bl-tree-models` mit Laser-Attraktoren; dieselben Parameter für Museumsinsel, Kollwitzkiez und Karl-Marx-Allee. Vergleich an festen Ansichten gegen B-058 (Museumsinsel) und das Fotomesh, dazu Punkte pro Baum, Dachaufbauten, Laufzeit pro Block.

**Schwelle:** Gate von Phase A: Caspar zieht Bäume und Dächer im Blindvergleich auf allen drei Blöcken vor.

**Aufgaben:** B-059.

### E-AI-10 – Berlin-Restorer (LoRA aus Paaren Render/Foto)

**Frage:** Erfindet FLUX.2 Klein weniger und trifft den Ort besser, wenn eine LoRA auf Paaren aus Fotomesh-Render und echtem Foto derselben Kamera trainiert ist?

**Methode:** `bl-restorer bank/align/pairs` auf Fotos von Wikimedia Commons und Panoramax rund um die Alte Nationalgalerie, LoRA per `mflux-train` auf dem Mac mini, Messung auf zurückgehaltenen Fotos (`bl-restorer evaluate`, LPIPS und L1 gegen das Foto) für Render, FLUX.2 und FLUX.2 mit LoRA; danach dieselben 105 Ansichten wie in E-AI-7, zurückgebacken, A/B im Viewer gegen „KI FLUX.2“.

**Schwelle:** Kein Gate. Weiterverfolgen, wenn LPIPS mit LoRA niedriger ist als ohne und Caspar im Viewer die LoRA-Variante an mindestens zwei von drei Ansichten vorzieht.

**Aufgaben:** B-060.

### E-AI-11 – Splats aus den KI-Ansichten

**Frage:** Kommt die Bildqualität der KI-Ansichten (E-AI-10) in 3D an, wenn Gaussian Splats direkt auf den Ansichten mit bekannten Kameras trainiert werden statt aufs Fotomesh gebacken?

**Methode:** `bl-splat-views export` (105 KI-Ansichten, exakte Kameras, Startpunkte aus der Render-Tiefe), Training mit Brush auf dem Mac mini, `bl-splat-views import` zu einem SPZ-Tileset; A/B im Viewer gegen „KI FLUX.2 Berlin“ (gebacken) aus denselben und aus neuen Blickwinkeln.

**Schwelle:** Kein Gate. Weiterverfolgen, wenn Caspar die Splats aus Trainingsblickwinkeln klar vorzieht und abseits davon keine störenden Schlieren sieht; Datei unter 30 MB für den Block.

**Aufgaben:** B-061.

### E-AI-12 – Prinzip umdrehen: KI-Bild je Fläche und KI-3D-Modell

**Frage:** Wird es schärfer, wenn die KI-Bilder die Wahrheit sind und die Geometrie nur stützt, statt dass Backen oder Splats widersprüchliche Ansichten mitteln?

**Methode:** (a) `bl-hybrid bake --select`: jede Fläche der Hybrid-Hülle trägt genau eine der 105 KI-Ansichten, geglättet und mit Helligkeitsabgleich. (b) TRELLIS.2-4B (MLX) baut die Alte Nationalgalerie aus drei KI-Ansichten, `scripts/i23d_fit.py` passt das Modell auf LoD2 und Fotomesh ein, dann (a) darauf. Vergleich an festen Ansichten und im Viewer.

**Schwelle:** Kein Gate. Weiterverfolgen, wenn Caspar eine Variante klar schärfer findet als „Hybrid + FLUX.2“ und die Nähte nicht stören.

**Aufgaben:** B-062, B-063 (schrittweises Texturieren als Variante c).

## Standardformat für einen Versuch

    ID:
    Datum:
    Hypothese:
    Schwelle (aus Gate):
    Datenquelle + Datenstand:
    Gebiet + Koordinaten:
    Git-Commit:
    Pipeline-Version + Optionen + Modellversionen:
    Device / OS / Browser / Stromsparmodus:
    Netzwerkprofil / Cache-Zustand:
    Kameraablauf / Sonnendatum:
    Rohdaten-Bytes:
    Asset-Bytes + GPU-Speicher:
    Erste nutzbare Szene / Frame-Zeiten p50, p95, p99:
    Visuelle Befunde:
    Ergebnis: bestanden / nicht bestanden / offen
    Entscheidung + nächster Versuch:

Experimentwerte kommen in den Ordner `benchmarks/`; Rohassets bleiben außerhalb von Git.


## E-QUALITY — Schärfe, Vegetation und echte Fotos

**Frage:** Liefert das volle Ausgangsmaterial einen besseren visuellen Stand als
erneute generative Rekonstruktion?

**Methode:** Eine Originalkachel in vier Stufen ohne KTX2-Kompression bauen, Auto gegen
Ultra bei gleicher Kamera vergleichen. Einen 120 × 115 m Ausschnitt separat mit
modellierten Bäumen und interpoliertem Boden darstellen. Optische Geometrie aus dem
Fotomesh erhalten. Auf exakt derselben Geometrie registrierte Fotos gegen die
Originaltextur vergleichen. Schatten im Texturvergleich abschalten, da Eigenverschattung
auf dem Fotomesh zu Streifen führte.

**Schwelle:** Kein Produktionswechsel ohne messbaren Gewinn und Referenzflug.
Wandtexel-Abdeckung, Pixelzahl, Dateigröße und sichtbare Fehlstellen dokumentieren.

**Prüfwerkzeuge:** `scripts/build_quality_pilot.sh`, `scripts/quality_check.mjs`,
Viewer A/B, [Messprotokoll](../benchmarks/quality-pilot-museumsinsel.json).

**Aufgaben:** B-074, B-075, B-076.


## E-PROCEDURAL — Stadtgenerator in Prenzlauer Berg

**Frage:** Liefert eine wiederverwendbare Fassadengrammatik reale visuelle Merkmale
und kleine LOD-Stufen?

**Methode:** Einen Block aus LoD2 und gemessenen Baumdaten erzeugen; Original,
Generator und Originalgebäude mit Baumersatz bei gleicher Kamera vergleichen.

**Ergebnis:** Visuelles Gate nicht bestanden; generische Fassaden, flache Dachdetails.
LOD-Technik und Vegetation nützlich. Gebäudehöhen separat gegen erste Bildflugtreffer
geprüft, nicht als amtliche Höhenkorrektur interpretiert. Keine FPS-Qualifikation.

**Aufgaben:** B-077, B-078. [Messwerte](../benchmarks/procedural-pilot-prenzlauer-berg.json),
[Pilot](PROCEDURAL_CITY_PILOT.md).


## E-FACADES — Fassaden aus gemessenen Fenstern

**Frage:** Reicht das Fotomesh selbst als Vorlage, um Fassaden mit echten Öffnungen zu bauen,
ohne etwas zu erfinden?

**Methode:** Jede LoD2-Wand senkrecht mit 5-cm-Strahlen abtasten (Farbe und Relief). Fenster
per Kontrast suchen, zu Achsen und Geschossen ordnen. Zwölf Fassaden von Hand markiert, sechs
zum Einstellen, sechs nur zum Prüfen. Danach die ganze Kachel rechnen und im Viewer bei
gleicher Kamera und Sonne gegen das entschattete Fotomesh vergleichen
(`scripts/facade_check.mjs`).

**Schwelle:** Präzision und Trefferquote auf den Prüffassaden über 0,9; sichtbar besser als das
Fotomesh; höchstens 20 % mehr Daten je Kachel.

**Ergebnis:** Präzision 0,97, Trefferquote 0,92, 4 % mehr Daten. Aus der Nähe deutlich besser.
Einschränkung: Die Markierungen stammen von Claude, nicht von einer Vermessung, und alle zwölf
Fassaden liegen in einem Block. Die Bildrate ist nicht gemessen.

**Nachtrag Mitte (24. Dezember 2026):** Zweite Gegend mit anderer Bebauung, zehn Kacheln.
Wohn- und Geschäftshäuser gelingen, Säulenfronten (Humboldt-Universität, Alte Nationalgalerie)
wurden zu glatten Wänden. Seitdem bleibt eine Wand Fotomesh, wenn sie nicht flach ist
(`flatness()`). Zu schmale und versetzte Fenster misst `refine()` am Median der ganzen Reihe
nach. Die Prüffassaden stehen damit bei Präzision 1,00 und Trefferquote 0,95; sie wurden dafür
nicht zum Einstellen benutzt, waren aber schon bekannt. Rundbögen zu erkennen ist gescheitert
(29 Treffer, einer echt). [Messwerte Mitte](../benchmarks/facades-mitte.json).

**Aufgaben:** B-079. [Messwerte](../benchmarks/facades-prenzlauer-berg.json).
