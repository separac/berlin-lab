# Backlog

**Stand:** 2026-12-04 · **Status:** Einzige Aufgabenliste des Projekts (D-022), keine Implementierung begonnen

## Lesart

- Jede Aufgabe hat ein **Ergebnis** (woran man „fertig“ erkennt), **Abhängigkeiten** (`nach:`) und bei Spikes einen **Zeitrahmen**.
- Meilenstein-Ziele, Gates und Aufwand stehen in der [Roadmap](ROADMAP.md), Versuchsdesigns in [Experimente](EXPERIMENTS.md).
- IDs werden nie neu vergeben. Erledigte Aufgaben bleiben mit `[x]` stehen, gestrichene unten mit Grund.
- `python3 scripts/check_docs.py` prüft, dass jede hier genannte ID existiert und jede ID in Roadmap, Experimenten und Risiken auf diese Liste zeigt.

## Arbeitsregeln (D-021)

1. **WIP-Limit 2:** höchstens zwei Aufgaben gleichzeitig in Arbeit, davon höchstens ein Spike.
2. **Zeitrahmen ist hart:** Ist ein Spike nach dem Zeitrahmen nicht entschieden, wird das Zwischenergebnis festgehalten und an der Abbruchregel der Roadmap entschieden, nicht verlängert.
3. Vor größeren neuen Features den Referenzflug erneut ausführen.
4. Ergebnisse als Datei in `benchmarks/`, Entscheidungen als Eintrag in DECISIONS.md; die übrigen Docs nicht weiter aufblähen.
5. Kein neuer Plattformdienst vor einem konkreten Bedarf.

## M0 — Durchstich

