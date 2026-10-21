import { useCallback, useEffect, useState } from 'react';
import { type AppRoute, formatRoute, normalizeRoute, parseRoute } from '../utils/routes';

export function useHashRoute(): [AppRoute, (r: AppRoute) => void] {
  const [route, setRouteState] = useState<AppRoute>(() => parseRoute(window.location.hash));

  useEffect(() => {
    const onChange = () => {
      const next = parseRoute(window.location.hash);
      setRouteState(prev => (prev.tab === next.tab && prev.sub === next.sub ? prev : next));
    };
    window.addEventListener('hashchange', onChange);
    return () => window.removeEventListener('hashchange', onChange);
  }, []);

  const setRoute = useCallback((input: AppRoute) => {
    const r = normalizeRoute(input);
    const hash = formatRoute(r);
    setRouteState(prev => (prev.tab === r.tab && prev.sub === r.sub ? prev : r));
    if (window.location.hash !== hash) {
      window.location.hash = hash;
    }
  }, []);

  return [route, setRoute];
}
