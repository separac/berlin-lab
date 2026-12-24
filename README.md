# Berlin Lab

**An open playground for exploring Berlin through 3D, open data, AI and interactive simulations.**

> **Status:** M0 in Arbeit · **Stand:** 3. Dezember 2026  
> **Source of truth:** Dieses GitHub-Repository. Frühere Chats dienen nur als Ausgangsmaterial; Entscheidungen und Fortschritt werden hier dokumentiert.

## Was ist Berlin Lab?

Berlin Lab ist ein privates Lern- und Showcase-Projekt mit dem Ziel, Berlin als interaktiven, leistungsfähigen **3D-Stadtraum im Browser** erlebbar zu machen. Nutzerinnen und Nutzer sollen Berlin frei erkunden, Kameraperspektiven wechseln, Datum und Uhrzeit einstellen sowie später Themen wie Sonnenlicht, Verschattung, Stadtklima und Geschichte als Datenebenen aufrufen können.

Das Projekt ist bewusst **breiter als ein Sonnenstand-Tool**. Es ist eine experimentelle Plattform für 3D, Geodaten, KI-gestützte Datenverarbeitung und gutes Web-Produktdesign. **Sofortige Monetarisierung ist kein Ziel.** Im Vordergrund stehen Lernen mit aktuellen Werkzeugen, technische Qualität, Freude an der Entwicklung und ein vorzeigbares Portfolio-Projekt.

## Leitprinzipien

1. **Performance zuerst:** 60 FPS auf definierten Zielgeräten als harte Entwicklungsanforderung, mit messbaren Budgets, adaptiver Qualität und transparenten Grenzen.
2. **Schön und überprüfbar:** Fotorealistisches Erkunden und analytisch korrekte Schattenberechnung sind getrennte Aufgaben.
3. **Nur benötigte Daten laden:** räumliches Streaming, mehrere Detailstufen, komprimierte Texturen und sorgfältige Speicherbudgets.
4. **AI als Kern, nicht als Zusatz:** Delighting, Segmentierung, vorberechnete Besonnung und ein Stadt-Agent tragen Optik, Performance und Nutzwert (siehe [AI-Strategie](docs/AI_STRATEGY.md)). Teures wird offline gerechnet, der Browser schlägt nur nach.
5. **Klein anfangen:** erst eine reale Berliner Testkachel vermessen, dann eine reproduzierbare Pipeline und einen Browser-Viewer bauen.
6. **Berechnet und erzählt trennen:** Datenquelle, Messgenauigkeit und AI-Eingriffe werden offen gekennzeichnet.

## Geplanter erster nutzbarer Prototyp

- Desktop-, Tablet- und Smartphone-Browser.
- Virtueller Rundflug über ein kleines Berliner Testgebiet, voraussichtlich Museumsinsel / Mitte.
- Freie Kamera, 360°-Ansicht und wenige attraktive Kamerapositionen.
- Datum- und Uhrzeitregler; berechneter Sonnenstand.
- Zwei Darstellungszwecke: **Explore** (schönes Fotomesh, per AI-Delighting neu beleuchtbar) und **Analyse** (LoD2 plus Baumkronen für Schatten und Besonnung).
- Performance-Messung mit echten Geräten und ein Vergleich der Datenoptimierung.
- Danach: Stadt-Agent, der Leitfragen wie „Wo sitze ich Samstag um 17 Uhr in der Sonne am Wasser?“ beantwortet.

Eine erste Fotomesh-Kachel (Museumsinsel, TUM-Spiegel des Berliner Meshs) ist umgewandelt und läuft im Viewer (B-050); das 2025er Fotomesh aus dem Portal steht noch aus. Darauf laufen Sonnenlicht und Schlagschatten für frei wählbares Datum und Uhrzeit, mit Tagesablauf-Animation (B-051, D-026).

## Dokumentation

