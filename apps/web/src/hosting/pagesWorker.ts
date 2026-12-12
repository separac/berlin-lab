/**
 * Cloudflare Pages "advanced mode" worker (dist/_worker.js, B-010, D-040).
 * It replaces functions/tiles: Pages only finds functions/ next to the project root directory,
 * while dist/_worker.js works whatever root directory the dashboard uses.
 * /tiles/<key> streams <key> from the R2 binding TILES, everything else goes to the static assets.
 */
import { serveTile, type R2BucketLike } from "./r2Tiles";

export interface PagesEnv {
  TILES?: R2BucketLike;
  ASSETS: { fetch(request: Request): Promise<Response> };
}

export async function handle(request: Request, env: PagesEnv): Promise<Response> {
  const url = new URL(request.url);
  if (!url.pathname.startsWith("/tiles/")) return env.ASSETS.fetch(request);
  if (request.method !== "GET" && request.method !== "HEAD") {
    return new Response("method not allowed", { status: 405 });
  }
  if (!env.TILES) {
    // Visible in the viewer's tileset error instead of an HTML page parsed as JSON.
    return new Response("R2 binding TILES missing (Pages settings -> Bindings)", { status: 503 });
  }
  return serveTile(request, env.TILES, url.pathname.slice("/tiles/".length));
}

export default { fetch: handle };
