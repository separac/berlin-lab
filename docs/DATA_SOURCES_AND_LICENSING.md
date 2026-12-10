# Datenquellen und Qualität

**Stand:** 2026-12-02 (überarbeitet) · **Status:** Quellenkatalog; technische Zugänge noch nicht geprüft

## Grundsatz

Für jede Quelle erfassen wir im Manifest: Herausgeber, URL, Abrufdatum, Datenstand, räumliche Abdeckung, Koordinatensystem, Höhenreferenz, Dateiformat, Auflösung und Lizenzangabe.

## Zentrale Berliner Quellen

| Quelle | Rolle in Berlin Lab | Stand / Rechte / offene Fragen |
| --- | --- | --- |
| [3D-Meshmodell Berlin](https://daten.berlin.de/datensaetze/3d-meshmodell-berlin) | Fotorealistisches Explore-Modell | Amtliches Fotomesh aus Multiperspektiv-Bildflug 2025; Einzelkacheln als OBJ mit Texturen. Basis für Explore, Segmentierung und Delighting. |
| [Berlin 3D Downloadportal](https://download-berlin3d.virtualcitymap.de/) | Download einzelner Kacheln | Kacheln im ZIP-Archiv, OBJ/Texturen. Am 2026-12-02 wegen Wartung nicht erreichbar (R-007); Stand 2026-12-10 weiter in Wartung, auch der 3D-Viewer, kein Termin (D-039). |
| [TUM MovingDrone, Mesh-Kacheln](https://webshare.cvg.cit.tum.de/g/papers/Dhaouadi/MovingDrone/explorer.html#mesh/3912_58200_-002) | Erste Explore-Kachel (D-025) | Spiegel des Berliner VirtualCityMap-Meshs als OBJ/MTL/JPG pro Kachel, Download mit `bl-fetch-tum`. Kachel 3912_58200_-002 (Museumsinsel): 246.137 Dreiecke, Texturen bis 8192², rund 6 cm/px geschätzt, EPSG:25833 absolut, Höhen vermutlich DHHN2016. Laut Paper (Anhang B.5) dl-de/by-2-0. Stand 2026-12-10: 717 Kacheln zu je 384 m, 105,7 km² (rund 12 % Berlins), größte Gebiete Charlottenburg bis Spandau und die Innenstadt; Inventar in `benchmarks/tum-coverage.json` (`bl-fetch-tum --list`), Quelle bis auf Weiteres laut D-039. |
| [LoD2-Gebäudemodell Berlin](https://daten.berlin.de/datensaetze/3d-gebaudemodelle-im-level-of-detail-2-lod-2-3c7c49af) | Vereinfachte, konsistente Gebäudegeometrie für Schatten | Landesweites Gebäudemodell der Senatsverwaltung für Stadtentwicklung, Bauen und Wohnen; dl-de-zero-2.0. Download über den [ATOM-Dienst](https://gdi.berlin.de/data/a_lod2/atom/). Laut Portal zuletzt aktualisiert am 22.04.2024, also älter als das Mesh 2025; Neubauten dazwischen beachten (E-GEO). Format und Höhenbezug stehen nicht auf der Portalseite und werden in B-003 bestimmt. |
| [TrueDOP Sommer 2025 (DOP20RGBI)](https://gdi.berlin.de/data/truedop_2025_sommer/atom/) | Baumkronen (NDVI aus dem Infrarotkanal), Boden unter Kronen, Dachfarben (B-058) | True-Orthophoto 20 cm ohne Kippeffekt, RGB plus Infrarot; dl-de/zero-2.0. Kleine Ausschnitte per WMS `gdi.berlin.de/services/wms/truedop_2025_sommer` (Layer `truedop_2025_sommer_cir`, `truedop_2025_sommer_rgb`), ganze Bezirke als JPEG 2000 (Mitte 3,1 GB). Schrägluftbilder des Mesh-Bildflugs sind nicht offen verfügbar (Stand 2026-12-05). |
| [Airborne Laserscanning 2025](https://gdi.berlin.de/data/a_als/atom/) | Gelände, Bäume (Stamm, Kronenansatz, Äste), Dachaufbauten (B-059) | Unbelaubter Flug am 23. November und 2. bis 4. Dezember 2025, LAS 1.4, an der Museumsinsel 19 Punkte/m², Klassen 2 (Boden), 5 (alles darüber) und 7 (Rauschen); dl-de/zero-2.0. Nur als neun Regionsarchive mit je rund 60 GB; einzelne 1-km-Kacheln per HTTP-Range mit `bl-als fetch`. |
| [Berliner Umweltatlas / Solaranlagen](https://www.berlin.de/umweltatlas/energie/solaranlagen/) | Solarpotenzial-/Plausibilitätslayer | Rechenmodell und verfügbare Ausgabeschichten getrennt prüfen; keine ungeprüfte Übernahme exakter Stundenwerte. |
| [Berliner Baumbestand](https://daten.berlin.de/datensaetze/baumbestand-berlin-wfs-48ad3a23) | Baumstandorte / später Vegetationsschatten | Standortdaten sind nicht automatisch vollständige Baumkronen oder 3D-Volumen. |
| [Berliner Stadtklima](https://www.berlin.de/umweltatlas/klima/klimaanalyse/) | Hitzebelastung / Vergleich von Gebieten | Modellzeitraum und Auflösung je Produkt prüfen. |
| [Strategische Lärmkarten](https://daten.berlin.de/datensaetze/strategische-larmkarten-2022-umweltatlas-dd1f2d09) | Lärm-Layer | Kartenjahr und räumliche Aussagekraft beachten. |
| [Starkregen](https://www.berlin.de/umweltatlas/wasser/starkregen/) | Späteres Gefährdungslayer | Kein Echtzeit-Hochwasserwarnsystem. |
| [Historische Luftbilder 1928](https://daten.berlin.de/datensaetze/luftbilder-1928-massstab-1-4-000-4c17a384) | Time Machine / Bildüberlagerung | Historische Bilder enthalten keine vollständige historische 3D-Geometrie. |
| [Denkmalkarte Berlin](https://daten.berlin.de/datensaetze/denkmalkarte-berlin-wms-1892d073) | Sehenswürdigkeiten / Stadterkundung | Abruf- und Nutzungsrechte des konkreten Dienstes prüfen. |
| Airborne-Laserscanning Berlin (Geoportal) | Baumkronen, Höhenmodell, Prüfung der Mesh-Höhen | Verfügbarkeit, Jahrgang und Punktdichte prüfen. Grundlage für Baumkronen (B-034). |
| DWD Open Data | Wolkenbedeckung für echten Himmel, optional Wetterbezug | Optional; nur für Optik, nicht für Analyse. |
| [SimRa](https://daten.berlin.de/datensaetze/simra) | Spätere Radverkehrs-Analyse | Abdeckung, Verzerrung der Stichprobe und Lizenz prüfen. |

Weitere Kandidaten: Adressdaten und Gebäudegrundrisse aus dem Berliner Geoportal, Luftbilder/Orthofotos, OpenStreetMap (mit ODbL-Pflichten), Copernicus-Landbedeckung.

## Was wir über das 2025er Mesh **wissen**

- Das Modell ist photogrammetrisch erstellt; es zeigt fotografierte Oberflächen.
- Berlin stellt räumliche Kacheln als OBJ/mit Texturen zum Download bereit.
- Die Abdeckung betrifft das Berliner Stadtgebiet.
- Es ist **nicht** schon automatisch ein fertig optimiertes 3D-Tiles-Streamingprodukt für unseren Browser.

## Was noch **nicht** belastbar bekannt ist

- Texturgrößen und tatsächliche Detailauflösung der 2025er OBJ-Kacheln aus dem Portal. Die TUM-Kopie einer Kachel hat Texturen bis 8192² und rund 6 cm/px (`benchmarks/baseline-tum-3912_58200.json`); ob sie dem Portal-Original entspricht, ist offen.
- Geometriefehler und Original-Dateigrößen der Portal-Kacheln.
- Effiziente Download- und Verarbeitungskette.
- Vorhandene Schatten, Bildnähte und mögliche zusätzliche Metadaten je Kachel.

**Wichtig:** Orthofotos mit 20 cm Bodenauflösung beweisen **nicht**, dass das photogrammetrische Mesh dieselbe Texturauflösung besitzt. Das messen wir anhand einer echten Beispielkachel.

## Georeferenzierung

Verbindlicher Weg: D-023, Prüfung: E-GEO. Vor dem Einlesen:

1. Ursprüngliches Koordinatensystem und Höhenbezug aus Quelldokumentation/Dateien ermitteln.
2. Jedes Asset reproduzierbar in die gemeinsame Koordinatenreferenz bringen.
3. LoD2 und Fotomesh auf identische Orte ausrichten.
4. Abweichungen anhand bekannter Punkte und Gebäude dokumentieren.
5. Niemals Höhen oder Positionen aufgrund visueller Ähnlichkeit raten.

## Qualitätsgrenzen für spätere Aussagen

- Ein Mesh aus Luftbildern zeigt nur zu einem Erfassungszeitpunkt sichtbare Oberflächen.
- Baumstandorte reichen für genaue Baumverschattung nicht aus.
- LoD2 enthält vereinfachte Dachformen und nicht jedes Fassadendetail.
- Tageslicht ist nicht gleich tatsächliches Wetter oder Besonnung hinter Fenstern.
- KI-Upscaling kann fotorealistische **erfundene** Details erzeugen.
- Historische Bilder dürfen nicht als vollständiges historisches 3D verkauft werden.

## Lizenzen

Berlin Lab ist ein persönliches Projekt; Lizenzen sind kein Gate (D-012). Quelle, Abrufdatum und Datenstand werden trotzdem im Manifest festgehalten, weil sie für Genauigkeitsaussagen und eine spätere Veröffentlichung gebraucht werden.
