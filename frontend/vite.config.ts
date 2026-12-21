import { defineConfig, loadEnv, type ProxyOptions } from 'vite';
import react from '@vitejs/plugin-react';
import tailwindcss from '@tailwindcss/vite';

// https://vite.dev/config/
export default defineConfig(({ mode }) => {
  // Where /api goes in dev and preview. Default: the trading runtime on :8000 (SigForgeService,
  // `serve-trading`). Research mode (`npm run dev:research`, frontend/.env.research) points it at the
  // analysis backend (`sf serve --port 8001` on config/ + data/), where ml-direction is admitted at the
  // research stage. SIGFORGE_API_TARGET from the environment or any .env file overrides both.
  const env = loadEnv(mode, process.cwd(), 'SIGFORGE_');
  const apiTarget = env.SIGFORGE_API_TARGET || 'http://127.0.0.1:8000';
  const backend = (error: string): ProxyOptions => ({
    changeOrigin: true,
    configure: proxy => {
      proxy.on('error', (_err, _req, res) => {
        if (res && 'writeHead' in res && !res.headersSent) {
          res.writeHead(503, { 'Content-Type': 'application/json' });
          res.end(JSON.stringify({ error }));
        }
      });
    },
  });
  const nodeProxy = {
    ...backend('SigForge research API offline'),
    target: 'http://127.0.0.1:' + (env.SIGFORGE_NODE_PORT || '3101'),
  };
  const backendProxy = {
    // An explicit archive bar interval opts into the namespaced exploration API.
    '^/api/research/factors(?:/(?!evaluate(?:/|[?]))[A-Za-z0-9_-]+)?/?[?](?:[^&]+&)*interval=(?:1d|4h)(?:&|$)': {
      ...nodeProxy,
      rewrite: url => url.replace('/api/research/factors', '/api/research/node/factors'),
    },
    // Only paths owned by the standalone research and public observation service.
    '^/api/(?:research/(?:node/(?:health|factors(?:/[A-Za-z0-9_-]+)?|models/experiments)|archive/status|factors/evaluate|multifactor/models|portfolio/(?:suite|run)|validation/cs-mf-crypto|jobs(?:/[A-Za-z0-9_-]+/cancel)?)|market/(?:multifactor-screener|screener|regime|anomalies|asset-network|pair-detail|historical-snapshot|funding-history|orderbook/snapshot)|stream/(?:orderbook|topology)|topology/snapshot|forecast/probabilistic|docs/development-log)/?(?:\\?|$)': {
      ...nodeProxy,
    },
    '^/api/strategy-builder/(?:catalog|sessions(?:/[A-Za-z0-9_-]+)?|parse|modify|validate|backtest|diagnose|reproduce)/?(?:\\?|$)': nodeProxy,
    '/api': { ...backend('SigForge backend offline'), target: apiTarget },
  };
  return {
    // Allow overriding base via SIGFORGE_BASE (e.g. /ui/react/ when served by sf serve);
    // default to '/' for standalone dev and preview hosting.
    base: env.SIGFORGE_BASE || '/',
    plugins: [react(), tailwindcss()],
    server: {
      port: 3000,
      host: '127.0.0.1',
      strictPort: true,
      proxy: backendProxy,
    },
    preview: {
      port: 3000,
      host: '127.0.0.1',
      strictPort: true,
      proxy: backendProxy,
    },
  };
});
