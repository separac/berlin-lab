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
4. **AI als Kern, nicht als Zusatz:** Delighting, Segmentierung, vorberechnete Besonnung und ein Stadt-Agent tragen Optik, Performance und Nutzwert (siehe [AI-Strategie](docs/AI_STRATEGY.md)). Teures wird offline gerechnet, der Browser schlägt nur nach.
5. **Klein anfangen:** erst eine reale Berliner Testkachel vermessen, dann eine reproduzierbare Pipeline und einen Browser-Viewer bauen.
6. **Berechnet und erzählt trennen:** Datenquelle, Messgenauigkeit und AI-Eingriffe werden offen gekennzeichnet.

## Geplanter erster nutzbarer Prototyp

- Desktop-, Tablet- und Smartphone-Browser.
- Virtueller Rundflug über ein kleines Berliner Testgebiet, voraussichtlich Museumsinsel / Mitte.
- Freie Kamera, 360°-Ansicht und wenige attraktive Kamerapositionen.
- Datum- und Uhrzeitregler; berechneter Sonnenstand.
- Zwei Darstellungszwecke: **Explore** (schönes Fotomesh, per AI-Delighting neu beleuchtbar) und **Analyse** (LoD2 plus Baumkronen für Schatten und Besonnung).
- Performance-Messung mit echten Geräten und ein Vergleich der Datenoptimierung.
- Danach: Stadt-Agent, der Leitfragen wie „Wo sitze ich Samstag um 17 Uhr in der Sonne am Wasser?“ beantwortet.

Das 2025er Fotomesh ist noch nicht heruntergeladen oder umgewandelt.

## Dokumentation

| Datei | Inhalt |
| --- | --- |
| [Vision und Scope](docs/VISION_AND_SCOPE.md) | Ziele, Nutzer, Modi, Nicht-Ziele |
| [AI-Strategie](docs/AI_STRATEGY.md) | AI-Hebel für Optik, Performance und Nutzwert; Leitfragen |
| [Technische Architektur](docs/ARCHITECTURE.md) | Komponenten, Datenfluss, Hosting und Schnittstellen |
| [Datenquellen](docs/DATA_SOURCES_AND_LICENSING.md) | Berliner Daten, Genauigkeit, Herkunft |
| [City Pipeline](docs/CITY_PIPELINE.md) | Vom OBJ-Mesh zu komprimierten 3D Tiles; KI-Experimente |
| [Performance](docs/PERFORMANCE.md) | 60-FPS-Ziel, Geräte, Budgets, Messmethoden |
| [Experimente](docs/EXPERIMENTS.md) | Versuchsdesigns, Schwellen und Prüfwerkzeuge |
| [Roadmap](docs/ROADMAP.md) | Meilensteine, Gates mit Schwellen, kritischer Pfad |
| [Risiken](docs/RISKS.md) | Pre-Mortem und Risikoregister |
| [Backlog](docs/BACKLOG.md) | Einzige Aufgabenliste mit Abhängigkeiten und Zeitrahmen |
| [Entscheidungen](docs/DECISIONS.md) | Getroffene, vorläufige und offene Architekturentscheidungen |

## Vorgehen

**Aktueller Schritt:** M0, ein Durchstich in etwa 35 bis 45 Hobby-Stunden: Testkachel Museumsinsel plus LoD2 deckungsgleich im Viewer, geprüfter Sonnenstand und ein gemessener Referenzflug auf einem echten iPhone. Details in [Roadmap](docs/ROADMAP.md) und [Backlog](docs/BACKLOG.md).

**Nicht im Repo speichern:** Rohdaten, große Texturen oder generierte Kacheln (wegen der Größe, siehe `.gitignore`). Im Repo liegen Quellcode, Konfiguration, Messwerte, Dokumentation und kleine Testassets.

Berlin Lab ist ein persönliches Projekt; Lizenzen sind kein Gate (D-012). Die Repo-Sichtbarkeit ist **private**, eine spätere Veröffentlichung wird gesondert entschieden.