- [x] **B-006: Repo-Grundgerüst.** Vite, React, TypeScript, CesiumJS (Version gepinnt), Formatierung, Tests. *Ergebnis:* `npm run dev` zeigt einen leeren Globus, `npm test` läuft. `.gitignore` und CLAUDE.md sind erledigt. *Stand 2026-12-02:* npm-Workspaces, CesiumJS 1.148.0 gepinnt, Vitest, ESLint, Prettier, Playwright 1.63.
- [ ] **B-002: Testdaten beschaffen.** LoD2 über den ATOM-Dienst, eine bis vier Fotomesh-Kacheln Museumsinsel/Mitte aus dem Downloadportal. *Ergebnis:* Dateien lokal, Abrufdatum notiert. *Hinweis:* Portal war am 2026-12-02 in Wartung (R-007); LoD2 zuerst. *Stand 2026-12-04:* Eine Mesh-Kachel Museumsinsel über den TUM-Spiegel geholt (B-050, D-025); LoD2-Kacheln 391_5820 und 391_5819 über den ATOM-Dienst geholt und in `data-manifest.json` eingetragen. Fotomesh aus dem Downloadportal offen.
- [ ] **B-050: Fotorealistischer Test mit TUM-Kachel.** MovingDrone-Kachel 3912_58200_-002 (Museumsinsel) mit `bl-fetch-tum` laden, mit `bl-convert --max-texture … --meshopt` in Varianten für Desktop und iPhone umwandeln, im Viewer mit `?focus=1` zeigen (D-025). *Ergebnis:* Kachel lädt fehlerfrei, Referenzflug auf dem iPhone 16 Pro gemessen. *Stand 2026-12-03:* Download, Konvertierung (Validator 0 Fehler) und Viewer-Einbindung fertig, siehe `benchmarks/convert-tum-3912_58200.json`; Flug auf dem iPhone offen.
- [ ] **B-051: Sonne und Schatten auf dem Fotomesh.** Datum, Uhrzeit und Tagesablauf-Animation steuern Licht und Schlagschatten auf der TUM-Kachel, Sonnenrichtung aus SolarCore (D-026). *Nach:* B-050, B-009. *Ergebnis:* Schatten laufen flüssig auf dem iPhone 16 Pro, Referenzflug mit Schatten gemessen. *Stand 2026-12-03:* Viewer, Zeitregler und Artefakt fertig; Kosten der Schattenkarte relativ gemessen (`benchmarks/shadows-tum-3912_58200.json`, SwiftShader); Messung auf dem iPhone offen.
- [ ] **B-052: Schatten des Bildflugs aus der Geometrie entfernen.** `bl-delight-geo` schätzt die Sonne zur Aufnahmezeit, rechnet eine Schattenmaske per Raycast und hellt sie in der Textur auf (D-027). *Nach:* B-050, B-029. *Ergebnis:* Viewer schaltet zwischen Original und entschattet um, Vorher/Nachher dokumentiert. *Stand 2026-12-04:* Lauf in der Cloud in 196 s, Sonne 239°/49° (Mitte Juni bis Anfang Juli, ca. 15:40), Kacheln und Artefakt mit Umschalter fertig (`benchmarks/delight-geo-tum-3912_58200.json`); Beurteilung auf dem iPhone offen.
- [ ] **B-054: Volle Texturauflösung beim Ranzoomen.** `bl-texture-lod` baut für die TUM-Kachel vier Texturstufen (1, 4, 16, 64 Zellen), jede Zelle mit eigenem Atlas aus den Original-UV-Inseln; feinste Stufe 1:1 aus dem 8192er-Atlas (D-030). Viewer mit Speicherbudget `&tilecache=`. *Nach:* B-050. *Ergebnis:* Nahansicht so scharf wie das Original, Speicher auf dem iPhone 16 Pro gemessen. *Stand 2026-12-04:* Pipeline und Viewer fertig, Original und entschattete Variante gebaut (je rund 45 MB, 85 Kacheln, 83 s), Vorher/Nachher in `benchmarks/texture-lod-tum-3912_58200.json`; Messung auf dem iPhone offen. Nächste Hebel: Geometrie der groben Stufen vereinfachen (B-011), KTX2 (B-013).
- [ ] **B-055: Test KI-Hochskalierung der Nahtexturen.** `bl-texture-upscale` rechnet die Atlanten der feinsten Stufe mit Real-ESRGAN (realesr-general-x4v3, ONNX Runtime, ohne PyTorch) doppelt so fein; eigenes Tileset, Schalter „KI-geschärft (Test)“ mit Hinweis (E-AI-6, D-030). *Nach:* B-054. *Ergebnis:* Vorher/Nachher an festen Kamerapunkten, Laufzeit und Speicher. *Stand 2026-12-04:* 64 Atlanten (100 Mpx) in 17 min auf 4 CPU-Kernen im Cloud-Container, 46 MB; Kanten etwas knackiger, Flächen glatter, Gewinn klein gegenüber dem Sprung von 40 auf 10 cm, Speicher in der Nahansicht rund doppelt (`benchmarks/texture-lod-tum-3912_58200.json`). Urteil von Caspar offen.
- [x] **B-056: Viewer-Bedienung für Variantenvergleich.** Statt eines Schalters pro Test: benannte Varianten, ein A/B-Vergleich mit Taste V, feste Testszenen (21. Juni 9:00 und 18:30, 21. Dez. 12:00), Einzelschalter eingeklappt, Zustand mit Kamera im Link (D-032). *Nach:* B-052, B-053, B-055, B-034. *Ergebnis:* Jede bisherige Kombination bleibt erreichbar, ein Vergleich braucht zwei Klicks. *Stand 2026-12-04:* Umgesetzt in `apps/web/src/variants.ts` mit Tests; neue Varianten kommen als Option auf eine Achse.
- [ ] **B-057: KI-Detail für Texturen (Rendern, KI, Zurückbacken).** `bl-detail` rendert einen Block aus 105 Drohnen-, Schräg- und Senkrechtansichten, ein Bildmodell schärft die Ansichten auf dem Mac mini (`scripts/detail_enhance_mlx.py`, mflux), `bl-detail bake` backt sie über die Geometrie in einen neuen 5,5-cm-Atlas zurück; Baumkronen aus `bl-trees` behalten die Originaltextur (D-033, E-AI-7). Der Block kommt als Aufsatz (`--patch-only`, 3 bis 4 MB) auf die entschattete Kachel; der Viewer schneidet ihn per Clipping-Polygon aus der Kachel aus. Viewer: Textur-Optionen „Block 5 cm“ (ohne KI), „KI SeedVR2“, „KI FLUX.2“ mit A/B-Vergleichen. *Nach:* B-052, B-055, B-034. *Ergebnis:* Vorher/Nachher an festen Ansichten, Laufzeit und Speicher. *Stand 2026-12-05:* Block Alte Nationalgalerie/Kolonnadenhof gerechnet: SeedVR2 3B (150 s/Bild, 18 GB MLX-Spitze) ändert praktisch nichts; FLUX.2 Klein 4B (127 s/Bild, 13 GB) bringt viel Detail (Pflaster, Quader, Säulen, Fenster), erfindet aber Herbstlaub und verschiebt Farben (`benchmarks/detail-tum-3912_58200.json`). Urteil von Caspar offen. Nächste Hebel: Mehransichts-konsistente Generierung statt Einzelbild, Geometrie verbessern (Fassaden aus LoD2), Ausschnitt ausweiten.
- [ ] **B-058: Hybrid-Geometrie mit modellierten Bäumen.** `bl-hybrid` baut für den Block aus B-057 eine Hülle aus LoD2-Wänden und -Dächern, behält das Fotomesh nur bei Säulen, Portiken und Vorbauten, schneidet Baumklumpen aus und schließt den Boden; Kronen kommen aus dem TrueDOP 2025 (Infrarot, NDVI) plus Mesh-Höhe; `bl-tree-models` baut pro Krone ein Modell aus Ästen und Blattkarten; Textur aus den Ansichten von B-057 (ohne KI und FLUX.2) zurückgebacken (D-034, E-AI-8). Viewer: Textur-Optionen „Hybrid“ und „Hybrid + FLUX.2“, Vergleiche gegen das Fotomesh. *Nach:* B-057, B-034. *Ergebnis:* Vorher/Nachher an festen Ansichten, Zahlen in `benchmarks/hybrid-tum-3912_58200.json`. *Stand 2026-12-05:* Block gerechnet, 13 Kronen, Bäume und Kanten deutlich besser, Boden unter Kronen und ersetzte Wandflächen noch unruhig. Urteil von Caspar offen. Nächste Hebel: Fenster als Laibungen (Segmentierung) und KI-Normalen auf dem Mac mini, Inpainting unter Kronen, Laub nach Jahreszeit.
- [ ] **B-059: Skalierbare Standard-Pipeline, Phase A: Laserscan als Messschicht.** `bl-als` holt einzelne 1-km-Kacheln des Laserscans 2025 (unbelaubt, dl-de/zero) per HTTP-Range aus den Regionsarchiven. `bl-hybrid canopy/shell --als` übernimmt das Gelände, Stamm, Kronenansatz und Höhe jedes Baums sowie Dachaufbauten als Quader. `bl-tree-models` lässt die Äste zu den Laserechos wachsen (D-035, E-AI-9). Die drei Testblöcke Museumsinsel, Kollwitzkiez (Gründerzeit) und Karl-Marx-Allee (Plattenbau) laufen mit denselben Parametern. Plan der vier Phasen: Claude Doc „Skalierbare KI-Optimierungs-Pipeline“. *Nach:* B-058. *Ergebnis:* Vorher/Nachher gegen B-058 und das Fotomesh, Zahlen in `benchmarks/als-phase-a.json`. *Gate:* Bäume und Dächer gewinnen Caspars Blindvergleich gegen B-058 auf allen drei Blöcken. *Stand 2026-12-06:* Alle drei Blöcke gerechnet. 220 von 222 Kronen mit Laserechos, 23, 58 und 5 Dachaufbauten, Hülle 30 s statt bis zu 21 min (npz-Fix), Zurückbacken 4 bis 7 min pro Block. Laub etwas dunkel, Baummodelle für große Flächen zu schwer (Detailstufen fehlen), Kachelgrenzen von Hand. Caspars Urteil offen.
- [ ] **B-003: Inspektionsskript (Python).** Dateigrößen, Dreiecke, Materialien, Texturgrößen, Bodenauflösung der Textur in cm/px, Koordinatenbereich, vermutetes CRS. *Nach:* B-002. *Ergebnis:* `benchmarks/baseline.json`. *Stand:* Skript `bl-inspect` fertig und getestet; Lauf mit echten Daten offen.
- [ ] **B-005: Quellen-Manifest.** Herausgeber, URL, Abrufdatum, Datenstand, CRS, Höhenbezug, Prüfsummen. *Nach:* B-002. *Ergebnis:* `data-manifest.json` im Repo, Rohdaten außerhalb. *Stand:* `bl-manifest add/verify` fertig; Einträge entstehen beim Download.
- [ ] **B-043: Georeferenz-Kette und Passpunkte.** Transformation EPSG:25833 + DHHN2016 → Ellipsoidhöhen für den Renderer mit PROJ und GCG2016 (D-023); mindestens 5 Passpunkte aus amtlichen Koordinaten. *Nach:* B-003. *Ergebnis:* Versatz-Tabelle in `benchmarks/georef.json` (E-GEO). *Zeitrahmen:* 6 h. *Stand:* `bl-georef check/passpoints` fertig; bricht ab, wenn das GCG2016-Grid fehlt, statt still ohne Geoid zu rechnen. Grid und Passpunkte auf dem Mac offen. *Stand 2026-12-04:* Mesh gegen LoD2 mit `bl-align-lod2` gemessen (Raycast von 61 Gebäuden ins Mesh): waagerechter Versatz 9 cm, flache Dächer 9 cm, Gate-Paar mesh-lod2 bestanden (`benchmarks/align-lod2-tum-3912_58200.json`). Der Vergleich mit amtlichen Punkten fehlt noch.
- [ ] **B-028: Schnelle 3D-Tiles-Konvertierung.** Fotomesh und LoD2 als Tileset, noch ohne echte LOD-Hierarchie. *Nach:* B-043. *Ergebnis:* beide Tilesets laden, Validatoren melden 0 Fehler. *Stand:* `bl-convert` für OBJ fertig, Testkachel validiert mit 0 Fehlern und lädt im Viewer; *Stand 2026-12-04:* `bl-convert-lod2` wandelt CityGML (Earcut mit Löchern, Normalen, je Flächentyp eine Farbe) über dieselbe Georeferenz-Kette; 239 Gebäude in 5 s, 320 KB, Validator 0 Fehler (`benchmarks/lod2-shadows-tum-3912_58200.json`). Beide Tilesets laden; offen ist nur die Hierarchie für mehr als eine Kachel (B-011).
- [x] **B-009: Sonnenstand-Modul (SolarCore).** Standort, Datum, Zeitzone → Azimut und Höhe; Tests gegen pvlib-Referenzwerte für ein Jahr in Stundenschritten, Sommer- und Winterzeit, Auf- und Untergang. *Ergebnis:* Tests grün mit maximal 0,01° Abweichung (E4). *Stand 2026-12-02:* `packages/solar-core`, NREL SPA portiert, gemessene Abweichung zu pvlib 0,0000005° (Rundung der Referenzdatei) über 8760 Stunden.
- [ ] **B-007: ViewerAdapter und Kamera-Presets.** Freiflug/Orbit, Touch, Mindesthöhe für Explore; alle Renderer-Aufrufe nur im Adapter (R-006). Sonnenrichtung des Renderers kommt aus SolarCore. *Nach:* B-006, B-009.
- [ ] **B-008: UI-Hülle.** Vollbild-3D, Zeitregler, Ladeanzeige. *Nach:* B-007.
- [ ] **B-049: Zugriff vom echten iPhone und iPad.** Dev-Server im lokalen Netz oder privates Preview, Safari Web Inspector verbunden. *Ergebnis:* Viewer läuft auf beiden Geräten, Remote-Profiling funktioniert.
- [ ] **B-004: Referenzgeräte und Referenzflug.** Geräte laut D-024 (iPhone 16 Pro, iPad Air M3, Mac mini M4), Playwright-Flug mit festen Kamerapunkten; Frame-Zeiten (p50, p95, p99), Bytes, Zeit bis zur ersten nutzbaren Szene. *Nach:* B-028, B-007, B-049. *Ergebnis:* `benchmarks/m0-baseline.json` für drei Geräte. *Stand:* Flug, Messung und JSON-Ausgabe fertig (Playwright und `?autorun=1`); Messungen auf den Geräten offen.
- [ ] **B-029: Mini-Spike Delighting.** Fünf Texturen mit bekannten Schatten, kleine Modellvarianten zuerst, PyTorch MPS. *Nach:* B-003. *Ergebnis:* Schattenrest-Quotient und Speicherbedarf (E-AI-1). *Zeitrahmen:* 8 h. *Stand 2026-12-04:* Lauf mit Intrinsic (Careaga & Aksoy) auf dem Mac mini, MPS, gekachelt: rund 92 s für alle Texturen, bis 7 GiB Speicher; Schattenpixel nur 45 % heller, Schlagschatten bleiben sichtbar, Dächer waschen aus. Nicht brauchbar, weil der Atlas aus kleinen Inseln ohne Bildzusammenhang besteht (`benchmarks/delight-spike-tum-3912_58200.json`). Abgelöst durch B-052 (Schattenmaske aus der Geometrie). Viewer kann eine entschattete Variante per `?alt=` umschalten.
- [ ] **B-042: Kostenrahmen einrichten.** `benchmarks/costs.md`, Monatslimit Claude-API, Prepaid ohne Auto-Aufladen. *Stand:* Kostenlog angelegt; Limits in den Accounts setzt Caspar.
- [x] **B-045: Prüfskript für die Doku.** `scripts/check_docs.py` prüft IDs und relative Links.

