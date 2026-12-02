# City Pipeline: Daten kleiner, schöner und schneller machen

**Stand:** 2026-12-02 (überarbeitet) · **Status:** Designhypothese und geplanter Versuch

## Ziel

Aus Berliner Mesh-Ausgangsdaten ein **gestreamtes Stadtmodell** erzeugen, dessen sichtbare Qualität pro Download-Megabyte und pro Millisekunde möglichst hoch ist.

**Erste Priorität:** Performance, reproduzierbare Konvertierung und glaubwürdige Darstellung. **Nicht:** maximale Auflösung jeder Einzeltextur.

## Begriffe einfach erklärt

- **Mesh:** Oberfläche aus Dreiecken; beschreibt die Form.
- **Textur:** Bild, das auf die Oberfläche gelegt wird.
- **OBJ/MTL:** Ausgangsformat für Dreiecke, Materialien und Bildverweise.
- **glTF / GLB:** kompakteres Standardformat für 3D-Modelle im Web.
- **3D Tiles:** räumliche Hierarchie mehrerer Detailstufen, aus der der Browser das Sichtbare auswählt.
- **LOD:** Level of Detail; unterschiedliche Genauigkeit je nach Entfernung und Bildgröße.
- **KTX2:** effizient übertragbares Texturformat, das auf passenden Geräten im GPU-Speicher komprimiert bleibt.

## Vorgesehener Datenweg

    Berliner ZIP-Kachel
         |
         v
    OBJ + MTL + Bilder
         |
         v
    1. Inspect: Dreiecke, Texture-Atlas, Metadaten
         |
         v
    2. Repair/normalize: Georeferenz, Normals, Materialdaten
         |
         v
    2b. AI: Segmentierung, Delighting, Materialien, Baumersatz
         |
         v
    3. Hierarchical LOD: Geometrie & räumliche Unterteilung
         |
         +--> Meshopt / Draco / Quantisierung (Vergleich)
         |
         +--> Original-/kompakte Texturen
         |       |
         |       +--> KTX2 ETC1S / UASTC + Zstd
         |       +--> Profil pro Segmentierungsklasse
         |
         v
    4. glTF/GLB + 3D-Tiles-Hierarchie
         |
         v
    5. Validieren, Benchmarking, Versionsmanifest
         |
         v
    R2/CDN (privat, hinter Login)
         |
         v
    CesiumJS Browser-Viewer

## Verarbeitungsschritte

### 1. Inventarisieren

Für jede Kachel messen: Archivgröße, entpackte Bytes, Dreiecke, Mesh-Objekte, Material-/Draw-Call-Anzahl, Texturabmessungen, Speicherbedarf, Koordinatensystem, auffällige Defekte.

### 2. Geometrie effizient machen

- Ungültige Geometrie, doppelte Punkte und problematische Normalen vorsichtig bereinigen.
- Kompakt- und Nahvarianten erzeugen; sichtbare Silhouetten und Dächer schützen.
- Meshes sinnvoll nach Material und Region gruppieren, damit die GPU nicht zu viele einzelne Befehle erhält.
- **meshoptimizer** als Favorit für schnelle Geometrieoptimierung; **Draco** als Vergleich.
- Keine pauschale Vereinfachung ohne visuelle Prüfung.

### 3. Texturen aufwerten und komprimieren

- Qualität/Schärfe der Originalbilder zuerst messen.
- **KTX2 ETC1S** für stark komprimierte, entfernte Oberflächen testen.
- **KTX2 UASTC mit Zstd** für hochwertige Nahansichten testen.
- Auf richtige Mipmaps, Farbräume, Alpha-Kanäle und UV-Ränder achten.
- Speicherbedarf der entpackten/geparkten GPU-Texturen messen.
- **KI-Super-Resolution** (z. B. Real-ESRGAN) nur an ausgewählten Texturen offline testen.
- KI-Ergebnisse nicht als Vermessungsdaten interpretieren; Eingriff und Modellversion vermerken.
- Bei KI-Texturen Artefakte, Nähte, erfundene Fenster und ggf. Textur-Atlas-Ränder kritisch prüfen.

### 3b. AI-Schritte (Details in [AI-Strategie](AI_STRATEGY.md))

- **Segmentierung:** Kachel aus vielen Blickwinkeln rendern, mit textgesteuertem Segmentierungsmodell labeln, Labels per Mehrheitsentscheid zurück aufs Mesh. Ergebnis: Klasse pro Dreieck.
- **Delighting:** Texturen in Albedo und Schattierung zerlegen; Sonnenrichtung zum Flugzeitpunkt und LoD2-Schattenmasken dienen als Stütze und Prüfung.
- **Materialien:** Normal- und Roughness-Karten pro Klasse (Glas, Wasser, Metall, Dachpappe).
- **Bäume:** Photogrammetrie-Bäume entfernen, durch Instanzen oder Splats ersetzen; Kronen aus Laserscan und Baumkataster.
- **Saliency:** Wichtigkeit pro Kachel und Fläche für die Verteilung von Texturauflösung und LOD.
- Modellversion und Parameter jedes AI-Schritts kommen ins Manifest.

### 4. Klare Licht- und Schattenstrategie

