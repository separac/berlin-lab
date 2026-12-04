# Benchmarks

Messwerte und Berichte als JSON oder Markdown, auch von gescheiterten Versuchen (CLAUDE.md, Regel 5). Rohdaten und Kacheln liegen nie hier.

| Datei | Inhalt | Erzeugt von |
| --- | --- | --- |
| `baseline.json` | Inventar der Rohkacheln (E1) | `bl-inspect` (B-003) |
| `georef.json` | Versatz an Passpunkten (E-GEO) | `bl-georef passpoints` (B-043) |
| `flights/<gerät>-<datum>.json` | Referenzflug: Frame-Zeiten, Bytes, erste Szene (E5) | Playwright oder `?autorun=1` (B-004) |
| `baseline-tum-3912_58200.json` | Inventar der TUM-Kachel Museumsinsel (E1) | `bl-inspect` (B-050) |
| `convert-tum-3912_58200.json` | Konvertierte Varianten: Bytes, GPU-Texturspeicher, Werkzeuge | `bl-convert` (B-050) |
| `shadows-tum-3912_58200.json` | Kosten der Schlagschatten, Flug mit und ohne Schattenkarte (relativ, SwiftShader) | Referenzflug (B-051) |
| `delight-spike-tum-3912_58200.json` | KI-Delighting mit Intrinsic auf dem Mac mini: Laufzeit, Speicher, Schattenrest (E-AI-1) | B-029 |
| `delight-geo-tum-3912_58200.json` | Schatten des Bildflugs per Geometrie entfernt: Sonne zur Aufnahmezeit, Laufzeit, Speicher | `bl-delight-geo` (B-052) |
| `align-lod2-tum-3912_58200.json` | Deckungsgleichheit LoD2 und Fotomesh: Versatz von Dächern, Wänden, Boden (E-GEO) | `bl-align-lod2` (B-043) |
| `lod2-shadows-tum-3912_58200.json` | LoD2 als unsichtbarer Schattenwerfer: Umwandlung, Flug im Vergleich zum Mesh als Werfer | `bl-convert-lod2`, Referenzflug (B-018) |
| `splats-tum-3912_58200.json` | Splats aus dem entschatteten Mesh mit LoD2-Schatten: Größen, Höhenkarte, Bildzeiten Mesh gegen Splats (relativ) | `bl-mesh-to-splats`, `bl-lod2-heightmap` (B-053) |
| `trees-tum-3912_58200.json` | Bäume aus Kataster und Fotomesh als Schattenwerfer, Punktabfrage Sonnenzeiten: Größen, Laufzeiten, Flug mit und ohne Bäume (relativ) | `bl-trees`, Referenzflug (B-034, B-026) |
| `costs.md` | Cloud- und API-Ausgaben (D-018) | von Hand |

Format eines Flug-Ergebnisses: Schema `berlin-lab/flight@1`, siehe `apps/web/src/flight/runFlight.ts`.