## M1 — Renderer, Pipeline, Atlas-Spike

- [ ] **B-044: Atlas-Mini-Spike.** Ein Häuserblock aus LoD2, Sonnen-Sichtbarkeit offline (Embree oder Open3D-Raycasting), einfache Kodierung, Auswertung per CesiumJS `CustomShader`. *Nach:* B-043, B-009. *Ergebnis:* Fehler, Größe und GPU-Zeit gegen Gate M1 (E-AI-4). *Zeitrahmen:* 10 h.
- [ ] **B-030: Renderer-Vergleich.** CesiumJS gegen three.js mit WebGPU und 3DTilesRendererJS, gleicher Referenzflug. *Nach:* B-004, B-044. *Entscheidungsregel:* Wechsel nur, wenn three.js auf dem iPhone mindestens 20 % bessere p95-Frame-Zeit liefert oder der Atlas-Shader in CesiumJS nicht umsetzbar ist; sonst bleibt CesiumJS. WebGPU-Unterstützung von 3DTilesRendererJS vorher prüfen (R-011). *Zeitrahmen:* 16 h.
- [ ] **B-011: Echte LOD-Hierarchie.** OBJ → glTF → 3D Tiles mit mehreren Detailstufen und geometricError pro Ebene. *Nach:* B-028. *Stand 2026-12-04:* Texturstufen für eine Kachel mit `bl-texture-lod` (B-054); offen sind vereinfachte Geometrie pro Stufe und mehrere Kacheln.
- [ ] **B-012: Geometrie.** Meshopt (gltfpack) als Default; Draco nur bei Auffälligkeiten. *Nach:* B-011.
- [ ] **B-013: KTX2-Profile.** ETC1S gegen UASTC, Mipmaps, GPU-Speicher. *Nach:* B-011.
- [ ] **B-015: Benchmark mit Bildmetriken.** Varianten A, B, C; FLIP und LPIPS an festen Kamerapositionen (E2). *Nach:* B-012, B-013.
- [ ] **B-016: Adaptive Qualität.** Dynamische Auflösung mit Hysterese, TAA-Upsampling. *Nach:* B-030.
- [ ] **B-031: JS-Bundle-Budget.** Größe messen (Brotli), Budget aus der Baseline ableiten. *Nach:* B-030.
- [ ] **B-010: Privates Test-Hosting und CI.** Cloudflare hinter Login, CI führt Tests und `scripts/check_docs.py` aus. *Stand:* GitHub-Actions-CI vorhanden (Lint, Typen, Tests, Build, Pipeline-Tests, Doku-Prüfung, Validator); Cloudflare offen.

