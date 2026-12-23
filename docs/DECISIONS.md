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

**Faktenstand 2026-12-02:** Aktuell ist CesiumJS 1.148 (2026-12-01, laut `CHANGES.md`); die Version wird in B-006 gepinnt. Für 3DTilesRendererJS (Version 0.5.4) ist eine WebGPU-Unterstützung weder im README noch per Code-Suche belegt; sie wird vor B-030 geprüft (R-011).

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

## D-019 — Gates mit Schwellen und Abbruchregeln

**Status:** entschieden · **Datum:** 2026-12-02

**Kontext:** Die Gates der ersten Fassungen waren weich („läuft flüssig“, „glaubwürdig“, „plausibel“). Damit lässt sich weder ein Meilenstein abschließen noch ein gescheiterter Ansatz rechtzeitig beenden.

**Optionen:** (a) weiche Gates und Bauchgefühl; (b) feste Zahlen ab sofort; (c) Startwerte jetzt, einmalige Kalibrierung nach der Baseline.

**Entscheidung:** (c). Jedes Gate in der [Roadmap](ROADMAP.md) hat Zahlen, eine Abbruch- oder Rückfallregel und eine Streichliste. Nach dem Ende von M0 dürfen die Startwerte einmal begründet angepasst werden, danach nur über einen neuen Eintrag hier.

**Folgen:** Experimente nennen ihre Schwelle im Protokoll. Ein verfehltes Gate ist ein Ergebnis, kein Versagen.

## D-020 — Kernhebel früh prüfen

**Status:** entschieden · **Datum:** 2026-12-02

**Kontext:** Der Wow-Moment hängt an zwei Hebeln: Delighting (D-013) und Besonnungsatlas (D-014). Der Atlas war erst für M2 geplant, also nach Renderer-Entscheidung und Pipeline-Arbeit.

**Optionen:** (a) Atlas in M2 lassen; (b) Atlas-Mini-Spike an einem Häuserblock in M1, vor dem Renderer-Vergleich.

**Entscheidung:** (b), als B-044 mit 10 h Zeitrahmen. Der Spike ist zugleich ein Kriterium im Renderer-Vergleich (B-030), weil der Atlas einen eigenen Shader braucht.

**Folgen:** M1 wird um etwa 10 h größer, M2 entsprechend kleiner. Scheitert der Spike, wird D-014 vor M2 neu entschieden statt mittendrin.

## D-021 — WIP-Limit und harte Zeitrahmen

**Status:** entschieden · **Datum:** 2026-12-02

**Kontext:** Hobbyzeit ist knapp und unregelmäßig. M2 enthält neun Aufgaben; parallel begonnen wird keine fertig (R-005).

**Entscheidung:** Höchstens zwei Aufgaben gleichzeitig, davon höchstens ein Spike. Spikes haben einen Zeitrahmen im [Backlog](BACKLOG.md), der nicht verlängert wird. Aufwand wird in Hobby-Stunden geschätzt; bei mehr als 50 % Überschreitung gilt die Streichliste des Meilensteins.

**Folgen:** Optionale Aufgaben in M2 (B-033, B-036, B-017) fallen zuerst weg.

## D-022 — Backlog ist die einzige Aufgabenliste

**Status:** entschieden · **Datum:** 2026-12-02

**Kontext:** Roadmap, Backlog und Experimente führten dieselben Aufgaben in drei Varianten, die beim Überarbeiten auseinanderliefen.

**Entscheidung:** Aufgaben stehen nur in [BACKLOG.md](BACKLOG.md). Die Roadmap nennt Ziel, Gate und IDs; die Experimente nennen Frage, Methode, Schwelle und IDs. `scripts/check_docs.py` prüft, dass alle genannten IDs existieren und alle relativen Links funktionieren.

**Folgen:** Wer eine Aufgabe ändert, ändert nur den Backlog. CI führt das Prüfskript aus, sobald es CI gibt (B-010).

## D-023 — Eine Georeferenz-Kette für alle Geometrien

**Status:** vorgeschlagen, Bestätigung durch E-GEO · **Datum:** 2026-12-02

**Kontext:** Berliner Geodaten liegen erwartbar in ETRS89 / UTM 33N (EPSG:25833) mit DHHN2016-Normalhöhen; der Renderer erwartet WGS84-Ellipsoidhöhen. Der Unterschied beträgt in Berlin rund 40 m. Mesh und LoD2 müssen auf wenige Dezimeter übereinanderliegen, sonst fallen Schatten neben die Gebäude (R-002).

**Optionen:** (a) Höhe im Viewer per Hand verschieben, bis es passt; (b) Transformation dem Tiler überlassen; (c) eigene, dokumentierte PROJ-Kette in der Pipeline, für alle Quellen gleich.

**Entscheidung:** (c). Eine Transformationskette mit dem GCG2016-Quasigeoid des BKG, PROJ-Version und Grid im Manifest, Prüfung an mindestens 5 Passpunkten (B-043). (a) widerspricht der Regel „niemals Höhen nach Augenmaß raten“; (b) bleibt als Vergleich erlaubt.

**Folgen:** Jede neue Quelle durchläuft dieselbe Kette. Die Differenz ETRS89 gegen WGS84 (knapp 1 m) wird für externe Daten wie Geocoder und OSM getrennt behandelt.

## D-024 — Referenzgeräte

**Status:** entschieden · **Datum:** 2026-12-02

**Kontext:** Die Gates (D-019) brauchen konkrete Geräte, sonst sind Frame-Zeit-Schwellen nicht prüfbar (O-004).

**Entscheidung:** Referenzgeräte sind ab iPhone 16 Pro und das iPad Air M3, jeweils mit Safari. Als Desktop gilt vorläufig der Mac mini M4 mit 16 GB (Safari und Chrome), bis Caspar ein anderes Gerät nennt.

**Folgen:** „iPhone“ in einem Gate heißt iPhone 16 Pro. Das iPhone 16 Pro hat ein 120-Hz-Display; die Gates gelten trotzdem für 60 FPS (16,7 ms), 120 Hz wird nur protokolliert. Ältere Geräte bekommen eine dokumentierte reduzierte Qualität (D-004).

## D-025 — TUM-MovingDrone-Kachel als erste Explore-Quelle

**Status:** entschieden · **Datum:** 2026-12-03

**Kontext:** Das Berliner Downloadportal war in Wartung (R-007), der erste fotorealistische Test sollte nicht darauf warten. Die TU München veröffentlicht im MovingDrone-Datensatz (arXiv:2606.25245) das Berliner VirtualCityMap-Mesh kachelweise als OBJ, MTL und JPG. Kachel 3912_58200_-002 deckt die Museumsinsel ab: 246.137 Dreiecke, sechs Texturen bis 8192², absolute Koordinaten in EPSG:25833, Höhen 30 bis 73 m (passt zu DHHN2016-Normalhöhen).

**Optionen:** (a) auf das Portal warten; (b) Gaussian Splats aus Splataverse (rund 517 Mio. Splats für Mitte, HF-Login); (c) TUM-Kachel durch den bestehenden OBJ-Konverter.

**Entscheidung:** (c). Gleiches Datenformat wie das Portal, also derselbe Pfad durch Pipeline und Viewer; (b) ist kein Startpunkt für 60 FPS auf dem iPhone. Rohdaten bleiben außerhalb von Git, `bl-fetch-tum` lädt sie reproduzierbar und trägt sie in `data-manifest.json` ein.

