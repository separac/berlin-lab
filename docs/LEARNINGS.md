# Learnings aus den Versuchen (Stand 2026-12-08)

Diese Datei fasst zusammen, was die Versuche von Dezember 2026 gezeigt haben, und hält fest, was wir daraus mitnehmen. Sie ist die Wissensbasis für spätere Entscheidungen. Details stehen in den verlinkten Entscheidungen, Experimenten und Benchmarks. Alle Versuche liefen auf demselben Ort, der TUM-Kachel 3912_58200 (Museumsinsel), meist auf dem Block um die Alte Nationalgalerie, damit die Ergebnisse vergleichbar sind.

## Kurzfassung

1. **Für Sonne und Schatten trägt die einfache Kombination.** Das Fotomesh mit geometrischem Delighting als Bild, LoD2 und Bäume als unsichtbare Schattenwerfer und Sonnenzeiten aus derselben Geometrie liefern das Erlebnis. Alles läuft auf der CPU, ohne Handarbeit, und ist gebaut (D-026 bis D-031).
2. **KI-Detail auf der Mesh-Vorlage bringt keinen Sprung.** Sieben Wege, um Texturen und Geometrie per KI aufzuwerten, haben keinen tragfähigen Gewinn gebracht (B-055, B-057 bis B-063): Real-ESRGAN, SeedVR2, FLUX.2, Berlin-LoRA, Splats aus KI-Ansichten, eine KI-Ansicht je Fläche, TRELLIS.2 und schrittweises Texturieren. Die Bildmodelle übernehmen entweder die Fehler der Vorlage oder erfinden etwas Neues, das nicht auf die Flächen passt.
3. **Die Grenze ist die Vorlage, nicht das Modell.** Ohne Original-Luftbilder oder echte Straßenfotos in Menge fehlt die Information, die ein Modell treu verfeinern könnte. Bessere Ergebnisse brauchen bessere Eingangsdaten (Mesh 2025 aus dem Portal, Straßenpanoramen) oder eine Miet-GPU für Video-Modelle mit Geometriesteuerung.
4. **Gemessene Daten schlagen generierte.** LoD2 (9 cm Versatz), Baumkataster und Laserscan 2025 verbessern Schatten, Bäume und Dächer verlässlich. Generiertes (Äste, Blätter, Detailtextur) bleibt Beiwerk und muss gekennzeichnet sein.
5. **Empfehlung für ganz Berlin** (Claude Doc „Berlin Lab: Empfehlung für ganz Berlin“, 2026-12-08): Fotomesh 2025, Delighting, LoD2 mit Dachaufbauten aus dem Laserscan, Bäume in zwei Stufen, Texturstufen und eine offline gerechnete Sonnenstundenkarte. Geschätzt sind das rund 6.000 Kacheln, etwa 300 GB, 7 bis 10 Tage auf dem Mac oder 15 bis 40 € Cloud-CPU. Ein Stapellauf über 10 Kacheln prüft die Hochrechnung.

## Zeitleiste der Versuche

