# CLAUDE.md

Hinweise für AI-Assistenten, die in diesem Repository arbeiten.

## Projekt

Berlin Lab: Berlin als interaktive 3D-Stadt im Browser (Desktop, Tablet, Smartphone), mit Sonnenstand, Besonnung und weiteren Datenebenen. Persönliches Lern- und Portfolio-Projekt. Ausgangslage, Ziele und Entscheidungen stehen in `README.md` und `docs/`.

- Kommunikation und Dokumentation auf **Deutsch**; Code, Bezeichner und Commit-Präfixe auf Englisch.
- Das Repository ist die **Single Source of Truth** (D-011). Neue Entscheidungen kommen als Eintrag in `docs/DECISIONS.md`, Aufgaben in `docs/BACKLOG.md`.
- Vor größerer Arbeit `docs/ROADMAP.md`, `docs/BACKLOG.md`, `docs/RISKS.md` und `docs/AI_STRATEGY.md` lesen.
- Aufgaben stehen nur im Backlog (D-022). Nach Änderungen an `docs/` `python3 scripts/check_docs.py` ausführen.

## Architektur in Kürze

- Web-App: React, TypeScript, Vite; Renderer CesiumJS (Vergleich mit three.js/WebGPU in M1, D-005).
- Daten: statische 3D Tiles (glTF/GLB, Meshopt, KTX2) über CDN, kein Backend im MVP außer dem Stadt-Agenten als Cloudflare Worker.
- Pipeline und AI-Schritte: Python (D-016); Node nur für glTF Transform.
- Explore (Fotomesh) und Analyse (LoD2 plus Baumkronen) sind getrennte Geometrien, koordinatengenau ausgerichtet (D-006).

## Regeln

1. **Performance zuerst:** Keine neuen visuellen Features ohne Vergleich mit dem Referenzflug. Keine 3D-Geometrie im React-Renderzyklus. Keine Server-Berechnung pro Kamera-Frame.
2. **Offline statt live:** Teure Berechnungen (Besonnung, AI-Schritte) gehören in die Pipeline, nicht in den Browser.
3. **Keine Rohdaten im Git:** OBJ, ZIP, Texturen, Kacheln, Punktwolken und Modellgewichte bleiben außerhalb (siehe `.gitignore`). Kleine Testassets nur unter `tests/fixtures/`.
4. **Berechnet und erzählt trennen:** AI-veränderte Daten und Agent-Antworten werden gekennzeichnet; der Agent rechnet nicht selbst, er ruft Werkzeuge auf und nennt die Quelle.
5. **Messwerte festhalten:** Benchmarks als JSON/Markdown in `benchmarks/`, auch fehlgeschlagene Versuche. Jedes Experiment folgt dem Format in `docs/EXPERIMENTS.md`.
6. **Reproduzierbarkeit:** Jede erzeugte Variante hat ein Manifest mit Eingangsprüfsumme, Toolversionen, Modellversionen und Parametern.
7. **Geheimnisse:** API-Schlüssel (z. B. für die Claude-API) nur in Worker-Secrets oder `.env`, nie im Client oder im Git.
8. Kein neuer Plattformdienst ohne konkreten Bedarf.
9. **Kosten:** Zuerst lokal auf dem Mac mini M4 rechnen. Cloud-Ausgaben nur innerhalb der Deckel aus D-018 und immer in `benchmarks/costs.md` eintragen.
10. **MVP-Fokus:** Sonne und Schatten (D-017); keine weiteren Layer vor dem MVP.
11. **Gates und WIP:** Meilensteine schließen nur über die Zahlen ihres Gates (D-019); höchstens zwei Aufgaben gleichzeitig, Spike-Zeitrahmen sind hart (D-021).

## Befehle

- `npm test`, `npm run lint`, `npm run typecheck`, `npm run build`: Web-App und SolarCore.
- `pytest pipelines`, `ruff check pipelines`: Python-Pipeline (`pip install -e "pipelines[dev]"`).
- `npm run flight` in `apps/web`: Referenzflug per Playwright, Umgebungsvariablen im Spec-Kopf.
- `packages/solar-core/src/spaTables.ts` und die pvlib-Referenzdatei sind generiert (`python -m berlin_lab_pipeline.gen_spa_tables`, `bl-solar-reference`), nicht von Hand ändern.
- Ablauf mit echten Daten auf dem Mac mini: README, Abschnitt „Lokale Entwicklung“.

## Geplante Struktur

Siehe `docs/ARCHITECTURE.md`, Abschnitt „Repo-Zielstruktur“. Ordner werden erst angelegt, wenn sie Inhalt bekommen.