**Folgen:** Texturen werden pro Gerätevariante verkleinert (`--max-texture`, iPhone 2048, Desktop 4096), Geometrie mit Meshopt komprimiert (Vorgriff auf B-012). Der Höhenbezug ist aus den Koordinaten abgeleitet, nicht dokumentiert; Passpunkte (B-043) bestätigen ihn. Sobald das Portal wieder läuft, wird die Kachel mit dem Original verglichen. Vor einer öffentlichen Demo die Rechte der Texturen klären (laut Paper dl-de/by-2-0).

## D-026 — Sonne und Schatten live auf dem Fotomesh

**Status:** entschieden · **Datum:** 2026-12-03

**Kontext:** Der Kern-Use-Case (D-017) soll früh sichtbar werden, LoD2 hat aber noch keinen Konverter (B-028) und Delighting (B-029) ist nicht gelaufen. Das Fotomesh hat keine Normalen und trägt das Licht des Bildflugs in der Textur.

**Optionen:** (a) warten, bis LoD2 deckungsgleich vorliegt und Schatten nur daraus rechnen; (b) Schattenkarte von CesiumJS mit dem Fotomesh selbst als Schattenwerfer, Lichtrichtung aus SolarCore; (c) vorberechneter Besonnungsatlas (B-044).

**Entscheidung:** (b) als Explore-Darstellung. Ein `CustomShader` schattiert das Mesh flach über Bildschirm-Ableitungen der Position (keine zusätzlichen Vertexdaten) und moduliert die Textur mit Himmels- und Sonnenlicht aus `sunLook`; die Schattenkarte legt Schlagschatten darüber. Auf Touch-Geräten 1024 px pro Kaskade, sonst 2048 px. Unter dem Horizont sind Schattenkarten aus.

**Folgen:** Das ist eine Darstellung, keine geprüfte Analyse: Bäume und Fassaden aus der Photogrammetrie werfen ungenaue Schatten, und die eingebrannten Schatten des Bildflugs bleiben sichtbar (doppelte Schatten). Aussagen wie „hier ist um 17 Uhr Sonne“ kommen weiter aus LoD2 plus Kronen (B-018, B-035). Delighting (B-029) entfernt die eingebrannten Schatten; danach wird der Sonnen-Anteil im Shader stärker gewichtet (`setDirectScale`).

## D-027 — Eingebrannte Schatten über die Geometrie entfernen

**Status:** entschieden · **Datum:** 2026-12-04

**Kontext:** Live-Schatten (D-026) auf der Fototextur ergeben doppelte Schatten, weil die Schatten des Bildflugs eingebrannt sind. Das Bildmodell Intrinsic (B-029) hellte sie nur um 45 % auf: Der Texturatlas besteht aus kleinen Inseln ohne Bildzusammenhang.

**Optionen:** (a) größeres oder anderes Bildmodell; (b) Delighting in den Original-Luftbildern vor dem Texturieren (Bilder liegen nicht vor); (c) Schattenmaske aus der eigenen Geometrie mit der Sonnenrichtung zur Aufnahmezeit.

**Entscheidung:** (c), als Pipeline-Schritt `bl-delight-geo` vor `bl-convert`. Die Sonnenrichtung wird aus der Textur geschätzt: Die Richtung, deren Raycast-Schattenmaske am stärksten mit dunklen Texeln korreliert, ist die Sonne beim Flug (Museumsinsel: Azimut 239°, Höhe 49°). In der Maske wird pro Farbkanal mit dem lokalen Verhältnis hell/Schatten aufgehellt. Kein KI-Modell, aber eine veränderte Textur: Der Viewer zeigt sie nur auf Wunsch und kennzeichnet sie.

**Folgen:** Schlagschatten von Gebäuden verschwinden weitgehend; Baumschatten sind so ungenau wie die Photogrammetrie-Kronen. Dunkle Materialien in der Maske werden mit aufgehellt (Verstärkung auf 4× begrenzt). Mit 8192er Texturen braucht der Schritt rund 9,4 GB Speicher. Die geschätzte Aufnahmezeit ist ein Nebenprodukt für die Plausibilitätsprüfung (B-019). Ein besseres Bildmodell kann später auf die Maske aufsetzen.

## D-028 — LoD2 wirft die Schatten auf dem Fotomesh

**Status:** entschieden · **Datum:** 2026-12-04

**Kontext:** Bisher wirft das Fotomesh seine Schatten selbst (D-026): ungeprüfte Geometrie mit verschmierten Kanten und Bäumen aus der Photogrammetrie. Die amtlichen LoD2-Gebäude (ATOM-Dienst, Datenstand 2026-03) liegen nach Messung mit `bl-align-lod2` auf der TUM-Kachel 9 cm waagerecht und 9 cm senkrecht (Median, flache Dächer) neben dem Mesh; Gate M0 Punkt 1 (≤ 0,5 m) ist damit für Mesh gegen LoD2 erfüllt (`benchmarks/align-lod2-tum-3912_58200.json`).

**Optionen:** (a) Mesh wirft weiter selbst; (b) LoD2 sichtbar über dem Mesh (Z-Fighting, sieht nach Klötzen aus); (c) LoD2 als unsichtbarer Schattenwerfer, Mesh empfängt nur; (d) Schatten offline in die Textur backen (keine Tageszeit-Animation).

**Entscheidung:** (c) als Standard, sobald `?lod2=` gesetzt ist; (a) bleibt per Schalter „Schatten aus: Fotomesh“. Umsetzung im ViewerAdapter: LoD2-Tileset mit `ShadowMode.CAST_ONLY` und einem CustomShader, der im Farbdurchgang jedes Fragment verwirft; Cesiums Schattendurchgang für opake Modelle führt diesen Code nicht aus und schreibt nur Tiefe. Damit das Mesh dort, wo es bis rund einen Meter innerhalb der generalisierten LoD2-Körper liegt, sich nicht selbst verschattet, schiebt der Vertex-Shader den Werfer um `casterBias` (1 m geteilt durch sin(Sonnenhöhe), höchstens 4 m) von der Sonne weg. Das verschiebt nichts am Schattenvolumen, nur nahe an den Werfer-Flächen.

**Folgen:** Gebäudeschatten kommen aus geprüfter Geometrie, auch von Nachbarn außerhalb der Mesh-Kachel (150 m Rand). Bäume werfen in diesem Modus keine Schatten, bis Baumkronen dazukommen (B-034). Dachaufbauten und Kuppeln sind in LoD2 generalisiert. Der Schattendurchgang zeichnet rund 30 000 statt 246 000 Dreiecke (SwiftShader p50 ×0,88, nur relativ); 320 KB zusätzlich. Die Ansicht „LoD2 zeigen“ ersetzt das Mesh durch die Analysegeometrie. Rückfall: Schalter auf Fotomesh. Betroffen: B-018, B-028, B-043, B-044.

## D-029 — Splat-Test aus dem Mesh, Schatten über eine LoD2-Höhenkarte

**Status:** entschieden · **Datum:** 2026-12-04

**Kontext:** Caspar wollte Gaussian Splats für mehr Fotorealismus testen, mit den LoD2-Schatten (D-028) darauf. Die Suche ergab keine Berliner Splats mit mehr Fotodetail als das Mesh: Splataverse Berlin (22 Mrd. Splats) ist analytisch aus demselben TUM-Mesh erzeugt, ein flacher Fleck pro Texel, ohne Training; die Original-Luftbilder sind nicht öffentlich. CesiumJS 1.148 lädt Splats nur als glTF mit `KHR_gaussian_splatting` und SPZ-Kompression und zeichnet sie ohne Schattenkarte.