| Datum | Versuch | Ergebnis | Urteil |
| --- | --- | --- | --- |
| 12-03 | B-050 TUM-Kachel als Fotomesh (D-025) | Kachel lädt, 246k Dreiecke, 8192er-Atlas, Meshopt 29 → 17 MB | Grundlage |
| 12-03 | B-051 Live-Schatten auf dem Fotomesh (D-026) | Läuft, aber doppelte Schatten durch eingebrannte Schatten | Zwischenstufe |
| 12-04 | B-029 KI-Delighting mit Intrinsic | Schatten nur 45 % heller, Dächer waschen aus | verworfen |
| 12-04 | B-052 Delighting per Geometrie (D-027) | Sonne zur Flugzeit geschätzt (239°/49°), Schlagschatten weg, 196 s je Kachel | **behalten** |
| 12-04 | B-018 LoD2 als Schattenwerfer (D-028) | 9 cm Versatz, scharfe Schatten, Schattendurchgang 30k statt 246k Dreiecke | **behalten**, Caspar klar lieber als Fotomesh |
| 12-04 | B-053 Splats aus dem Mesh (D-029) | Technik geht (SPZ, Schatten per Höhenkarte), kein Detailgewinn, etwa 5× teurer | verworfen als Bildquelle |
| 12-04 | B-034/B-026 Bäume und Sonnenzeiten pro Ort (D-031) | Kataster plus Mesh-Kronen werfen Schatten, Tipp liefert Sonnenstunden in rund 60 ms | **behalten** |
| 12-04 | B-054 Texturstufen (D-030) | 10 cm nah statt 40 cm, 45 MB je Kachel, lädt nur Sichtbares | **behalten** |
| 12-04 | B-055 Real-ESRGAN auf Atlanten | Kanten etwas knackiger, doppelter Speicher | verworfen |
| 12-04 | B-056 Viewer mit Achsen und A/B (D-032) | Vergleich in zwei Klicks, Zustand im Link | **behalten** |
| 12-05 | B-057 KI-Detail im Bildraum (D-033) | SeedVR2 ohne Wirkung, FLUX.2 viel Detail, erfindet aber (Herbstlaub, Kupfer wird Glas) | Lehre: Geometrie ist der Engpass |
| 12-05 | B-058 Hybrid LoD2 plus Fotomesh, Baummodelle (D-034) | Kanten scharf, Bäume klar besser, Kolonnade verschmiert | Bäume behalten, Hülle „nicht gut genug“ |
| 12-06 | B-059 A Laserscan 2025 als Messschicht (D-035) | Gelände, Astgerüste, Dachaufbauten gemessen, drei Blöcke mit gleichen Parametern | Bäume und Dächer **behalten** |
| 12-06 | B-060 Berlin-Restorer-LoRA (D-036) | LPIPS 0,465 statt 0,586 (FLUX.2) und 0,620 (Render) | Bilder „erstaunlich“, gebacken „wie vorher“ |
| 12-07 | B-061 Splats aus KI-Ansichten, zwei Runden | Lage stimmt, Bäume gut, Fassaden krisselig und schlierig | verworfen |
| 12-07 | B-062 KI-Bild je Fläche, TRELLIS.2 | Schärfer, aber Flickenteppich; TRELLIS weich und zu kurz | verworfen |
| 12-08 | B-063 Flussausrichtung und schrittweises Texturieren | Versatz nur 2 bis 5 px; etwas einheitlicher, kein Sprung | verworfen |
| 12-08 | Empfehlung ganz Berlin | Mesh 2025 + Delighting + LoD2 + Bäume + Sonnenstundenkarte | **aktueller Plan** |

## Was trägt und warum

### LoD2 als unsichtbarer Schattenwerfer

- Amtliche LoD2-Gebäude liegen nur 9 cm neben dem Mesh. Als `CAST_ONLY`-Tileset, das im Farbdurchgang alles verwirft, wirft es scharfe, geprüfte Schatten, auch von Nachbarn außerhalb der Mesh-Kachel.
- Ein Versatz des Werfers von der Sonne weg (`casterBias`) verhindert, dass sich das Mesh dort selbst verschattet, wo es innerhalb der generalisierten LoD2-Körper liegt.
- Lehre: Sichtbare Geometrie und Analysegeometrie getrennt halten (D-006). Die Schatten sehen besser aus und sind zugleich die Zahlenbasis.

### Delighting über die Geometrie statt per Bildmodell

- Bildmodelle auf Texturatlanten scheitern grundsätzlich: Der Atlas besteht aus rund 8.200 Inseln ohne Bildzusammenhang.
- Die eigene Geometrie kennt die Schatten. Die Sonnenrichtung lässt sich aus der Textur schätzen, denn die Richtung, deren Raycast-Maske am besten mit dunklen Texeln korreliert, ist die Sonne zur Flugzeit. Aufgehellt wird pro Farbkanal.
- Grenzen: Dunkle Materialien werden mit aufgehellt (Verstärkung höchstens 4×), Baumschatten sind so ungenau wie die Mesh-Kronen. Der Schritt braucht 9,4 GB RAM.
- Die Kernlehre gilt allgemein: **KI nie auf Atlas-Inseln anwenden.** Entweder im gerenderten Bildraum arbeiten oder mit Geometrie rechnen.

### Bäume aus gemessenen Daten

