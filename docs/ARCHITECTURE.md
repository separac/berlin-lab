# Technische Architektur

**Stand:** 2026-12-02 (überarbeitet) · **Status:** Vorläufiger Entwurf, noch nicht implementiert

## Kurzentscheidung

**Client-first, asset-heavy, API-light:** Der Browser rendert die Stadt und berechnet Kamera und Sonnenstand. Große 3D-Daten kommen als statische, optimierte Kacheln über CDN/Objektspeicher. Ein Backend und eine Datenbank kommen erst hinzu, wenn konkrete Funktionen sie benötigen.

Rust ist für rechenintensive Offline-Verarbeitung eine Option, **kein Pflichtbestandteil**. Ein Rust-HTTP-Server allein löst weder Download- noch GPU-Probleme.

## Zwei ernsthafte Architekturvarianten

| | A: Client-first (favorisiert) | B: Serverseitige 3D-Renderfarm |
| --- | --- | --- |
| Berechnung von Bildern | Browser-GPU | Zentrale GPU |
| Übertragung | 3D-Tiles, Texturen | Videostream |
| Latenz / Interaktion | Nach dem Laden meist lokal | Abhängig von Verbindung |
| Betriebskosten | Bei Hobbyprojekt niedrig haltbar | Potenziell hoch |
| Mobilgeräte | Adaptive Qualität nötig | Weniger Geräte-GPU, aber hohe Netzlast |
| Offene Datenebenen | Direkt kombinierbar | Zusätzliche Serverlogik |
| Entscheidung | **Startarchitektur** | Keine MVP-Priorität |

Eine zweite Entscheidung betrifft **3D-Rendering**: CesiumJS ist der Startpunkt. three.js mit WebGPU-Renderer und 3DTilesRendererJS wäre flexibler für eigene Shader (Besonnungsatlanten, Delighting-Relighting), Splats und Compute, müsste aber mehr Geofunktionen selbst abbilden. In M1 werden beide zwei Tage lang am selben Referenzflug verglichen (B-030, D-005); die Entscheidungsregel steht in B-030. Ob 3DTilesRendererJS mit dem WebGPU-Renderer von three.js zusammenarbeitet, ist noch nicht bestätigt. MapLibre eignet sich gut für Karten, weniger als primäre Fotomesh-Engine.

## Komponenten und Verantwortlichkeit

### Web-App

- **React + TypeScript + Vite** für Oberfläche, Navigation und Build.
- **CesiumJS** für Geokoordinaten, 3D-Tiles-Streaming, Kamera und Visualisierung.
- **Tailwind CSS** als mögliche leichte Styling-Schicht.
- **ViewerAdapter** kapselt Cesium-spezifische Aufrufe: Kamera, Kachelquellen, Renderqualität.
- **SolarCore** berechnet Sonne anhand von Zeit und Ort; darf nicht von UI oder API abhängen.
- **LayerRegistry** kennt aktive Datenebenen, Datenstand, Darstellung, Sichtbarkeit und Genauigkeit.
- **State** trennt flüchtige Kamera-/UI-Zustände von später gespeicherten Nutzerprojekten.
- **SunAtlasShader** wertet vorberechnete Besonnungsatlanten mit dem aktuellen Sonnenstand aus (D-014).
- **AgentBridge** nimmt Tool-Aufrufe des Stadt-Agenten entgegen (Kamera fliegen, Zeit setzen, Layer schalten) und gibt Ergebnisse zurück.

### Datenverarbeitung, außerhalb des Nutzerbrowsers

- Geodaten importieren, Projektionen umrechnen und Herkunft festhalten.
- Fotogrammetrie-OBJ samt Texturen validieren.
- Mehrere Detailstufen erzeugen und Kachelhierarchie bauen.
- Geometrie und Texturen komprimieren.
- AI-Schritte: Segmentierung, Delighting, Materialschätzung, Baumkronen, Saliency (siehe [AI-Strategie](AI_STRATEGY.md)).
- Besonnungsatlanten per GPU-Raytracing über LoD2 plus Baumkronen berechnen.
- Testvarianten erstellen, Bildmetriken (FLIP, LPIPS) und Leistungsberichte erzeugen.
- Sprache: Python (D-016). Große Eingabedaten **nicht** in GitHub ablegen.

### Bereitstellung

- **Cloudflare Workers Static Assets** als Hosting-Kandidat für die Web-App.
- **Cloudflare R2 + CDN** als Kandidat für 3D Tiles, KTX2 und vorberechnete Layer.
- **Cloudflare Workers** für kleine APIs, zuerst den Stadt-Agenten (Claude-API, Schlüssel nur serverseitig).
- Privater Zugang hinter Login, solange nicht veröffentlicht.
- **PostgreSQL/PostGIS** erst für echte räumliche Datenbankabfragen, Suche, Nutzerprojekte oder personalisierte Abfragen.
- Backend zunächst TypeScript; Rust/Axum nur, falls ein profilierter Engpass die Einführung rechtfertigt.
- Keine permanente Echtzeit-Backend-Berechnung für Kamerabewegungen.

## Datenfluss

    Berlin Open Data / LoD2 / Fotomesh
                   |
                   v
        Lokale/CI-Datenpipeline
       |      |       |       |
       v      v       v       v
      LOD   Meshopt   KTX2  Provenienz
       \      |       /       /
        \     |      /       /
         v    v     v       v
        3D Tiles / statische Layer
                   |
             R2 + CDN
                   |
                   v
           Browser: CesiumJS
             ^          |
             |          v
       React-UI     Kamera/Sonne
                   |
            optional API/PostGIS