| Datei | Inhalt |
| --- | --- |
| [Vision und Scope](docs/VISION_AND_SCOPE.md) | Ziele, Nutzer, Modi, Nicht-Ziele |
| [AI-Strategie](docs/AI_STRATEGY.md) | AI-Hebel für Optik, Performance und Nutzwert; Leitfragen |
| [Technische Architektur](docs/ARCHITECTURE.md) | Komponenten, Datenfluss, Hosting und Schnittstellen |
| [Datenquellen](docs/DATA_SOURCES_AND_LICENSING.md) | Berliner Daten, Genauigkeit, Herkunft |
| [City Pipeline](docs/CITY_PIPELINE.md) | Vom OBJ-Mesh zu komprimierten 3D Tiles; KI-Experimente |
| [Performance](docs/PERFORMANCE.md) | 60-FPS-Ziel, Geräte, Budgets, Messmethoden |
| [Experimente](docs/EXPERIMENTS.md) | Versuchsdesigns, Schwellen und Prüfwerkzeuge |
| [Roadmap](docs/ROADMAP.md) | Meilensteine, Gates mit Schwellen, kritischer Pfad |
| [Risiken](docs/RISKS.md) | Pre-Mortem und Risikoregister |
| [Backlog](docs/BACKLOG.md) | Einzige Aufgabenliste mit Abhängigkeiten und Zeitrahmen |
| [Entscheidungen](docs/DECISIONS.md) | Getroffene, vorläufige und offene Architekturentscheidungen |
| [Learnings](docs/LEARNINGS.md) | Was die Versuche gezeigt haben: was trägt, was nicht, und warum |

## Lokale Entwicklung (Mac mini M4)

Voraussetzungen: Node 22 (`.nvmrc`), Python 3.11 oder neuer, Git. Rohdaten und Kacheln liegen außerhalb des Repos, empfohlen in `~/berlin-lab-data/{raw,tiles}`.

```bash
# Web-App und Tests
npm ci
npm test                      # SolarCore gegen pvlib, Flug- und Statistik-Logik
npm run dev                   # Viewer auf http://localhost:5173, im WLAN auch unter der "Network"-Adresse

# Pipeline (Python)
python3 -m venv .venv && source .venv/bin/activate
pip install -e "pipelines[dev]"
pytest pipelines
pyproj sync --file de_bkg_gcg2016.tif   # GCG2016-Geoid einmalig laden (D-023)
bl-georef check                          # muss rund 40 m Geoidabstand zeigen, sonst stimmt die Höhe nicht
```

**M0-Ablauf mit echten Daten:**

1. Daten nach `~/berlin-lab-data/raw/` laden (B-002) und je Datei eintragen: `bl-manifest add <datei> --data-dir ~/berlin-lab-data --source mesh --url … --crs EPSG:25833 --vertical DHHN2016`.
2. Inventar: `bl-inspect ~/berlin-lab-data/raw/mesh/*.zip --out benchmarks/baseline.json` (B-003).
3. Konvertieren: `bl-convert <kachel>.obj --out ~/berlin-lab-data/tiles/mesh` (B-028). Liegen die OBJ-Koordinaten lokal, den Versatz aus den Begleitdateien mit `--offset E N H` angeben. Ohne Geoid-Grid bricht das Skript absichtlich ab.
4. Kacheln einbinden: `ln -s ~/berlin-lab-data/tiles apps/web/public/tiles` (von Git ignoriert), dann `http://localhost:5173/?tiles=mesh:/tiles/mesh/tileset.json`.
5. Passpunkte als CSV (`id,source,e,n,h` mit `source` = mesh, lod2 oder official) erfassen und `bl-georef passpoints punkte.csv --out benchmarks/georef.json` laufen lassen (B-043, Gate M0 Punkt 1).
6. Referenzflug auf dem Mac: `npx playwright install chromium`, dann im Ordner `apps/web`: `BL_LABEL=macmini-m4-chrome BL_TILES=mesh:/tiles/mesh/tileset.json BL_OUT=../../benchmarks/flights/macmini-m4-chrome.json npm run flight`.
7. Referenzflug auf iPhone 16 Pro und iPad Air M3 (D-024): Mac und Gerät im selben WLAN, in Safari `http://<mac-name>.local:5173/?tiles=mesh:/tiles/mesh/tileset.json&autorun=1&label=iphone16pro-safari` öffnen, nach dem Flug „JSON herunterladen“ und die Datei nach `benchmarks/flights/` legen. Für Profiling auf dem Gerät Einstellungen › Apps › Safari › Erweitert › Web-Inspektor aktivieren und am Mac Safari › Entwickler nutzen (B-049).

