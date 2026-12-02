# Performance-Strategie und Qualitätsbudgets

**Stand:** 2026-12-02 (überarbeitet) · **Status:** Ziele vor erster Messung

## Nordstern

**Berlin Lab soll sich jederzeit schnell und flüssig anfühlen.** 60 FPS sind ein bewusst anspruchsvolles Entwicklungsziel auf definierten Geräten. Dafür müssen wir nicht nur Dateien verkleinern, sondern auch Rendering, Speicher und Ladeverhalten optimieren.

60 FPS bedeuten **16,67 ms pro Bild**. Manche Aufgaben von CPU und GPU laufen parallel; ein einfaches additives Zeitbudget bildet reale Browser nicht vollständig ab.

## Zielwerte (vorläufig und messbar)

| Kennzahl | Ziel | Bemerkung |
| --- | --- | --- |
| Flüssiger Referenzflug Desktop | 60 FPS stabil | An festgelegter Hardware und Kamerafahrt prüfen |
| Flüssiger Referenzflug leistungsfähiges Tablet | 60 FPS | Reduzierte Qualitätsstufe erlaubt |
| Flüssiger Referenzflug aktuelles Smartphone | 60 FPS nach Möglichkeit | Adaptive interne Auflösung/LOD; ältere Geräte können unter Ziel liegen |
| Überlastungsstrategie | Automatische Qualitätsanpassung | Zuerst Bildauflösung/LOD/Schatten reduzieren |
| Erste nutzbare Desktop-Szene | ≤ 4 s | Nur vorläufiges Ziel bei definiertem Breitbandprofil |
| Erste nutzbare mobile Szene | ≤ 8 s | Nur vorläufiges Ziel bei definiertem Mobilnetzprofil |
| Keine langen Standbilder beim Kameraschwenk | Pflicht | Kacheln dürfen asynchron nachladen |
| Speicherverbrauch | Innerhalb stabiler Gerätebudgets | Erst nach Profiling absolute MB-Grenzen festlegen |
| JS-Bundle | Budget festlegen (B-031) | Renderer allein ist mehrere MB; ohne Budget sind die Ladeziele nicht haltbar |

**Gate-Werte (D-019):** Für den Referenzflug auf dem iPhone gelten ab Gate M1 Frame-Zeit p50 ≤ 16,7 ms, p95 ≤ 20 ms, kein Frame über 100 ms nach der ersten nutzbaren Szene und kein Tab-Absturz in 5 Läufen. Frame-Zeit-Perzentile sind aussagekräftiger als ein FPS-Mittelwert, weil einzelne Ruckler im Mittel verschwinden.

**Keine dieser Zahlen ist bisher gemessen.** 60 FPS lassen sich nicht für jede Hardware, Netzsituation und jede Kameraansicht garantieren. Ein erreichbares festes Testprofil ist ehrlicher als ein pauschales Produktversprechen.

## Was wir pro Testlauf messen

- FPS: Median, 1%-Low, zeitlicher Verlauf, auffällige Einbrüche.
- Frame-Zeiten: CPU und GPU, soweit Browser/Plattform Messungen erlauben.
- Zeit bis zur ersten sichtbaren und zur ersten nutzbaren Stadtszene.
- Übertragene Bytes insgesamt, pro 3D-Kachel und bis zur ersten nutzbaren Szene.
- Kachelzahl, LOD-Wechsel, Nachladeereignisse, Pop-in-Bewertung.
- Textur-/GPU-Speicher, soweit beobachtbar; Browserabstürze oder Reloads.
- Browser-/JS-Heap und Hauptthread-Blockaden.
- Bildqualität bei gleichen Kamera-, Licht- und Renderparametern.

**Wichtig:** Kleine ZIP-Dateien allein garantieren keine 60 FPS. Draw Calls, CPU-Decodierung, GPU-Speicher, Bildauflösung und Schattenkosten können entscheidender sein.

## Geplante Testgeräte

- Desktop-Browser: Chrome und Safari auf verfügbarer leistungsfähiger Hardware.
- Tablet: Safari auf einem aktuellen iPad; Browser-Besonderheiten prüfen.
- Smartphone: Safari auf einem aktuellen iPhone, später Android/Chrome als Gegenprobe.
- Gleiche Testkamera, gleiche Gebietsdaten und identische Licht-/Zeitlage.
- Netzwerkprofile: gutes Breitband, gedrosseltes Mobilnetz, wiederholter Abruf mit warmem Cache.
- Gerät, OS, Browser, Bildschirmauflösung und thermischen Zustand festhalten.