- Baumkataster (Höhe, Krone, Art) per WFS, Lücken aus Mesh-Kronen, Laubbäume nach Laubzeit. Damit werfen auch Plätze und Parks Schatten.
- Der Laserscan 2025 ist unbelaubt und trifft deshalb die Äste. Astgerüste wachsen per Space Colonization zu den Echos, so ist die Astverteilung gemessen und nicht erfunden. 220 von 222 Kronen hatten Laserechos.
- Probleme: Laub wirkt etwas zu dunkel, dichte Straßen sind schwer (Karl-Marx-Allee rund 10 MB je Block). Daraus folgen Bäume in zwei Stufen: einfache Kronenkörper als Schattenwerfer für alle, Astgerüste nur als Nahstufe.

### Texturstufen statt KI-Schärfung

- Der Matsch beim Ranzoomen lag zum größten Teil bei uns: Das iPhone zeigte den 8192er-Atlas mit 2048 px, also 40 cm pro Texel. Vier Stufen mit eigenem Atlas pro Zelle bringen 10 cm in der Nähe, geladen wird nur, was sichtbar ist.
- Lehre: Erst prüfen, ob die vorhandene Auflösung ankommt, bevor KI dazukommt.

### Sonnenzeiten im Browser, Fläche offline

- Ein Tipp rechnet einige hundert Strahlen gegen LoD2-Höhen und Kronen-Ellipsoide, das dauert rund 60 ms. Bild und Zahl kommen aus derselben Geometrie, die Ursache des Schattens (Baum, Gebäude, kahle Äste) wird genannt.
- Für die Fläche (Sonnenstundenkarte) gilt Regel 2: offline in der Pipeline rechnen.

## Was nicht trägt und warum

### KI-Detail auf der Mesh-Vorlage (B-055, B-057 bis B-063)

| Weg | Was passiert ist | Ursache |
| --- | --- | --- |
| Real-ESRGAN auf Atlanten | Kanten etwas knackiger, Flächen glatter, Speicher doppelt | Superauflösung erfindet keine Struktur, Atlasinseln haben keinen Zusammenhang |
| SeedVR2 3B im Bildraum | Praktisch keine Änderung (150 s je Bild, 18 GB) | Treue Restaurierung findet nichts zu restaurieren |
| FLUX.2 Klein 4B im Bildraum | Viel Detail, erfindet aber Herbstlaub, Glas statt Kupfer, beliebigen Altbau | Das Modell kennt den Ort nicht |
| FLUX.2 plus Berlin-LoRA | Bilder treffen den Ort (LPIPS 0,465), gebacken aber wie vorher | Backen mittelt 105 sich widersprechende Ansichten auf matschiger Geometrie |
| Splats aus den KI-Ansichten (zwei Runden) | Lage und Bäume gut, Fassaden krisselig, etwa 28 % der Splats fast schwarz | Training mittelt die Widersprüche, Luftansichten liefern zu wenig Parallaxe |
| Eine KI-Ansicht je Fläche | Deutlich schärfer, aber Flickenteppich, gemalte Säulen auf flachen Wänden | Jede Ansicht erfindet anders, die Nähte bleiben sichtbar |
| TRELLIS.2 aus drei KI-Bildern | Gesamtform stimmt, ohne Treppe, weiche Säulen, 64 statt 76,5 m lang | Image-to-3D ist für Einzelobjekte gebaut, nicht für maßhaltige Gebäude |
| Optischer Fluss vor dem Backen | Versatz nur 2,5 bis 4,6 px, verschlechtert 2 von 3 Ansichten | Das Krumme steckt schon in der Fotomesh-Textur |
| Schrittweises Texturieren (Prinzip CityPaint) | Etwas einheitlicher, 89,5 % der Texel, kein Sprung | Bei Nahansichten verlässt FLUX den Bildausschnitt und erfindet eine neue Szene |