**Optionen:** (a) Splataverse-Daten laden (HF-Login, 517 Mio. Splats für Mitte, eingebrannte Schatten); (b) eigene Splats aus dem entschatteten Mesh, Schatten per Shader; (c) warten auf eigene Aufnahmen (B-023).

**Entscheidung:** (b) als Technik-Test für einen Ausschnitt von 200 × 200 m. `bl-mesh-to-splats` legt ein Gitter in jede Dreiecksebene, färbt aus der entschatteten Textur (B-052), schreibt SPZ selbst und gibt die Flächennormale als Feature-ID mit. LoD2-Dächer sind ein Höhenfeld; `bl-lod2-heightmap` rastert sie auf 0,5 m, der Viewer berechnet daraus pro Sonnenstand in einem Durchlauf die Schattenhöhe je Zelle, und der Splat-Shader dunkelt alles darunter ab. Im Ausschnitt wird das Mesh per ClippingPlanes ausgeschnitten.

**Folgen:** Schatten und Licht der Splats passen zum Mesh, ohne Schattenakne. Kein Gewinn an Fotorealismus, weil dieselbe Textur dahintersteht; die Splats wirken weicher. Pro Bild rund 5× (25 cm) bis 11× (15 cm) teurer als das Mesh in SwiftShader, Messung auf Geräten offen (`benchmarks/splats-tum-3912_58200.json`). Die Pipeline (SPZ, Normalen, Höhenkarten-Schatten) ist die Grundlage für echte Splats aus eigenen Aufnahmen (B-023). Bäume werfen weiter keine Schatten (B-034). Betroffen: B-053, B-023, D-010.

## D-030 — Texturstufen pro Kachel, KI-Schärfung nur als gekennzeichneter Test

**Status:** entschieden · **Datum:** 2026-12-04

**Kontext:** Beim Ranzoomen wirken die Fototexturen matschig. Die Ursache liegt zum größten Teil bei uns: Die TUM-Kachel hat einen Fotoatlas von 8192 × 8192 px (rund 10 cm pro Texel), die iPhone-Variante zeigt ihn mit 2048 px (40 cm), die Desktop-Variante mit 4096 px (20 cm). Den vollen Atlas am Stück verträgt ein Telefon nicht (rund 256 MB GPU-Speicher). Der Atlas besteht aus rund 8200 kleinen UV-Inseln ohne räumliche Ordnung, ein Ausschnitt der Kachel braucht Inseln aus dem ganzen Bild.

**Optionen:** (a) volle Auflösung nur dort nachladen, wo die Kamera nah ist (Quadtree mit eigenem Atlas pro Zelle); (b) KI-Hochskalierung der Fotos; (c) aufgelegte Detailtexturen (Stein, Putz); (d) KTX2-Kompression für mehr Pixel im selben Speicher (B-013).

**Entscheidung:** (a) als Standard: `bl-texture-lod` teilt die Kachel in vier Stufen (1, 4, 16, 64 Zellen), schneidet für jede Zelle die Pixelrechtecke ihrer UV-Inseln 1:1 aus dem Original, packt sie in einen eigenen Atlas und verschiebt die UVs. Die feinste Stufe hat volle Auflösung ohne Umrechnung, gröbere Stufen sind verkleinert. Der geometrische Fehler einer Stufe ist ihre Texelgröße mal 16, also lädt CesiumJS die feine Stufe erst, wenn ein Texel größer als etwa ein Bildschirmpixel wird, und nur für sichtbare Zellen. Ein Speicherbudget (`&tilecache=`, 192 MB auf Touch-Geräten, sonst 512 MB) lässt CesiumJS selbst gröber werden, wenn es eng wird. (b) nur als Test (`bl-texture-upscale`, Real-ESRGAN über ONNX Runtime) mit eigenem Tileset, eigenem Schalter „KI-geschärft (Test)“ und Hinweis im Panel (CLAUDE.md Regel 4). (c) und (d) später.

**Folgen:** In der Nahansicht sind Treppen, Banner und Fassadenkanten erkennbar, die auf dem iPhone bisher verschwammen. Das Tileset ist rund 45 MB groß statt 7 MB, geladen wird aber nur, was sichtbar ist. Die Geometrie liegt in jeder Stufe noch vollständig vor (keine Vereinfachung), das ist der nächste Hebel für Bytes. Auf dem iPhone ist der Speicher die Grenze, Messung offen. Betroffen: B-054, B-055, B-011, B-013, E-AI-6.

## D-031 — Bäume aus Kataster und Fotomesh, Sonnenzeiten pro Ort im Browser

**Status:** entschieden · **Datum:** 2026-12-04

**Kontext:** Im LoD2-Modus (D-028) warfen Bäume keine Schatten; auf Plätzen und in Parks fehlt damit der wichtigste Schatten. Caspar wollte außerdem den Wow-Moment: auf einen Ort tippen und sehen, wann dort an einem Tag Sonne ist. Der Laserscan für Baumkronen (B-034, R-008) ist noch nicht geprüft; der Besonnungsatlas (B-035) existiert noch nicht.

**Optionen:** (a) Kronen aus dem Laserscan, Sonnenzeiten aus dem Atlas, also warten; (b) Baumkataster (Höhe, Kronendurchmesser, Art) als Ellipsoide, Lücken aus dem Fotomesh; Punktabfrage im Browser gegen dieselbe Geometrie; (c) Bäume nur aus dem Fotomesh segmentieren (KI, B-032).

**Entscheidung:** (b). `bl-trees` holt Straßen- und Anlagenbäume per WFS, setzt Kronen als Ellipsoid von `max(2 m, 0,35 × Höhe)` bis zur Baumhöhe, Radius halber Kronendurchmesser, Boden aus den LoD2-Bodenflächen. Museums- und Privatgärten fehlen im Kataster; deshalb sucht der Schritt im Fotomesh grüne Oberflächen über dem Boden außerhalb von LoD2-Dächern, rastert ein Kronenhöhenmodell und setzt an dessen lokalen Maxima weitere Kronen (Spalte `from_mesh`). Laubbäume liegen in einem eigenen Tileset und fallen außerhalb der Laubzeit (20. April bis 5. November) aus den Schatten. Die Punktabfrage rechnet für jeden 5-Minuten-Schritt einen Strahl zur Sonne gegen die LoD2-Dachhöhen (1-m-Raster) und die Kronen-Ellipsoide; das sind einige hundert Strahlen und rund 60 ms pro Tipp, deshalb im Browser statt in der Pipeline. Die Fläche bleibt Sache des Atlas (B-044, B-035).

**Folgen:** Bild und Zahlen stammen aus derselben Geometrie. Die Karte nennt Sonnenstunden, sonnige Zeiträume und die Ursache des Schattens (Baum, Gebäude, kahle Äste) und ist als berechnet gekennzeichnet. Grenzen: Kronenform und -ansatz sind geschätzt; kahle Laubbäume werfen gar keinen Schatten statt eines lichten; Gebäude weiter als etwa 350 m fehlen; Mesh-Kronen nur innerhalb der Mesh-Kachel. Rückfall für die Bäume: Laserscan-Kronen ersetzen die Ellipsoide, sobald B-034 einen brauchbaren Datensatz findet. Betroffen: B-034, B-026, B-018, R-008, `benchmarks/trees-tum-3912_58200.json`.

## D-032 — Varianten als Achsen, Vergleich A/B statt Einzelschalter