**Wichtig:** 3D Tiles sind eine räumliche Hierarchie aus Detailstufen, nicht nur in kleinere Dateien geschnittene OBJ-Archive. Bei 3D Tiles 1.1 kommt häufig glTF/GLB als Inhalt einer Kachel zum Einsatz.

## Zwei Modelle, zwei Zwecke

**Explore-Modell:** fotorealistisches Berliner Mesh, Bildqualität und Geschwindigkeit priorisiert. Eingebackene Schatten in Fototexturen sind zu berücksichtigen.

**Analyse-Modell:** vereinfachte, georeferenzierte Gebäudeoberflächen (LoD2), später Vegetation. Hier steht nachvollziehbare Sonnen-/Schattenberechnung im Mittelpunkt.

Beide müssen **koordinatengenau ausgerichtet** sein. Das System zeigt ausdrücklich, ob es einen dekorativen visuellen Eindruck oder eine berechnete Analyse liefert.

## Zentrale Typen (Entwurf, nicht Code)

- **GeoPosition:** Länge, Breite, Höhe, Höhenbezug, Koordinatenreferenz.
- **CameraPose:** Position, Blickrichtung, Ziel, eventuell Bewegungsmodus.
- **LayerDefinition:** ID, Quelle, Datenstand, Lizenz, Raumbezug, Eignung für Analyse.
- **TileVariant:** Version, räumliches Gebiet, LOD, Kompressionsprofil, Dateigröße, Prüfsummen.
- **SunState:** Datum/Uhrzeit inkl. Zeitzone, Ort, Azimut und Höhe.
- **BenchmarkRun:** Device, Browser, Kameraablauf, Netzwerkprofil, Code-/Asset-Version, Leistungswerte.

## API-Verträge (erst später nötig)

- POST /api/agent : Frage an den Stadt-Agenten; Antwort enthält Text, Quellen und Tool-Aufrufe für den Viewer.

- GET /api/places?q=... : Suche nach georeferenzierten Orten.
- GET /api/layers : Metadaten zu verfügbaren Ebenen.
- GET /api/locations/{id}/insights : versionierte Analysedaten.

Keine API für jedes Kamerabild oder für jeden Frame. Versions- und Cache-Eigenschaften sollen Teil der Asset-URLs sein.

## Performance-/Betriebsgrundsätze

- Rendern und Datenübertragung getrennt messen.
- Langsame oder fehlende Kacheln dürfen die Benutzeroberfläche nicht blockieren.
- CDN-Caching mit versionierten, unveränderlichen Dateinamen.
- Abbruch und Priorisierung von Downloads beim schnellen Kameraschwenk.
- Kontinuierliche Wiedergabe wichtiger Referenzflüge auf Desktop und Mobilgeräten.
- Keine Nutzerverfolgung ohne Bedarf; Datenschutz und externe Kartenanbieter gesondert prüfen.

## Repo-Zielstruktur (größtenteils noch nicht angelegt)

    apps/web/              React, Cesium, Solar-UI, Referenzflug (vorhanden)
    packages/solar-core/   SolarCore: NREL SPA in TypeScript, Zeitzonen (vorhanden)
    pipelines/             Python-Paket berlin_lab_pipeline: Inspektion, Manifest, Georeferenz, OBJ → 3D Tiles (vorhanden)
    services/api/          Worker, zuerst Stadt-Agent
    packages/geo/          Koordinaten & Georeferenzierung
    packages/shared/       gemeinsame Typen
    pipelines/mesh/        Import, Reprojektion, LOD, Kacheln
    pipelines/textures/    Delighting, Materialien, KTX2, Qualitätsvergleich
    pipelines/ai/          Segmentierung, Saliency, Baumkronen
    pipelines/solar/       Besonnungsatlanten
    pipelines/import/      zusätzliche Open-Data-Ebenen
    infrastructure/        Deployment & Konfiguration
    docs/                  diese Dokumentation
    benchmarks/            Messwerte und Berichte (JSON, Markdown)
    scripts/               Hilfsskripte, z. B. Doku-Prüfung (vorhanden)
    .github/workflows/     Tests und Deployment

## Noch zu klären

1. Renderer nach dem Vergleich in M1 (O-010).
2. Geeigneter 3D-Tiler (Cesium ion, lokales Werkzeug oder eigene Orchestrierung).
3. Reale Datenformate, Höhenreferenzen, Kachelgrenzen und Koordinaten.
4. Verfügbarkeit einzelner Browser-/WebGL-Erweiterungen und mobiler Grafikfunktionen.
5. Ob wir für Schatten LoD2-Gebäude direkt rendern oder eine zusätzliche Geometrievariante erzeugen.
6. Ob Desktop und mobile Hardware eine einheitliche Renderpipeline erlauben.
7. Höhenbezug: Berliner Daten liegen meist in ETRS89/UTM 33N mit Normalhöhen (DHHN2016), 3D-Renderer rechnen mit Ellipsoidhöhen. Lösungsweg in D-023, Prüfung in E-GEO (B-043).
8. Basiskarte und Gelände: CesiumJS nutzt standardmäßig Cesium ion (Token nötig); Alternative ist ein eigenes Berliner Geländemodell.
