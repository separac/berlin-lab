# Vision, Nutzen und Projektrahmen

**Stand:** 2026-12-02 (überarbeitet) · **Status:** Planungsgrundlage

## Kernidee

**Berlin Lab macht Berlin im Browser als interaktiven dreidimensionalen Datenraum erlebbar.** Der Einstieg soll sich wie ein Rundflug anfühlen: flüssig, visuell überzeugend und mit vollständiger Kamerafreiheit. Zusätzliche Datenebenen machen aus der Stadtansicht ein Werkzeug zum Erkunden, Vergleichen und Verstehen.

Der Name ist absichtlich offen. Sonnenstand ist der erste ernsthafte Analysefall, nicht die endgültige Produktgrenze.

## Warum bauen wir das?

- **Lernprojekt:** Moderne Entwicklung mit KI-Unterstützung, 3D-Geodaten, Rendering, Datenpipelines und Web-Performance praktisch üben.
- **Technischer Showcase:** Eine anspruchsvolle, gut dokumentierte Anwendung statt eines einfachen KI-Wrappers; als öffentlich vorführbare Arbeitsprobe für Produkt-, Strategie-, Innovations- und Technologierollen.
- **Produktfreude:** Nutzer sollen Berlin erkunden *wollen*, nicht nur Daten abrufen.
- **Späterer Nutzwert:** Potenzial in PropTech, Stadtplanung, Tourismus, Bildung, Fotografie und Klimathemen. Kein kurzfristiger Umsatzdruck.

Es ist ein **Hobby- und Portfolio-Projekt**. Wir optimieren deshalb zuerst auf Erkenntnis, Qualität, Vorführbarkeit und begrenzte laufende Kosten.

## Produktprinzipien

1. Desktop **und** Tablet **und** Smartphone sind echte Zielplattformen.
2. Die Oberfläche bleibt leicht; der Nutzer betrachtet primär die Stadt.
3. **60 FPS** sind das Entwicklungsziel auf definierten Zielgeräten, nicht ein leeres Versprechen für jede Hardware.
4. Schnelle erste Darstellung; Details werden stufenweise und möglichst ohne sichtbare Sprünge ergänzt.
5. Fantasievolle optische Aufwertung wird niemals als verlässliche Geoinformation ausgegeben.
6. Alle Analysen zeigen Datenstand, Annahmen und Unsicherheit.
7. Keine Abhängigkeit von einem einzigen proprietären Daten- oder KI-Anbieter.

## Leitfragen

Berlin Lab ist nützlich, wenn es konkrete Fragen schneller beantwortet als eine Karten-App. Die fünf Leitfragen stehen in der [AI-Strategie](AI_STRATEGY.md); der MVP konzentriert sich auf Sonne und Schatten (Leitfragen 1 und 2, D-017). Jedes Feature wird daran gemessen.

## Vorgesehene Nutzungsmodi

### 1. Explore (MVP)

- Freier Flug, Orbit, Drehen, Zoomen und Panoramasicht.
- Vordefinierte Ansichten; schön gestaltete Kamerafahrten.
- Zeit-/Lichtstimmung als visuelles Erlebnis; das Fotomesh wird per AI-Delighting neu beleuchtbar (D-013).
- Mindesthöhe der Kamera, weil Luftbild-Meshes in Bodennähe unscharf wirken; bodennahe Ansichten nur an Hero-Orten mit Splats.
- Browser-Link zu einer Kameraansicht oder einem Ort (später).
- Maus/Tastatursteuerung am Desktop; angepasste Touch-Gesten auf Mobilgeräten.

### 2. Sun & Shadow (erster Analysefall)

- Datum, Uhrzeit und Sonnenrichtung.
- Sonnenstand astronomisch berechnet, unabhängig von einem KI-Modell.
- Schatten und Besonnung aus vorberechneten Atlanten über LoD2 plus Baumkronen (D-014).
- Später Auswahl eines Punktes: geschätzte direkte Sonnenstunden im Tagesverlauf.
- Deutliche Kennzeichnung von Grenzen: Gebäudeaktualität, Baumdaten, Unsicherheit, keine Wettervorhersage.