**Status:** entschieden · **Datum:** 2026-12-04

**Kontext:** Mit PR 6 bis 12 kamen für jeden Test eigene Schalter dazu: Schatten an/aus, Schattenquelle LoD2/Fotomesh, „LoD2 zeigen“, Darstellung Mesh/Splats, „Entschattet“, „KI-geschärft (Test)“, Laub. Caspar fand es zu viele Knöpfe, um Varianten zu vergleichen und die besten zu bestätigen. Weitere Varianten (KI-Detailtexturen) kommen dazu.

**Optionen:** (a) Schalter nur umsortieren; (b) Varianten als wenige Achsen mit sich ausschließenden Optionen, darüber benannte Varianten und Vergleiche; (c) geteilter Bildschirm mit zwei Varianten nebeneinander.

**Entscheidung:** (b). Vier Achsen: Schatten aus (LoD2, Fotomesh, aus), Darstellung (Fotomesh, Splats, LoD2-Modell), Textur (Original, entschattet, KI-geschärft), Laub (nach Datum, an, aus). Darüber benannte Varianten („Bester Stand“ = LoD2-Schatten auf entschattetem Mesh, „Rohes Fotomesh“, „Rechenmodell“, „Splats“, „KI-Test“) und Vergleiche, die genau eine Achse gegen den besten Stand ändern; A und B wechseln per Knopf oder Taste V am selben Bildausschnitt. Feste Testszenen setzen Datum und Uhrzeit. Die Einzelschalter liegen eingeklappt unter „Einzeln einstellen“, dort startet auch ein eigener Vergleich. Varianten, Uhrzeit und eine gemerkte Kamera stehen im Hash der URL (`#a=lod2.mesh.delit.auto&b=…&t=…&cam=…`), die Datenquellen bleiben in der Query. Optionen ohne geladene Daten werden ausgeblendet. (c) verworfen: Schattenquelle und Texturen gelten für die ganze Szene, ein Split bräuchte zwei Renderer.

**Folgen:** Ein Vergleich braucht zwei Klicks, das Umschalten ist nach dem ersten Laden sofort (Texturvarianten bleiben im Speicher). Eine neue Variante ist eine Option in `variants.ts` mit Datenquelle; Varianten, Vergleiche, Link und Expertenbereich übernehmen sie. `window.__berlinLab.setVariant()` erlaubt Screenshot-Reihen per Playwright. Der Standard ist jetzt die entschattete Textur, wenn sie geladen ist. Betroffen: B-056, B-018, B-052, B-053, B-055.

## D-033 — KI-Detail im Bildraum erzeugen und über die Geometrie zurückbacken

**Status:** entschieden (als Testweg) · **Datum:** 2026-12-05

**Kontext:** Trotz 10-cm-Nahtexturen (B-054) wirken Texturen und viele Objekte matschig. Caspar wünscht einen Wow-Effekt wie bei neuronalem Rendering (DLSS 5); leichte Abweichungen von der Realität sind in Ordnung. Bildmodelle auf den Atlas-Inseln scheiterten (B-029, B-055), weil Inseln keinen Bildzusammenhang haben. Echtzeit-Generierung im Browser scheidet aus: DLSS 5 braucht eine RTX-50-Karte, das schnellste offene Gegenstück (AlayaRenderer-Flash) schafft 30 FPS auf einer H200.

**Optionen:** (a) Echtzeit-Nachbearbeitung im Browser oder auf einem Server; (b) offline: Block aus vielen Ansichten rendern, Ansichten mit einem Bildmodell schärfen, Ergebnis über die Geometrie in einen feineren Atlas zurückbacken (Idee wie Orbit2Ground, CVPR 2026); (c) Straßenfotos (Mapillary) auf Fassaden projizieren; (d) Texturen per Mehransichts-Diffusion für das ganze Objekt neu erzeugen.

**Entscheidung:** (b) als erster Test, weil er im Browser nichts kostet (gleiche Kachelgröße), lokal auf dem Mac mini läuft (D-018) und jedes Bildmodell austauschbar ist. Zwei Modelle im Vergleich an einem Block: SeedVR2 3B (treue Restaurierung) und FLUX.2 Klein 4B (Bearbeitung per Prompt). Eine Referenz ohne KI läuft durch dieselbe Pipeline, damit nicht die Auflösung den Unterschied macht. Baumkronen aus `bl-trees` (D-031) behalten die Originaltextur, weil das Bildmodell Mesh-Baumklumpen zu Mauern macht. Der Block wird als eigener kleiner Aufsatz geliefert; der Viewer schneidet seinen Umriss (`extras.clipPolygon` im Tileset) aus der Fotomesh-Kachel und den Aufsatz auf den Umriss zu, so bleibt der Rest in voller Texturstufe und jede Variante kostet nur 3 bis 4 MB. KI-veränderte Varianten sind im Viewer und im Manifest gekennzeichnet (Regel 4).

**Folgen:** SeedVR2 bringt keinen Gewinn; FLUX.2 bringt deutlich mehr Detail, erfindet aber auch (E-AI-7). Rückfall: Variante „Block 5 cm“ oder entschattete Textur. Offen: Mehransichts-Konsistenz, Geometriefehler (beulende Fassaden) bleiben, größere Fläche, Kachelstufen (B-054) für die neue Textur. Betroffen: B-057, B-055, B-034.

## D-034 — Hybrid-Geometrie: LoD2-Hülle, Fotomesh-Details und modellierte Bäume

**Status:** entschieden (als Testweg) · **Datum:** 2026-12-05

**Kontext:** Der KI-Detail-Test (D-033, E-AI-7) zeigt: FLUX.2 bringt Detail, aber der Matsch kommt vor allem aus der Geometrie. Die Fotomesh-Kachel hat im Block nur rund 27 000 Dreiecke, Wände beulen, Kanten sind rund, Bäume sind mit dem Boden verschmolzene Klumpen. Caspar: KI-Textur ohne bessere Geometrie bringt wenig; die Bäume sehen besonders schlecht aus. Die Schrägluftbilder des Bildflugs gibt es nicht offen, eine neue Rekonstruktion (Splats, MVS) fällt also weg. Offen verfügbar sind LoD2 (ebene Wände, Dächer), das Baumkataster und das TrueDOP 2025 mit Infrarotkanal (20 cm, dl-de/zero).

**Optionen:** (a) Fotomesh glätten und begradigen (2,5D-Höhenfeld wie Orbit2Ground); (b) Hybrid aus LoD2 und Fotomesh, Textur aus denselben Ansichten zurückbacken, Bäume aus Luftbild und Mesh-Höhe als Modelle neu aufbauen; (c) generative 3D-Modelle (TRELLIS.2, SuperCarver) für einzelne Objekte; (d) Geometrie-Superauflösung aus KI-Normalen.

