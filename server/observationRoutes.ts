import type { Express, Request, Response } from 'express';
import { fetchFundingHistoryWithSummary, sanitizeSymbol } from './binanceMarketData';
import { orderBookManager, type OrderBookHeatmapFrame } from './binanceOrderBook';
import { computeAssetNetwork, computePairDetail, type CorrelationMethod } from './assetNetworkEngine';
import { computeHistoricalSnapshot, computeMarketAnomalies, computeMarketRegimeAndFactors, computeMarketScreener } from './marketIntelligenceEngine';
import { computeProbabilisticForecast, type ForecastModelId } from './probabilisticForecastEngine';
import { telemetryBus, type TelemetryEventBatch } from './telemetry';

function setSseHeaders(res: Response): void {
  res.setHeader('Content-Type', 'text/event-stream; charset=utf-8');
  res.setHeader('Cache-Control', 'no-cache, no-transform');
  res.setHeader('X-Accel-Buffering', 'no');
  res.flushHeaders();
}

function sendSse(res: Response, event: string, payload: unknown): void {
  if (res.writableEnded || res.destroyed) return;
  if (res.writableLength > 1024 * 1024) {
    res.end();
    return;
  }
  res.write('event: ' + event + '\ndata: ' + JSON.stringify(payload) + '\n\n');
}

