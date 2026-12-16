import { EventEmitter } from 'node:events';

export type NodeRuntimeStatus = 'LIVE' | 'IDLE' | 'STALE' | 'DEGRADED' | 'UNAVAILABLE' | 'FROZEN';

export type TopologyLayer =
  | 'ingest'
  | 'quality'
  | 'storage'
  | 'compute'
  | 'inference'
  | 'portfolio'
  | 'execution'
  | 'monitoring';

export interface TopologyNodeSpec {
  id: string;
  labelZh: string;
  labelEn: string;
  layer: TopologyLayer;
  col: number;
  row: number;
  sourceRef: string;
  descriptionZh: string;
  descriptionEn: string;
  /** Fixed status override for physically frozen or unattached modules. */
  fixedStatus?: 'FROZEN' | 'UNAVAILABLE';
  governanceNote?: string;
}

export interface TopologyEdgeSpec {
  id: string;
  from: string;
  to: string;
  labelZh: string;
  labelEn: string;
  protocol: string;
  /** True when the edge is structurally present in SigForge docs but isolated/inactive in this runtime. */
  isolated?: boolean;
}

export interface TopologyNodeMetrics {
  id: string;
  labelZh: string;
  labelEn: string;
  layer: TopologyLayer;
  col: number;
  row: number;
  sourceRef: string;
  descriptionZh: string;
  descriptionEn: string;
  governanceNote?: string;
  status: NodeRuntimeStatus;
  eventsPerSec: number;
  avgLatencyMs: number | null;
  p95LatencyMs: number | null;
  queueDepth: number;
  lastActiveAt: number | null;
  successCount: number;
  errorCount: number;
  lastDetail: string | null;
}

export interface TopologyEdgeMetrics {
  id: string;
  from: string;
  to: string;
  labelZh: string;
  labelEn: string;
  protocol: string;
  isolated: boolean;
  status: NodeRuntimeStatus;
  eventsPerSec: number;
  avgLatencyMs: number | null;
  lastActiveAt: number | null;
  totalEvents: number;
  errorCount: number;
}

export interface TelemetryEventBatch {
  seq: number;
  ts: number;
  edgeId: string;
  from: string;
  to: string;
  kind: string;
  count: number;
  latencyMs: number | null;
  ok: boolean;
  symbol?: string;
  detail?: string;
}

export interface TopologySnapshot {
  ts: number;
  runtimeMode: 'LIVE_NODE_SERVER';
  externalBackendConfigured: boolean;
  nodes: TopologyNodeMetrics[];
  edges: TopologyEdgeMetrics[];
  recentEvents: TelemetryEventBatch[];
}