**Entscheidung:** (b), weil alle Daten offen vorliegen, kein Modell im Browser läuft und jeder Teil einzeln austauschbar bleibt. `bl-hybrid canopy` findet Kronen über NDVI aus dem TrueDOP plus Kronenhöhe aus dem Mesh und trennt sie per Watershed; `bl-hybrid shell` ersetzt Mesh-Flächen nahe LoD2 (unter 0,7 m) durch LoD2-Wände und -Dächer, lässt LoD2-Bodenflächen, doppelte und zwischen Gebäuden liegende Wände weg und gibt LoD2-Fassaden ganz auf, hinter denen das Mesh auf mindestens 30 % der Fläche mehr als 0,6 m zurückliegt (Portiken, Kolonnaden, Säulenfassaden), denn eine ebene Wand vor Säulen verschmiert die Textur; Kronen werden ausgeschnitten, der Boden darunter aus dem Geländemodell geschlossen. `bl-hybrid bake` backt Original- oder KI-Ansichten auf die neue Geometrie (Sichtbarkeit gegen neue und alte Tiefe), Lücken füllt die Originaltextur, auf Dächern und Boden das farbangepasste Luftbild. `bl-tree-models` baut pro Krone ein Modell aus Ästen (Space Colonization, Pipe-Modell) und Blattkarten mit Alpha-Maske, Kronenumriss in acht Sektoren aus dem Luftbild, Farbe aus der sonnigen Kronenseite. Der Viewer lädt die Bäume als Begleiter des Aufsatzes (`extras.companions`), sie werfen eigene Schatten; die Kronen-Ellipsoide (D-031) werden im Block ausgeschnitten.

**Folgen:** Kanten und ebene Wände werden scharf, Bäume bekommen Stamm, Äste und Kronenform; Säulenfassaden bleiben Fotomesh. Lage, Höhe und Umriss der Bäume sind gemessen, Äste und Blätter generiert (Kennzeichnung im Viewer). Offen: Fenster als Laibungen und KI-Normalen (Modelle auf dem Mac mini), Boden unter Kronen per Inpainting, Baumarten (im Block stehen keine Katasterbäume), Laub nach Jahreszeit für die Modelle, größere Fläche. Rückfall: Aufsatz „KI FLUX.2“ oder entschattete Kachel. Betroffen: B-058, B-057, B-034.

## D-035 — Laserscan 2025 als Messschicht der Hybrid-Pipeline

**Status:** entschieden (als Testweg) · **Datum:** 2026-12-05

**Kontext:** Caspar will eine skalierbare Standard-Pipeline statt Handarbeit an einzelnen Gebäuden (Plan B-059, Version 2). Der Hybrid aus D-034 leitet Boden, Baumhöhe und Kronen aus dem Fotomesh ab und erfindet Äste. Berlin hat am 23. November und 2. bis 4. Dezember 2025 die ganze Stadt unbelaubt per Laser gescannt und die Punktwolke unter dl-de/zero-2.0 veröffentlicht: LAS 1.4, an der Museumsinsel 19 Punkte pro m², bis zu neun Echos, Klassen 2 (Boden), 5 (alles darüber, auch Dächer) und 7 (Rauschen). Der ATOM-Dienst bietet nur neun Regionsarchive mit je rund 60 GB an.

**Optionen:** (a) weiter nur Fotomesh und Luftbild; (b) Laserscan als Messschicht für Gelände, Bäume und Dachaufbauten, KI nur für das Aussehen; (c) Laserscan als Hauptgeometrie (Vermaschung der Punktwolke).

**Entscheidung:** (b). `bl-als fetch` zieht einzelne 1-km-Kacheln per HTTP-Range aus den Regionsarchiven (rund 330 MB, 5 bis 8 Minuten). `bl-als points` schneidet den Block aus. `bl-hybrid canopy --als` nimmt das Gelände aus den Bodenechos, verschiebt den Laserscan über die mittlere Dachdifferenz auf das Fotomesh (Museumsinsel 0,12 m) und bestimmt pro Krone Stamm, Kronenansatz und Höhe aus den Echos. `bl-tree-models` lässt die Äste per Space Colonization zu den Echos wachsen (Voxel 0,35 m, höchstens 2.600 Punkte, dazu eine dünne Hülle aus dem Kronenumriss für das Laub): ohne Laub treffen die Pulse die Äste, die Astverteilung ist also gemessen. `bl-hybrid shell --als` setzt Quader für Gauben, Schornsteine und Aufzugsschächte, wo die Laseroberfläche mehr als 0,6 m über dem LoD2-Dach liegt (1 bis 40 m², ohne Vegetation), und entfernt dort die Fotomesh-Klumpen. (c) scheidet aus: Wände sieht der Laser kaum.

**Folgen:** Bäume, Gelände und Dachaufbauten kommen aus Messungen und skalieren ohne GPU über die Stadt. Blätter und feine Zweige bleiben generiert. Der Laserscan ist unbelaubt, die Kronenausdehnung im Sommer kommt deshalb weiter aus dem Infrarot-Luftbild. Klasse 5 trennt Gebäude und Bäume nicht, das übernehmen LoD2-Grundrisse und NDVI. Betroffen: B-059, B-058, D-034.

## D-036 — Bildmodell auf Paaren Render/Foto dieses Ortes nachtrainieren

**Status:** entschieden (als Testweg) · **Datum:** 2026-12-06

**Kontext:** FLUX.2 Klein bringt im Bildraum viel Detail (D-033), erfindet aber Dinge: Herbstlaub, ein Kupferdach wird Glas, die Nationalgalerie wird zum beliebigen Altbau. Das Modell hat nie gesehen, wie dieser Ort aussieht. Orbit2Ground (CVPR 2026) trainiert seinen Restorer deshalb auf Paaren aus schwachem und gutem Render. Wir haben keine guten Renders, aber viele echte Fotos des Ortes mit offener Lizenz. Die Methodenrecherche vom 5. Dezember 2026 setzt diesen Weg auf Platz 1.

**Optionen:** (a) Prompt und Maskierung weiter verfeinern; (b) LoRA auf Paaren *Fotomesh-Render → echtes Foto*, gleiche Kamera; (c) Mehransichts- oder Video-Restorer (FixAnything, Wan 14B) mit LoRA, braucht eine H100; (d) synthetische Paare aus degradierten 3D-Modellen.

**Entscheidung:** (b). `bl-restorer` richtet Fotos ohne genaue Pose gegen das Fotomesh aus: Kandidatenkameras auf freiem Boden und in einem Ring über dem Block, Vorauswahl per GPS und DINOv2, Merkmale per LightGlue (SIFT als Rückfall), Pose per PnP RANSAC auf der Tiefe des Renders, zwei Verfeinerungsrunden. Die Paare gehen im Edit-Format an `mflux-train` (FLUX.2 Klein base 4B, Rang 16, 8 bit, 768 px), das auf dem Mac mini läuft (D-018). Die LoRA wirkt auch am destillierten Klein mit 4 Schritten, das ist fünfmal schneller als base. Bewertet wird gegen zurückgehaltene Fotos (LPIPS, L1), nicht nur nach Augenmaß.

**Folgen:** Eine LoRA kann für viele Blöcke gelten: Training einmal pro Stadt oder Stilraum, nicht pro Gebäude. Fotos tragen echte Sonne und Schatten, die Renders sind entschattet; das LoRA kann Schatten mitlernen. Fotos mit Personen oder Baustellen verrauschen die Paare. Die Menge hängt an offenen Fotos: Wikimedia verlangt für Massendownloads einen Kontakt im User-Agent. KI-veränderte Texturen bleiben gekennzeichnet (Regel 4). Rückfall: „KI FLUX.2“ ohne LoRA. Betroffen: B-060, B-057, D-033.

## D-037 — Standardkette für ganz Berlin ohne KI-Detail

**Status:** entschieden (Caspar, 2026-12-08) · **Datum:** 2026-12-08