Das Fotomesh kann **eingebrannte** Beleuchtung enthalten. Zusätzliche dynamische Schatten wären dort möglicherweise optisch falsch.

- Explore: fotorealistisches Mesh für die Erlebnisqualität.
- Analyse: geometrisch geeignete LoD2-Oberflächen für die Sonnen-/Schattenberechnung.
- *Delighting* macht das Fotomesh neu beleuchtbar (D-013); Mini-Spike in M0, Umsetzung in M2.
- Besonnung für die Analyse offline als Atlas vorberechnen (D-014).
- Sonnenstand aus Astronomie; nicht durch ein generatives Modell schätzen.

### 5. Streamen

- Räumliche Kachelgrenzen und LOD-Hierarchie.
- Niedrige Detailstufen schnell zuerst anzeigen.
- Kameraabhängiges Nachladen priorisieren.
- Sichtbare Übergänge und Popping minimieren.
- Browser-Cache und GPU-Speicher begrenzen.
- Assets eindeutig versionieren, mit Checksums und Manifest.

## Experimentelle Zukunft: Gaussian Splatting

**Für Hero-Orte in M4 eingeplant, flächendeckend weiter zurückgestellt** (D-010, geändert).

Seit April 2026 sind Gaussian Splats mit hierarchischen LODs im Cesium-/3D-Tiles-Umfeld verfügbar ([Cesium-Blog vom 27.04.2026](https://cesium.com/blog/2026/04/27/3d-gaussian-splats-lod/)). Format: glTF mit `KHR_gaussian_splatting` und `KHR_gaussian_splatting_compression_spz_2`; Cesium nennt Splats als Teil des vorgeschlagenen 3D Tiles 2.0, das Format ist also noch in Bewegung (R-011). Sie könnten Vegetation und fotorealistische Oberflächen lebendiger erscheinen lassen. Das ist zunächst nur eine **Hypothese für unser Material**.

**Grund der Zurückstellung für die Fläche:** Splats speichern Erscheinungsbild aus Aufnahmen; freie Beleuchtung ist damit schwierig. Das Schatten-Argument fällt aber weg, weil Schatten aus LoD2 und Besonnungsatlanten kommen. Es wäre außerdem zu testen, ob die Datenmenge oder GPU-Last gegenüber unserem Mesh wirklich besser ist.

Später prüfen:

1. Separate Splat-Variante aus geeignetem Datensatz oder rechtskonformer Ableitung.
2. Identischer Kameraflug und Gerätevergleich gegenüber Mesh.
3. Messung von Bildqualität, FPS, Ladezeiten, Speicher, Bewegungsartefakten.
4. Möglichkeit für hybrides Rendering: Mesh/LoD2 für Physik, Splats für visuelle Ergänzungen.
5. Nur übernehmen, wenn echte Vorteile messbar sind.

**Kein flächendeckendes Splat-Rendering im MVP; Hero-Orte aus eigenen Aufnahmen in M4.**

## Werkzeugkandidaten

- GDAL/PROJ (pyproj, `projinfo`, `projsync`): Koordinaten, Höhenbezug und GCG2016-Grid (D-023).
- `3d-tiles-validator` und `gltf-validator`: formale Prüfung jeder erzeugten Kachel (0 Fehler als Gate).
- Assimp/Blender: OBJ untersuchen, Import/Export und Reparatur.
- [meshoptimizer](https://github.com/zeux/meshoptimizer): Geometrieoptimierung, Kompression, LOD-Bausteine.
- [glTF Transform](https://gltf-transform.dev/): glTF/GLB-Optimierung.
- [Khronos KTX-Software](https://github.com/KhronosGroup/KTX-Software): Texturkonvertierung.
- Cesium ion / Reality Tiler: Referenzkette für 3D Tiles.
- Lokale 3D-Tiler: gegen Cesium-Ergebnis vergleichen, keine eigene Engine bauen, bevor ein echter Bedarf besteht.
- Segmentierungsmodelle der SAM-Familie, Diffusions-Modelle für Intrinsic Images, PyTorch, Open3D.
- NVIDIA FLIP und LPIPS: Bildqualitätsmetriken.
- gsplat / Brush, SPZ: Gaussian Splats für Hero-Orte.
- Real-ESRGAN oder neuere Super-Resolution: nur Nebentest für Hero-Orte.

## Reproduzierbarkeit

Jede erzeugte Variante erhält:

- Eingangsdatei und Prüfsumme, Quellen-Manifest;
- Toolversionen, Optionen, Run-ID, Datum;
- Anzahl Dreiecke, Materialanzahl, Texturgrößen;
- Gesamtbytes, GPU-Speicher und Browser-Leistungswerte;
- reproduzierbare Kamera-/Lichtreferenz.

Kein Versprechen einer festen Kompressionsquote vor den Messungen.

## Technische Quellen

- [OGC / Cesium 3D Tiles](https://github.com/CesiumGS/3d-tiles)
- [Cesium 3D Gaussian Splats mit LOD, April 2026](https://cesium.com/blog/2026/04/27/3d-gaussian-splats-lod/)
- [Khronos glTF Transform](https://gltf-transform.dev/)