Die gemeinsame Lehre: **Bildraum-KI auf schlechter Vorlage stößt an eine harte Grenze.** Je treuer das Modell arbeitet, desto mehr Fehler übernimmt es; je freier es arbeitet, desto weniger passt das Ergebnis auf die Flächen. Mehrere Ansichten zu mischen ergibt Matsch, eine Ansicht pro Fläche ergibt Nähte. Diesen Widerspruch löst erst eine bessere Vorlage oder ein Modell, das über viele Ansichten konsistent arbeitet (Video-Diffusion mit Geometriesteuerung, braucht eine H100-Klasse-GPU).

### Splats

- Ohne Original-Luftbilder bringen Splats keinen Detailgewinn: Aus dem Mesh erzeugt, tragen sie dieselbe Textur und wirken weicher. Splataverse Berlin ist ebenfalls aus dem TUM-Mesh abgeleitet.
- Aus KI-Ansichten trainiert, mitteln sie Widersprüche. Stark ausgedünnt (335k statt 3,7 Mio.) sehen sie deutlich schlechter aus.
- Was bleibt: Die Technik (SPZ-Schreiber, `KHR_gaussian_splatting`, Schatten per LoD2-Höhenkarte) ist gelöst und taugt für spätere eigene Aufnahmen (B-023).

### Hybrid-Hülle aus LoD2 und Fotomesh

- Ebene Wände und scharfe Kanten sind ein Gewinn. Säulenfassaden und Kolonnaden verlieren aber, und die Textur muss neu gebacken werden, was der Engpass ist (4 bis 7 min je Block).
- Ohne Fenster als Geometrie wirken flache LoD2-Wände wie bemalte Pappe. Caspar fand den Hybrid besser, aber nicht gut genug für den Aufwand.

## Methodische Lehren

- **Ein fester Testort** (Museumsinsel, Block Alte Nationalgalerie, 105 feste Ansichten) macht Varianten vergleichbar. Feste Kameras und A/B im Viewer (Taste V) haben jedes Urteil schnell gemacht.
- **Eine Referenz ohne KI** durch dieselbe Pipeline schicken, damit nicht die Auflösung den Unterschied macht (B-057).
- **Messen statt Augenmaß, wo es geht:** LPIPS gegen zurückgehaltene Fotos (B-060), Kantenversatz (B-063), Versatz LoD2 gegen Mesh (B-028). Das Urteil über die Optik bleibt trotzdem Caspars Blick im Viewer.
- **Schöne KI-Bilder sind kein Beweis.** Die LoRA-Bilder waren „erstaunlich“, angekommen ist davon in 3D wenig. Prüfen, was nach dem Backen oder Training im Viewer übrig bleibt.
- **Nach drei Varianten ohne Sprung die Vorlage hinterfragen,** nicht das nächste Modell probieren. Hier kam die Einsicht erst nach sieben Varianten.
- **Abbruchkriterien vorab festlegen** (D-019, D-021). Die KI-Detail-Versuche hatten kein Gate und liefen deshalb länger als nötig.

## Praktische Lehren zu Werkzeugen und Infrastruktur

### Mac mini M4 (16 GB)

- FLUX.2 Klein 4B per mflux läuft mit rund 13 bis 14 GB und 127 bis 140 s je Bild. Der Speicher reicht knapp, macOS lagert bis 14 GB in Swap aus.
- 105 Ansichten mit FLUX dauern rund 4 h, Brush mit 30.000 Schritten und 5 Mio. Splats rund 3 h, das LoRA-Training mit 200 Schritten rund 4 h.
- Die KI-Versuche belegten zusammen über 60 GB (Modelle, Umgebungen, Zwischenstände). Zwischenstände und Modelle sofort nach einem verworfenen Versuch löschen.
- `device_bash` ist eine Linux-VM ohne Metal. MLX-Läufe gehen nur über eine Remote-Control-Session. Eine RC-Session vor den Gerätewerkzeugen beenden, sonst sind die Ordner gesperrt. Nach langen Hintergrundläufen meldet sich die RC-Session oft nicht von selbst.

### Cloud-Container

- Keine GPU, 15 GB RAM. Schwere CPU-Schritte (Delighting, LoD2-Ausrichtung) nacheinander laufen lassen, parallel gibt es OOM.
- huggingface.co und cdn.proj.org sind gesperrt, das Geoid kommt über raw.githubusercontent.com (PROJ-data). gdi.berlin.de und die TUM-Server sind freigegeben.
- Hintergrundprozesse sterben am Ende eines Turns. Lange Läufe in Vordergrund-Blöcken unter 10 min, fertige Teile überspringen.
- Headless-Rendern mit Cesium in SwiftShader geht (rund 1 min je Ansicht mit 4 Browsern). Die Skybox ausschalten, sonst klappt Alpha nicht.

