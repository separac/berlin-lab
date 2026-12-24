# Fassaden-Pilot: nächster Prüfpunkt (19.12.2026)

Ziel: sichtbarer Qualitätssprung an **einem nachweislich identischen Haus**, nicht
Ausrollen weiterer generischer Straßenblöcke. Der unveränderte Fotomesh bleibt
der Vergleich. Verbesserte Bäume bleiben als separate Option.

## Erster Durchlauf

- Tatsächliche Suche in Panoramax und Wikimedia Commons. Panoramax: keine
  Kameraposition im engeren Suchrechteck des Blocks inklusive Straßenrand.
  Die größere Umgebung hat Bilder, aber diese sind kein Nachweis für Sicht
  auf den Pilotblock.
- 100 Commons-Geotags (Abfragelimit erreicht), 14 ausgewählte Vorschaubilder
  heruntergeladen, alle visuell geprüft (6,78 MB).
- Kandidaten 52580673 und 52580674 zeigen Straßenansichten mit echten
  Balkonen, Gesimsen und Fensterreihen nahe Wörther/Rykestraße. Die Zuordnung
  zu einzelnen CityGML-Gebäuden ist noch offen. 105262593 zeigt ausschließlich
  das Ladengeschäft Wörther Straße 29. Andere Bilder zeigen den Markt, Objekte,
  Nachbarblöcke oder nur Fassadenausschnitte. Sie ersetzen keine Hausaufnahme.
- Automatischer Überlappungstest mit sieben Quellen und 21 Bildpaaren:
  maximal 10 beidseitige SIFT-Korrespondenzen, maximal 7 Fundamentalmodell-
  Inlier und 4 Homographie-Inlier. Kein Paar belegt eine brauchbare
  Mehrbildrekonstruktion. Das ist ein negativer Test, kein Beweis, dass andere
  Bilder oder bessere Matcher ebenfalls scheitern.
- Quellen und Lizenzinformationen stehen im
  [Messprotokoll](../benchmarks/facade-source-coverage-prenzlauer-berg.json).
  Fotos verbleiben im ignorierten Datenordner. Die Lizenzanforderungen
  abgeleiteter Texturen sind vor Veröffentlichung separat zu klären.

## Nächste Experimente und klare Abbruchkriterien

1. **Geometrie vor Textur:** Ein Haus aus den Kandidaten eindeutig identifizieren.
   CityGML-Höhen und Dachflächen mit Photomesh und vorhandenen ALS/DSM-Daten
   vergleichen, Baum-Ausreißer maskieren. Dachaufbauten abtrennen, sofern
   gemessen; keine erfundenen Dachaufbauten hinzufügen.
2. **Kamera registrieren:** Bestehenden `restorer` gegen eine kleine Auswahl
   gerenderter Ansichten nutzen, SIFT zuerst. Geotags sind Hinweise, keine
   garantierten Kamerapositionen. Alternativ manuelle Zuordnung der
   Gebäudeecken. Beleg vor jedem Texturtransfer: unabhängige Kontrollpunkte,
   mindestens 40 plausibel verteilte Inlier bei SIFT, maximal 3 px
   Reprojektionsfehler als Startkriterien. Wiederholte Fenster und
   Vordergrundobjekte visuell ausschließen.
3. **Drei Varianten:** (A) erhaltenes Fotomesh; (B) korrekt registrierte,
   maskierte Fototextur; (C) B plus messbare Balkon-, Laibungs- und
   Gesimsgeometrie. Unsichere Maße ausdrücklich kennzeichnen, keine
   fiktive Hausfassade als Rekonstruktion ausgeben. Keine Bild-KI zum
   Überschreiben des gesamten Hauses verwenden.
4. **Dach:** vorhandenes Bildflugmaterial in nativer Auflösung mit
   geometrisch korrekten Flächen vergleichen. Flache und räumlich
   modellierte Aufbauten bei gleichen Blickwinkeln zeigen. Eine Normalmap
   allein ersetzt keine räumliche Silhouette.
5. **Abnahme:** gleiche Kamera und Beleuchtung aus mindestens zwei Ansichten;
   Höhenabweichung, Anzahl/Position belegter Fenster und Balkone,
   Texturauflösung (Pixel pro Meter), Fehlstellen, Tile-Größe, Ladezeit,
   FPS. Kein Rollout ohne sichtbaren Vorteil. Wenn keine belastbare Quelle
   verfügbar ist, anderen Beispielblock mit belegter Straßenbildabdeckung
   auswählen, statt weitere Details zu erfinden.

Disk-Schutz: mindestens 20 GiB frei; keine großen neuen Modelle,
keine kompletten Stadt-Datensätze, kein Upload/Deployment. Bestehende
Daten und Originale erhalten. Keine kostenpflichtigen Ressourcen.

## Reproduktion des ersten Experiments

```bash
PYTHONPATH=pipelines/src python3 -m berlin_lab_pipeline.facade_sources \
  --bbox 13.4185 52.5360 13.4215 52.5383 \
  --commons-id 105262593 52580674 52580673 50537427 50536470 69791147 \
    105263447 105263448 105263445 31555987 52580675 52581149 52581150 51039487 \
  --out data/facade-pilot/photos
python scripts/facade_pair_audit.py data/facade-pilot/photos \
    52580673 52580674 105262593 50536470 105263445 105263447 105263448
PYTHONPATH=pipelines/src python -m pytest -q pipelines/tests/test_facade_sources.py
```

Der zweite Befehl benötigt OpenCV aus den bereits installierten
Pipeline-Extras. Die Preview-Abfrage ist auf 20 Dateien und 2 MiB pro
Datei begrenzt. Kein Download der Originalbilder.