**Kontext:** Bildraum-KI (D-033, D-036), Splats und Image-to-3D (B-061 bis B-063) haben das Fotomesh nicht auf ein ansprechendes Niveau gebracht: Ansichten widersprechen sich, die krumme Fotomesh-Textur wird übernommen, Nahansichten kippen. Für den Use Case Sonne und Schatten zählen Lage, Schattenwerfer und ruhiges Licht mehr als Fassadendetail. Die Empfehlung vom 8. Dezember 2026 (Claude Doc „Berlin Lab: Empfehlung für ganz Berlin“) wägt Qualität, Aufwand, Kosten und Zeit ab.

**Optionen:** (a) KI-Detail weiter verfolgen (LoRA v2, Video-Modelle auf Miet-GPU); (b) Fotomesh 2025 mit geometrischem Delighting, LoD2 und Bäumen als Schattenwerfer, Sonnenstundenkarte offline; (c) nur LoD2 mit Luftbild-Dächern.

**Entscheidung:** (b). Jede Kachel läuft mit denselben Parametern durch `scripts/batch_tiles.py` (Laden, `bl-delight-geo`, `bl-texture-lod --meshopt`), LoD2 und Bäume (`bl-tree-lod`) kommen als eigene Tilesets dazu. Erst ein Stapellauf über 10 Kacheln (B-064), dann ganz Berlin.

**Folgen:** Der KI-Detail-Zweig ist geschlossen (B-057 bis B-063 bleiben als Versuche dokumentiert). Rechenzeit ~256 s je Kachel auf 4 vCPU, ~430 h für ~6.000 Kacheln; das passt in die Cloud-Deckel aus D-018 oder läuft über rund zwei Wochen auf dem Mac mini. Entschattete Texturen bleiben gekennzeichnet (Regel 4). Betroffen: B-064, D-027, D-028.
## D-038 — Bäume für ganze Gebiete in zwei Detailstufen

**Status:** entschieden · **Datum:** 2026-12-08

**Kontext:** Die Baummodelle aus B-058/B-059 sehen gut aus, kosten aber an der Karl-Marx-Allee rund 10 MB pro Block und brauchen das Fotomesh, die Hybrid-Hülle und je Block eine Handvoll Schritte. Die Empfehlung für ganz Berlin (Fotomesh mit Delighting, LoD2 und Bäume als Schattengeometrie, Sonnenstundenkarte) braucht Bäume für Tausende Kacheln im Stapellauf, mit festem Budget pro Kachel.

**Optionen:** (a) Ellipsoide aus dem Kataster wie B-034, ohne Nahstufe; (b) volle Baummodelle aus B-059 pro Kachel; (c) zwei Stufen: Kronenkörper als Grobstufe, grobes Astgerüst mit wenigen Blattkarten als Nahstufe, Detail nach Budget; (d) Impostor-Billboards pro Baum.

**Entscheidung:** (c) mit `bl-tree-lod`. Kronen werden ohne Fotomesh gefunden: NDVI aus dem Sommer-Orthofoto (TrueDOP 2025 CIR) und Kronenhöhe aus dem unbelaubten Laserscan, außerhalb der LoD2-Dächer, Saat aus Kataster und Höhenmaxima wie in B-058 (`hybrid.segment_crowns`). Katasterbäume ohne eigene Krone kommen aus der Katastergröße und den Echos um den Stamm; ohne Echos über 2 m gilt ein über 6 m hoher Katasterbaum als gefällt. Höhen über 40 m stammen von Türmen oder Kränen und werden verworfen oder begrenzt. Jeder Baum gehört zur Kachel seines Stamms. Pro Kachel ein Knoten mit der Grobstufe (refine REPLACE, geometricError für etwa 150 m bei SSE 16 und 1000 px), darunter die Nahstufe. Die Nahstufe probiert fünf Stufen (dünnster Ast 6 bis 20 cm, 120 bis 30 Blattkarten für eine Krone von 4 m Radius), bis die Kachel ins Budget passt. Blattfarben stehen als COLOR_0 an den Vertices, so reicht ein Material pro Kachel.

**Folgen:** Ein Befehl pro Gebiet, kein Mesh nötig, rund 2,7 min pro km² auf 4 Kernen plus Laserdownload; das Budget hält auch in dichten Parkkacheln. Nah sind die Kronen gröber als in B-059 (weniger, größere Karten), aus der Ferne sind es glatte Körper. Kronen unter Bäumen, die das Orthofoto verdeckt, fehlen weiter. Der unbelaubte Scan unterschätzt die Kronendichte im Sommer, ein Belaubungsfaktor je Gattung fehlt noch. Betroffen: B-065, B-064, D-035, D-037.

## D-039 — TUM-Spiegel als Mesh-Quelle, solange das Portal fehlt

**Status:** entschieden (Caspar, 2026-12-10) · **Datum:** 2026-12-10

**Kontext:** Das Berliner Downloadportal und der 3D-Viewer der Stadt melden seit dem 2. Dezember 2026 Wartungsarbeiten; die Stadt kann laut Caspar derzeit nicht sagen, wann sie zurückkommen. Einen anderen Zugang zum Portal-Mesh gibt es nicht (kein ATOM-Dienst für das Mesh). Der TUM-Spiegel (D-025) hat laut Verzeichnis 717 Kacheln zu je 384 m, zusammen 105,7 km² oder rund 12 % Berlins. Unsere Sonnenschätzung (B-064) ergab für alle zehn Mitte-Kacheln Juni gegen 15:40, passend zum Bildflug Juni 2025 des Portals. Recherche zu Alternativen: Konzeptseite „Berlin Lab Konzept“ (Claude-Artefakt, 2026-12-10).

**Optionen:** (a) auf das Portal warten; (b) Google Photorealistic 3D Tiles; (c) andere Stadt mit offenem Mesh (NRW, Zürich 2025, Helsinki 2017); (d) TUM-Spiegel für die abgedeckten Gebiete, LoD2 mit Luftbild-Dächern als Rückfall für den Rest.

**Entscheidung:** (d). `bl-fetch-tum --list` schreibt das Verzeichnis als `benchmarks/tum-coverage.json` mit zusammenhängenden Gebieten; `--area N` und `--bbox` laden ganze Gebiete. Die Rohdaten der Innenstadt werden außerhalb des Spiegels gesichert. Google-Kacheln scheiden als Basis aus, weil Zwischenspeichern, Herauslösen und Verändern verboten sind; sie bleiben Vergleich. Eine andere Stadt kommt erst als Skalierungsbeleg, weil nur Berlin neben dem Mesh auch LoD2, den unbelaubten Laserscan 2025, ein Baumkataster mit Arten und ein Infrarot-Orthofoto offen hat.

**Folgen:** Größtes Gebiet: Charlottenburg bis Spandau (231 Kacheln, 34 km²), dann die Innenstadt von Tiergarten bis Friedrichshain-West (207 Kacheln, 30,5 km²), daneben Charlottenburg-Ost (50), BER (45) und Spandau-Nord (37). Rest Berlins braucht die Rückfallebene. Ob das Portal-Mesh schärfer ist, bleibt offen (R-007). Betroffen: B-002, B-064, B-068, D-025.

## D-040 — Viewer auf Cloudflare Pages, Kacheln in R2 hinter einer Adresse

**Status:** entschieden (Caspar hat ein Cloudflare-Konto, 2026-12-11) · **Datum:** 2026-12-11

**Kontext:** Das Claude-Artefakt fasst 256 MB und blockiert Abrufe von anderen Servern, für die Innenstadt (207 Kacheln, D-039) reicht das nicht. B-010 sah Cloudflare hinter Login vor. Kosten sollen bei 0 € bleiben (D-018).

