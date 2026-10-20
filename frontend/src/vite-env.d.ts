/// <reference types="vite/client" />

interface ImportMetaEnv {
  readonly VITE_SIGFORGE_API_KEY?: string;
}

interface ImportMeta {
  readonly env: ImportMetaEnv;
}
