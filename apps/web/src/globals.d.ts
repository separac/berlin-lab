declare const __GIT_COMMIT__: string;

interface ImportMetaEnv {
  /** Query string used when the page URL has none, e.g. for an artifact build. */
  readonly VITE_DEFAULT_QUERY?: string;
}