## M2 — AI-Kern

- [ ] **B-032: Mesh-Segmentierung (E-AI-2).** Multi-View-Rendering, textgesteuerte Segmentierung, Rückprojektion.
- [ ] **B-048: Handgelabelte Stichprobe.** Etwa 300 Dreiecke oder 20 Bildausschnitte pro Klasse aus einer Kachel als Prüfdaten für B-032. *Ergebnis:* `tests/fixtures/segmentation-sample.json`.
- [ ] **B-024: Delighting (E-AI-1).** Albedo/Schattierung für eine ganze Kachel, gestützt durch Sonnenrichtung zum Flugzeitpunkt und LoD2-Schattenmasken. *Nach:* B-029, B-032. *Zeitrahmen:* 16 h plus höchstens ein Cloud-Lauf im Deckel.
- [ ] **B-034: Baumkronen.** Laserscan-Verfügbarkeit und Jahrgang prüfen, Kronen ableiten, Photogrammetrie-Bäume ersetzen. Rückfall: Kronen aus Baumkataster mit Höhenklassen (R-008). *Stand 2026-12-04:* Rückfall umgesetzt (D-031): `bl-trees` setzt 343 Kataster-Bäume als Ellipsoide und ergänzt 119 Kronen aus dem Fotomesh (Museumsgärten fehlen im Kataster); sie werfen im LoD2-Modus Schatten, Laubbäume nur in der Laubzeit (`benchmarks/trees-tum-3912_58200.json`). Offen: Laserscan prüfen, Kronenform aus Messdaten.
- [ ] **B-018: LoD2 als Analysegeometrie.** Koordinatengenau zum Fotomesh, unsichtbar im Explore-Modus. *Nach:* B-043. *Stand 2026-12-04:* Im Viewer wirft LoD2 unsichtbar die Schatten auf das Mesh (D-028), Schalter „Schatten aus“ und Ansicht „LoD2 zeigen“; Referenzflug relativ gemessen. Offen: Messung auf dem iPhone, Baumkronen (B-034), Sonnenstunden aus LoD2 (B-044).
- [ ] **B-035: Besonnungsatlas (E-AI-4).** Ganze Testkachel, LoD2 plus Kronen. *Nach:* B-044, B-034.
- [ ] **B-019: Schatten-Plausibilität.** Analytische Testkörper und mindestens drei eigene datierte Fotos. *Nach:* B-035.
- [ ] **B-046: Delighting-Messung automatisieren.** Schattenrest-Quotient und ΔE2000 an Nähten als Skript, Ergebnis ins Benchmark-JSON. *Nach:* B-032.
- [ ] **B-033: Materialschätzung.** Normal- und Roughness-Karten pro Klasse. *Nach:* B-024. Optional.
- [ ] **B-036: Perzeptuelle Byte-Verteilung (E-AI-3).** Saliency plus Segmentierung steuern Texturauflösung und LOD. Optional.
- [ ] **B-017: Prefetching.** Kacheln entlang bekannter Routen vorladen. Optional.