export const TOPOLOGY_NODES: TopologyNodeSpec[] = [
  {
    id: 'binance_ingest',
    labelZh: '市场数据接入',
    labelEn: 'Market Data Ingest',
    layer: 'ingest',
    col: 0,
    row: 1,
    sourceRef: 'server/binanceOrderBook.ts · fapi.binance.com / fstream.binance.com',
    descriptionZh: 'Binance USDT-M 永续合约 L2 深度快照、增量深度 WebSocket、聚合成交与多资产 K 线接入。',
    descriptionEn: 'Binance USDT-M perpetual L2 snapshots, incremental depth WS, aggregate trades, and multi-asset klines.',
  },
  {
    id: 'data_hub_quality',
    labelZh: 'Data Hub 与质量校验',
    labelEn: 'Data Hub & Quality Gate',
    layer: 'quality',
    col: 1,
    row: 1,
    sourceRef: 'server/binanceOrderBook.ts · pu/u sequence & freshness gate',
    descriptionZh: '校验 L2 序列号连续性（pu == lastUpdateId）、报价新鲜度、缺口/乱序标记，绝不做虚假插值补全。',
    descriptionEn: 'Verifies L2 sequence continuity (pu == lastUpdateId), quote freshness, gap/out-of-order detection with zero fake interpolation.',
  },
  {
    id: 'buffer_persistence',
    labelZh: '数据处理与缓冲持久化',
    labelEn: 'Buffer & Persistence',
    layer: 'storage',
    col: 2,
    row: 0,
    sourceRef: 'server/binanceOrderBook.ts · config/ · docs/registries/',
    descriptionZh: '有界环形订单簿帧缓冲、多周期 K 线时间窗口缓存及本地研究与策略注册表只读加载。',
    descriptionEn: 'Bounded ring-buffer L2 history, multi-interval kline cache, and read-only local registry storage.',
  },
  {
    id: 'feature_factor_compute',
    labelZh: '特征与因子统计计算',
    labelEn: 'Feature & Factor Compute',
    layer: 'compute',
    col: 2,
    row: 2,
    sourceRef: 'server/assetNetworkEngine.ts · rolling correlation / cointegration',
    descriptionZh: '基于对齐已收盘 K 线实时计算滚动相关性、协方差、层次聚类、Engle-Granger 协整与统计套利价差。',
    descriptionEn: 'Real-time rolling correlation, covariance, clustering, Engle-Granger cointegration, and stat-arb spreads over aligned closed bars.',
  },
  {
    id: 'quant_model_inference',
    labelZh: '量化研究与非冻结模型推断',
    labelEn: 'Quant Research & Inference',
    layer: 'inference',
    col: 3,
    row: 1,
    sourceRef: 'server/probabilisticForecastEngine.ts · HAR-RV & empirical quantiles',
    descriptionZh: '非冻结 HAR-RV 波动率/风险事件预测与条件收益分位分布推断；严格区分波动率风险与价格方向。',
    descriptionEn: 'Non-frozen HAR-RV volatility/risk inference and conditional return quantile evolution; strict risk vs direction separation.',
  },
  {
    id: 'frozen_ai_quarantine',
    labelZh: '证据冻结区 (FREEZE)',
    labelEn: 'Evidence Freeze Quarantine',
    layer: 'inference',
    col: 3,
    row: 2.35,
    sourceRef: 'docs/governance/2026-11-05-evidence-freeze-decision.md',
    descriptionZh: 'Kronos / Chronos2 / TimesFM / ml_direction / layer3_research / layer4_decision 处于证据冻结，禁止接入主线。',
    descriptionEn: 'Kronos, Chronos2, TimesFM, ml_direction, layer3_research & layer4_decision remain under Evidence Freeze.',
    fixedStatus: 'FROZEN',
    governanceNote: 'FREEZE-2026-11-05 (至 2027-01-31) · 严禁启用或伪造推断活动',
  },
  {
    id: 'strategy_portfolio',
    labelZh: '策略决策与组合登记',
    labelEn: 'Strategy & Portfolio Registry',
    layer: 'portfolio',
    col: 4,
    row: 0.4,
    sourceRef: 'config/production/strategy_registry.json · research specs',
    descriptionZh: '读取已登记策略元数据与研究组合配置；研究信号永远不直接授权真实下单。',
    descriptionEn: 'Reads registered strategy metadata and research portfolio specs; research never directly authorizes live orders.',
  },
  {
    id: 'policy_risk_oms',
    labelZh: 'Policy / Risk / OMS 门禁',
    labelEn: 'Policy / Risk / OMS Gate',
    layer: 'execution',
    col: 4,
    row: 1.75,
    sourceRef: 'src/sigforge/layer5_execution/ (Frozen Zone · 需外接实盘后端)',
    descriptionZh: 'C06/C07/C08 治理门禁、Kill Switch 与 OMS 成交真相；未连接外部授权后端时保持物理隔离（UNAVAILABLE）。',
    descriptionEn: 'C06/C07/C08 governance gates, Kill Switch, and OMS execution truth; physically isolated unless external trading backend connects.',
    fixedStatus: 'UNAVAILABLE',
    governanceNote: 'Frozen Zone 零改动保护 · 研究路径不可越权触达实盘执行',
  },
  {
    id: 'monitor_sse_push',
    labelZh: '系统监控与前端推送',
    labelEn: 'Monitoring & Frontend Push',
    layer: 'monitoring',
    col: 5,
    row: 1,
    sourceRef: 'server.ts · /api/stream/orderbook · /api/stream/topology',
    descriptionZh: 'SSE 事件流合并推送、API 响应监控与前端按需渲染状态同步。',
    descriptionEn: 'Coalesced SSE event streaming, API telemetry tracking, and demand-driven frontend synchronization.',
  },
];

