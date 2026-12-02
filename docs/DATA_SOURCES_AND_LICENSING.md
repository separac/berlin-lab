# Datenquellen, Qualität und Lizenzen

**Stand:** 2026-12-02 · **Status:** Quellenkatalog; nicht alle Nutzungsrechte und technischen Zugänge abschließend geprüft

## Grundsatz

**Offen zugänglich ist nicht gleich frei veröffentlichbar.** Vor Upload, Bearbeitung, kommerziellem Einsatz oder CDN-Verteilung eines Datensatzes müssen dessen konkrete Nutzungsbedingungen geprüft und dokumentiert werden.

Für jede Quelle erfassen wir künftig: Herausgeber, URL, Abrufdatum, Datenstand, räumliche Abdeckung, Koordinatensystem, Höhenreferenz, Dateiformat, Auflösung, Lizenz, Verbreitungsrechte und etwaige Verpflichtungen zur Namensnennung.

## Zentrale Berliner Quellen

| Quelle | Rolle in Berlin Lab | Stand / Rechte / offene Fragen |
| --- | --- | --- |
| [3D-Meshmodell Berlin](https://daten.berlin.de/datensaetze/3d-meshmodell-berlin) | Fotorealistisches Explore-Modell | Amtliches Fotomesh aus Multiperspektiv-Bildflug 2025; Einzelkacheln als OBJ mit Texturen. **Besondere Nutzungsbedingungen**; öffentliche Ableitungen/Hosting vorher prüfen. |
| [Berlin 3D Downloadportal](https://download-berlin3d.virtualcitymap.de/) | Download einzelner Kacheln | Kacheln im ZIP-Archiv, OBJ/Texturen; Nutzungsbedingungen bei Abruf bestätigen. Zugang und Betrieb beim Test prüfen. |
| [LoD2-Gebäudemodell Berlin](https://daten.berlin.de/datensaetze/3d-gebaudemodelle-im-level-of-detail-2-lod-2-3c7c49af) | Vereinfachte, konsistente Gebäudegeometrie für Schatten | Landesweites Gebäudemodell; als Datenlizenz Deutschland – Zero – 2.0 ausgewiesen. Aktualität und Höhenbezug prüfen. |
| [Berliner Umweltatlas / Solaranlagen](https://www.berlin.de/umweltatlas/energie/solaranlagen/) | Solarpotenzial-/Plausibilitätslayer | Rechenmodell und verfügbare Ausgabeschichten getrennt prüfen; keine ungeprüfte Übernahme exakter Stundenwerte. |
| [Berliner Baumbestand](https://daten.berlin.de/datensaetze/baumbestand-berlin-wfs-48ad3a23) | Baumstandorte / später Vegetationsschatten | Standortdaten sind nicht automatisch vollständige Baumkronen oder 3D-Volumen. |
| [Berliner Stadtklima](https://www.berlin.de/umweltatlas/klima/klimaanalyse/) | Hitzebelastung / Vergleich von Gebieten | Modellzeitraum und Auflösung je Produkt prüfen. |
| [Strategische Lärmkarten](https://daten.berlin.de/datensaetze/strategische-larmkarten-2022-umweltatlas-dd1f2d09) | Lärm-Layer | Kartenjahr und räumliche Aussagekraft beachten. |
| [Starkregen](https://www.berlin.de/umweltatlas/wasser/starkregen/) | Späteres Gefährdungslayer | Kein Echtzeit-Hochwasserwarnsystem. |
| [Historische Luftbilder 1928](https://daten.berlin.de/datensaetze/luftbilder-1928-massstab-1-4-000-4c17a384) | Time Machine / Bildüberlagerung | Historische Bilder enthalten keine vollständige historische 3D-Geometrie. |
| [Denkmalkarte Berlin](https://daten.berlin.de/datensaetze/denkmalkarte-berlin-wms-1892d073) | Sehenswürdigkeiten / Stadterkundung | Abruf- und Nutzungsrechte des konkreten Dienstes prüfen. |
| [SimRa](https://daten.berlin.de/datensaetze/simra) | Spätere Radverkehrs-Analyse | Abdeckung, Verzerrung der Stichprobe und Lizenz prüfen. |

Weitere Kandidaten: Adressdaten und Gebäudegrundrisse aus dem Berliner Geoportal, Luftbilder/Orthofotos, OpenStreetMap (mit ODbL-Pflichten), Copernicus-Landbedeckung.

## Was wir über das 2025er Mesh **wissen**

- Das Modell ist photogrammetrisch erstellt; es zeigt fotografierte Oberflächen.
- Berlin stellt räumliche Kacheln als OBJ/mit Texturen zum Download bereit.
- Die Abdeckung betrifft das Berliner Stadtgebiet.
- Es ist **nicht** schon automatisch ein fertig optimiertes 3D-Tiles-Streamingprodukt für unseren Browser.

## Was noch **nicht** belastbar bekannt ist

- Texturgrößen und tatsächliche Detailauflösung der 2025er OBJ-Kacheln.
- Anzahl der Dreiecke pro Kachel, Geometriefehler und Original-Dateigrößen.
- Effiziente Download- und Verarbeitungskette.
- Erlaubnis zur Veröffentlichung der Originaldaten und bestimmter abgeleiteter/AI-veränderter Varianten.
- Vorhandene Schatten, Bildnähte und mögliche zusätzliche Metadaten je Kachel.

**Wichtig:** Orthofotos mit 20 cm Bodenauflösung beweisen **nicht**, dass das photogrammetrische Mesh dieselbe Texturauflösung besitzt. Das messen wir anhand einer echten Beispielkachel.

## Georeferenzierung

Vor dem Einlesen:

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

## Datenfreigabe-Checkliste

- [ ] Nutzungsbedingungen für konkreten Download dokumentiert
- [ ] Erlaubnis für lokale KI-/Cloud-Verarbeitung bestätigt
- [ ] Erlaubnis für Bearbeitung und Veröffentlichung von Ableitungen bestätigt
- [ ] Pflichtangaben/Attribution festgelegt
- [ ] Roh- und abgeleitete Daten getrennt abgelegt
- [ ] Datenstand, Lizenz und Verarbeitungsrezept im Manifest festgehalten
- [ ] Veröffentlichung und CDN-Zugriff erst nach Freigabe

Bis dahin: kein Upload der amtlichen Rohdaten oder abgeleiteten Kacheln in ein öffentliches GitHub-Repository, öffentliches CDN oder fremde KI-Dienste.
