# Backlog: nächste konkrete Schritte

**Stand:** 2026-12-02 · **Status:** Aufgabenliste, keine Implementierung begonnen

## Priorität P0 — Vor dem Codieren

- [ ] **B-001: Nutzungsbedingungen Berliner 2025er Fotomesh prüfen.** Konkret: Bearbeitung, Cloud-Verarbeitung, öffentliche Ableitungen, Hosting, Namensnennung. Ergebnis in Datenquellen-Dokument eintragen.
- [ ] **B-002: Eine reale Testkachel und zulässige Referenzdaten beschaffen.** Gebiet Museumsinsel/Mitte, alternativ freies Testasset.
- [ ] **B-003: Rohdaten-Inspektionsskript definieren.** Dateigrößen, Dreiecke, Materialien, Texturgrößen, Koordinaten, Grenzen.
- [ ] **B-004: Referenzgeräte und Netzwerkbedingungen festlegen.** Desktop, iPad, iPhone, später Android; reproduzierbarer Kameraflug.
- [ ] **B-005: Reproduzierbares Quellen-Manifest anlegen.** Keine Rohdaten in Git; Datenstand und Prüfsummen erfassen.

## Priorität P1 — Erstes Viewer-Gerüst

- [ ] **B-006: Monorepo-Basis aufsetzen.** Vite, React, TypeScript, CesiumJS, Formatierung, Tests.
- [ ] **B-007: ViewerAdapter und erste Kamera-Presets.** Freiflug/Orbit, Testflug, einfache Touch-Bedienung.
- [ ] **B-008: UI-Hülle bauen.** Vollbild-3D, minimalistische Steuerung, Ladeanzeige.
- [ ] **B-009: Sonne als unabhängiges Modul.** Standort/Datum/Zeitzone → berechneter Sonnenstand.
- [ ] **B-010: Lokales Test-Hosting und CI.** Keine Veröffentlichung lizenzrechtlich ungeklärter Assets.

## Priorität P1 — Pipeline- und Performance-Forschung

- [ ] **B-011: OBJ/glTF/3D-Tiles-Pfad vergleichen.** Echtes LOD und Koordinaten prüfen.
- [ ] **B-012: Geometriekompression testen.** Meshopt und Draco, Dekodierung und Draw Calls messen.
- [ ] **B-013: KTX2-Texturprofile testen.** ETC1S, UASTC, Mipmaps, GPU-Speicher.
- [ ] **B-014: Selektive KI-Texturen ausprobieren.** Nur an nachvollziehbar schwachen Stellen, mit Qualitätsvergleich.
- [ ] **B-015: A/B/C/D-Benchmark anlegen.** Bytes, Ladezeit, Bildqualität, Frame-Zeiten.
- [ ] **B-016: Adaptive Qualitätsstufen implementieren.** Nur auf Grundlage der Messwerte.
- [ ] **B-017: Kachel-Pop-in und Vorladen optimieren.** Vergleich über festen Referenzflug.

## Priorität P2 — Analyse und zusätzliche Daten

- [ ] **B-018: LoD2 als geometrisch getrennten Analyse-Layer laden.**
- [ ] **B-019: Schattentest mit einfachen Referenzgebäuden.** Plausibilitäts- und Genauigkeitstests.
- [ ] **B-020: Erste Datenebene auswählen.** Solar / Bäume / Lärm / Klima.
- [ ] **B-021: Orts- und Adresssuche evaluieren.** Nur bei Bedarf PostGIS und API integrieren.
- [ ] **B-022: Layer-Lizenz-/Provenienzanzeige im Produkt.**

## Parkliste: interessante Experimente, nicht MVP

- [ ] **B-023: Gaussian Splatting oder Mesh/Splat-Hybrid vergleichen.** Derzeit nach hinten gestellt wegen Sonnen-/Schattenphysik.
- [ ] **B-024: KI-Delighting ausprobieren.** Eingebrannte Schatten aus Fototexturen entfernen.
- [ ] **B-025: Historische Luftbilder als Time-Machine-Layer.**
- [ ] **B-026: Direktsonnenstunden für definierte Punkte berechnen.**
- [ ] **B-027: Golden-Hour-Fotografie und geführte Rundflüge.**

## Arbeitsregeln

1. Jede Aufgabe hat ein **Ergebnis**, nicht nur eine technische Aktion.
2. Vor größeren neuen Features einen bestehenden Benchmark erneut ausführen.
3. Ergebnisse, Blocker und Änderungen an Zielen im Repository dokumentieren.
4. GitHub Issues können die Checkliste später ersetzen; diese Datei bleibt bis dahin der gepflegte Backlog.
5. Nicht mehrere neue Plattformdienste integrieren, bevor ein echter Bedarf besteht.

## Naheliegende Reihenfolge für die allererste Arbeit

**B-001 → B-002 → B-003 → B-004 → B-006 → B-007 → B-011 → B-015.**

Damit wissen wir früh, ob Rohdaten, Browser-Streaming und 60-FPS-Ziel überhaupt zusammenpassen.