export const TOPOLOGY_EDGES: TopologyEdgeSpec[] = [
  {
    id: 'e_ingest_quality',
    from: 'binance_ingest',
    to: 'data_hub_quality',
    labelZh: 'L2 深度 / 成交 / K 线',
    labelEn: 'L2 Depth / Trades / Klines',
    protocol: 'WS + HTTPS',
  },
  {
    id: 'e_quality_buffer',
    from: 'data_hub_quality',
    to: 'buffer_persistence',
    labelZh: '已校验帧与窗口数据',
    labelEn: 'Validated Frames & Windows',
    protocol: 'In-Process',
  },
  {
    id: 'e_quality_feature',
    from: 'data_hub_quality',
    to: 'feature_factor_compute',
    labelZh: '对齐收盘序列',
    labelEn: 'Aligned Closed Bars',
    protocol: 'In-Process',
  },
  {
    id: 'e_buffer_inference',
    from: 'buffer_persistence',
    to: 'quant_model_inference',
    labelZh: '历史滚动窗口',
    labelEn: 'Rolling History Window',
    protocol: 'In-Process',
  },
  {
    id: 'e_feature_inference',
    from: 'feature_factor_compute',
    to: 'quant_model_inference',
    labelZh: '波动率与跨资产特征',
    labelEn: 'Volatility & Cross-Asset Features',
    protocol: 'In-Process',
  },
  {
    id: 'e_buffer_strategy',
    from: 'buffer_persistence',
    to: 'strategy_portfolio',
    labelZh: '策略与研究注册表',
    labelEn: 'Registry Read',
    protocol: 'Read-Only FS',
  },
  {
    id: 'e_inference_strategy',
    from: 'quant_model_inference',
    to: 'strategy_portfolio',
    labelZh: '非生产风险参考',
    labelEn: 'Advisory Risk Metrics',
    protocol: 'Advisory Only',
  },
  {
    id: 'e_strategy_oms',
    from: 'strategy_portfolio',
    to: 'policy_risk_oms',
    labelZh: '授权执行门禁 (隔离)',
    labelEn: 'Authorized Gate (Isolated)',
    protocol: 'Human Gate / C06-C08',
    isolated: true,
  },
  {
    id: 'e_buffer_push',
    from: 'buffer_persistence',
    to: 'monitor_sse_push',
    labelZh: '盘口热力流',
    labelEn: 'Order Book Stream',
    protocol: 'SSE',
  },
  {
    id: 'e_feature_push',
    from: 'feature_factor_compute',
    to: 'monitor_sse_push',
    labelZh: '资产关系网络快照',
    labelEn: 'Asset Network Payload',
    protocol: 'HTTP JSON',
  },
  {
    id: 'e_inference_push',
    from: 'quant_model_inference',
    to: 'monitor_sse_push',
    labelZh: '概率预测与校准结果',
    labelEn: 'Probabilistic Forecast',
    protocol: 'HTTP JSON',
  },
  {
    id: 'e_oms_push',
    from: 'policy_risk_oms',
    to: 'monitor_sse_push',
    labelZh: '安全状态 / 执行反馈',
    labelEn: 'Safety / Execution Feedback',
    protocol: 'Upstream Proxy',
    isolated: true,
  },
];

interface WindowBucket {
  ts: number;
  count: number;
  latencyMs: number | null;
  ok: boolean;
}

interface NodeTracker {
  spec: TopologyNodeSpec;
  window: WindowBucket[];
  queueDepth: number;
  lastActiveAt: number | null;
  successCount: number;
  errorCount: number;
  lastDetail: string | null;
  explicitStatus: NodeRuntimeStatus | null;
}

interface EdgeTracker {
  spec: TopologyEdgeSpec;
  window: WindowBucket[];
  lastActiveAt: number | null;
  totalEvents: number;
  errorCount: number;
}

const RATE_WINDOW_MS = 10_000;
const STALE_AFTER_MS = 30_000;
const IDLE_AFTER_MS = 12_000;
const MAX_RECENT_EVENTS = 80;

export class SystemTelemetryBus extends EventEmitter {
  private readonly nodes = new Map<string, NodeTracker>();
  private readonly edges = new Map<string, EdgeTracker>();
  private readonly recentEvents: TelemetryEventBatch[] = [];
  private seq = 0;
  private externalBackendConfigured = false;
  private externalBackendOnline = false;

  constructor() {
    super();
    this.setMaxListeners(100);
    for (const spec of TOPOLOGY_NODES) {
      this.nodes.set(spec.id, {
        spec,
        window: [],
        queueDepth: 0,
        lastActiveAt: null,
        successCount: 0,
        errorCount: 0,
        lastDetail: null,
        explicitStatus: spec.fixedStatus ?? null,
      });
    }
    for (const spec of TOPOLOGY_EDGES) {
      this.edges.set(spec.id, {
        spec,
        window: [],
        lastActiveAt: null,
        totalEvents: 0,
        errorCount: 0,
      });
    }
  }

  setExternalBackendState(configured: boolean, online: boolean): void {
    this.externalBackendConfigured = configured;
    this.externalBackendOnline = online;
    const oms = this.nodes.get('policy_risk_oms');
    if (oms) {
      oms.explicitStatus = configured ? (online ? null : 'DEGRADED') : 'UNAVAILABLE';
      oms.lastDetail = configured
        ? online
          ? '已连接外部授权交易后端'
          : '已配置 SIGFORGE_API_TARGET，但外部后端暂不可达'
        : '本地研究/可视化模式，实盘 OMS 保持隔离';
    }
  }

