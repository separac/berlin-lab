# Architektur- und Produktentscheidungen (Decision Log)

**Stand:** 2026-12-02 (überarbeitet)

Dieses Dokument hält fest, **was wir entschieden haben, warum und was noch veränderbar ist**. Neue Entscheidungen werden unten ergänzt. Bei späteren Änderungen die alte Entscheidung nicht lautlos überschreiben, sondern Datum und Grund notieren.

## D-001 — Name: Berlin Lab

**Status:** entschieden · **Datum:** 2026-12-02

Das Projekt heißt **Berlin Lab** (Repository: separac/berlin-lab). Der Name lässt Raum für 3D, Stadtgeschichte, Klima, Mobilität, KI und weitere Experimente. Ein enger Name wie „Sunflight“ wäre zu stark auf Sonnenanalysen begrenzt.

## D-002 — Hobby, Lernen und Showcase vor Umsatz

**Status:** entschieden

Vorrang haben Entwicklungskompetenz, Einsatz moderner KI-Werkzeuge, technische Substanz, Gestaltung und sichtbare Ergebnisse. Sofortige Monetarisierung ist ausdrücklich kein Muss.

## D-003 — Browser zuerst, mehrere Gerätegrößen

**Status:** entschieden

Primäre Plattform ist eine responsive **Web-App** für Desktop, Tablet und Smartphone. Keine eigene iOS-/Android-App im MVP.

## D-004 — 60-FPS-Anspruch und messbare Qualität

**Status:** entschiedenes Ziel, Umsetzung offen

60 FPS sind ein wichtiges Qualitätsziel auf **definierten Zielgeräten und Referenzszenen**. Die Anwendung soll adaptiv skalieren; absolute Garantien für jede Hardware sind unmöglich.

Die endgültigen Qualitätsbudgets entstehen erst nach einer echten Rohkachel und Performance-Messung.

## D-005 — CesiumJS, React und 3D Tiles als Startarchitektur

**Status:** vorläufig gewählt, technische Validierung ausstehend · **Aktualisiert:** 2026-12-02

**Update 2026-12-02:** CesiumJS bleibt Default, wird aber in M1 zwei Tage lang gegen three.js mit WebGPU und 3DTilesRendererJS verglichen (B-030). Grund: Splats, eigene Shader für Besonnungsatlanten und Compute-Effekte sind in einem WebGL-Renderer mühsam. Danach wird D-005 endgültig entschieden.

React/TypeScript/Vite für UI; CesiumJS für Kamera/Geodaten/3D-Tiles-Rendering; 3D Tiles 1.1 mit glTF/GLB für Streaming. Entscheidung wegen existierender Geofunktionen und LOD-Streaming, nicht als Festlegung auf ewig.

**Alternativen:** Three.js mit mehr Eigenentwicklung; MapLibre als spätere Kartenebene.

## D-006 — Zwei Darstellungszwecke statt unrealistischer Schatten

**Status:** entschiedenes Architekturprinzip

Fotomesh für die optische Explore-Ansicht; geeignetes LoD2-Modell für nachvollziehbare Schattenberechnung. Eingebrannte Schatten in Fototexturen dürfen nicht unbemerkt mit dynamischen Schatten verwechselt werden.

**Update 2026-12-02:** Ziel ist, das Fotomesh per AI-Delighting neu beleuchtbar zu machen (D-013). Der Nutzer sieht dann das schöne Modell mit passenden Schatten; LoD2 bleibt die unsichtbare Rechengeometrie für Analyse und Besonnungsatlanten.

## D-007 — Keine Pflichtdatenbank / kein Rust-Backend im MVP

**Status:** vorläufig gewählt

Statische optimierte Daten über CDN; Sonnenstand und Kamera lokal. PostGIS nur bei benötigter räumlicher Suche/Abfrage; Rust bevorzugt in messbar rechenintensiven Pipelines, nicht reflexartig für HTTP.

## D-008 — Cloudflare als bevorzugtes Hosting

**Status:** Kandidat, noch nicht bestellt oder konfiguriert

Cloudflare Workers Static Assets, R2 und CDN bieten eine passende Trennung von App, API und großen statischen Dateien. Kosten, Datenrechte und tatsächliche Cache-/Netz-Performance vor produktivem Betrieb prüfen.