**Schnellstart mit der TUM-Kachel Museumsinsel (B-050, D-025):** echtes Fotomesh ohne Downloadportal.

```bash
bl-fetch-tum 3912_58200_-002 --data-dir ~/berlin-lab-data      # ca. 66 MB, trägt sich in data-manifest.json ein
O=~/berlin-lab-data/raw/mesh/tum/3912_58200_-002/Mesh_3912_58200_-002.obj
bl-convert $O --out ~/berlin-lab-data/tiles/tum-3912_58200/desktop --max-texture 4096 --meshopt   # ca. 10 MB
bl-convert $O --out ~/berlin-lab-data/tiles/tum-3912_58200/mobile  --max-texture 2048 --meshopt   # ca. 7 MB
ln -s ~/berlin-lab-data/tiles apps/web/public/tiles && npm run dev
```

Dann `http://localhost:5173/?tiles=tum:/tiles/tum-3912_58200/desktop/tileset.json&focus=1` öffnen, auf dem iPhone `http://<mac-name>.local:5173/?tiles=tum:/tiles/tum-3912_58200/mobile/tileset.json&focus=1`; für die Messung `&autorun=1&label=iphone16pro-safari-tum` anhängen. `--meshopt` braucht `npm ci`. Die Kachel liegt in absoluten UTM-Koordinaten, `--offset` entfällt.

Sonne und Schatten (B-051): Datum, Uhrzeit und ▶ (Tagesablauf) im Panel; `&shadows=0` schaltet die Schlagschatten aus, `&shadowmap=512|1024|2048|4096` setzt die Größe der Schattenkarte (Standard 2048; 1024 auf Touch-Geräten mit `&cascades=4`). Der Viewer rendert nur bei Änderung (D-041), `&ondemand=0` zeichnet dauernd; `&cascades=1|4` wählt die Zahl der Schattenkaskaden (Standard 1 auf Touch-Geräten, sonst 4), `&shadowdist=` die Schattenreichweite in Metern (Standard 1000 auf Touch-Geräten, sonst 2000).

Eingebrannte Schatten entfernen (B-052, D-027): `pip install -e "pipelines[delight]"`, dann `bl-delight-geo $O --out ~/berlin-lab-data/raw/mesh/tum-delit/3912_58200_-002` (schätzt die Sonne zur Aufnahmezeit, rund 3 min, bis 9,4 GB Speicher) und die Ausgabe-OBJ wie oben mit `bl-convert` umwandeln. Im Viewer `&alt=delit:/tiles/…/tileset-delit.json` anhängen, dann erscheint die Textur „Entschattet“.

LoD2-Gebäude als Schattenwerfer (B-018, D-028): Kacheln vom ATOM-Dienst holen (`https://gdi.berlin.de/data/a_lod2/atom/LoD2_391_5820.zip`, für den 150-m-Rand auch `LoD2_391_5819.zip`), entpacken, dann

```bash
bl-convert-lod2 LoD2_33_391_5820_1_BE.xml LoD2_33_391_5819_1_BE.xml --out ~/berlin-lab-data/tiles/lod2-3912_58200 \
  --bbox 391242.4 5820013.6 391626.4 5820397.1 --margin 150 --meshopt
bl-align-lod2 $O LoD2_33_*.xml --out benchmarks/align-lod2-tum-3912_58200.json   # Versatz Mesh gegen LoD2
```

