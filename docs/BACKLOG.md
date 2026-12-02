# Backlog: nächste konkrete Schritte

**Stand:** 2026-12-02 (überarbeitet) · **Status:** Aufgabenliste, keine Implementierung begonnen

IDs der ersten Fassung bleiben erhalten, wo die Aufgabe weiter besteht. Gestrichene Aufgaben stehen am Ende.

## M0 — Vertikaler Schnitt

- [ ] **B-006: Repo-Grundgerüst.** Vite, React, TypeScript, CesiumJS, Formatierung, Tests; `.gitignore` für Rohdaten (erledigt), CLAUDE.md (erledigt).
- [ ] **B-002: Testkacheln beschaffen.** Eine bis vier Fotomesh-Kacheln Museumsinsel/Mitte plus LoD2 desselben Gebiets.
- [ ] **B-003: Inspektionsskript (Python).** Dateigrößen, Dreiecke, Materialien, Texturgrößen, Koordinaten, Höhenbezug, Grenzen → `benchmarks/`.
- [ ] **B-005: Quellen-Manifest.** Datenstand, Abrufdatum, Prüfsummen; Rohdaten außerhalb von Git.
- [ ] **B-028: Schnelle 3D-Tiles-Konvertierung.** Fotomesh und LoD2 deckungsgleich, Höhenbezug gelöst.
- [ ] **B-007: ViewerAdapter und Kamera-Presets.** Freiflug/Orbit, Touch, Mindesthöhe für Explore.
- [ ] **B-008: UI-Hülle.** Vollbild-3D, minimalistische Steuerung, Ladeanzeige.
- [ ] **B-009: Sonnenstand-Modul.** Standort/Datum/Zeitzone → Azimut und Höhe; Tests für Sommer, Winter, Zeitumstellung.
- [ ] **B-004: Referenzgeräte und Referenzflug.** Konkrete Modelle festlegen (O-004), Playwright-Flug, FPS/Bytes/Ladezeit als JSON.
- [ ] **B-029: Mini-Spike Delighting.** Fünf Texturen, Vorher/Nachher-Vergleich, lokal auf dem Mac mini M4; klärt, ob PyTorch MPS mit 16 GB reicht; kleine Modellvarianten zuerst (D-018).
- [ ] **B-042: Kostenrahmen einrichten.** Kostenlog `benchmarks/costs.md`, Monatslimit Claude-API, Prepaid statt Auto-Aufladen.

## M1 — Renderer und Pipeline

- [ ] **B-030: Renderer-Vergleich.** CesiumJS gegen three.js mit WebGPU und 3DTilesRendererJS, zwei Tage, gleicher Referenzflug → D-005 final.
- [ ] **B-011: Echte LOD-Hierarchie.** OBJ → glTF → 3D Tiles mit mehreren Detailstufen.
- [ ] **B-012: Geometrie.** Meshopt als Default; Draco nur bei Auffälligkeiten vergleichen.
- [ ] **B-013: KTX2-Profile.** ETC1S, UASTC, Mipmaps, GPU-Speicher.
- [ ] **B-015: Benchmark mit Bildmetriken.** Varianten A (Referenz), B (optimiert), C (kompakt); FLIP und LPIPS an festen Kamerapositionen.
- [ ] **B-016: Adaptive Qualität.** Dynamische Auflösung mit Hysterese, TAA-Upsampling.
- [ ] **B-031: JS-Bundle-Budget.** Größe von Renderer und App messen und begrenzen.
- [ ] **B-010: Privates Test-Hosting und CI.** Cloudflare hinter Login.

## M2 — AI-Kern

- [ ] **B-032: Mesh-Segmentierung (E-AI-2).** Multi-View-Rendering, textgesteuerte Segmentierung, Rückprojektion.
- [ ] **B-024: Delighting (E-AI-1).** Albedo/Schattierung, gestützt durch Sonnenrichtung und LoD2-Schatten.
- [ ] **B-033: Materialschätzung.** Normal- und Roughness-Karten pro Klasse.
- [ ] **B-034: Baumkronen.** Laserscan-Daten beschaffen, Kronen ableiten, Photogrammetrie-Bäume ersetzen.
- [ ] **B-018: LoD2 als Analysegeometrie.** Koordinatengenau zum Fotomesh.
- [ ] **B-035: Besonnungsatlas (E-AI-4).** Offline-Raytracing, kompakte Kodierung, Shader-Auswertung.
- [ ] **B-019: Schatten-Plausibilität.** Einfache Referenzgebäude und Fotos zu bekannten Zeitpunkten.
- [ ] **B-036: Perzeptuelle Byte-Verteilung (E-AI-3).** Saliency plus Segmentierung steuern Texturauflösung und LOD.
- [ ] **B-017: Prefetching.** Kacheln entlang bekannter Routen vorladen.

## M3 — Stadt-Agent und Leitfragen

- [x] **B-037: Leitfragen auswählen.** Leitfragen 1 und 2, Sonne und Schatten (D-017).
- [ ] **B-038: Stadt-Agent (E-AI-5).** Worker mit Claude-API, Tools für Geocoding, Besonnung, Layer, Kamera, Zeit.
- [ ] **B-039: Klick-Steckbrief.** Gebäudedaten plus kurze Zusammenfassung.
- [ ] **B-040: Fenster- und Balkon-Besonnung.**
- [ ] **B-026: Sonnenstunden für gewählte Punkte.**
- [ ] **B-022: Quellen- und Genauigkeitsanzeige im Produkt.**

## M4 — Showcase

- [ ] **B-023: Gaussian Splats für Hero-Orte.** Eigene Aufnahmen, SPZ, als 3D-Tiles-Inhalt.
- [ ] **B-027: Geführte Erzähl-Flüge und Golden Hour.**
- [ ] **B-025: Zeitreise 1928.** Registrierung und Änderungserkennung.
- [ ] **B-041: Demo-Video und Fallstudie.**

## Gestrichen oder verschoben

- ~~B-001: Nutzungsbedingungen prüfen~~ — entfällt, persönliches Projekt (D-012).
- ~~B-014: Selektive KI-Texturen als eigene Variante D~~ — nur noch Nebentest für Hero-Orte (D-009).
- B-021: Eigene Orts-/Adresssuche mit PostGIS — verschoben; der Agent nutzt einen öffentlichen Geocoder.
- B-020: Zusatzlayer Hitze und Grün — nach dem MVP (D-017).

## Arbeitsregeln

1. Jede Aufgabe hat ein **Ergebnis**, nicht nur eine technische Aktion.
2. Vor größeren neuen Features den Referenzflug erneut ausführen.
3. Ergebnisse, Blocker und Zieländerungen im Repository dokumentieren; neue Erkenntnisse als kurze Einträge in DECISIONS.md und als Dateien in `benchmarks/`, die Docs nicht weiter aufblähen.
4. GitHub Issues können die Checkliste später ersetzen.
5. Nicht mehrere neue Plattformdienste integrieren, bevor ein echter Bedarf besteht.

## Reihenfolge für die allererste Arbeit

**B-006 → B-002 → B-003 → B-028 → B-007 → B-009 → B-004**, parallel B-029.