### Daten

- Laserscan 2025: ganze Stadt unbelaubt, LAS 1.4, dl-de/zero, nur neun Regionsarchive mit je etwa 60 GB. Einzelne 1-km-Kacheln lassen sich per HTTP-Range herausziehen (`bl-als fetch`, 5 bis 8 min). Klasse 5 trennt Gebäude und Bäume nicht.
- TrueDOP 2025 mit Infrarotkanal (20 cm) liefert Kronenumrisse per NDVI.
- Schrägluftbilder des Bildflugs sind nicht offen. Damit fallen Splat- und MVS-Neurekonstruktion weg.
- Wikimedia Commons sperrt Massendownloads ohne Kontakt im User-Agent. Von 152 Fotos ließen sich 58 ausrichten.
- Ein `NpzFile` entpackt bei jedem Zugriff neu, darum `dict(np.load(...))` (machte die Hülle von 21 min auf 30 s schneller).

### Viewer-Artefakt

- Das Limit ist 256 MiB je Version. Die Artefakt-Hosts liefern kein `.glb` aus, deshalb gehen Kacheln als glTF-JSON mit eingebettetem Puffer raus.
- Varianten für Blöcke als Aufsatz mit `extras.clipPolygon` liefern statt als ganze Kachelkopie. `bl-convert --meshopt` verkleinert stark (TRELLIS-Kachel von 15 auf 5,9 MB).
- Das JS-Bundle nur aus dem gemergten main bauen, wenn mehrere Threads am selben Artefakt arbeiten.

### Nacht vom 23. auf den 24. Dezember 2026