Im Viewer `&lod2=lod2:/tiles/lod2-3912_58200/tileset.json` anhängen: Die Schatten kommen dann aus den LoD2-Gebäuden; die Variante „Rohes Fotomesh“ oder der Vergleich „Schatten: LoD2 ↔ Fotomesh“ schaltet zurück, „Rechenmodell“ zeigt die Analysegeometrie. `&lod2bias=1` setzt den Abstand, um den der unsichtbare Werfer von der Sonne weggeschoben wird.

Splat-Test (B-053, D-029): Splats für einen Ausschnitt aus der entschatteten Kachel und die LoD2-Dachhöhen für ihre Schatten:

```bash
bl-mesh-to-splats ~/berlin-lab-data/tiles/tum-3912_58200/desktop/tileset-delit.json --out ~/berlin-lab-data/tiles/splats-3912_58200 \
  --crop -10 -150 190 50 --spacing 0.25 --name splats-mobile --tiles 2      # --embed für das Artefakt
bl-lod2-heightmap ~/berlin-lab-data/tiles/lod2-3912_58200/tileset.json --target ~/berlin-lab-data/tiles/splats-3912_58200/tileset-splats-mobile.json \
  --window -160 -300 340 200 --cell 0.5 --out ~/berlin-lab-data/tiles/splats-3912_58200/lod2-heights.json
```

Im Viewer `&splats=splats:/tiles/splats-3912_58200/tileset-splats-mobile.json&heights=/tiles/splats-3912_58200/lod2-heights.json` anhängen; „Darstellung: Splats“ ersetzt das Mesh im Ausschnitt. Beide Schritte brauchen Node für das Entpacken der Meshopt-Kacheln (`scripts/gltf-decode.mjs`).

Scharfe Texturen beim Ranzoomen (B-054, D-030): `pip install -e "pipelines[texture-lod]"`, dann

```bash
bl-texture-lod $O --out ~/berlin-lab-data/tiles/tum-3912_58200/lod --meshopt                       # ca. 1,5 min, 45 MB
bl-texture-lod <entschattete OBJ> --out ~/berlin-lab-data/tiles/tum-3912_58200/lod --name tileset-delit --meshopt
```

Im Viewer `?tiles=tum:/tiles/tum-3912_58200/lod/tileset.json&alt=delit:/tiles/tum-3912_58200/lod/tileset-delit.json&focus=1`. Vier Stufen (1, 4, 16, 64 Zellen), die feinste mit voller Fotoauflösung (10 cm pro Texel statt 40 cm in der iPhone-Variante); CesiumJS lädt sie nur für sichtbare Zellen in der Nähe. `&tilecache=MB` setzt das Speicherbudget (Standard 192 auf Touch-Geräten, sonst 512).

KI-Schärfung als Test (B-055, E-AI-6): `pip install -e "pipelines[upscale]"`, Gewichte laden und die feinste Stufe hochrechnen:

```bash
curl -LO https://github.com/xinntao/Real-ESRGAN/releases/download/v0.2.5.0/realesr-general-x4v3.pth
bl-texture-upscale ~/berlin-lab-data/tiles/tum-3912_58200/lod/tileset-delit.json --weights realesr-general-x4v3.pth \
  --name tileset-delit-ai --meshopt            # auf dem Mac mit --provider coreml
```

Dann `&ai=ai:/tiles/tum-3912_58200/lod/tileset-delit-ai.json` anhängen; die Variante „KI-Test“ zeigt sie mit Hinweis. Für das Artefakt wandelt `bl-artifact-tiles <tileset.json> --out <ziel>` die GLB-Kacheln in glTF-JSON mit eingebettetem Puffer um.

Bäume als Schattenwerfer und Sonnenzeiten pro Ort (B-034, B-026, D-031): Bäume aus dem Berliner Baumkataster (WFS, wird abgerufen) plus Kronen, die nur das Fotomesh zeigt, dazu die LoD2-Dachhöhen im Rahmen der Mesh-Kachel für die Punktabfrage. Absolute Pfade, weil Node aus dem Repo heraus entpackt:

