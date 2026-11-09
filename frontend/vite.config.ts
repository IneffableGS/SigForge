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
  const backendProxy = {
    '/api': env.SIGFORGE_API_TARGET || 'http://localhost:8000',
  };
  return {
    // The production build is served by the backend at /ui/react/ (sf serve);
    // the dev server stays at the root.
    base: command === 'build' || isPreview ? '/ui/react/' : '/',
    plugins: [react(), tailwindcss()],
    server: {
      port: 3000,
      host: '0.0.0.0',
      strictPort: true,
      proxy: backendProxy,
    },
    preview: {
      port: 3000,
      host: '0.0.0.0',
      strictPort: true,
      proxy: backendProxy,
    },
  };
});
