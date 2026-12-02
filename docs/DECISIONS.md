# Architektur- und Produktentscheidungen (Decision Log)

**Stand:** 2026-12-02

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

**Status:** vorläufig gewählt, technische Validierung ausstehend

React/TypeScript/Vite für UI; CesiumJS für Kamera/Geodaten/3D-Tiles-Rendering; 3D Tiles 1.1 mit glTF/GLB für Streaming. Entscheidung wegen existierender Geofunktionen und LOD-Streaming, nicht als Festlegung auf ewig.

**Alternativen:** Three.js mit mehr Eigenentwicklung; MapLibre als spätere Kartenebene.

## D-006 — Zwei Darstellungszwecke statt unrealistischer Schatten

**Status:** entschiedenes Architekturprinzip

Fotomesh für die optische Explore-Ansicht; geeignetes LoD2-Modell für nachvollziehbare Schattenberechnung. Eingebrannte Schatten in Fototexturen dürfen nicht unbemerkt mit dynamischen Schatten verwechselt werden.

## D-007 — Keine Pflichtdatenbank / kein Rust-Backend im MVP

**Status:** vorläufig gewählt

Statische optimierte Daten über CDN; Sonnenstand und Kamera lokal. PostGIS nur bei benötigter räumlicher Suche/Abfrage; Rust bevorzugt in messbar rechenintensiven Pipelines, nicht reflexartig für HTTP.

## D-008 — Cloudflare als bevorzugtes Hosting

**Status:** Kandidat, noch nicht bestellt oder konfiguriert

Cloudflare Workers Static Assets, R2 und CDN bieten eine passende Trennung von App, API und großen statischen Dateien. Kosten, Datenrechte und tatsächliche Cache-/Netz-Performance vor produktivem Betrieb prüfen.

## D-009 — Erst messen, dann KI-Texturen aufwerten

**Status:** entschiedenes Vorgehen

Keine pauschale KI-Vergrößerung aller Texturen. Zunächst Schärfe/Dateigröße/Geometrie der Rohkachel messen, dann KTX2/LOD/Geometriekompression testen und nur selektiv KI-Upscaling ergänzen. KI-Details werden nicht als Realität ausgegeben.

## D-010 — Gaussian Splatting bewusst für später

**Status:** entschiedenes Scoping · **Datum:** 2026-12-02

Gaussian Splatting ist ein interessanter Kandidat für lebendigere fotorealistische Stadt- und Vegetationsdarstellung. **Nicht Bestandteil des MVP**, weil frei bewegliche und physikalisch plausible Sonnen-/Schattenberechnung mit Splats nicht einfach abbildbar ist. Als spätere, messbare, eventuell hybride Renderoption dokumentiert. Siehe [City Pipeline](CITY_PIPELINE.md).

## D-011 — GitHub ist die Single Source of Truth

**Status:** entschieden

Ziele, Architektur, Quellen, Entscheidungen, Experimente, Roadmap und Aufgaben werden im Repository gepflegt. Chats und externe Notizen gelten erst nach Übernahme ins Repo als Projektstand. Änderungen am technischen Ansatz werden hier dokumentiert.

## Offene Entscheidungen

- O-001: Darf das amtliche 2025er Mesh in einer frei zugänglichen App und einem CDN als Ableitung bereitgestellt werden?
- O-002: Welcher Tiler erzeugt die beste gültige 3D-Tiles-Hierarchie aus den Ausgangsdaten?
- O-003: Welche Texturkompression und LOD-Stufen bringen die beste Qualität pro Byte?
- O-004: Welche konkreten Desktop-/Tablet-/Telefonmodelle werden verbindliche Testgeräte?
- O-005: Welche PostGIS-/Hosting-Kosten entstehen bei echten Zugriffsmustern?
- O-006: Wann ist die App bereit, öffentlich statt privat entwickelt zu werden?
- O-007: Wie genau muss unsere Schattenanalyse für welche Aussage sein?

## Pflegekonvention

Bei einer neuen Entscheidung ergänzen:

- ID, Datum, Status (vorgeschlagen / entschieden / ersetzt);
- Problem und relevante Daten;
- Optionen mit Vor- und Nachteilen;
- Entscheidung und Begründung;
- Mess-/Lizensierungsfolgen und Rückfalloption.
