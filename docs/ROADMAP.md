# Roadmap

**Stand:** 2026-12-02 (überarbeitet) · **Status:** Reihenfolge festgelegt, Termine bewusst offen

## Warum keine festen Daten?

Es ist ein Hobbyprojekt. Wir planen in **nachprüfbaren Meilensteinen**. Jede Phase endet an einem Gate: einer sichtbaren, messbaren Funktion oder einer belastbaren technischen Entscheidung.

**Änderung gegenüber der ersten Fassung:** Die Rechteprüfung als Startphase entfällt (D-012). Die Roadmap beginnt mit einem lauffähigen Ausschnitt, und die AI-Arbeit ist eine eigene Phase statt einer Parkliste (siehe [AI-Strategie](AI_STRATEGY.md)).

## M0 — Vertikaler Schnitt (ca. 2 Wochen)

**Ziel:** Ein echter Berliner Ausschnitt läuft im Browser und ist gemessen.

- [x] Projektdokumentation im Repository.
- [ ] Repo-Grundgerüst: `.gitignore`, Vite, React, TypeScript, CesiumJS, CLAUDE.md.
- [ ] Eine bis vier Fotomesh-Kacheln Museumsinsel plus LoD2 herunterladen; Inspektionsskript (Python).
- [ ] Schnelle Konvertierung zu 3D Tiles; Fotomesh und LoD2 deckungsgleich im Viewer.
- [ ] Freie Kamera, Orbit, Touch; Sonnenstand-Modul mit Zeitregler, Schatten zunächst über die Shadow Map des Renderers.
- [ ] Playwright-Referenzflug mit FPS-, Byte- und Ladezeitmessung; Werte als JSON in `benchmarks/`.
- [ ] Mini-Spike: Delighting an fünf Texturen.

**Gate:** Referenzflug läuft auf allen Zielgeräten, Baseline steht im Repo.

## M1 — Renderer und Pipeline

**Ziel:** Technische Basis entscheiden und die Pipeline reproduzierbar machen.

- [ ] Zwei-Tage-Vergleich CesiumJS gegen three.js mit WebGPU und 3DTilesRendererJS; danach D-005 final.
- [ ] Python-Pipeline: Import, Reprojektion, echte 3D-Tiles-LOD-Hierarchie.
- [ ] Meshopt als Default, KTX2 ETC1S gegen UASTC.
- [ ] Automatische Qualitätsmessung mit FLIP und LPIPS gegen die Referenz.
- [ ] Dynamische Auflösung mit Hysterese, JS-Bundle-Budget.
- [ ] Lokales und privates Test-Deployment (Cloudflare, hinter Login), CI.

**Gate:** Renderer entschieden, optimierte Variante schlägt die Referenz bei gleicher Optik.

**Kosten:** Pipeline läuft lokal auf dem Mac mini M4 (D-018).

## M2 — AI-Kern

**Ziel:** Das Fotomesh reagiert auf die Uhrzeit, und Besonnung ist berechnet statt geschätzt.

- [ ] Semantische Mesh-Segmentierung (E-AI-2).
- [ ] Delighting und Materialschätzung (E-AI-1).
- [ ] Baumkronen aus Laserscan und Baumkataster; Photogrammetrie-Bäume ersetzen.
- [ ] Besonnungsatlas offline über LoD2 plus Bäume, im Shader ausgewertet (E-AI-4).
- [ ] Perzeptuelle Byte-Verteilung über Saliency und Segmentierung (E-AI-3).
- [ ] Explore- und Analyseansicht klar gekennzeichnet.

**Gate:** Fotomesh reagiert glaubwürdig auf die Uhrzeit, Atlas an Testgebäuden plausibel.

**Kosten:** Cloud-GPU nur falls Delighting lokal nicht läuft, Deckel 50 € (D-018).

## M3 — Stadt-Agent und Leitfragen

**Ziel:** Die MVP-Leitfragen 1 und 2 (Sonne und Schatten, D-017) sind vollständig beantwortbar und erzeugen einen Wow-Moment.

- [ ] Stadt-Agent: Claude mit Tools für Geocoding, Besonnung, Layer, Kameraflug, Zeitregler (E-AI-5).
- [ ] Klick-Steckbrief für Gebäude.
- [ ] Fenster- und Balkon-Besonnung, Sonnenplatz-Suche.
- [ ] Quelle, Datenstand und Genauigkeit in jeder Antwort.

**Gate:** Ein Testnutzer beantwortet eine Leitfrage ohne Erklärung.

## M4 — Showcase

**Ziel:** Vorführbare Demo und erklärbare Fallstudie.

- [ ] Gaussian Splats für 3 bis 5 Hero-Orte.
- [ ] Geführter Erzähl-Flug.
- [ ] Zeitreise 1928 mit Änderungserkennung.
- [ ] Browser- und Mobiltests, Domain.
- [ ] Demo-Video, Fallstudie mit Messwerten.
- [ ] Veröffentlichung separat entscheiden (O-006).

**Gate:** Ein externer Besucher kann den Showcase ohne persönliche Erklärung nutzen.

## Später

- [ ] Weitere Leitfragen und Layer: Hitze, Grün, Gebäudegeschichte, Solarpotenzial.
- [ ] Lärm, Starkregen, Radverkehr (SimRa).
- [ ] Neuronales Upscaling auf dem Desktop.
- [ ] Weitere Stadtgebiete, ganz Berlin.

## Reihenfolgeregel

**Kein großer Feature-Ausbau vor einer funktionierenden, gemessenen Streamingbasis.** Ein flüssiger kleiner Ausschnitt sagt mehr als eine langsame Demo von ganz Berlin.
