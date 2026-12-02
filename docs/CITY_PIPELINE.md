# City Pipeline: Daten kleiner, schöner und schneller machen

**Stand:** 2026-12-02 · **Status:** Designhypothese und geplanter Versuch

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
    1. Inspect: Dreiecke, Texture-Atlas, Metadaten, Lizenz
         |
         v
    2. Repair/normalize: Georeferenz, Normals, Materialdaten
         |
         v
    3. Hierarchical LOD: Geometrie & räumliche Unterteilung
         |
         +--> Meshopt / Draco / Quantisierung (Vergleich)
         |
         +--> Original-/kompakte Texturen
         |       |
         |       +--> KTX2 ETC1S / UASTC + Zstd
         |       +--> optional selektives KI-Upscaling
         |
         v
    4. glTF/GLB + 3D-Tiles-Hierarchie
         |
         v
    5. Validieren, Benchmarking, Versionsmanifest
         |
         v
    R2/CDN (nur rechtlich freigegebene Assets)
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

### 4. Klare Licht- und Schattenstrategie

Das Fotomesh kann **eingebrannte** Beleuchtung enthalten. Zusätzliche dynamische Schatten wären dort möglicherweise optisch falsch.

- Explore: fotorealistisches Mesh für die Erlebnisqualität.
- Analyse: geometrisch geeignete LoD2-Oberflächen für die Sonnen-/Schattenberechnung.
- Optionaler KI-Ansatz *Delighting* (bestehende Schatten aus Texturen entfernen) erst nach Qualitätsstudie.
- Sonnenstand aus Astronomie; nicht durch ein generatives Modell schätzen.

### 5. Streamen

- Räumliche Kachelgrenzen und LOD-Hierarchie.
- Niedrige Detailstufen schnell zuerst anzeigen.
- Kameraabhängiges Nachladen priorisieren.
- Sichtbare Übergänge und Popping minimieren.
- Browser-Cache und GPU-Speicher begrenzen.
- Assets eindeutig versionieren, mit Checksums und Manifest.

## Experimentelle Zukunft: Gaussian Splatting

**Bewusst zurückgestellt, nicht verworfen.**

Seit April 2026 sind Gaussian Splats mit hierarchischen LODs im Cesium-/3D-Tiles-Umfeld verfügbar. Sie könnten Vegetation und fotorealistische Oberflächen lebendiger erscheinen lassen. Das ist zunächst nur eine **Hypothese für unser Material**.

**Grund der Zurückstellung:** Splats speichern Erscheinungsbild aus Aufnahmen; korrekte frei bewegliche Beleuchtung und Sonnen-/Schattenphysik sind damit nicht ohne Weiteres gewährleistet. Es wäre außerdem zu testen, ob die Datenmenge oder GPU-Last gegenüber unserem Mesh wirklich besser ist.

Später prüfen:

1. Separate Splat-Variante aus geeignetem Datensatz oder rechtskonformer Ableitung.
2. Identischer Kameraflug und Gerätevergleich gegenüber Mesh.
3. Messung von Bildqualität, FPS, Ladezeiten, Speicher, Bewegungsartefakten.
4. Möglichkeit für hybrides Rendering: Mesh/LoD2 für Physik, Splats für visuelle Ergänzungen.
5. Nur übernehmen, wenn echte Vorteile messbar sind.

**Kein Standard-Splat-Rendering in MVP 1.**

## Werkzeugkandidaten

- GDAL/PROJ: Koordinaten und Geodaten.
- Assimp/Blender: OBJ untersuchen, Import/Export und Reparatur.
- [meshoptimizer](https://github.com/zeux/meshoptimizer): Geometrieoptimierung, Kompression, LOD-Bausteine.
- [glTF Transform](https://gltf-transform.dev/): glTF/GLB-Optimierung.
- [Khronos KTX-Software](https://github.com/KhronosGroup/KTX-Software): Texturkonvertierung.
- Cesium ion / Reality Tiler: Referenzkette für 3D Tiles; Nutzungsbedingungen und Hochladen amtlicher Daten zuvor prüfen.
- Lokale 3D-Tiler: gegen Cesium-Ergebnis vergleichen, keine eigene Engine bauen, bevor ein echter Bedarf besteht.
- Real-ESRGAN / Upscayl: optionaler Offline-Test zur Texturaufwertung.

## Reproduzierbarkeit

Jede erzeugte Variante erhält:

- Eingangsdatei und Prüfsumme, Lizenz-Manifest;
- Toolversionen, Optionen, Run-ID, Datum;
- Anzahl Dreiecke, Materialanzahl, Texturgrößen;
- Gesamtbytes, GPU-Speicher und Browser-Leistungswerte;
- reproduzierbare Kamera-/Lichtreferenz.

Kein Versprechen einer festen Kompressionsquote vor den Messungen.

## Technische Quellen

- [OGC / Cesium 3D Tiles](https://github.com/CesiumGS/3d-tiles)
- [Cesium 3D Gaussian Splats mit LOD, April 2026](https://cesium.com/blog/2026/04/27/3d-gaussian-splats-lod/)
- [Khronos glTF Transform](https://gltf-transform.dev/)