## M3 — Stadt-Agent und Leitfragen

- [x] **B-037: Leitfragen auswählen.** Leitfragen 1 und 2, Sonne und Schatten (D-017).
- [ ] **B-038: Stadt-Agent (E-AI-5).** Worker mit Claude-API, Tools für Geocoding, Besonnung, Layer, Kamera, Zeit. *Nach:* B-035.
- [ ] **B-047: Agent-Testset.** 20 Fragen mit erwartetem Ort, erwarteten Tool-Aufrufen und einer automatischen Prüfung, dass jede Zahl der Antwort aus einem Tool-Ergebnis stammt. *Ergebnis:* `tests/agent-eval.json` plus Skript.
- [ ] **B-039: Klick-Steckbrief.** Gebäudedaten plus kurze Zusammenfassung.
- [ ] **B-040: Fenster- und Balkon-Besonnung.** *Nach:* B-032, B-035.
- [ ] **B-026: Sonnenstunden für gewählte Punkte.** *Nach:* B-035. *Stand 2026-12-04:* Vorgezogen ohne Atlas (D-031): Tipp auf einen Ort zeigt für den gewählten Tag Sonnenstunden, sonnige Zeiträume und eine Tagesleiste mit Gebäude- und Baumschatten, gerechnet im Browser gegen LoD2-Dachhöhen und Kronen (rund 60 ms pro Tipp). Offen: Abgleich mit dem Atlas (B-035) und mit datierten Fotos (B-019), Geräte-Test.
- [ ] **B-022: Quellen- und Genauigkeitsanzeige im Produkt.**

