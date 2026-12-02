# Berlin Lab

**An open playground for exploring Berlin through 3D, open data, AI and interactive simulations.**

> **Status:** Konzept und technische Planung · **Stand:** 2. Dezember 2026  
> **Source of truth:** Dieses GitHub-Repository. Frühere Chats dienen nur als Ausgangsmaterial; Entscheidungen und Fortschritt werden hier dokumentiert.

## Was ist Berlin Lab?

Berlin Lab ist ein privates Lern- und Showcase-Projekt mit dem Ziel, Berlin als interaktiven, leistungsfähigen **3D-Stadtraum im Browser** erlebbar zu machen. Nutzerinnen und Nutzer sollen Berlin frei erkunden, Kameraperspektiven wechseln, Datum und Uhrzeit einstellen sowie später Themen wie Sonnenlicht, Verschattung, Stadtklima und Geschichte als Datenebenen aufrufen können.

Das Projekt ist bewusst **breiter als ein Sonnenstand-Tool**. Es ist eine experimentelle Plattform für 3D, Geodaten, KI-gestützte Datenverarbeitung und gutes Web-Produktdesign. **Sofortige Monetarisierung ist kein Ziel.** Im Vordergrund stehen Lernen mit aktuellen Werkzeugen, technische Qualität, Freude an der Entwicklung und ein vorzeigbares Portfolio-Projekt.

## Leitprinzipien

1. **Performance zuerst:** 60 FPS auf definierten Zielgeräten als harte Entwicklungsanforderung, mit messbaren Budgets, adaptiver Qualität und transparenten Grenzen.
2. **Schön und überprüfbar:** Fotorealistisches Erkunden und analytisch korrekte Schattenberechnung sind getrennte Aufgaben.
3. **Nur benötigte Daten laden:** räumliches Streaming, mehrere Detailstufen, komprimierte Texturen und sorgfältige Speicherbudgets.
4. **Offen für neue Technologien:** KI-Upscaling, Gaussian Splatting und andere Darstellungen lassen sich experimentell ergänzen, ohne den Kern zu ersetzen.
5. **Klein anfangen:** erst eine reale Berliner Testkachel vermessen, dann eine reproduzierbare Pipeline und einen Browser-Viewer bauen.
6. **Datenherkunft respektieren:** Nutzungsbedingungen, Quellennachweise, Messgenauigkeit und mögliche KI-Halluzinationen offen dokumentieren.

## Geplanter erster nutzbarer Prototyp

- Desktop-, Tablet- und Smartphone-Browser.
- Virtueller Rundflug über ein kleines Berliner Testgebiet, voraussichtlich Museumsinsel / Mitte.
- Freie Kamera, 360°-Ansicht und wenige attraktive Kamerapositionen.
- Datum- und Uhrzeitregler; berechneter Sonnenstand.
- Zwei Darstellungszwecke: **Explore** (schönes Fotomesh) und **Analyse** (geeignete Geometrie für Schatten).
- Performance-Messung mit echten Geräten und ein Vergleich der Datenoptimierung.

Keine Zusage, dass das amtliche 2025er Fotomesh bereits bezogen, lizenziert oder umgewandelt wurde. **Das sind noch offene Schritte.**

## Dokumentation

| Datei | Inhalt |
| --- | --- |
| [Vision und Scope](docs/VISION_AND_SCOPE.md) | Ziele, Nutzer, Modi, Nicht-Ziele |
| [Technische Architektur](docs/ARCHITECTURE.md) | Komponenten, Datenfluss, Hosting und Schnittstellen |
| [Datenquellen & Lizenzen](docs/DATA_SOURCES_AND_LICENSING.md) | Berliner Daten, Rechte, Genauigkeit, Herkunft |
| [City Pipeline](docs/CITY_PIPELINE.md) | Vom OBJ-Mesh zu komprimierten 3D Tiles; KI-Experimente |
| [Performance](docs/PERFORMANCE.md) | 60-FPS-Ziel, Geräte, Budgets, Messmethoden |
| [Experimente](docs/EXPERIMENTS.md) | Erste technische Nachweise und A/B/C/D-Vergleich |
| [Roadmap](docs/ROADMAP.md) | Phasen und Abnahmekriterien |
| [Backlog](docs/BACKLOG.md) | Konkrete nächste Aufgaben |
| [Entscheidungen](docs/DECISIONS.md) | Getroffene, vorläufige und offene Architekturentscheidungen |

## Vorgehen

**Aktueller Schritt:** Datenzugang und Lizenz zum Berliner Fotomesh prüfen. Danach eine Testkachel untersuchen und die Verarbeitung gegen eine unveränderte Referenz messen. Der Viewer folgt auf Basis dieser Ergebnisse.

**Nicht im Repo speichern:** amtliche Rohdaten, große Texturen oder generierte Kacheln, solange Rechte und Vertriebsbedingungen nicht geklärt sind. Geplant sind nur Quellcode, Konfiguration, Messwerte, Dokumentation und zulässige kleine Testassets.

Die Repo-Sichtbarkeit ist derzeit **private**. Eine spätere Veröffentlichung wird gesondert entschieden.