- **Der Median einer Fensterreihe ist schärfer als jedes einzelne Fenster.** Ein Fenster ist im Fotomesh nur rund zehn unscharfe Pixel breit. Legt man alle Fenster eines Geschosses übereinander, treten die Kanten klar hervor. Damit stimmen Lage und Größe auch bei Fenstern über 1,8 m Breite, und eine um 0,8 m falsch gemessene Reihe rückte von selbst an ihren Platz (`refine()` in `facades.py`).
- **Rundbögen lassen sich so nicht erkennen.** Zwei Regeln auf demselben Medianbild fanden in drei Kacheln 29 „Bögen“, davon war einer echt. Die Unschärfe rundet alle Ecken. Verworfen; Bogenfenster werden eckig oder die Wand bleibt Fotomesh.
- **Monumente brauchen eine Ablehnungsregel, keine bessere Erkennung.** Säulenhallen wurden zu glatten Wänden. Wie weit das Fotomesh von „glatte Wand mit diesen Fenstern“ abweicht, trennt sie gut von Wohnhäusern (`flatness()`).
- **Cesium zeichnet bei Speichermangel irgendwann nichts mehr**, weil es den erlaubten Bildfehler ohne Obergrenze erhöht (B-082). Eigene Grenze setzen.
- **`czm_view` gehört im Schattendurchgang der Lichtkamera.** Alles, was dort mit der Sonnenrichtung rechnet, muss im Weltraum rechnen (B-080).
- **Ecken teilen spart 44 % je Kachel ohne einen geänderten Pixel** (B-083). Vor jeder neuen Kompression nachsehen, ob die Geometrie überhaupt indiziert ist.
- **Cesiums Kommentarfilter stürzt bei einzeiligen `/** */`-Kommentaren in GLSL ab.** Betroffene Kacheln verschwinden ohne klare Meldung.
- **Auf Wasser findet die Photogrammetrie nichts.** Das Fotomesh spannt dort eine Fläche von Ufer zu Ufer, in Mitte bis zu 4 m über der Spree. Der Laserscan kennt den Wasserstand auf wenige Zentimeter, die Gewässerkarte den Umriss; beides zusammen reicht ohne KI (B-085).
- **Verstärkung nie je Farbkanal begrenzen.** Der violette Stich im entschatteten Fotomesh, den wir für Restlicht hielten, war eine Kappung bei 4,0: Rot und Grün stießen an, Blau nicht (B-087).
- **Cesiums Schattendurchgang führt den Fragmentcode undurchsichtiger Modelle nicht aus**, außer sie werden beschnitten. Über diesen Haken bekommen Baumkronen Lücken im Schatten; die Lücken müssen der Sonnenrichtung folgen, sonst schließt die Rückseite der Krone sie wieder (B-086).
- **Hohe Fenster antworten dem Detektor zweimal.** Seine Kästen reichen bis 2,8 m; die hohen Fenster der Beletage (Unter den Linden) wurden so zu zwei Geschossen, aus Rundbogenfenstern wurden kleine Quadrate. Berühren sich zwei Reihen auf denselben Achsen und läuft der Kontrast über die Naht durch, ist es eine Reihe (`join_tall`). Ohne die Prüfung der Naht verschmolzen am Prenzlauer Berg echte Geschosse. Aufgefallen ist es erst im Vorher-nachher-Bild: Die Prüffassaden stammen alle aus einem Wohnviertel und kennen solche Fenster nicht.
- **Den Horizont nicht an den Himmel anpassen, sondern überdecken.** Cesiums Himmel wird bei tiefer Sonne auf der Gegenseite am Horizont fast schwarz. Den Boden auf diese Farbe zu rechnen, ließ eine Linie stehen. Ein durchscheinendes Dunstband in der Farbe des Bodendunstes, das vor dem Horizont steht, schließt die Naht zu jeder Stunde und kommt ohne Atmosphärenrechnung je Bodenpixel aus. Steht es genau auf Horizontentfernung, blitzen Striche durch.
- **Neue Darstellung immer gegen das Speicherbudget messen.** Die gemessenen Fassaden sahen gut aus, lagen aber mit 817 MB über dem Budget; Cesium hätte die Stadt dann vergröbert. Volle Texturauflösung war der Grund und nicht zu sehen (B-088).
- Im Cloud-Container brauchen Delighting (bis 8,5 GB, seit B-087 weniger) und mehrere Browser zusammen zu viel Speicher. Neben einem Stapellauf nur einen Browser starten.

## Offene Fragen und mögliche spätere Wege

- **Mesh 2025 aus dem Downloadportal:** Ist es schärfer als der TUM-Spiegel? Das ist die wichtigste offene Datenfrage (R-007).
- **Berliner Straßenpanoramen** (Mobile Mapping) sind als Open Data angekündigt, Stand Dezember 2026 aber nicht veröffentlicht. Mit ihnen könnte die LoRA oder eine Fassadenprojektion wieder interessant werden.
- **Fassaden als Geometrie** geht ohne KI-Modell: Fenster lassen sich aus dem entzerrten Fotomesh messen (B-079, D-046). Offen sind Bildrate und andere Stadtteile.
- **Video-Diffusion mit Geometriesteuerung** (z. B. Wan VACE) nur mit Miet-GPU und Kostendeckel (D-018).
- **Messung auf echten Geräten** fehlt weiterhin für fast alle Varianten (Gate M1).

## Wo Ergebnisse liegen

- Entscheidungen: D-025 bis D-036 in [DECISIONS.md](DECISIONS.md)
- Versuchsdesigns: E-AI-1 und E-AI-6 bis E-AI-12 in [EXPERIMENTS.md](EXPERIMENTS.md)
- Zahlen: `benchmarks/*-tum-3912_58200.json`, `benchmarks/als-phase-a.json`
- Aufgaben und Stand: B-029 und B-050 bis B-063 in [BACKLOG.md](BACKLOG.md)
- Vergleichsbilder: Projektdateien des Claude-Projekts (Ordner nach Versuch, z. B. `restorer/`, `hybrid/`, `als-phase-a/`)
- Pipeline-Code der verworfenen Versuche bleibt im Repo (`bl-detail`, `bl-restorer`, `bl-splat-views`, `bl-hybrid`, `scripts/*_mlx.py`, `scripts/i23d_fit.py`), damit sie nachvollziehbar und wiederholbar bleiben.
