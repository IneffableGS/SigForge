import { defineConfig, loadEnv } from 'vite';
import react from '@vitejs/plugin-react';
import tailwindcss from '@tailwindcss/vite';

// https://vite.dev/config/
export default defineConfig(({ command, isPreview, mode }) => {
  // Where /api goes in dev and preview. Default: the trading runtime on :8000 (SigForgeService,
  // `serve-trading`). Research mode (`npm run dev:research`, frontend/.env.research) points it at the
  // analysis backend (`sf serve --port 8001` on config/ + data/), where ml-direction is admitted at the
  // research stage. SIGFORGE_API_TARGET from the environment or any .env file overrides both.
  const env = loadEnv(mode, process.cwd(), 'SIGFORGE_');
  const apiTarget = env.SIGFORGE_API_TARGET || 'http://localhost:8000';
  const backendProxy = {
    '/api': {
      target: apiTarget,
      changeOrigin: true,
      configure: (proxy: { on: (event: string, cb: (err: Error, req: unknown, res: { headersSent?: boolean; writeHead?: (code: number, headers: Record<string, string>) => void; end?: (body: string) => void }) => void) => void }) => {
        proxy.on('error', (_err, _req, res) => {
          if (res && typeof res.writeHead === 'function' && typeof res.end === 'function' && !res.headersSent) {
            res.writeHead(503, { 'Content-Type': 'application/json' });
            res.end(JSON.stringify({ error: 'SigForge backend offline' }));
          }
        });
      },
    },
  };
  return {
    // Allow overriding base via SIGFORGE_BASE (e.g. /ui/react/ when served by sf serve);
    // default to '/' for standalone dev and preview hosting.
    base: env.SIGFORGE_BASE || '/',
    plugins: [react(), tailwindcss()],
    server: {
      port: 3000,
      host: '0.0.0.0',
      strictPort: true,
      allowedHosts: true,
      proxy: backendProxy,
    },
    preview: {
      port: 3000,
      host: '0.0.0.0',
      strictPort: true,
      allowedHosts: true,
      proxy: backendProxy,
    },
  };
});
