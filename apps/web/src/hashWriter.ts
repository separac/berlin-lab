/**
 * Writes the URL hash only after the value has been still for a moment.
 *
 * Safari (and Firefox) throw a SecurityError after 100 history.replaceState
 * calls within 10 to 30 seconds. Dragging the time slider changes the minute on
 * every touch move, so writing the hash each time crashed the whole app on the
 * iPhone (B-067). A failed write is ignored: the hash is a convenience, the view
 * itself must keep working.
 */
export interface HashWriter {
  /** Schedule a hash; a newer one within the delay replaces it. */
  set(hash: string): void;
  /** Write a pending hash now. */
  flush(): void;
  /** Drop a pending hash. */
  cancel(): void;
}

export function createHashWriter(
  replace: (hash: string) => void = (hash) => window.history.replaceState(null, "", `#${hash}`),
  delayMs = 400,
): HashWriter {
  let timer: ReturnType<typeof setTimeout> | null = null;
  let pending: string | null = null;
  let written: string | null = null;

  const flush = () => {
    if (timer !== null) clearTimeout(timer);
    timer = null;
    const hash = pending;
    pending = null;
    if (hash === null || hash === written) return;
    try {
      replace(hash);
      written = hash;
    } catch {
      // Rate limit or sandboxed frame: keep the old hash, try again with the next change.
    }
  };

  return {
    set(hash) {
      pending = hash;
      if (timer !== null) clearTimeout(timer);
      timer = setTimeout(flush, delayMs);
    },
    flush,
    cancel() {
      if (timer !== null) clearTimeout(timer);
      timer = null;
      pending = null;
    },
  };
}
