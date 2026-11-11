import { useCallback, useEffect, useState } from 'react';
import { type AppRoute, formatRoute, normalizeRoute, parseRoute } from '../utils/routes';

/** Show the canonical address of a route (an old or moved link is rewritten in place, no history entry). */
function canonicalize(route: AppRoute): void {
  const hash = formatRoute(route);
  if (window.location.hash !== hash) window.history.replaceState(null, '', hash);
}

export function useHashRoute(): [AppRoute, (r: AppRoute) => void] {
  const [route, setRouteState] = useState<AppRoute>(() => parseRoute(window.location.hash));

  useEffect(() => {
    canonicalize(parseRoute(window.location.hash));
    const onChange = () => {
      const next = parseRoute(window.location.hash);
      canonicalize(next);
      setRouteState(prev => (prev.tab === next.tab && prev.sub === next.sub && prev.item === next.item ? prev : next));
    };
    window.addEventListener('hashchange', onChange);
    return () => window.removeEventListener('hashchange', onChange);
  }, []);

  const setRoute = useCallback((input: AppRoute) => {
    const r = normalizeRoute(input);
    const hash = formatRoute(r);
    setRouteState(prev => (prev.tab === r.tab && prev.sub === r.sub && prev.item === r.item ? prev : r));
    if (window.location.hash !== hash) {
      window.location.hash = hash;
    }
  }, []);

  return [route, setRoute];
}