**Mobile Risiken:** Safari auf iOS beendet Tabs bei zu hohem Grafikspeicher; im Stromsparmodus sind dort nur 30 FPS möglich; 120-Hz-Displays verändern das Frame-Budget. Beides wird im Messprotokoll festgehalten.

**Referenzgeräte (D-024):**

| Klasse | Gerät | Hinweis |
| --- | --- | --- |
| Smartphone | iPhone 16 Pro, Safari | ProMotion bis 120 Hz; Gates gelten für 60 FPS, das Frame-Budget bleibt 16,7 ms |
| Tablet | iPad Air M3, Safari | 60-Hz-Display |
| Desktop | Mac mini M4, 16 GB, Safari und Chrome (vorläufig) | Monitorauflösung und Bildwiederholrate im Protokoll festhalten |

Das sind Mindestgeräte. Android/Chrome bleibt eine spätere Gegenprobe ohne Gate.

## Adaptive Qualität

| Parameter | Desktop | Tablet | Smartphone |
| --- | --- | --- | --- |
| LOD-Schärfe | Hoch | Mittel–hoch | Dynamisch |
| Renderauflösung | 1,0× | Bis 1,0× | Dynamisch, bei Bedarf reduziert |
| Texturen | Hoch, Budget beachten | Hoch/mittel | Mittel/kompakt |
| Schatten | Atlas plus optionale Live-Schatten | Atlas | Atlas (keine Live-Shadow-Maps) |
| Nachladen | Blickrichtung + Kamerabewegung | Gleiches Prinzip | Gleiches Prinzip, striktes Budget |

Die interne Auflösung wird dynamisch geregelt und mit temporalem Upsampling (TAA) ausgeglichen; neuronales Upscaling pro Frame ist auf Mobilgeräten nicht vorgesehen.

Die automatische Steuerung sollte auf **gemessene Frame-Zeiten** reagieren, nicht allein auf „Mobilgerät oder Desktop“. Auflösung und LOD sollen sich nicht sichtbar sekündlich aufschaukeln; wir brauchen Hysterese.

## Optimierungsreihenfolge

1. **Datenarchitektur:** Kachelhierarchie, LOD, passende Kachelgrößen.
2. **Asset-Größe:** Meshopt/Draco und KTX2/Texture-Atlas-Vergleich.
3. **GPU-Kosten:** Geometrie, Materialien, Draw Calls, Texturbudget.
4. **Rendering:** Sichtbarkeit, Schatten, interne Auflösung, Antialiasing.
5. **Nachladen:** Priorisierung, Vorladen, Caching, saubere Abbruchlogik.
6. **Interaktion:** geringe JS-Arbeit pro Frame und keine blockierenden React-Neurenderings.
7. **Offline-AI:** Besonnungsatlanten, perzeptuelle Byte-Verteilung und segmentierungsbasierte Kompression verlagern Arbeit aus dem Browser in die Pipeline (siehe [AI-Strategie](AI_STRATEGY.md)).

## Harte Entwicklungsregeln

- Keine neuen visuellen Features ohne Vergleich mit dem Referenzflug.
- Kein pauschales KI-Upscaling aller Texturen.
- Keine 3D-Geometrie im React-Renderzyklus verwalten.
- Keine Berechnung auf einem Server während jedes Kamera-Frames.
- Keine unveränderten großen Originaldateien ungeprüft an den Browser senden.
- Messwerte im Repository festhalten, einschließlich fehlgeschlagener Versuche.
- Performance-Regressionsschwellen nach erster Baseline festlegen.

## Messung und Werkzeuge

- Browser Performance Panel, GPU-/Rendering-Profiler (wo verfügbar); Safari Web Inspector über Kabel für iPhone und iPad.
- Spector.js für Draw Calls und Texturspeicher pro Frame.
- Playwright für feste Startzustände, Kamerasteuerung und Screenshots.
- Instrumentierung für Ladebeginn, erste Stadtszene und geladene Kachelbytes.
- Vergleich der Bilder bei identischer Kamera und Beleuchtung; automatisierte Bildmetriken (NVIDIA FLIP, LPIPS) **plus Sichtprüfung**.
- Optional browserübergreifende Performance-Tests in CI; Hardware-GPU-Messungen benötigen echte Geräte.

## Definition von „schnell“

Nicht nur ein Durchschnittswert. Berlin Lab ist erst dann schnell, wenn **Kamera und Regler sofort reagieren, die Stadt trotz Streaming vollständig wirkt und Detailwechsel nicht stören**.
