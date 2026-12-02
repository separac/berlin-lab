# AI-Strategie

**Stand:** 2026-12-02 · **Status:** Entschiedene Stoßrichtung, Experimente ausstehend

## Kurzfassung

AI ist in Berlin Lab kein Zusatz für Texturen, sondern trägt drei Dinge: **Optik** (ein Fotomesh, das auf die eingestellte Uhrzeit reagiert), **Performance** (Bytes und Rechenzeit dorthin, wo sie sichtbar sind) und **Nutzwert** (Fragen in natürlicher Sprache, beantwortet mit berechneten Daten).

Grundregel: **Alles Teure offline rechnen, im Browser nur nachschlagen.** Neuronale Verfahren pro Frame auf dem Smartphone kosten fast immer mehr, als sie sparen.

Die technischen Angaben beruhen auf dem Wissensstand Mitte 2026 und werden im jeweiligen Experiment geprüft.

## Die fünf größten Hebel

1. **Delighting des Fotomesh** (E-AI-1): eingebrannte Schatten aus den Fototexturen entfernen. Erst dann passt das schöne Explore-Modell zum Sonnenregler.
2. **Semantische Segmentierung** (E-AI-2): jedes Dreieck bekommt eine Klasse (Dach, Fassade, Fenster, Baum, Straße, Wasser). Grundlage für Baumersatz, Materialien, Fenster-Besonnung, Kompression und Klick-Interaktion.
3. **Vorberechnete Besonnungsatlanten** (E-AI-4): Sonnen-Sichtbarkeit pro Fassaden- und Dachpunkt über das Jahr, offline berechnet, im Shader ausgewertet. Analyse-Qualität bei 60 FPS.
4. **Stadt-Agent** (E-AI-5): Claude mit Tool-Aufrufen übersetzt Fragen in Kameraflug, Zeitregler, Layer und Abfragen.
5. **Perzeptuelle Optimierung** (E-AI-3): Bildmetriken (FLIP, LPIPS) und Saliency entscheiden, wo Texturauflösung und Geometrie hingehen.

## Optik (Explore)

| Methode | Was es bringt | Konkreter Ansatz | Aufwand / Risiko |
| --- | --- | --- | --- |
| Delighting (intrinsische Zerlegung) | Fototexturen ohne Sonnenschatten; Mesh lässt sich neu beleuchten | Offline pro Kachel: Texturen in Albedo und Schattierung zerlegen mit Diffusions-Modellen für Intrinsic Images, gestützt durch bekannte Sonnenrichtung zum Flugzeitpunkt und LoD2-Schattenmasken | Hoch; Kernexperiment. Risiko: Farbverschiebung an Atlas-Nähten |
| Materialschätzung (PBR) | Glas glänzt, Wasser spiegelt, Dächer wirken matt | Normal- und Roughness-Karten aus den Fotos, gesteuert über Segmentierungsklassen | Mittel; nach Delighting |
| Semantische Segmentierung | Klasse pro Dreieck | Kachel aus vielen Blickwinkeln rendern, mit textgesteuertem Segmentierungsmodell (SAM-3-Klasse) labeln, per Mehrheitsentscheid aufs Mesh zurückprojizieren | Mittel |
| Bäume ersetzen | Echte Kronen statt Klumpen, korrekte Schatten | Baum-Dreiecke entfernen, durch instanzierte Modelle oder Splats ersetzen; Position und Höhe aus Baumkataster und Laserscan | Mittel |
| Gaussian Splats für Hero-Orte | Bodennahe Fotorealistik an 3 bis 5 Orten | Eigene Handy- oder Drohnenaufnahmen, Training mit gsplat oder Brush, SPZ-Kompression, Einbindung als 3D-Tiles-Inhalt | Mittel; punktuell |
| Echter Himmel | Atmosphäre und Wolken passend zu Uhrzeit und optional Wetter | Physikalisches Himmelsmodell, Wolkenbedeckung aus offenen DWD-Daten | Niedrig |
| Textur-Super-Resolution | Nur für Hero-Orte und nah betrachtete Fassaden | Selektiv, FLIP-Vergleich gegen Original, als „verbessert“ markiert | Niedrig |

## Performance