  setNodeQueueDepth(nodeId: string, depth: number): void {
    const tracker = this.nodes.get(nodeId);
    if (!tracker || tracker.spec.fixedStatus) return;
    tracker.queueDepth = Math.max(0, Math.round(depth));
  }

  setNodeStatus(nodeId: string, status: NodeRuntimeStatus | null, detail?: string): void {
    const tracker = this.nodes.get(nodeId);
    if (!tracker || tracker.spec.fixedStatus) return;
    tracker.explicitStatus = status;
    if (detail !== undefined) tracker.lastDetail = detail;
  }

  recordFlow(params: {
    edgeId: string;
    kind: string;
    count?: number;
    latencyMs?: number | null;
    ok?: boolean;
    symbol?: string;
    detail?: string;
  }): void {
    const edge = this.edges.get(params.edgeId);
    if (!edge) return;
    const fromNode = this.nodes.get(edge.spec.from);
    const toNode = this.nodes.get(edge.spec.to);
    if (!fromNode || !toNode) return;
    // Never emit fake flow through frozen nodes
    if (fromNode.spec.fixedStatus === 'FROZEN' || toNode.spec.fixedStatus === 'FROZEN') return;

    const now = Date.now();
    const count = Math.max(1, Math.round(params.count ?? 1));
    const latencyMs = typeof params.latencyMs === 'number' && Number.isFinite(params.latencyMs) ? Number(params.latencyMs.toFixed(2)) : null;
    const ok = params.ok ?? true;

    const bucket: WindowBucket = { ts: now, count, latencyMs, ok };
    edge.window.push(bucket);
    edge.lastActiveAt = now;
    edge.totalEvents += count;
    if (!ok) edge.errorCount += count;

    for (const node of [fromNode, toNode]) {
      if (node.spec.fixedStatus === 'FROZEN') continue;
      if (node.spec.id === 'policy_risk_oms' && !this.externalBackendConfigured) continue;
      node.window.push(bucket);
      node.lastActiveAt = now;
      if (ok) node.successCount += count;
      else node.errorCount += count;
      if (params.detail) node.lastDetail = params.detail;
    }

    const batch: TelemetryEventBatch = {
      seq: ++this.seq,
      ts: now,
      edgeId: edge.spec.id,
      from: edge.spec.from,
      to: edge.spec.to,
      kind: params.kind,
      count,
      latencyMs,
      ok,
      symbol: params.symbol,
      detail: params.detail,
    };

    this.recentEvents.push(batch);
    if (this.recentEvents.length > MAX_RECENT_EVENTS) {
      this.recentEvents.splice(0, this.recentEvents.length - MAX_RECENT_EVENTS);
    }

    this.emit('flow', batch);
  }

  private pruneAndSummarize(window: WindowBucket[], now: number): {
    eventsPerSec: number;
    avgLatencyMs: number | null;
    p95LatencyMs: number | null;
    recentErrors: number;
    recentCount: number;
  } {
    const cutoff = now - RATE_WINDOW_MS;
    while (window.length > 0 && window[0].ts < cutoff) {
      window.shift();
    }
    let recentCount = 0;
    let recentErrors = 0;
    const latencies: number[] = [];
    for (const item of window) {
      recentCount += item.count;
      if (!item.ok) recentErrors += item.count;
      if (item.latencyMs !== null) latencies.push(item.latencyMs);
    }
    const eventsPerSec = Number((recentCount / (RATE_WINDOW_MS / 1000)).toFixed(2));
    let avgLatencyMs: number | null = null;
    let p95LatencyMs: number | null = null;
    if (latencies.length > 0) {
      latencies.sort((a, b) => a - b);
      const sum = latencies.reduce((acc, v) => acc + v, 0);
      avgLatencyMs = Number((sum / latencies.length).toFixed(1));
      const idx = Math.min(latencies.length - 1, Math.floor(latencies.length * 0.95));
      p95LatencyMs = Number(latencies[idx].toFixed(1));
    }
    return { eventsPerSec, avgLatencyMs, p95LatencyMs, recentErrors, recentCount };
  }