## M4 — Showcase

- [ ] **B-023: Gaussian Splats für Hero-Orte.** Eigene Aufnahmen, Training mit Brush oder OpenSplat, Einbindung als 3D-Tiles-Inhalt mit `KHR_gaussian_splatting` und `KHR_gaussian_splatting_compression_spz_2`. *Stand 2026-12-04:* Einbindung, SPZ-Schreiber und Schatten auf Splats im Technik-Test B-053 gelöst; offen sind eigene Aufnahmen und Training.
- [ ] **B-053: Technik-Test Splats mit LoD2-Schatten.** Splats für einen Ausschnitt der TUM-Kachel aus dem entschatteten Mesh, LoD2-Schatten per Höhenkarte im Splat-Shader, Umschalter Mesh/Splats (D-029). *Nach:* B-052, B-018. *Ergebnis:* Splats laden im Viewer, Schatten folgen der Sonne, Kosten gemessen. *Stand 2026-12-04:* `bl-mesh-to-splats` und `bl-lod2-heightmap` fertig, 1,36 Mio. Splats (25 cm) im Artefakt, Schatten und Licht passen zum Mesh; in SwiftShader rund 5× teurer pro Bild (`benchmarks/splats-tum-3912_58200.json`). Messung auf Mac, iPad und iPhone offen (Bildzeit steht jetzt in der Statuszeile).
- [ ] **B-027: Geführte Erzähl-Flüge und Golden Hour.**
- [ ] **B-025: Zeitreise 1928.** Registrierung und Änderungserkennung.
- [ ] **B-041: Demo-Video und Fallstudie.**

## Gestrichen oder verschoben

- ~~B-001: Nutzungsbedingungen prüfen~~ — entfällt, persönliches Projekt (D-012).
- ~~B-014: Selektive KI-Texturen als eigene Variante D~~ — nur noch Nebentest für Hero-Orte (D-009 ersetzt).
- B-021: Eigene Orts-/Adresssuche mit PostGIS — verschoben; der Agent nutzt einen öffentlichen Geocoder.
- B-020: Zusatzlayer Hitze und Grün — nach dem MVP (D-017).

## Reihenfolge für die allererste Arbeit

**Sofort und parallel:** B-006, B-009, B-042, B-049 (brauchen keine Daten).
**Danach:** B-002 → B-003 → B-043 → B-028 → B-007 → B-004, daneben B-029 als einziger Spike.