| Hebel | Wirkung | Konkreter Ansatz |
| --- | --- | --- |
| Besonnungsatlanten | Schatten und Sonnenstunden ohne Shadow Maps auf dem Gerät | Offline GPU-Raytracing über LoD2 plus Baumkronen; kompakte Kodierung (z. B. Horizontprofil pro Texel), Auswertung im Shader |
| Perzeptuelle Byte-Verteilung | Gleiche Optik mit weniger Daten (Höhe messen) | Saliency plus Segmentierung gewichten Texturauflösung und LOD pro Kachel |
| Automatische Qualitätsmessung | Jede Variante bekommt eine Zahl | Feste Kamerapositionen per Playwright, FLIP und LPIPS gegen Referenz, Ergebnis ins Benchmark-JSON |
| Segmentierungsbasierte Kompression | Passende Kompression pro Klasse | Klassen steuern KTX2-Profil (ETC1S/UASTC) und Vereinfachungsstärke |
| WebGPU | Compute für Culling, Splat-Sortierung, Atlas-Auswertung | Teil des Renderer-Vergleichs; WebGL2-Fallback |
| Dynamische Auflösung + temporales Upsampling | Stabile Frame-Zeit bei hohem Pixel-Ratio | Interne Auflösung nach Frame-Zeit regeln, TAA-Upsampling; neuronales Upscaling nur als späteres Desktop-Experiment |
| Vorhersagendes Prefetching | Weniger Pop-in | Bei Presets und Agent-Flügen ist die Route bekannt: Kacheln vorladen |

**Nicht verfolgt:** neuronale Texturkompression (braucht Tensor-Hardware, im Browser nicht verfügbar) und Echtzeit-Neural-Rendering auf Mobilgeräten.

## Nutzwert

### Leitfragen

Jedes Feature wird daran gemessen, ob es eine dieser Fragen besser beantwortet. Für den MVP werden zwei bis drei ausgewählt (O-008).

1. Wann hat dieser Balkon, dieses Fenster oder dieses Dach direkte Sonne, über den Tag und über das Jahr?
2. Wo finde ich jetzt oder zu einer gewählten Zeit einen sonnigen oder schattigen Platz draußen, etwa am Wasser oder im Park?
3. Wie heiß, laut und grün ist es rund um eine Adresse im Vergleich zu anderen Orten?
4. Was ist dieses Gebäude, wie alt ist es, und was stand hier 1928?
5. Wie viel Solarstrom könnte dieses Dach realistisch liefern?

### Bausteine

| Baustein | Leitfragen | Konkreter Ansatz |
| --- | --- | --- |
| Stadt-Agent | alle, vor allem 2 | Claude mit Tool-Aufrufen über einen Cloudflare Worker. Tools: Geocoding, Sonnenstand, Besonnungsabfrage, Layer-Filter, Kameraflug, Zeitregler. Antworten nennen die Datenquelle; der Agent steuert die Ansicht |
| Klick-Steckbrief | 4, 5 | Baujahr, Nutzung, Denkmalstatus, Besonnung, Solarpotenzial aus offenen Daten; Sprachmodell formuliert zwei Sätze, Rohdaten aufklappbar |
| Fenster- und Balkonerkennung | 1 | Segmentierung findet Fenster und Balkone; Besonnung direkt aus dem Atlas |
| Baumkronen aus Laserscan | 1, 2, 3 | Laserscan-Punktwolken Berlin (Jahrgang prüfen), Kronen per Punktwolken-Segmentierung, Abgleich mit Baumkataster |
| Geführte Erzähl-Flüge | 4 | Route aus Denkmal- und Wikipedia-Daten, Text oder Sprachausgabe |
| Zeitreise 1928 | 4 | Historische Luftbilder registrieren, Änderungserkennung gegen heutige Gebäude |

**Glaubwürdigkeit:** Der Agent rechnet nicht selbst. Er ruft Werkzeuge auf und zitiert deren Ergebnis. Die Trennung „berechnet“ gegen „erzählt“ aus D-006 bleibt erhalten.

## Infrastruktur für AI-Schritte

- Offline-Schritte in Python (PyTorch, Open3D, GDAL), reproduzierbar mit Modellversion und Parametern im Manifest.
- GPU: lokal, falls vorhanden, sonst Cloud-GPU nach Bedarf (offen, siehe O-009).
- Agent: Claude-API über einen Worker; API-Schlüssel nie im Client.
