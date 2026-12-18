# Prenzlauer Berg: Stadtgenerator und datentreue Referenz (18.12.2026)

**Ergebnis:** Skalierbare Geometrie-Regeln funktionieren, aber der visuelle Gewinn
des generierten Stadtblocks wurde nicht erreicht. Die Fassaden sehen generisch
aus und stimmen nicht mit den realen Fenstern, Balkonen und Stuckelementen überein.
Die projizierten Dachbilder erhalten nicht die räumliche Form von Aufbauten.
Der bessere Ausgangspunkt für die nächste Iteration ist das erhaltene Fotomesh
mit modellierter Vegetation. Es ist noch keine neue fotorealistische Stadt.

## Lokaler Vergleich

[Original + modellierte Bäume](http://127.0.0.1:5173/?tiles=Original:/tiles/procedural-pilot/original/tileset.json&procedural=Stadtgenerator:/tiles/procedural-pilot/tileset.json&preserved=Original%2BBaeume:/tiles/procedural-pilot/preserved/tileset.json&basemap=0&sse=4&quality=ultra&shadowmap=2048#a=mesh.mesh.original.auto&b=mesh.mesh.preserved.auto&show=b&t=2026-06-21T14:00&cam=13.418405,52.536102,215,45,-36)

Taste V wechselt zwischen A und B. Im Ebenenmenü kann der Stadtgenerator
zum Vergleich gewählt werden. Der Pilot liegt nahe Kollwitzplatz. Der innere
Block misst knapp 1,70 ha, zuzüglich eines zehn Meter breiten Straßenrands.
Die Originalkachel ist größer und hat eine Texturgrenze von 4096 px.

## Pipeline

- Amtliche CityGML-Hüllen, Höhen in EPSG:25833 + DHHN2016. Gleiche
  Georeferenzierung wie beim bisherigen Fotomesh, mit GCG2016-Grid.
- Deterministische Fassadenregeln für Fensteröffnungen, Laibungen, Rahmen,
  Gesimse und einzelne Balkone; geschätzte Geschosszahl und Materialwahl,
  nicht als genaue Gebäudeerfassung ausgegeben.
- Gemeinsame Putz-, Dach-, Stein- und Bodenmaterialien, Normalmaps, GLB/meshopt.
  Drei 3D-Tiles-Stufen (Hülle, vereinfachte Fenster, Nahgeometrie).
- Optionale Dachprojektion aus dem entschatteten Bildflug: 12 cm Texel;
  94,87 % der gültigen Strahlen innerhalb einer Höhentoleranz von 1,6 m.
  Jede Dachfläche benötigt zusätzliche Datenabdeckung. Die Aufbauten bleiben
  flach oder generalisiert. Die Textur ist nicht hochgerechnet.
- 89 Baumdatensätze; Kronenumriss, Höhe und Fußpunkt aus vorhandenen Daten,
  Astgerüst und Blattkarten aus den bestehenden prozeduralen Modellen.
- Gegenversuch: Original-Fotomesh-Dreiecke und native Bildtexel erhalten;
  25.077 Kronendreiecke außerhalb geschützter Grundrisse entfernt.
  Boden darunter ist geschätzt. Die Ersetzung kann Restkronen, Löcher und
  künstliche Bodenflächen an Übergängen hinterlassen.

## Warum der Generator noch nicht die richtige Lösung ist

Die optische Prüfung im Browser mit gleicher Kamera zeigt:
Reale Fassaden enthalten viel mehr Information als ein Gebäudetyp.
Bei 34.611 vertikalen Dachstrahlen beträgt die mediane absolute Differenz
zwischen LoD2 und erster Photomesh-Oberfläche 0,166 m, P95 1,769 m.
Bei einzelnen Gebäuden erreicht P95 über 17 m. Solche Strahlen können auch
Bäume oder überhängende Nachbarflächen treffen. Nicht ungeprüft die LoD2-Höhe korrigieren.
Der bisherige lokale Fotobestand von 152 Bilder enthält keine Aufnahme in diesem Block.
Die gemessenen Unterschiede sind weder ein Nachweis falscher amtlicher Höhen noch
ein Nachweis korrekter Fenster, Fassaden oder Dachaufbauten.

## Weiterer Plan (kein Rollout)

1. Gebäudeteile und Dachaufbauten aus Bildflug, ALS/DSM und LoD2 gemeinsam
   registrieren. Echte Höhen vor der Modellierung überprüfen.
2. Straßenfotos pro Haus suchen und registrieren. KI soll **Merkmale erkennen**
   (Fenster, Türen, Balkone, Stuck, Materialien), nicht Merkmale erfinden.
   Datenabdeckung und Lizenzen zuerst prüfen. Fehlende Bereiche markieren.
3. Regeln nach belegten Merkmalen parametrisieren. Detailgeometrie und
   echte Fototexturen nur dort einsetzen, wo sie neue Information liefern.
4. Eine einzelne Straßenfront in Nahansicht abnehmen; erst dann 10–20 Blöcke.
   Danach KTX2, geteilte Materialien, Instanzen, räumliche Kacheln und
   gemessene Cache-/Framebudgets. Die Nahdatei pro Block ist zu groß für
   eine flächendeckende Vorabgenerierung; die grobe Stufe ist erheblich kleiner.

## Reproduktion

Bestehenden Datenordner und Python-Umgebung verwenden; keine Daten neu herunterladen.
Die benötigten Extras sind `procedural` (SciPy, Earcut, Embree).

```bash
npm ci
BL_SOURCE="$HOME/Documents/test/berlin-restorer" \
BL_PYTHON="$HOME/Documents/test/berlin-restorer/berlin-lab/.venv/bin/python" \
bash scripts/build_procedural_pilot.sh
npm run dev -w apps/web
```

Messwerte: [procedural-pilot-prenzlauer-berg.json](../benchmarks/procedural-pilot-prenzlauer-berg.json).
Assets bleiben lokal und außerhalb von Git. Keine Änderung der R2-/Pages-Produktion.
