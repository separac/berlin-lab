# Visual-Quality-Pilot: Museumsinsel (17.12.2026)

Die Ergebnisse bleiben lokal. Keine Kachel wird in R2 oder Pages veröffentlicht.
Der Pilot berührt die Analysegeometrie nicht.

## Reproduktion auf dem Mac

Vorhandenen Datenordner mit `bank/bank.json`, `photos/meta.jsonl`, `align/align.jsonl`,
`data/raw/mesh/tum`, `data/raw/mesh/tum-delit`, LoD2 und den Baumkacheln verwenden.
Python benötigt die Extras `hybrid` und `lod2`. Das BKG-Grid muss unter
`BL_PROJ` oder im PROJ-Datenverzeichnis liegen. Im Repo:

```bash
npm ci
BL_SOURCE="$HOME/Documents/test/berlin-restorer" \
BL_PYTHON="$HOME/Documents/test/berlin-restorer/berlin-lab/.venv/bin/python" \
bash scripts/build_quality_pilot.sh
npm run dev -w apps/web
```

[Lokaler Pilot](http://127.0.0.1:5173/?tiles=original:/tiles/quality/raw/tileset.json&alt=delit:/tiles/quality/delit/tileset.json&clean=clean:/tiles/quality/clean-v2/tileset.json&photo=photo:/tiles/quality/photo-v2/tileset.json&basemap=0&quality=ultra#a=off.mesh.delit.auto&b=off.mesh.photo.auto&t=2026-06-21T13:00&cam=13.39745,52.51993,155,39,-36)

In der Leiste oben A/B oder Taste V verwenden. Im Ebenen-Menü den Vergleich
„Gelände + Bäume ↔ echte Fassadenfotos“ wählen, um nur die Textur zu vergleichen.
Für den Texturvergleich Schatten abschalten; das Fotomesh zeigt sonst Eigenverschattung.

Die Prüfdateien liegen unter `data/quality/pilot/v2`. Die Fotoquellen, Autoren,
Lizenzen, Daten und Registrierungsfehler stehen in `photo-sources.json` neben
dem Foto-Tileset. Der sichtbare Viewer verlinkt diese Liste.
Die generierten Dateien sind nicht Teil des Git-Repositories.

```bash
BL_CHROME="/Applications/Google Chrome.app/Contents/MacOS/Google Chrome" \
BL_FLIGHT=1 node scripts/quality_check.mjs
```

Siehe [Messprotokoll](../benchmarks/quality-pilot-museumsinsel.json).