```bash
D=~/berlin-lab-data/tiles
bl-trees --lod2 LoD2_33_391_5820_1_BE.xml LoD2_33_391_5819_1_BE.xml \
  --bbox 391242.4 5820013.6 391626.4 5820397.1 --margin 60 --save-geojson ~/berlin-lab-data/trees-wfs.json \
  --target $D/tum-3912_58200/mobile/tileset.json --mesh $D/tum-3912_58200/mobile/tileset.json \
  --out $D/trees-3912_58200 --meshopt
bl-lod2-heightmap $D/lod2-3912_58200/tileset.json --target $D/tum-3912_58200/mobile/tileset.json \
  --window -400 -388 405 367 --cell 1 --out $D/trees-3912_58200/lod2-heights-mesh.json
```

Im Viewer `&trees=/tiles/trees-3912_58200/trees.json&analysis=/tiles/trees-3912_58200/lod2-heights-mesh.json` anhängen. Im LoD2-Modus werfen dann auch die Bäume Schatten, „Laub“ folgt der Jahreszeit (Ende April bis Anfang November), und ein Tipp auf einen Ort zeigt, wann dort an diesem Tag Sonne ist.

Für ganze Gebiete mit Bäumen aus `bl-tree-lod` schreibt `bl-sun-scene --trees <bäume>/trees.json --lod2 <lod2>/tileset.json --out <ziel>` dieselben beiden Dateien (B-084); im Viewer `&trees=/tiles/<ziel>/trees.json&analysis=/tiles/<ziel>/heights.json`.

Flüsse und Kanäle (B-085): `bl-water area --bbox E0 N0 E1 N1 --data-dir <daten> --out <wasser>` holt die Umrisse und misst Wasserstand und Uferhöhe im Laserscan; `scripts/batch_tiles.py … --facades --water <wasser>` setzt das Wasser in jede Kachel ein.

Varianten vergleichen (B-056, D-032): Oben stehen Uhrzeit und feste Testszenen, darunter benannte Varianten („Bester Stand“, „Rohes Fotomesh“, „Rechenmodell“, „Splats“, „KI-Test“) und ein Vergleich, der eine Einstellung gegen den besten Stand ändert; A und B wechseln per Knopf oder Taste V. „Einzeln einstellen“ enthält alle Einzelschalter, einen eigenen Vergleich, „Ansicht merken“ (Kamera in den Link) und den Referenzflug. Der Zustand steht im Hash der URL, z. B. `#a=lod2.mesh.delit.auto&b=mesh.mesh.delit.auto&t=2026-06-21T18:30`. Eine neue Variante ist eine Option in `apps/web/src/variants.ts`.

Artefakt-Build für claude.ai: `npm run build:artifact` in `apps/web` erzeugt `dist-artifact/` mit relativen Pfaden und den Texturstufen (B-054) als Standard-Query.

**Bekannte Grenzen des Gerüsts:** Die Kacheln haben noch keine LOD-Hierarchie (B-011). Ohne Internet zeigt der Viewer einen einfarbigen Globus, mit `?basemap=0` lässt sich das erzwingen.

## Vorgehen

**Aktueller Schritt:** M0, ein Durchstich in etwa 35 bis 45 Hobby-Stunden: Testkachel Museumsinsel plus LoD2 deckungsgleich im Viewer, geprüfter Sonnenstand und ein gemessener Referenzflug auf einem echten iPhone. Details in [Roadmap](docs/ROADMAP.md) und [Backlog](docs/BACKLOG.md).

**Nicht im Repo speichern:** Rohdaten, große Texturen oder generierte Kacheln (wegen der Größe, siehe `.gitignore`). Im Repo liegen Quellcode, Konfiguration, Messwerte, Dokumentation und kleine Testassets.

Berlin Lab ist ein persönliches Projekt; Lizenzen sind kein Gate (D-012). Die Repo-Sichtbarkeit ist **private**, eine spätere Veröffentlichung wird gesondert entschieden.