## D-009 — Erst messen, dann KI-Texturen aufwerten

**Status:** ersetzt am 2026-12-02 durch D-013 und [AI-Strategie](AI_STRATEGY.md)

**Grund der Ersetzung:** Textur-Upscaling ist der schwächste AI-Hebel (erfundene Details, wenig Nutzen aus Flughöhe). Es bleibt nur als Nebentest für Hero-Orte. Ursprünglicher Text:

Keine pauschale KI-Vergrößerung aller Texturen. Zunächst Schärfe/Dateigröße/Geometrie der Rohkachel messen, dann KTX2/LOD/Geometriekompression testen und nur selektiv KI-Upscaling ergänzen. KI-Details werden nicht als Realität ausgegeben.

## D-010 — Gaussian Splatting bewusst für später

**Status:** geändert am 2026-12-02 · **Datum:** 2026-12-02

**Änderung:** Das Schatten-Argument fällt weg, weil Schatten aus LoD2 und vorberechneten Atlanten kommen (D-014). Splats werden in M4 für 3 bis 5 Hero-Orte und als Option für Bäume eingesetzt; als flächendeckende Darstellung bleiben sie außerhalb des MVP. Ursprünglicher Text:

Gaussian Splatting ist ein interessanter Kandidat für lebendigere fotorealistische Stadt- und Vegetationsdarstellung. **Nicht Bestandteil des MVP**, weil frei bewegliche und physikalisch plausible Sonnen-/Schattenberechnung mit Splats nicht einfach abbildbar ist. Als spätere, messbare, eventuell hybride Renderoption dokumentiert. Siehe [City Pipeline](CITY_PIPELINE.md).

## D-011 — GitHub ist die Single Source of Truth

**Status:** entschieden

Ziele, Architektur, Quellen, Entscheidungen, Experimente, Roadmap und Aufgaben werden im Repository gepflegt. Chats und externe Notizen gelten erst nach Übernahme ins Repo als Projektstand. Änderungen am technischen Ansatz werden hier dokumentiert.

## D-012 — Lizenzen sind kein Gate

**Status:** entschieden · **Datum:** 2026-12-02

Berlin Lab ist ein rein persönliches Projekt. Lizenzprüfungen blockieren keine Arbeit mehr (B-001, E0 und die Freigabe-Checkliste entfallen). Es bleiben zwei praktische Regeln: Rohdaten und große generierte Dateien gehören wegen ihrer Größe nicht ins Git, und die App läuft privat hinter einem Login. Vor einer Veröffentlichung (O-006) wird das Thema neu bewertet.

## D-013 — AI-Delighting ist Kernexperiment im MVP

**Status:** entschieden · **Datum:** 2026-12-02

Eingebrannte Schatten werden per intrinsischer Bildzerlegung aus den Fototexturen entfernt, damit das Explore-Modell auf den Sonnenregler reagiert. Das ist der optisch wichtigste Unterschied zu anderen 3D-Stadtviewern. Mini-Spike in M0, volle Umsetzung in M2. Rückfall: Explore mit Originaltexturen und deutlicher Kennzeichnung wie bisher (D-006).

## D-014 — Besonnung wird offline vorberechnet

**Status:** vorgeschlagen · **Datum:** 2026-12-02

Statt Live-Shadow-Maps über das ganze Stadtmesh wird die Sonnen-Sichtbarkeit pro Fassaden- und Dachpunkt über das Jahr offline berechnet (LoD2 plus Baumkronen) und als kompakte Textur gestreamt. Der Browser wertet sie nur noch mit dem aktuellen Sonnenstand aus. Vorteil: Analyse-Qualität bei 60 FPS auch auf Smartphones. Live-Schatten bleiben für die optische Explore-Ansicht möglich. Validierung in E-AI-4.

## D-015 — Stadt-Agent mit Claude ab M3

**Status:** entschieden · **Datum:** 2026-12-02

Ein Agent beantwortet Fragen in natürlicher Sprache, indem er Werkzeuge aufruft (Geocoding, Sonnenstand, Besonnung, Layer, Kamera, Zeit) und die Ansicht steuert. Er rechnet nicht selbst und nennt immer die Datenquelle. Die klassische Bedienung bleibt vollwertig. Umsetzung als kleiner Cloudflare Worker; der API-Schlüssel liegt nie im Client.

