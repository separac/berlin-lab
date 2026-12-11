// Cloudflare Pages Function: /tiles/<key> streams <key> from the R2 bucket bound as TILES (D-040).
import { serveTile, type R2BucketLike } from "../../src/hosting/r2Tiles";

interface Context {
  request: Request;
  env: { TILES: R2BucketLike };
  params: { path?: string | string[] };
}

export const onRequestGet = ({ request, env, params }: Context): Promise<Response> => {
  const path = Array.isArray(params.path) ? params.path.join("/") : (params.path ?? "");
  return serveTile(request, env.TILES, path);
};
