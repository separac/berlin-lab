# Roadmap

**Stand:** 2026-12-02 · **Status:** Reihenfolge festgelegt, Termine bewusst offen

## Warum keine festen Daten?

Es ist ein Hobbyprojekt. Wir planen in **nachprüfbaren Meilensteinen**, nicht mit künstlichen Lieferterminen. Jede Phase endet mit einer sichtbaren, messbaren Funktion oder einer belastbaren technischen Entscheidung.

## M0 — Projektwissen und Rechte

**Ziel:** Repo als Single Source of Truth; rechtlich sichere Testdatenbasis.

- [x] Projektdokumentation im Repository beginnen.
- [ ] Nutzungsrechte zum Berliner Mesh 2025 prüfen.
- [ ] Eine kleine Testkachel beschaffen oder zulässiges Ersatzmaterial finden.
- [ ] Quellenmanifest, Raumbezug, Datenstand und Rohdatenqualität erfassen.

**Abnahme:** Quelle, Lizenzstatus, Grenzen und Beispielgebiet schriftlich festgehalten.

## M1 — Funktionsfähiger Viewer

**Ziel:** Berlin Lab läuft im Browser und bietet einen brauchbaren Rundflug.

- [ ] React + TypeScript + Vite + CesiumJS aufsetzen.
- [ ] Ein Testmodell georeferenziert darstellen.
- [ ] Maus-, Tastatur- und Touch-Steuerung definieren.
- [ ] Frei fliegen, drehen, zoomen, Ort/Kameraposition wählen.
- [ ] Responsive Oberfläche und erste definierte Kamerafahrt.
- [ ] Lokale Entwicklung, CI und Test-Deployment einrichten.

**Abnahme:** Ein neuer Besucher kann mit Desktop und Tablet/Smartphone das Gebiet erkunden.

## M2 — City Pipeline und Performance-Baseline

**Ziel:** Echte Daten effizient streamen, Qualität und Leistung nachweisen.

- [ ] Messwerte der Originalkachel erheben.
- [ ] OBJ → glTF → 3D Tiles mit echtem LOD testen.
- [ ] Meshopt vs. Draco sowie KTX2 ETC1S vs. UASTC vergleichen.
- [ ] A/B/C/D-Vergleich inklusive selektivem KI-Upscaling.
- [ ] R2/CDN-Auslieferung nur mit erlaubten Daten.
- [ ] Leistungsbudget für Desktop und mobile Geräte festlegen.
- [ ] Frame-Zeiten, Nachladen, Speicher, sichtbares Popping messen.

**Abnahme:** Reproduzierbarer Benchmark; nachvollziehbare Pipeline und mindestens ein flüssiger Referenzflug.

## M3 — Sun & Shadow Explorer

**Ziel:** Erster technisch eigenständiger, erklärbarer Analysefall.

- [ ] Sonnenstand nach Datum, Uhrzeit und Standort berechnen.
- [ ] Zeitregler und Tagesverlauf animieren.
- [ ] LoD2-Geometrie georeferenziert integrieren.
- [ ] Explore- und Analyseansicht klar unterscheiden.
- [ ] Schatten an Testgeometrien plausibilisieren.
- [ ] Darstellungs- und Genauigkeitsgrenzen erläutern.

**Abnahme:** Zeitänderung zeigt eine reproduzierbare und geprüfte Schattenentwicklung.

## M4 — Berlin Layers und Nutzwert

**Ziel:** Stadtinformationen über das 3D-Modell legen.

- [ ] Adress- und Ortssuche.
- [ ] Erster thematischer Layer: Solar oder Baumbestand.
- [ ] Zweiter Layer: Lärm oder Klima.
- [ ] Metadaten: Stand, Einheit, Quelle, räumliche Genauigkeit.
- [ ] Optional gespeicherter Standort und Zeitvergleiche.

**Abnahme:** Eine konkrete Ortsfrage lässt sich mit sichtbaren, korrekt gekennzeichneten Daten besser beantworten.

## M5 — Showcase und Veröffentlichung

**Ziel:** Öffentliche Demo und klar erklärbare Fallstudie.

- [ ] Domain und Hosting festlegen.
- [ ] Lizenzrechte und Attribution final prüfen.
- [ ] Browser- und Mobiltests.
- [ ] Dokumentation von Qualität, Kosten, Grenzen und technischen Entscheidungen.
- [ ] Kurzes Demo-Video, Screenshots und Projektbeschreibung.
- [ ] Öffentliche Repository-Sichtbarkeit separat entscheiden.

**Abnahme:** Ein externer Besucher kann den Showcase ohne persönliche Erklärung nutzen.

## Spätere Experimente (bewusst außerhalb MVP)

- [ ] Gaussian-Splat-Rendering oder hybride Mesh/Splat-Darstellung.
- [ ] KI-basiertes Entfernen eingebrannter Schatten (Delighting).
- [ ] Historische Bilder und Zeitleisten.
- [ ] Direktsonnenstunden für gewählte Punkte.
- [ ] Baumkronenmodellierung, Wärme, Lärm und weitere Open-Data-Layer.
- [ ] Weitere Geräteprofile, Bildverbesserung und neue Kompressionsverfahren.

## Reihenfolgeregel

**Kein großer Feature-Ausbau vor einer funktionierenden, gemessenen Streamingbasis.** Bei 3D-Daten hat ein flüssiger kleiner Test mehr Aussagekraft als eine langsame Demo von ganz Berlin.
