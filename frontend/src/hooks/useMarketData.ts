import { useCallback, useEffect, useRef, useState } from 'react';
import { apiFetch } from '../utils/api';

const FIRST_LOAD_RETRY_MS = 20_000;

export interface Resource<T> {
  data: T | null;
  /** HTTP / network failure, or the `error` the backend reported for its upstream. */
  error: string | null;
  source: string | null;
  loading: boolean;
  /** When the shown data arrived (ms). */
  at: number | null;
  reload: () => Promise<void>;
}

/**
 * One /api/market/* block: fetched on mount and when `deps` change, re-read every `intervalMs`
 * (the backend caches each upstream, so tabs share one request). A failed refresh keeps the last
 * good data on screen and shows the error next to it; data is never invented.
 */
export function useMarketResource<T>(
  request: () => Promise<Response>,
  parse: (body: any) => T,
  deps: unknown[],
  intervalMs = 0,
): Resource<T> {
  const [state, setState] = useState<Omit<Resource<T>, 'reload'>>({ data: null, error: null, source: null, loading: true, at: null });
  const requestRef = useRef(request);
  const parseRef = useRef(parse);
  requestRef.current = request;
  parseRef.current = parse;
  // The last clean answer; a later failure keeps it on screen beside the error.
  const goodRef = useRef(false);
  const retryRef = useRef<number | null>(null);
  const reloadRef = useRef<() => Promise<void>>(async () => {});

  const clearRetry = () => {
    if (retryRef.current !== null) window.clearTimeout(retryRef.current);
    retryRef.current = null;
  };
  // Nothing good to show yet (e.g. a TLS handshake through the proxy failed on the first load): try again soon
  // instead of waiting for the block's own interval, which is an hour for Fear & Greed.
  const retrySoon = () => {
    if (goodRef.current || retryRef.current !== null) return;
    retryRef.current = window.setTimeout(() => {
      retryRef.current = null;
      void reloadRef.current();
    }, FIRST_LOAD_RETRY_MS);
  };

  const reload = useCallback(async () => {
    setState(prev => ({ ...prev, loading: true }));
    try {
      const res = await requestRef.current();
      const body = await res.json().catch(() => null);
      if (!res.ok) {
        setState(prev => ({ ...prev, loading: false, error: `HTTP ${res.status}` }));
        retrySoon();
        return;
      }
      const upstreamError = typeof body?.error === 'string' ? body.error : null;
      if (upstreamError && goodRef.current) {
        setState(prev => ({ ...prev, loading: false, error: upstreamError }));
        return;
      }
      setState({
        data: parseRef.current(body),
        error: upstreamError,
        source: typeof body?.source === 'string' ? body.source : null,
        loading: false,
        at: upstreamError ? null : Date.now(),
      });
      if (upstreamError) {
        retrySoon();
      } else {
        goodRef.current = true;
        clearRetry();
      }
    } catch (e) {
      setState(prev => ({ ...prev, loading: false, error: e instanceof Error ? e.message : String(e) }));
      retrySoon();
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);
  reloadRef.current = reload;

  useEffect(() => {
    goodRef.current = false;
    void reload();
    const timer = intervalMs ? window.setInterval(() => void reload(), intervalMs) : null;
    return () => {
      if (timer !== null) window.clearInterval(timer);
      clearRetry();
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, deps);

  return { ...state, reload };
}

/** Width of an element, kept current with a ResizeObserver (charts lay out in real pixels). */
export function useElementWidth<T extends HTMLElement>(): [React.RefObject<T | null>, number] {
  const ref = useRef<T | null>(null);
  const [width, setWidth] = useState(0);
  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    const update = () => setWidth(Math.floor(el.getBoundingClientRect().width));
    update();
    if (typeof ResizeObserver === 'undefined') return;
    const ro = new ResizeObserver(update);
    ro.observe(el);
    return () => ro.disconnect();
  }, []);
  return [ref, width];
}
