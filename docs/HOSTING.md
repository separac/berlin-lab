# Hosting: Viewer auf Cloudflare Pages, Kacheln in R2

**Stand:** 2026-12-11 · **Entscheidung:** D-040 · **Aufgabe:** B-010

## Warum

Das Claude-Artefakt fasst höchstens 256 MB, also etwa 15 Kacheln, und es darf keine Daten von anderen Servern laden. Für die Innenstadt (207 Kacheln, geschätzt 3 GB fertige Kacheln) braucht es eigenes Hosting. Viewer und Kacheln liegen deshalb unter **einer** Adresse:

    https://berlin-lab-6go.pages.dev/            Viewer (apps/web, Cloudflare Pages)
    https://berlin-lab-6go.pages.dev/tiles/...   Worker dist/_worker.js liest aus dem R2-Bucket berlin-lab-tiles

Der Name `berlin-lab.pages.dev` gehört einem fremden Projekt; Cloudflare hat unserem Projekt deshalb das Kürzel `-6go` angehängt. Jeder Branch bekommt eine eigene Vorschau-Adresse (`<branch>.berlin-lab-6go.pages.dev`).

So braucht es kein CORS, und ein einziger Zugangsschutz (Cloudflare Access) schützt Viewer und Kacheln zusammen. Die Kachelpfade im Viewer bleiben dieselben wie im Artefakt (`tiles/mitte/...`).

## Kosten