export function mountObservationRoutes(app: Express): void {
  app.get('/api/market/funding-history', async (req: Request, res: Response) => {
    const symbol = sanitizeSymbol(String(req.query.symbol ?? 'BTCUSDT'));
    if (!symbol) {
      res.status(400).json({ error: 'Invalid symbol' });
      return;
    }
    const limit = Number(req.query.limit ?? 60);
    try {
      const { points, summary } = await fetchFundingHistoryWithSummary(symbol, Number.isFinite(limit) ? limit : 60);
      res.json({ source: 'binance_fapi_fundingRate', symbol, ts: Date.now(), history: points, summary });
    } catch (err) {
      res.status(502).json({ symbol, history: [], summary: null, error: err instanceof Error ? err.message : 'Funding history unavailable' });
    }
  });

  app.get('/api/market/screener', async (_req: Request, res: Response) => {
    try {
      const data = await computeMarketScreener();
      res.json(data);
    } catch (err) {
      res.status(502).json({
        ts: Date.now(),
        status: 'STALE',
        error: err instanceof Error ? err.message : 'Screener computation failed',
        rows: [],
      });
    }
  });

  app.get('/api/market/regime', async (_req: Request, res: Response) => {
    try {
      const data = await computeMarketRegimeAndFactors();
      res.json(data);
    } catch (err) {
      res.status(502).json({
        ts: Date.now(),
        status: 'DEGRADED',
        error: err instanceof Error ? err.message : 'Regime computation failed',
        dimensions: [],
        factors: [],
        history: [],
        transitions: [],
      });
    }
  });

  app.get('/api/market/anomalies', async (_req: Request, res: Response) => {
    try {
      const data = await computeMarketAnomalies();
      res.json(data);
    } catch (err) {
      res.status(502).json({
        ts: Date.now(),
        activeCount: 0,
        resolvedCount: 0,
        events: [],
        error: err instanceof Error ? err.message : 'Anomaly detector failed',
      });
    }
  });

  app.get('/api/market/pair-detail', async (req: Request, res: Response) => {
    const source = sanitizeSymbol(String(req.query.source ?? 'BTCUSDT'));
    const target = sanitizeSymbol(String(req.query.target ?? 'ETHUSDT'));
    if (!source || !target || source === target) {
      res.status(400).json({ error: 'Provide two distinct valid symbols' });
      return;
    }
    const interval = typeof req.query.interval === 'string' ? req.query.interval : '1h';
    const windowBars = Number(req.query.window ?? 96);
    try {
      const data = await computePairDetail({
        source,
        target,
        interval,
        windowBars: Number.isFinite(windowBars) ? windowBars : 96,
      });
      res.json(data);
    } catch (err) {
      res.status(502).json({
        ts: Date.now(),
        status: 'UNAVAILABLE',
        error: err instanceof Error ? err.message : 'Pair detail computation failed',
      });
    }
  });

  app.get('/api/market/historical-snapshot', async (req: Request, res: Response) => {
    const tsRaw = Number(req.query.ts);
    if (!Number.isFinite(tsRaw) || tsRaw <= 0) {
      res.status(400).json({ error: 'Valid millisecond timestamp `ts` required' });
      return;
    }
    const interval = typeof req.query.interval === 'string' ? req.query.interval : '1h';
    try {
      const data = await computeHistoricalSnapshot({ timestamp: tsRaw, interval });
      res.json(data);
    } catch (err) {
      res.status(502).json({
        ts: Date.now(),
        status: 'UNAVAILABLE',
        error: err instanceof Error ? err.message : 'Historical snapshot failed',
      });
    }
  });

  // ---- 1. Real-Time Order Book Liquidity Heatmap (SSE + Snapshot REST) ----
  app.get('/api/market/orderbook/snapshot', (req: Request, res: Response) => {
    const symbol = sanitizeSymbol(String(req.query.symbol ?? 'BTCUSDT'));
    if (!symbol) {
      res.status(400).json({ error: 'Invalid symbol' });
      return;
    }
    const stream = orderBookManager.acquire(symbol);
    const snap = orderBookManager.getSnapshot(symbol);
    if (stream) {
      setTimeout(() => orderBookManager.release(symbol), 20_000);
    }
    res.json(snap ?? { symbol, history: [], latest: null });
  });

  app.get('/api/stream/orderbook', (req: Request, res: Response) => {
    const symbol = sanitizeSymbol(String(req.query.symbol ?? 'BTCUSDT'));
    if (!symbol) {
      res.status(400).json({ error: 'Invalid symbol' });
      return;
    }
    const stream = orderBookManager.acquire(symbol);
    if (!stream) {
      res.status(400).json({ error: 'Unable to subscribe symbol' });
      return;
    }

    setSseHeaders(res);
    sendSse(res, 'history', {
      symbol,
      frames: stream.getHistory().slice(-300),
      ts: Date.now(),
    });

    const onFrame = (frame: OrderBookHeatmapFrame) => {
      if (res.writableEnded) return;
      sendSse(res, 'frame', frame);
      telemetryBus.recordFlow({
        edgeId: 'e_buffer_push',
        kind: 'orderbook_sse_frame',
        count: 1,
        latencyMs: 0.8,
        ok: frame.status === 'LIVE',
        symbol,
        detail: `SSE 推送 ${symbol} L2 帧 (${frame.status}, spread=${frame.spreadBps ?? '--'} bps)`,
      });
    };

    stream.on('frame', onFrame);

    const heartbeat = setInterval(() => {
      if (!res.writableEnded) res.write(': keepalive\n\n');
    }, 15_000);

    res.on('close', () => {
      clearInterval(heartbeat);
      stream.off('frame', onFrame);
      orderBookManager.release(symbol);
    });
  });

  // ---- 2. Dynamic Asset Relationship Network ----
  app.get('/api/market/asset-network', async (req: Request, res: Response) => {
    const interval = typeof req.query.interval === 'string' ? req.query.interval : '1h';
    const windowBars = Number(req.query.window ?? 72);
    const method: CorrelationMethod = req.query.method === 'spearman' ? 'spearman' : 'pearson';
    const symbolsParam = typeof req.query.symbols === 'string' ? req.query.symbols : '';
    const symbols = symbolsParam
      ? symbolsParam.split(',').map(s => s.trim()).filter(Boolean)
      : undefined;

    try {
      const snapshot = await computeAssetNetwork({
        symbols,
        interval,
        windowBars: Number.isFinite(windowBars) ? windowBars : 72,
        method,
      });
      res.json(snapshot);
    } catch (err) {
      res.status(502).json({
        ts: Date.now(),
        status: 'UNAVAILABLE',
        error: err instanceof Error ? err.message : 'Asset network computation failed',
      });
    }
  });

  // ---- 3. Probabilistic Forecast & Uncertainty Evolution ----
  app.get('/api/forecast/probabilistic', async (req: Request, res: Response) => {
    const symbol = sanitizeSymbol(String(req.query.symbol ?? 'BTCUSDT'));
    if (!symbol) {
      res.status(400).json({ error: 'Invalid symbol' });
      return;
    }
    const interval = typeof req.query.interval === 'string' ? req.query.interval : '1h';
    const modelRaw = typeof req.query.model === 'string' ? req.query.model : 'har_rv_v1';
    const modelId: ForecastModelId = modelRaw === 'return_quantile_v1' ? 'return_quantile_v1' : 'har_rv_v1';
    const horizonSteps = Number(req.query.horizon ?? 16);

    try {
      const forecast = await computeProbabilisticForecast({
        symbol,
        interval,
        modelId,
        horizonSteps: Number.isFinite(horizonSteps) ? horizonSteps : 16,
      });
      res.json(forecast);
    } catch (err) {
      res.status(502).json({
        ts: Date.now(),
        status: 'UNAVAILABLE',
        symbol,
        modelId,
        error: err instanceof Error ? err.message : 'Forecast inference failed',
      });
    }
  });

  // ---- 4. Live System Data Flow Topology (REST + SSE) ----
  app.get('/api/topology/snapshot', (_req: Request, res: Response) => {
    res.json(telemetryBus.getSnapshot());
  });

  app.get('/api/stream/topology', (_req: Request, res: Response) => {
    setSseHeaders(res);
    sendSse(res, 'snapshot', telemetryBus.getSnapshot());

    let pendingBatches: TelemetryEventBatch[] = [];
    const onFlow = (batch: TelemetryEventBatch) => {
      pendingBatches.push(batch);
      if (pendingBatches.length > 40) {
        pendingBatches = pendingBatches.slice(-40);
      }
    };
    telemetryBus.on('flow', onFlow);

    const flushTimer = setInterval(() => {
      if (res.writableEnded) return;
      if (pendingBatches.length > 0) {
        sendSse(res, 'events', { ts: Date.now(), batches: pendingBatches });
        pendingBatches = [];
      }
    }, 350);

    const snapTimer = setInterval(() => {
      if (res.writableEnded) return;
      sendSse(res, 'snapshot', telemetryBus.getSnapshot());
    }, 2000);

    res.on('close', () => {
      clearInterval(flushTimer);
      clearInterval(snapTimer);
      telemetryBus.off('flow', onFlow);
    });
  });
}
