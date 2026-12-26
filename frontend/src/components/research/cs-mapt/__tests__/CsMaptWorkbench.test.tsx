import React from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { describe, expect, it } from 'vitest';

import { FactorAttributionBarsSvg, MultiEquitySvg, SensitivityHeatmapSvg } from '../CsMaptCharts';
import { CsFactorLabPanel } from '../CsFactorLabPanel';
import { CsMaptCompareView } from '../CsMaptCompareView';
import { CsMaptResultsView } from '../CsMaptResultsView';
import { CsMaptStrategyHub } from '../CsMaptStrategyHub';
import { CsMaptStrategyWorkbench } from '../CsMaptStrategyWorkbench';
import { EvtFusionCanvasPanel } from '../EvtFusionCanvasPanel';
import { IntraSignalCanvasPanel } from '../IntraSignalCanvasPanel';
import {
  checkCompareCompatibility,
  computeTrialBudget,
  isAuthorizedForMode,
  resolveDataOrigin,
} from '../csMaptDomainMeta';
import { setLocale } from '../../../../i18n';

describe('CS-MAPT Strategy Research Terminal UI (Phase U3)', () => {
  it('renders the compact 4-strategy asset matrix, relationship SVG, and 4-part budget', () => {
    setLocale('zh-CN');
    const html = renderToStaticMarkup(
      <CsMaptStrategyHub onSelectStrategy={() => {}} onOpenClassicToolbox={() => {}} />,
    );
    expect(html).toContain('divergence_reversal');
    expect(html).toContain('CS-MAPT-CS');
    expect(html).toContain('CS-MAPT-INTRA');
    expect(html).toContain('CS-MAPT-EVT');
    expect(html).toContain('研究专用 · 严禁实盘');
    expect(html).toContain('2026-12-01');
    expect(html).toContain('hub-strategy-matrix');
    expect(html).toContain('data-testid="hub-svg-hover-bar"');
    expect(html).toContain('L3 正式回放证据绑定');
    // Fail-closed: when catalog is not yet loaded, NEVER fabricate 0/30 or L2_READY
    expect(html).toContain('未获取后端授权（不默认显示 0）');
    expect(html).toContain('待后端核验（未连接）');
    expect(html).not.toContain('L2 数据就绪 · L3 阻塞');
  });

  it('renders 3-column terminal shell with 4 primary views and 3 drawers for CS, INTRA, and EVT', () => {
    setLocale('zh-CN');
    for (const sid of ['CS-MAPT-CS', 'CS-MAPT-INTRA', 'CS-MAPT-EVT'] as const) {
      const html = renderToStaticMarkup(<CsMaptStrategyWorkbench strategyId={sid} onBack={() => {}} />);
      expect(html).toContain(sid);
      expect(html).toContain('研究专用 · 严禁实盘');
      expect(html).toContain('data-testid="wb-three-column-layout"');
      expect(html).toContain('data-testid="wb-right-console"');
      expect(html).toContain('data-testid="console-five-statuses"');
      expect(html).toContain('1. 配置摘要');
      expect(html).toContain('2. 执行门禁（五项独立）');
      expect(html).toContain('3. 主要操作');
      for (const tabId of ['config', 'results', 'compare', 'theory']) {
        expect(html).toContain(`data-testid="wb-tab-${tabId}"`);
      }
      for (const d of ['drafts', 'queue', 'approval']) {
        expect(html).toContain(`data-testid="open-drawer-${d}"`);
      }
      // Unauthorized launch button MUST be disabled by default
      expect(html).toContain('data-testid="console-launch-btn"');
      expect(html).toContain('未获授权（禁止运行）');
    }
  });

  it('strictly isolates CS factor versions: current cs_mapt_cs_runner/v1 shows 未验证 and blocks hysteresis overlap', () => {
    setLocale('zh-CN');
    const html = renderToStaticMarkup(
      <CsFactorLabPanel
        params={{
          'cs.factors.enabled': ['F1', 'F6', 'F7'],
          'cs.factors.weights': { F1: 0.5, F6: 0.25, F7: 0.25 },
          'cs.model_family': 'CUSTOM_WEIGHTED',
          'cs.portfolio_variant': 'LS',
          'universe.pool': 'fixed_20',
          'cs.selection.entry_quantile': 0.3,
          'cs.selection.retain_quantile': 0.6, // triggers 2 * ceil(0.6*20) = 24 > 20 overlap error
        }}
        paramMap={new Map()}
        derivedValues={{}}
        onUpdateParam={() => {}}
        onJumpToHistoricalEvidence={() => {}}
      />,
    );
    expect(html).toContain('cs_mapt_cs_runner/v1');
    expect(html).toContain('multiscale_hourly/4');
    expect(html).toContain('未验证');
    expect(html).toContain('data-testid="cs-hysteresis-overlap-error"');
    expect(html).toContain('多空持仓保留带重叠（已硬阻断提交）');
  });

  it('renders INTRA variant-accurate stages and teaching-isolated state machine', () => {
    const html = renderToStaticMarkup(
      <IntraSignalCanvasPanel
        params={{ 'intra.model': 'CSMOM', 'intra.holding_horizon_hours': 24 }}
        onUpdateParam={() => {}}
        onJumpToGroup={() => {}}
      />,
    );
    expect(html).toContain('本变体未调用');
    expect(html).toContain('本变体跳过');
    expect(html).toContain('教学示意 · 严禁混同实盘行情');
  });

  it('renders EVT 5-concept separation and warns when basic fusion has advanced modules off', () => {
    const html = renderToStaticMarkup(
      <EvtFusionCanvasPanel
        mode="L2"
        params={{
          'evt.fusion.cs_risk_share': 0.6,
          'capital.initial_usdt': 100000,
          'risk.portfolio_es_budget': 0.03,
          'evt.tail.single_symbol_es_budget': 0.01,
          'evt.tail.max_leverage_cap': 1.0,
          'evt.tail.enable_evt_sizing': false,
          'evt.prob.enable_probability_gate': false,
          'evt.fusion.enable_kelly': false,
          'evt.fusion.enable_regime_switch': false,
        }}
        onUpdateParam={() => {}}
        onModeChange={() => {}}
        onJumpToGroup={() => {}}
      />,
    );
    expect(html).toContain('data-testid="evt-basic-fusion-notice"');
    expect(html).toContain('data-testid="evt-five-concepts-card"');
    expect(html).toContain('data-testid="evt-module-status-matrix"');
    expect(html).toContain('未参与当前计算');
  });

  it('enforces L1 no-equity-curve isolation and INTRA honest K-line unavailable disclosure in Results', () => {
    const l1Html = renderToStaticMarkup(
      <CsMaptResultsView
        strategyId="CS-MAPT-CS"
        runsList={[]}
        selectedRun={{
          record_id: 'L1-SYNTH-01',
          kind: 'cs_mapt_cs',
          strategy_id: 'CS-MAPT-CS',
          name: 'L1 Stats Check',
          mode: 'L1',
          status: 'DONE',
          state: 'DONE',
          spec_sha256: 'a'.repeat(64),
          spec_sha256_short: 'aaaaaaaa',
          submitted_by: 'test',
          submitted_at: '2026-12-22T00:00:00Z',
          decided_by: 'test',
          decided_at: '2026-12-22T00:00:00Z',
          trials: 1,
          spec: { strategy_id: 'CS-MAPT-CS', mode: 'L1', params: {} },
          result: { factor_stats: { factors: { F1: { ic_168h: 0.04, rank_ic_168h: 0.03 } } } },
        }}
        tradesPage={null}
        tradeSymbolFilter=""
        onSelectRun={() => {}}
        onTradeSymbolFilterChange={() => {}}
        onReloadTrades={() => {}}
        onCloneRunAsDraft={() => {}}
        onOpenQueueDrawer={() => {}}
      />,
    );
    expect(l1Html).toContain('data-testid="results-mode-l1-factors"');
    expect(l1Html).not.toContain('策略净值曲线');

    const intraHtml = renderToStaticMarkup(
      <CsMaptResultsView
        strategyId="CS-MAPT-INTRA"
        runsList={[]}
        selectedRun={{
          record_id: 'INTRA-SYNTH-01',
          kind: 'cs_mapt_intra',
          strategy_id: 'CS-MAPT-INTRA',
          name: 'INTRA L2',
          mode: 'L2',
          status: 'DONE',
          state: 'DONE',
          spec_sha256: 'b'.repeat(64),
          spec_sha256_short: 'bbbbbbbb',
          submitted_by: 'test',
          submitted_at: '2026-12-22T00:00:00Z',
          decided_by: 'test',
          decided_at: '2026-12-22T00:00:00Z',
          trials: 1,
          spec: { strategy_id: 'CS-MAPT-INTRA', mode: 'L2', params: {} },
          result: {
            summary: { total_return: 0.05, sharpe: 0.9, max_drawdown: 0.04 },
            equity_curve: [
              { timestamp_ms: 1700000000000, equity: 100000, drawdown: 0 },
              { timestamp_ms: 1700086400000, equity: 105000, drawdown: 0.02 },
            ],
            diagnostics: { funnel: { signals: 12 }, exit_counts: { TP_RR: 7, STOP: 5 } },
          },
        }}
        tradesPage={null}
        tradeSymbolFilter=""
        onSelectRun={() => {}}
        onTradeSymbolFilterChange={() => {}}
        onReloadTrades={() => {}}
        onCloneRunAsDraft={() => {}}
        onOpenQueueDrawer={() => {}}
      />,
    );
    expect(intraHtml).toContain('data-testid="intra-kline-overlay-unavailable"');
    expect(intraHtml).toContain('K 线价值区与结构锚点叠加不可用');
  });

  it('computes 4-part trial budget, mode auth checks, and strict same-contract compare guards', () => {
    const unsignedBudget = computeTrialBudget({
      status: 'MISSING',
      grant_present: false,
      grant_path: 'docs/governance/cs_mapt_workbench_l2_owner.json',
      owner: null,
      max_trials: 30,
      used_trials: 0,
      remaining_trials: 0,
      live_eligible: false,
      authorizes_orders: false,
    });
    expect(unsignedBudget.plannedCap).toBe(30);
    expect(unsignedBudget.effectiveAuthorized).toBe(0);
    expect(unsignedBudget.availableTrials).toBe(0);

    const l3Check = isAuthorizedForMode(
      {
        status: 'ACTIVE',
        grant_present: true,
        grant_path: 'p',
        owner: 'owner',
        remaining_trials: 10,
        live_eligible: false,
        authorizes_orders: false,
      },
      'L3',
    );
    expect(l3Check.allowed).toBe(false);

    const compatMismatch = checkCompareCompatibility([
      { record_id: 'r1', strategy_id: 'CS-MAPT-CS', mode: 'L2', diffs_vs_first: [] },
      {
        record_id: 'r2',
        strategy_id: 'CS-MAPT-CS',
        mode: 'L2',
        diffs_vs_first: [{ param_id: 'cost.taker_bps', before: 5, after: 10 }],
      },
    ]);
    expect(compatMismatch.sameContract).toBe(false);
    expect(compatMismatch.economicRankingAllowed).toBe(false);

    const compareHtml = renderToStaticMarkup(
      <CsMaptCompareView
        strategyId="CS-MAPT-CS"
        params={{}}
        eligibleParams={[]}
        runsList={[]}
        selectedRun={null}
        gridEnabled={false}
        axis1Param=""
        axis1Vals=""
        axis2Param=""
        axis2Vals=""
        gridPointsCount={0}
        onGridEnabledChange={() => {}}
        onAxis1ParamChange={() => {}}
        onAxis1ValsChange={() => {}}
        onAxis2ParamChange={() => {}}
        onAxis2ValsChange={() => {}}
        onOpenApprovalForGrid={() => {}}
        compareBasket={[]}
        compareResult={{
          schema_version: '1.0',
          runs: [
            {
              record_id: 'r1',
              kind: 'cs_mapt_cs',
              strategy_id: 'CS-MAPT-CS',
              name: 'Run A',
              mode: 'L2',
              state: 'DONE',
              spec_sha256: 'a'.repeat(64),
              summary: { total_return: 0.1, sharpe: 1.0, max_drawdown: 0.05 },
              diffs_vs_first: [],
            },
            {
              record_id: 'r2',
              kind: 'cs_mapt_cs',
              strategy_id: 'CS-MAPT-CS',
              name: 'Run B',
              mode: 'L1',
              state: 'DONE',
              spec_sha256: 'b'.repeat(64),
              summary: {},
              diffs_vs_first: [],
            },
          ],
          series: [],
        }}
        busy={false}
        onToggleCompareBasket={() => {}}
        onRunCompare={() => {}}
        onClonePointAsDraft={() => {}}
      />,
    );
    expect(compareHtml).toContain('data-testid="compare-contract-mismatch-banner"');
  });

  it('renders upgraded charts honestly for real data, empty states, and baseline cell markers', () => {
    const emptyEq = renderToStaticMarkup(<MultiEquitySvg series={[]} emptyText="NO_EQUITY_YET" />);
    expect(emptyEq).toContain('NO_EQUITY_YET');

    const realEq = renderToStaticMarkup(
      <MultiEquitySvg
        series={[
          {
            id: 'run1',
            label: 'CS Baseline',
            color: '#0462d3',
            points: [
              { timestamp_ms: 1700000000000, equity: 100000, drawdown: 0 },
              { timestamp_ms: 1700086400000, equity: 102500, drawdown: 0.01 },
            ],
          },
        ]}
        showRangeControls
        emptyText="NO_EQUITY_YET"
      />,
    );
    expect(realEq).toContain('<svg');
    expect(realEq).toContain('CS Baseline');
    expect(realEq).toContain('全区间');

    const attrHtml = renderToStaticMarkup(
      <FactorAttributionBarsSvg entries={[['F1', 1250.5], ['F6', -320.25]]} emptyText="EMPTY" />,
    );
    expect(attrHtml).toContain('F1');
    expect(attrHtml).toContain('+1250.50');
    expect(attrHtml).toContain('-320.25');

    const heat2d = renderToStaticMarkup(
      <SensitivityHeatmapSvg
        results={[
          { point: { a: 1, b: 10 }, status: 'DONE', summary: { sharpe: 0.85, total_return: 0.12 } },
          { point: { a: 2, b: 10 }, status: 'DONE', summary: { sharpe: 1.15, total_return: 0.18 } },
          { point: { a: 1, b: 20 }, status: 'FAILED', summary: null },
          { point: { a: 2, b: 20 }, status: 'DONE', summary: { sharpe: 0.95, total_return: 0.14 } },
        ]}
        baselinePoint={{ a: 2, b: 10 }}
        emptyText="NO_GRID"
      />,
    );
    expect(heat2d).toContain('1.150');
    expect(heat2d).toContain('18.00%');
    expect(heat2d).toContain('基线');
    expect(heat2d).toContain('FAILED');
    expect(heat2d).toContain('data-testid="heatmap-color-legend"');
    // Sign-aware color ramp: all positive Sharpe cells MUST NOT be shaded red
    expect(heat2d).not.toContain('rgba(185, 28, 28');
  });

  it('enforces authoritative data_origin provenance, N/A metric boundaries, and synthetic compare isolation', () => {
    setLocale('zh-CN');
    // Must NEVER infer from SYNTH string or unverified claims when provenance proof is missing
    expect(resolveDataOrigin({ data_origin: null, data_provenance: null })).toBe('UNVERIFIED_PROVENANCE');
    expect(resolveDataOrigin({ data_origin: 'REAL_HISTORICAL', data_provenance: null })).toBe('UNVERIFIED_PROVENANCE');
    expect(
      resolveDataOrigin({
        data_provenance: { source: 'SYNTHETIC_ENGINEERING_PANEL', synthetic: true },
      }),
    ).toBe('SYNTHETIC_ENGINEERING');
    expect(
      resolveDataOrigin({
        data_origin: 'REAL_HISTORICAL',
        data_provenance: { source: 'RECOVERED_PARQUET_ROOT', minutes_manifest_sha256: 'abc123', synthetic: false },
      }),
    ).toBe('REAL_HISTORICAL');

    // Synthetic runs are blocked from formal economic ranking even if other contract fields match
    const synthCompare = checkCompareCompatibility([
      {
        record_id: 'r1',
        strategy_id: 'CS-MAPT-CS',
        mode: 'L2',
        data_origin: 'SYNTHETIC_ENGINEERING',
        diffs_vs_first: [],
      },
      {
        record_id: 'r2',
        strategy_id: 'CS-MAPT-CS',
        mode: 'L2',
        data_origin: 'SYNTHETIC_ENGINEERING',
        diffs_vs_first: [],
      },
    ]);
    expect(synthCompare.sameContract).toBe(false);
    expect(synthCompare.economicRankingAllowed).toBe(false);
    expect(synthCompare.mismatchesZh.some(m => m.includes('合成工程验收'))).toBe(true);

    // Results renders synthetic banner, N/A for undefined metrics, and real CS attribution + funding ratio
    const resHtml = renderToStaticMarkup(
      <CsMaptResultsView
        strategyId="CS-MAPT-CS"
        runsList={[]}
        selectedRun={{
          record_id: 'CS-QA-01',
          kind: 'cs_mapt_cs',
          strategy_id: 'CS-MAPT-CS',
          name: 'QA Check',
          mode: 'L2',
          status: 'DONE',
          state: 'DONE',
          data_origin: 'SYNTHETIC_ENGINEERING',
          data_provenance: { source: 'SYNTHETIC_ENGINEERING_PANEL', synthetic: true },
          spec_sha256: 'c'.repeat(64),
          spec_sha256_short: 'cccccccc',
          submitted_by: 'qa',
          submitted_at: '2026-12-22T00:00:00Z',
          decided_by: 'qa',
          decided_at: '2026-12-22T00:00:00Z',
          trials: 1,
          spec: { strategy_id: 'CS-MAPT-CS', mode: 'L2', params: {} },
          result: {
            summary: {
              total_return: 0.05,
              annualized_return: null,
              sharpe: 1.25,
              max_drawdown: 0,
              calmar: null,
              elapsed_days: 14,
            },
            equity_curve: [
              { timestamp_ms: 1700000000000, equity: 100000, drawdown: 0 },
              { timestamp_ms: 1700086400000, equity: 105000, drawdown: 0 },
            ],
            attribution: {
              by_symbol: { BTCUSDT: 420.5, ETHUSDT: -120.25 },
              by_factor: { F1: 300.25 },
              cost_breakdown: { fees_usdt: 45.1, funding_pnl_usdt: -12.3 },
            },
            funding_audit: {
              observed_events_applied: 20,
              proxy_events_applied: 0,
              net_funding_pnl_usdt: -12.3,
            },
          },
        }}
        tradesPage={null}
        tradeSymbolFilter=""
        onSelectRun={() => {}}
        onTradeSymbolFilterChange={() => {}}
        onReloadTrades={() => {}}
        onCloneRunAsDraft={() => {}}
        onOpenQueueDrawer={() => {}}
      />,
    );
    expect(resHtml).toContain('data-testid="results-synthetic-banner"');
    expect(resHtml).toContain('零回撤，Calmar N/A');
    expect(resHtml).toContain('样本不足 30d');
    expect(resHtml).toContain('BTCUSDT');
    expect(resHtml).toContain('100.00%');
  });

  it('converges Phase 1 budget freeze, missing-field fail-closed, L1/EVT anti-bypass, and multiyear provenance', () => {
    setLocale('zh-CN');

    // 1. Missing auth fails closed with null values (never defaults to 0/30/ACTIVE)
    const missing = computeTrialBudget(null);
    expect(missing.authAvailable).toBe(false);
    expect(missing.authActive).toBe(false);
    expect(missing.plannedCap).toBeNull();
    expect(missing.cumulativeUsedTrials).toBeNull();
    expect(missing.effectiveAvailableTrials).toBeNull();

    // 2. Contract ACTIVE + BUDGET_FROZEN (15/30 cumulative, 15 book remaining, 0 effective executable)
    const frozenAuth = {
      status: 'BUDGET_FROZEN',
      contract_status: 'ACTIVE',
      budget_frozen: true,
      budget_freeze: {
        frozen: true,
        reason_code: 'DSR_STOP_GATE_15_TRIALS',
        cumulative_trials_at_freeze: 15,
        path: '/etc/sigforge-governance/research_budget_frozen.json',
      },
      grant_present: true,
      grant_path: 'docs/governance/cs_mapt_workbench_l2_owner.json',
      owner: 'IneffableGS',
      max_trials: 18,
      prior_trials_consumed: 12,
      used_trials: 3,
      cumulative_used_trials: 15,
      total_campaign_cap: 30,
      remaining_trials: 15,
      effective_remaining_trials: 0,
      independent_grants: {
        L1_factor_statistics: { present: true, active: true, status: 'ACTIVE', path: 'l1.json' },
        L1_evt_risk_calibration: { present: true, active: true, status: 'ACTIVE', path: 'evt.json' },
      },
      live_eligible: false,
      authorizes_orders: false,
    };

    const frozenBudget = computeTrialBudget(frozenAuth);
    expect(frozenBudget.authAvailable).toBe(true);
    expect(frozenBudget.contractActive).toBe(true);
    expect(frozenBudget.contractStatus).toBe('ACTIVE');
    expect(frozenBudget.budgetFrozen).toBe(true);
    expect(frozenBudget.authActive).toBe(false);
    expect(frozenBudget.plannedCap).toBe(30);
    expect(frozenBudget.amendmentCap).toBe(18);
    expect(frozenBudget.priorTrialsConsumed).toBe(12);
    expect(frozenBudget.amendmentUsedTrials).toBe(3);
    expect(frozenBudget.cumulativeUsedTrials).toBe(15);
    expect(frozenBudget.bookRemainingTrials).toBe(15);
    expect(frozenBudget.frozenTrials).toBe(15);
    expect(frozenBudget.effectiveAvailableTrials).toBe(0);

    // 3. Budget freeze blocks L2, L1, and L1_RISK_CALIBRATION (independent grants cannot bypass freeze)
    expect(isAuthorizedForMode(frozenAuth, 'L2').allowed).toBe(false);
    expect(isAuthorizedForMode(frozenAuth, 'L2').code).toBe('WORKBENCH_BUDGET_FROZEN');
    expect(isAuthorizedForMode(frozenAuth, 'L1').allowed).toBe(false);
    expect(isAuthorizedForMode(frozenAuth, 'L1').code).toBe('WORKBENCH_BUDGET_FROZEN');
    expect(isAuthorizedForMode(frozenAuth, 'L1_RISK_CALIBRATION').allowed).toBe(false);
    expect(isAuthorizedForMode(frozenAuth, 'L1_RISK_CALIBRATION').code).toBe('WORKBENCH_BUDGET_FROZEN');

    // 4. Multi-year SQLite snapshot provenance resolves as REAL_HISTORICAL
    expect(
      resolveDataOrigin({
        data_origin: 'REAL_HISTORICAL',
        data_provenance: {
          source: 'MULTIYEAR_SQLITE_SNAPSHOT',
          multiyear_manifest_sha256: 'deadbeef1234',
          synthetic: false,
        },
      }),
    ).toBe('REAL_HISTORICAL');

    // 5. Strategy Hub renders consistent frozen banner & budget breakdown when catalog is frozen
    const hubFrozenHtml = renderToStaticMarkup(
      <CsMaptStrategyHub
        onSelectStrategy={() => {}}
        onOpenClassicToolbox={() => {}}
        initialCatalog={{
          schema_version: 'cs_mapt_workbench_catalog/1',
          strategies: [
            {
              strategy_id: 'CS-MAPT-CS',
              kind: 'cs_mapt_cs',
              category: 'CS_MAPT_WORKBENCH',
              name_zh: '截面多因子动量 (CS)',
              name_en: 'CS',
              subtitle_zh: 'CS',
              subtitle_en: 'CS',
              route: '#/models/backtests/CS-MAPT-CS',
              supported_modes: ['L1', 'L2', 'L3'],
              default_mode: 'L2',
              data_status: 'L2_READY_L3_BLOCKED',
              counts: { drafts: 1, records: 12, done: 12 },
              authorizes_orders: false,
              live_eligible: false,
            },
          ],
          authorization: frozenAuth,
          holdout_cutoff_utc: '2026-12-01',
          active_run: null,
          global_readiness: {
            formal_bindings_signed: 0,
            formal_bindings_total: 17,
            engineering_ready_bindings: [],
            external_evidence_blocked_bindings: [],
            owner_gate_bindings: [],
          },
          authorizes_orders: false,
          live_eligible: false,
        }}
      />,
    );
    expect(hubFrozenHtml).toContain('data-testid="hub-budget-frozen-banner"');
    expect(hubFrozenHtml).toContain('研究额度硬冻结');
    expect(hubFrozenHtml).toContain('累计 15/30 · 账面剩 15 · 冻结 15');
  });
});