## D-016 — Python für die Datenpipeline

**Status:** vorläufig gewählt · **Datum:** 2026-12-02

Pipeline und AI-Schritte in Python (GDAL, Open3D, PyTorch); Node nur für glTF Transform. Rust nur bei einem gemessenen Engpass (D-007 bleibt gültig).

## D-017 — MVP-Ziel: Machbarkeit und Wow-Erlebnis für Sonne und Schatten

**Status:** entschieden · **Datum:** 2026-12-02

Der MVP soll vor allem eine persönliche Frage beantworten: Gelingt es mit modernen AI-Werkzeugen, eine intelligente, innovative Kombination von Methoden zu einem echten Wow-Erlebnis zusammenzubringen? Erster und einziger Anwendungsfall im MVP ist **Sonnenstand und Schatten in Berlin**, also die Leitfragen 1 (Sonne an Fenster, Balkon, Dach) und 2 (sonniger oder schattiger Platz draußen). Weitere Leitfragen und Layer folgen danach.

**Folge:** M2 (Delighting, Besonnungsatlas) und M3 (Agent für Sonnenfragen) haben Vorrang vor zusätzlichen Datenebenen.

## D-018 — Lokal auf dem Mac mini M4, Cloud nur mit Prepaid-Deckel

**Status:** entschieden · **Datum:** 2026-12-02

Alle Pipeline- und AI-Schritte laufen zuerst lokal auf Caspars Mac mini M4 (PyTorch MPS, CPU-Raytracing, Metal-basierte Werkzeuge); lange Laufzeiten über Nacht sind akzeptabel. Cloud-GPUs nur für einzelne Schritte, die lokal nicht laufen, über Prepaid-Guthaben ohne Auto-Aufladen. Gesamtziel unter 100 € bis Ende M3, Einzeldeckel und Kostenlog in der [AI-Strategie](AI_STRATEGY.md). Wird ein Deckel erreicht, entscheidet Caspar neu.

**Begründung:** Der Testausschnitt ist klein, das Projekt ist ein günstiges Experiment, und vorab sollen keine großen Beträge fließen.

**Nachtrag 2026-12-02:** Der Mac mini hat 16 GB gemeinsamen Speicher. Modelle bis etwa 2 bis 3 Milliarden Parameter und gekachelte Verarbeitung laufen lokal; sehr große Modelle nur als einzelne Cloud-Läufe innerhalb des Deckels.

## Offene Entscheidungen

- ~~O-001: Darf das amtliche 2025er Mesh in einer frei zugänglichen App und einem CDN als Ableitung bereitgestellt werden?~~ Entfällt bis zur Veröffentlichung (D-012).
- O-002: Welcher Tiler erzeugt die beste gültige 3D-Tiles-Hierarchie aus den Ausgangsdaten?
- O-003: Welche Texturkompression und LOD-Stufen bringen die beste Qualität pro Byte?
- O-004: Welche konkreten Desktop-/Tablet-/Telefonmodelle werden verbindliche Testgeräte?
- O-005: Welche PostGIS-/Hosting-Kosten entstehen bei echten Zugriffsmustern?
- O-006: Wann ist die App bereit, öffentlich statt privat entwickelt zu werden?
- O-007: Wie genau muss unsere Schattenanalyse für welche Aussage sein?
- ~~O-008: Welche Leitfragen tragen den MVP?~~ Entschieden in D-017.
- ~~O-009: Lokale GPU oder Cloud-GPU?~~ Entschieden in D-018.
- ~~O-011: Arbeitsspeicher des Mac mini M4?~~ 16 GB; Folgen in der [AI-Strategie](AI_STRATEGY.md) und in D-018.
- O-010: Wird der Renderer nach dem Vergleich in M1 CesiumJS oder three.js mit WebGPU?

## Pflegekonvention

Bei einer neuen Entscheidung ergänzen:

- ID, Datum, Status (vorgeschlagen / entschieden / ersetzt);
- Problem und relevante Daten;
- Optionen mit Vor- und Nachteilen;
- Entscheidung und Begründung;
- Mess-/Lizensierungsfolgen und Rückfalloption.