**Optionen:** (a) mehrere Artefakte; (b) R2 mit öffentlicher r2.dev-Adresse plus Viewer anderswo, mit CORS; (c) Viewer auf Cloudflare Pages, Kacheln in R2 über eine Pages Function unter derselben Adresse, Cloudflare Access davor; (d) GitHub Pages plus R2.

**Entscheidung:** (c). `functions/tiles/[[path]].ts` streamt `/tiles/<key>` aus dem Bucket `berlin-lab-tiles` (Bindung `TILES`), mit Content-Type nach Endung, Range-Anfragen und einem Tag Browser-Cache; unsichere Pfade werden abgewiesen. Pages baut aus GitHub (`npm run build:pages`), es liegt kein Cloudflare-Schlüssel im Repo. Hochgeladen wird vom Mac mit `scripts/r2_upload.sh` (rclone). Anleitung: [HOSTING.md](HOSTING.md).

**Folgen:** Eine Adresse, ein Login, keine CORS-Regeln; die Kachelpfade bleiben wie im Artefakt. Jeder Kachelabruf zählt als Function-Aufruf (100.000 am Tag frei), bei viel Besuch wäre eine öffentliche R2-Domain mit CDN der nächste Schritt. Einrichtung im Dashboard macht Caspar einmal. Betroffen: B-010, B-042, D-018.

## D-041 — Rendern bei Änderung, eine Schattenkaskade auf Touch-Geräten, lange Cache-Zeiten

**Status:** entschieden (Caspar: „Los mit 1“, 2026-12-12) · **Datum:** 2026-12-12

**Kontext:** Ziel ist ein deutlich schnellerer Viewer, besonders auf dem iPhone (Vorschlag „Berlin Lab 10x schneller“, B-069 bis B-071). Messung: Cesium zeichnete jedes Bild neu, auch ohne Eingabe; die Schattenkarte zeichnete die Schattenwerfer in vier Kaskaden; Kacheln lagen nur einen Tag im Browser-Cache. Ein prozeduraler Nachbau in three.js wurde verworfen, weil der Engpass bei den Daten liegt und das Fotomesh das Erlebnis trägt; der Renderervergleich bleibt bei B-030.

**Optionen:** (a) nichts ändern; (b) nur Rendern bei Änderung; (c) zusätzlich eine Kaskade überall; (d) Rendern bei Änderung überall, eine Kaskade mit 2048er-Karte bis 1000 m nur auf Touch-Geräten, Desktop bleibt bei vier Kaskaden.

**Entscheidung:** (d). Eine Kaskade mit 1024er-Karte war im Bildvergleich sichtbar gröber, mit 2048 ähnlich scharf wie vier Kaskaden mit 1024 bei gleichem Grafikspeicher. Auf dem Desktop ist die Bildrate kein Engpass, dort zählt die Schärfe. Kachelinhalte bekommen 30 Tage Cache, weil ein neuer Lauf unter neuem Pfad landet; `tileset*.json` 5 Minuten.

**Folgen:** Jede Änderung an der Szene muss `scene.requestRender()` auslösen; im Adapter laufen alle Setter über `applyLook`/`applyGeometry`, die das tun. Rückfall per URL: `&ondemand=0`, `&cascades=4`. Neue Kachelläufe gehören unter einen neuen R2-Präfix, sonst sehen Besucher bis zu 30 Tage alte Inhalte. Betroffen: B-069, D-040.

## D-042 — KTX2 per WASM-Encoder, Übersichtsstufen mit Orthofoto statt Fotomesh-Atlas

**Status:** entschieden; KTX2-Variante für den Stapellauf: Mischung, ETC1S für grobe Stufen und UASTC für die feinste (Caspar per Karte, 2026-12-13) · **Datum:** 2026-12-13

**Kontext:** Schritt 2 und 3 des Vorschlags „Berlin Lab 10x schneller“ (B-070, B-071). JPEG-Texturen liegen auf der GPU unkomprimiert, und von oben lädt der Viewer die gröbste Stufe aller Kacheln einzeln. Rechnen soll lokal und ohne neue Installationen gehen (D-018).

**Optionen:** KTX2: (a) `toktx` aus KTX-Software (Installation nötig, im Cloud-Container nicht erreichbar); (b) `ktx2-encoder` (Basis Universal als WASM, npm, läuft auf Mac und Linux). Übersicht: (c) die Fotomesh-Atlanten der Kacheln zusammenlegen und verkleinern; (d) nur die Geometrie zusammenlegen und von oben mit dem TrueDOP 2025 texturieren; (e) LoD2-Klötze als Übersicht.

**Entscheidung:** (b) und (d). Der WASM-Encoder schafft Bilder bis etwa 12 Mpix, das reicht für Texturstufen bis 2048 px. Bei (c) blieben nach dem Ausdünnen nur Rauschen übrig, weil die Atlanten aus winzigen UV-Inseln bestehen und die Nähte den Vereinfacher bei etwa 25 % stoppen. (d) ergibt ein Material und einen Draw Call je Block, aus der Ferne dominieren die Dächer. (e) bleibt Rückfall, sieht aber nach Planspiel aus.

**Folgen:** Neue Node-Abhängigkeiten nur für glTF Transform (D-016): `ktx2-encoder`, `@gltf-transform/*` 4.5.1 und `meshoptimizer` 1.2 auf oberster Ebene. Die Orthofoto-Farben weichen vom entschatteten Fotomesh leicht ab und enthalten echte Schatten; das sieht man nur beim Übergang. Neue Kachelstände kommen unter neue Pfade (D-041). Betroffen: B-070, B-071.

## D-043 — HUD statt Panel, rechte Maustaste dreht

**Status:** entschieden · **Datum:** 2026-12-15

**Kontext:** B-072. Caspar wollte eine moderne, einfache Oberfläche mit freier 360°-Drehung und Perspektivwechseln, angelehnt an aktuelle 3D- und Strategiespiele. Cesium legt Drehen auf Strg+Ziehen bzw. die mittlere Taste, die rechte Taste zoomt.

**Optionen:** (a) Panel behalten und umsortieren; (b) HUD an den Bildrändern (Kompass, Kamera-Leiste, Minimap, Zeitleiste) und ein Ebenen-Menü für alles Seltene; (c) eigene Kamerasteuerung statt Cesiums ScreenSpaceCameraController.

**Entscheidung:** (b) mit Cesiums Steuerung, nur neu belegt: links ziehen schiebt, rechts ziehen dreht und neigt um den Punkt unter dem Zeiger, Mausrad und Pinch zoomen. Im Straßenmodus schaut Ziehen um, Gehen läuft über `walk()` auf fester Bodenhöhe (die Mitte ist flach). Kompass und Minimap hängen am Render-Callback und schreiben direkt ins DOM bzw. ein Canvas (Regel 1).

**Folgen:** Rechts ziehen zoomt nicht mehr. Die Minimap zeigt nur eine vereinfachte Spree und Wahrzeichen, keine Basiskarte. Alle Kamerabefehle liegen im `ViewerAdapter` (R-006). Betroffen: B-072.

## D-044 — Visuelle Qualität zuerst lokal belegen

**Status:** entschieden für den Pilot, nicht für die Produktion · **Datum:** 2026-12-17

**Kontext:** Die Innenstadt wirkt zu weich; bisherige generative Varianten ergänzen erfundene Details.
Die Testkachel der Museumsinsel hat noch Originaltexturen in voller Auflösung.