  private computeNodeStatus(tracker: NodeTracker, stats: { recentErrors: number; recentCount: number }, now: number): NodeRuntimeStatus {
    if (tracker.spec.fixedStatus === 'FROZEN') return 'FROZEN';
    if (tracker.spec.id === 'policy_risk_oms') {
      if (!this.externalBackendConfigured) return 'UNAVAILABLE';
      if (!this.externalBackendOnline) return 'DEGRADED';
    }
    if (tracker.explicitStatus === 'UNAVAILABLE' || tracker.explicitStatus === 'DEGRADED' || tracker.explicitStatus === 'STALE') {
      return tracker.explicitStatus;
    }
    if (tracker.lastActiveAt === null) return 'IDLE';
    const age = now - tracker.lastActiveAt;
    if (stats.recentCount > 0 && stats.recentErrors > 0 && stats.recentErrors / stats.recentCount >= 0.35) {
      return 'DEGRADED';
    }
    if (age <= IDLE_AFTER_MS) return 'LIVE';
    if (age <= STALE_AFTER_MS) return 'IDLE';
    return 'STALE';
  }

  getSnapshot(): TopologySnapshot {
    const now = Date.now();
    const nodes: TopologyNodeMetrics[] = [];
    const nodeStatusMap = new Map<string, NodeRuntimeStatus>();

    for (const tracker of this.nodes.values()) {
      const stats = this.pruneAndSummarize(tracker.window, now);
      const status = this.computeNodeStatus(tracker, stats, now);
      nodeStatusMap.set(tracker.spec.id, status);
      nodes.push({
        id: tracker.spec.id,
        labelZh: tracker.spec.labelZh,
        labelEn: tracker.spec.labelEn,
        layer: tracker.spec.layer,
        col: tracker.spec.col,
        row: tracker.spec.row,
        sourceRef: tracker.spec.sourceRef,
        descriptionZh: tracker.spec.descriptionZh,
        descriptionEn: tracker.spec.descriptionEn,
        governanceNote: tracker.spec.governanceNote,
        status,
        eventsPerSec: status === 'FROZEN' || status === 'UNAVAILABLE' ? 0 : stats.eventsPerSec,
        avgLatencyMs: stats.avgLatencyMs,
        p95LatencyMs: stats.p95LatencyMs,
        queueDepth: tracker.queueDepth,
        lastActiveAt: tracker.lastActiveAt,
        successCount: tracker.successCount,
        errorCount: tracker.errorCount,
        lastDetail: tracker.lastDetail,
      });
    }

    const edges: TopologyEdgeMetrics[] = [];
    for (const tracker of this.edges.values()) {
      const stats = this.pruneAndSummarize(tracker.window, now);
      const fromStatus = nodeStatusMap.get(tracker.spec.from) ?? 'IDLE';
      const toStatus = nodeStatusMap.get(tracker.spec.to) ?? 'IDLE';
      let status: NodeRuntimeStatus = 'IDLE';
      if (tracker.spec.isolated && !this.externalBackendConfigured) {
        status = 'UNAVAILABLE';
      } else if (fromStatus === 'FROZEN' || toStatus === 'FROZEN') {
        status = 'FROZEN';
      } else if (fromStatus === 'UNAVAILABLE' || toStatus === 'UNAVAILABLE') {
        status = 'UNAVAILABLE';
      } else if (tracker.lastActiveAt !== null) {
        const age = now - tracker.lastActiveAt;
        if (stats.recentErrors > 0 && stats.recentCount > 0 && stats.recentErrors / stats.recentCount >= 0.35) {
          status = 'DEGRADED';
        } else if (age <= IDLE_AFTER_MS) {
          status = 'LIVE';
        } else if (age <= STALE_AFTER_MS) {
          status = 'IDLE';
        } else {
          status = 'STALE';
        }
      }

      edges.push({
        id: tracker.spec.id,
        from: tracker.spec.from,
        to: tracker.spec.to,
        labelZh: tracker.spec.labelZh,
        labelEn: tracker.spec.labelEn,
        protocol: tracker.spec.protocol,
        isolated: Boolean(tracker.spec.isolated && !this.externalBackendConfigured),
        status,
        eventsPerSec: status === 'UNAVAILABLE' || status === 'FROZEN' ? 0 : stats.eventsPerSec,
        avgLatencyMs: stats.avgLatencyMs,
        lastActiveAt: tracker.lastActiveAt,
        totalEvents: tracker.totalEvents,
        errorCount: tracker.errorCount,
      });
    }

    return {
      ts: now,
      runtimeMode: 'LIVE_NODE_SERVER',
      externalBackendConfigured: this.externalBackendConfigured,
      nodes,
      edges,
      recentEvents: this.recentEvents.slice(-30).reverse(),
    };
  }
}

export const telemetryBus = new SystemTelemetryBus();