Freikontingent laut [R2-Preisliste](https://developers.cloudflare.com/r2/pricing/) (Stand Dezember 2026): 10 GB Speicher, 1 Mio. Schreib- und 10 Mio. Lesezugriffe im Monat, Datenabfluss kostenlos. Pages Functions: 100.000 Aufrufe am Tag kostenlos; ein Besuch lädt einige hundert Kacheldateien. Cloudflare Access ist bis 50 Personen kostenlos. Erwartet: 0 €. Jede Abweichung kommt in [costs.md](../benchmarks/costs.md).

## Einrichtung (einmalig, rund 20 Minuten, macht Caspar im Cloudflare-Dashboard)

1. **R2 aktivieren und Bucket anlegen:** Dashboard → R2 Object Storage → Create bucket, Name `berlin-lab-tiles`, Standort automatisch. Kein öffentlicher Zugang nötig.
2. **Abrechnungs-Benachrichtigung:** Billing → Notifications, Schwelle 1 € (B-042).
3. **Pages-Projekt aus GitHub:** Workers & Pages → Create → Pages → Connect to Git → `separac/berlin-lab`. Einstellungen: Projektname `berlin-lab`, Root directory `apps/web`, Build command `npm run build:pages`, Output `dist`. Die R2-Bindung `TILES` kommt aus `apps/web/wrangler.toml`; falls das Dashboard sie nicht übernimmt: Settings → Bindings → R2 bucket, Name `TILES`, Bucket `berlin-lab-tiles`.
4. **Zugangsschutz:** Zero Trust → Access → Applications → Self-hosted, Domain `berlin-lab-6go.pages.dev` (eingerichtet, Stand 2026-12-12), Regel „Emails“ mit den Adressen, die schauen dürfen. Anmeldung per Einmal-Code an die Mail.
5. **Upload-Schlüssel für den Mac:** R2 → Manage API tokens → Create token, Rechte „Object Read & Write“, nur Bucket `berlin-lab-tiles`. Auf dem Mac `brew install rclone`, dann `rclone config`: neuer Remote `r2`, Typ `s3`, Provider `Cloudflare`, Access Key und Secret aus dem Token, Endpoint `https://<Account-ID>.r2.cloudflarestorage.com`. Den Schlüssel gibst du nur dort ein, nie im Chat oder im Repo (Regel 7).

## Kacheln hochladen

    scripts/r2_upload.sh ~/berlin-lab-data/tiles/mitte mitte
    scripts/r2_upload.sh ~/berlin-lab-data/tiles/mitte-lod2 mitte-lod2

Das Skript sendet nur geänderte Dateien. `--delete` entfernt im Bucket, was lokal unter diesem Präfix fehlt. Neue Kachelstände bekommen ein neues Präfix (etwa `innenstadt-2026-12`), damit der Browser-Cache keine alten Dateien mischt: Kachelinhalte bleiben 30 Tage im Cache, `tileset*.json` 5 Minuten (D-041).

## Viewer bauen

Pages baut bei jedem Push auf `main` selbst. Der Standardausschnitt (Stand 2026-12-15: die Innenstadt mit KTX2-Texturen und Übersichtsstufen aus `innenstadt-ktx2/tileset-overview.json`, LoD2 und Bäume, noch ohne Sonnenstunden; der JPEG-Stand bleibt unter `innenstadt/`) steht in `build:pages` in `apps/web/package.json`; jeder andere Ausschnitt geht per Link-Query, etwa `?tiles=innenstadt:tiles/innenstadt/tileset-delit.json`. Vor einem lokalen Build den Symlink `apps/web/public/tiles` entfernen, sonst kopiert Vite alle Kacheln in `dist/`.

## Worker statt functions/

`build:pages` legt `dist/_worker.js` an (Quelle `apps/web/src/hosting/pagesWorker.ts`, Vite-Konfiguration `vite.worker.config.ts`). Bis 2026-12-12 lag die Route in `apps/web/functions/tiles/`. Pages hat sie nicht gefunden und für `/tiles/...` die Viewer-Seite ausgeliefert, im Viewer stand dann „Tileset-Fehler: Unexpected token '<'“ und die Karte blieb grau. `_worker.js` im Ausgabeordner gilt unabhängig vom Root-Verzeichnis. Fehlt die Bindung `TILES`, antwortet der Worker mit 503 und nennt sie. Die Bindung muss für Production und Preview gesetzt sein und gilt erst ab dem nächsten Deployment; ältere Deployments und Vorschau-URLs behalten den 503. Ohne „Retry deployment“-Knopf löst ein neuer Commit (z. B. ein PR) das Deployment aus.

## Prüfen

- `https://berlin-lab-6go.pages.dev/tiles/innenstadt/tileset-delit.json` liefert JSON (nach der Access-Anmeldung).
- Range-Anfragen antworten mit 206, unbekannte Pfade mit 404, Pfade mit `..` mit 400 (`apps/web/src/hosting/r2Tiles.test.ts`).

## Übersichtsstufen für ein Gebiet (B-071)

Auf dem Mac im Repo, mit installierter Pipeline, für den Ordner, der als `innenstadt/` in R2 liegt (Pfad hier nur Beispiel), (`pip install -e pipelines`) für den Orthofoto-Abruf:

    node scripts/hlod_overview.mjs ~/berlin-lab-data/tiles/innenstadt-mobile
    scripts/r2_upload.sh ~/berlin-lab-data/tiles/innenstadt-mobile innenstadt

Das Skript schreibt `overview/*.glb`, `tileset-overview.json` und `overview-manifest.json` neben die Kacheln und ändert keine vorhandene Datei. Danach in `build:pages` (apps/web/package.json) `tileset-delit.json` durch `tileset-overview.json` ersetzen.

## KTX2-Texturen für ein Gebiet (B-070)

Wandelt einen fertigen Kachelordner in einen neuen Ordner um (gröbere Stufen ETC1S, feinste Stufe UASTC, D-042) und lädt ihn unter neuem Präfix hoch, damit der 30-Tage-Cache keine alten Dateien mischt (D-041):

    node scripts/ktx2_tiles.mjs ~/berlin-lab-data/tiles/innenstadt-mobile ~/berlin-lab-data/tiles/innenstadt-ktx2
    scripts/r2_upload.sh ~/berlin-lab-data/tiles/innenstadt-ktx2 innenstadt-ktx2

Die Übersichtsstufen (oben) danach auf dem neuen Ordner bauen. Im Viewer vergleicht `&alt=ktx2:tiles/innenstadt-ktx2/tileset-delit.json` beide Stände per A/B.