**Optionen:** Renderer wechseln, generative Texturen erneut trainieren oder zunächst die
vorhandenen Originaldaten vollständig darstellen, sichtbare Baumgeometrie trennen und
echte Fotos nur auf belegte Fassadenflächen projizieren.

**Entscheidung:** Den dritten Weg als getrennten Pilot umsetzen (B-074, B-075, B-076).
Cesium bleibt. Ultra rendert mit doppelter linearer Auflösung, SSE 4 und größerem Cache.
Das Fotomesh bleibt bei Gebäuden erhalten; LoD2 schützt Gebäude beim Entfernen von Kronen.
Zwei Varianten mit identischer Geometrie isolieren die Wirkung der echten Fotos.
Die erste LoD2-Hüllen-Variante wurde wegen Detailverlust verworfen.
Ohne erreichbares TrueDOP und rohe DGM-Punkte bleibt der Boden unter Kronen geschätzt.

**Folgen:** Kein R2-Upload, keine neue KI-Rechnung, keine Änderung der Standardqualität.
Die JPEG-Referenz ist absichtlich nicht KTX2-komprimiert; die Nutzbarkeit von Ultra auf
mobilen Geräten und die rechtliche Weitergabe der abgeleiteten Fotos bleiben offen.
Messwerte in [quality-pilot-museumsinsel.json](../benchmarks/quality-pilot-museumsinsel.json).

## D-045 — Gebäudemerkmale aus Daten, keine generische Stadt als Endprodukt

**Status:** entschieden für den Pilot · **Datum:** 2026-12-18

**Kontext:** Der Prenzlauer-Berg-Pilot erzeugt Fenster, Dächer und Bäume aus
LoD2 und Regeln. Die Browserprüfung und das Nutzerfeedback zeigen: Die
Fassaden sind generisch, die Dachprojektion verliert räumliche Details.

**Entscheidung:** Den Generator nur als Technologietest mit drei Detailstufen
behalten; nicht ausrollen. Originalgebäude mit modellierten Bäumen als
datentreue Referenz ergänzen. Nächster Qualitätsversuch: belegte Fassadenmerkmale
und Dachaufbauten rekonstruieren, statt zufällige Details zu ergänzen.

**Folgen:** B-077/B-078; [Pilot und Reproduktion](PROCEDURAL_CITY_PILOT.md).
Keine Produktionsänderung.

## D-046 — Fassaden aus Messung neu bauen, Unsicheres im Foto lassen

**Status:** entschieden für den Pilot, Ausrollen offen · **Datum:** 2026-12-24

**Kontext:** Der Generator (D-045) erfindet Fassaden, KI-Bilder passen nicht auf die Flächen
([Lehren](LEARNINGS.md)). Im entzerrten Fotomesh sind Fenster als dunkle Rechtecke in
regelmäßigen Achsen lesbar, auch wenn die Geometrie weich ist.

**Optionen:** (a) Straßenfotos je Haus suchen; für den Pilotblock gibt es keine brauchbare
Abdeckung (B-078). (b) Ein KI-Modell Fenster erkennen lassen; braucht Modellgewichte und
Trainingsdaten von geraden Fotos. (c) Klassische Bildmessung auf der entzerrten Wand:
Helligkeitskontrast eines Rechtecks gegen seinen Rand, dann Achsen und Geschosse.

**Entscheidung:** (c). Eine Wand wird nur neu gebaut, wenn mindestens fünf Fenster und 40 %
des Rasters wirklich gesehen wurden; sonst bleibt das Fotomesh. Jedes Fenster trägt seinen
Status: gemessen, verdeckt oder ergänzt. Putz, Farben und Stuck bleiben die Pixel des
Bildflugs. Laibungstiefe, Sprossen, Geländer und die Neigung der Scheiben sind modelliert und
in Viewer und Manifest so benannt. Die Wand steht dort, wo das Fotomesh sie zeigt (im Median
0,2 m vor LoD2), nicht auf der LoD2-Ebene.

**Folgen:** B-079, E-FACADES. Neue Kacheln entstehen neben den alten (`tileset-facades.json`),
die Standardansicht ändert sich nicht. Vor dem Ausrollen: Bildrate auf den Geräten aus D-024,
eine zweite Gegend mit anderer Bebauung.

## D-047 — Scharf im Stand, flüssig in Bewegung

**Status:** entschieden, Messung auf Geräten offen · **Datum:** 2026-12-24

**Kontext:** Cesium zeichnet hier in CSS-Pixeln; auf dem iPhone nutzt das Bild damit nur ein
Neuntel der Displaypixel. Die Messung vom 15.12. (`benchmarks/fps-before-after-mac.json`)
deutet auf dem Mac mini eher auf Draw Calls und Schatten als auf Pixel als Grenze.

**Optionen:** (a) immer volle Auflösung; kostet Bildrate. (b) Feste Qualitätsstufen je Gerät;
rät, wo die Grenze liegt. (c) Ein Regler, der im Stand ein teures Bild zeichnet und in Bewegung
Hebel einzeln ausprobiert.

**Entscheidung:** (c). Seit `requestRenderMode` (D-041) kostet ein ruhendes Bild nur einmal.
Ein Hebel bleibt nur, wenn er die Bildzeit um mindestens 10 % senkt; so wird ein Gerät, das an
Draw Calls hängt, nicht umsonst unscharf. Der Regler ist reine Logik ohne Cesium und getestet.

**Folgen:** B-016. Referenzflüge schalten ihn ab, damit Messungen vergleichbar bleiben.
Rückfall: `&adaptive=0`.

## Offene Entscheidungen

- ~~O-001: Darf das amtliche 2025er Mesh in einer frei zugänglichen App und einem CDN als Ableitung bereitgestellt werden?~~ Entfällt bis zur Veröffentlichung (D-012).
- O-002: Welcher Tiler erzeugt die beste gültige 3D-Tiles-Hierarchie aus den Ausgangsdaten?
- O-003: Welche Texturkompression und LOD-Stufen bringen die beste Qualität pro Byte?
- ~~O-004: Welche konkreten Desktop-/Tablet-/Telefonmodelle werden verbindliche Testgeräte?~~ Entschieden in D-024.
- O-005: Welche PostGIS-/Hosting-Kosten entstehen bei echten Zugriffsmustern?
- O-006: Wann ist die App bereit, öffentlich statt privat entwickelt zu werden?
- O-007: Wie genau muss unsere Schattenanalyse für welche Aussage sein?
- ~~O-008: Welche Leitfragen tragen den MVP?~~ Entschieden in D-017.
- ~~O-009: Lokale GPU oder Cloud-GPU?~~ Entschieden in D-018.
- ~~O-011: Arbeitsspeicher des Mac mini M4?~~ 16 GB; Folgen in der [AI-Strategie](AI_STRATEGY.md) und in D-018.
- O-010: Wird der Renderer nach dem Vergleich in M1 CesiumJS oder three.js mit WebGPU? Entscheidungsregel steht in B-030.

## Pflegekonvention

Neue Entscheidungen folgen einem verkürzten MADR-Format (Markdown Architectural Decision Records), wie ab D-019:

- ID, Datum, Status (vorgeschlagen / entschieden / ersetzt durch D-xxx);
- **Kontext:** Problem und relevante Daten;
- **Optionen:** mit Vor- und Nachteilen;
- **Entscheidung:** mit Begründung;
- **Folgen:** Messfolgen, Rückfalloption, betroffene Aufgaben.

Eine geänderte Entscheidung wird nicht überschrieben: Der alte Eintrag bekommt „ersetzt durch …“ und bleibt lesbar.
