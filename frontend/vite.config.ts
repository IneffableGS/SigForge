import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';
import tailwindcss from '@tailwindcss/vite';

const backendProxy = {
  '/api': 'http://localhost:8000',
  '/scan': 'http://localhost:8000',
};

// https://vite.dev/config/
export default defineConfig(({ command, isPreview }) => ({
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
}));
