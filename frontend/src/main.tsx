import React from 'react';
import ReactDOM from 'react-dom/client';
import App from './App';
// All-serif face set (DESIGN.md "Typography"): Newsreader titles, Source Serif 4 text and figures,
// Noto Serif SC for Chinese, JetBrains Mono for code and ids. The opsz files carry the optical-size axis.
import '@fontsource-variable/newsreader/opsz.css';
import '@fontsource-variable/newsreader/opsz-italic.css';
import '@fontsource-variable/source-serif-4/opsz.css';
import '@fontsource-variable/source-serif-4/opsz-italic.css';
import '@fontsource-variable/noto-serif-sc';
import '@fontsource-variable/jetbrains-mono';
import './index.css';

ReactDOM.createRoot(document.getElementById('root')!).render(
  <React.StrictMode>
    <App />
  </React.StrictMode>
);
