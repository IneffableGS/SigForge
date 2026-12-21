import { timingSafeEqual } from 'node:crypto';
import { readFile, stat } from 'node:fs/promises';
import { resolve } from 'node:path';
import { pathToFileURL } from 'node:url';
import express, { type ErrorRequestHandler, type RequestHandler } from 'express';
import { ResearchExperimentRegistry } from './server/experimentRegistry';
import { mountObservationRoutes } from './server/observationRoutes';
import { mountStrategyBuilderRoutes } from './server/strategyBuilderRoutes';

export function createApp(apiKey = process.env.SIGFORGE_API_KEY?.trim() ?? '') {
  const app = express();
  app.disable('x-powered-by');
  app.use((_req, res, next) => {
    res.setHeader('X-Content-Type-Options', 'nosniff');
    res.setHeader('X-SigForge-Kernel-Authority', 'OBSERVATION_AND_RESEARCH_DRAFTS');
    next();
  });
  const expected = Buffer.from(apiKey);
  const requireKey: RequestHandler = (req, res, next) => {
    const auth = req.get('Authorization') ?? '';
    const supplied = Buffer.from((auth.startsWith('Bearer ') ? auth.slice(7) : req.get('X-API-Key') ?? '').trim());
    if (!expected.length || supplied.length !== expected.length || !timingSafeEqual(expected, supplied)) {
      res.status(401).json({ detail: 'Unauthorized' });
      return;
    }
    next();
  };
  mountObservationRoutes(app);
  mountStrategyBuilderRoutes(app, requireKey, express.json({ limit: '32kb' }));

  app.get('/api/research/experiments', requireKey, (req, res) => {
    const requested = Number(req.query.limit ?? 30);
    const limit = Number.isInteger(requested) && requested >= 1 ? Math.min(requested, 100) : 30;
    const registry = new ResearchExperimentRegistry();
    res.json({ summary: registry.getSummary(), entries: registry.listExperiments({ limit }) });
  });

  app.get('/api/docs/development-log', async (_req, res) => {
    const file = new URL('./docs/development-log.md', import.meta.url);
    try {
      const [metadata, content] = await Promise.all([stat(file), readFile(file, 'utf8')]);
      res.json({ path: 'docs/development-log.md', updatedAt: metadata.mtime.toISOString(), bytes: metadata.size, content });
    } catch (error) {
      if ((error as NodeJS.ErrnoException).code !== 'ENOENT') throw error;
      res.status(404).json({ error: 'DEVELOPMENT_LOG_NOT_FOUND' });
    }
  });
  const errorHandler: ErrorRequestHandler = (error, _req, res, next) => {
    if (res.headersSent) { next(error); return; }
    if (error.type === 'entity.parse.failed') { res.status(400).json({ error: 'INVALID_JSON' }); return; }
    if (error.type === 'entity.too.large') { res.status(413).json({ error: 'REQUEST_TOO_LARGE' }); return; }
    res.status(500).json({ error: 'OBSERVATION_OR_DRAFT_FAILED' });
  };
  app.use(errorHandler);
  return app;
}

if (process.argv[1] && pathToFileURL(resolve(process.argv[1])).href === import.meta.url) {
  const port = Number(process.env.SIGFORGE_NODE_PORT ?? '3101');
  if (!Number.isInteger(port) || port < 1 || port > 65535) throw new Error('Invalid SIGFORGE_NODE_PORT');
  createApp().listen(port, '127.0.0.1', () => console.log('SigForge observation API on loopback port ' + port));
}