### 3. Living Explorer (später)

- Orte und Grundstücksumgebung einschätzen.
- Ebenen für Solarpotenzial, Grün/Bäume, Lärm und Hitze.
- Vergleich von Adressen/Standorten; keine ungeprüften exakten Immobilienversprechen.

### Stadt-Agent (ab M3)

- Fragen in natürlicher Sprache, z. B. „Wo sitze ich Samstag um 17 Uhr in der Sonne am Wasser?“
- Der Agent steuert Kamera, Zeitregler und Layer und nennt die Datenquelle (D-015).

### 4. Berlin Time Machine (später)

- Historische Luftbilder über eine moderne Stadtansicht legen.
- Städtebauliche Veränderung entlang einer Zeitachse verstehen.
- Historische 3D-Geometrie wäre ein eigener Rekonstruktionsschritt.

### Weitere Ideen (nicht zugesagt)

Fotostandpunkte zur goldenen Stunde, Sehenswürdigkeiten, geführte Rundflüge, Rad- und Mobilitätsdaten, Dachflächen-Solar-Screening, Starkregengefahren, Stadtbegrünung, unterschiedliche Rendertechniken.

## Was Berlin Lab besonders machen könnte

**Arbeitshypothese:** eine *Perceptual City Pipeline*, die Fotogrammetrie so aufbereitet, dass die sichtbare Qualität bei knappem Download-, GPU- und Zeitbudget maximal bleibt.

Dafür kommen infrage:

- räumliche Kacheln und mehrere LOD-Stufen;
- priorisierter Kacheldownload und geringe sichtbare Pop-ins;
- Mesh- und Texturkompression;
- AI-Segmentierung, Delighting und perzeptuelle Byte-Verteilung, offline in der Pipeline;
- vorberechnete Besonnung statt teurer Live-Schatten;
- getrennte Explore- und Analyse-Geometrien;
- messbarer Qualitätsvergleich auf echten Geräten.

Dies ist noch **kein bewiesener technischer Vorsprung**, sondern ein bewusst gewähltes Experimentierfeld.

## Abgrenzung des ersten Meilensteins

**Enthalten (M0):** Ein kleines echtes Berliner Gebiet, Browser-Viewer, responsive Steuerung, Freiflug/Orbit, Sonnenzeitregler, erste Performance-Telemetrie und technische Dokumentation.

**Nicht enthalten:** Ganz Berlin in höchster Qualität, Nutzerkonten, Bezahlmodell, präzise Balkonsonnenstunden, vollständiges Wettermodell, Bau-/PV-Gutachten, historische 3D-Rekonstruktion, flächendeckende Gaussian Splats, native Apps.

## Persönliches MVP-Ziel

Der MVP klärt, ob sich mit modernen AI-Werkzeugen eine intelligente Kombination von Methoden zu einem echten Wow-Erlebnis für Sonne und Schatten in Berlin bauen lässt, als günstiges Experiment (unter 100 € bis Ende M3, D-018).

## Erfolgskriterien für den Showcase

Die messbaren Fassungen stehen als Gates in der [Roadmap](ROADMAP.md) (D-019):

- Funktioniert auf den Referenzgeräten aus O-004 (Gate M0, Punkt 3).
- Ein Besucher versteht die Idee ohne Einführung (Gate M3, Punkt 2: drei fremde Personen, je eine Leitfrage in unter 2 Minuten).
- Ein wiederholbarer Rundflug hält auf dem iPhone p95 ≤ 20 ms Frame-Zeit (Gate M1, Punkt 4).
- Für eine Testkachel sind Größe, Ladezeit, Bildqualität (FLIP) und Frame-Zeiten der Varianten in `benchmarks/` belegt (Gate M1, Punkt 3).
- Code, Datenherkunft, Entscheidungen und Grenzen stehen vollständig im Repository.
