import React, { useCallback, useEffect, useState } from 'react';
import { RefreshCw } from 'lucide-react';

import { NO_DATA, shortHash } from '../../utils/researchObjects';
import {
  fetchResearchDiagnosticsOverview,
  fetchResearchPboDiagnostics,
  fetchStatArbScreen,
  type PboDiagnosticsPayload,
  type ResearchDiagnosticsOverview,
  type StatArbScreenPayload,
} from '../../utils/researchDiagnostics';
import { Panel } from '../ui/Panel';
import { Readout, ReadoutItem } from '../ui/Readout';
import { Tag, type TagTone } from '../ui/Tag';

type DiagTab = 'pbo_funding' | 'stat_arb' | 'benchmark';

const fmtNum = (val: number | null | undefined, digits = 3): string =>
  typeof val === 'number' && Number.isFinite(val) ? val.toFixed(digits) : NO_DATA;

const fmtPct = (val: number | null | undefined, digits = 1): string =>
  typeof val === 'number' && Number.isFinite(val) ? `${(val * 100).toFixed(digits)}%` : NO_DATA;

const fundingTone = (status: string | null | undefined): TagTone => {
  if (status === 'COMPLETE') return 'up';
  if (status === 'PARTIAL_MISSING' || status === 'NO_FUNDING_DATA') return 'warn';
  return 'neutral';
};

const pboTone = (payload: PboDiagnosticsPayload | null | undefined): TagTone => {
  if (!payload || payload.status !== 'EVALUATED' || payload.pbo == null) return 'neutral';
  return payload.pbo < 0.5 ? 'up' : 'warn';
};

/**
 * Read-only research diagnostics module (Phase 2 productization):
 * - CSCV PBO & Funding Coverage Diagnostics
 * - Statistical Arbitrage Read-Only Pair Screen
 * - Non-Frozen Financial AI Benchmark (FREEZE-2026-11-05)
 *
 * Strictly exploratory (authorizes_orders = false); missing values render as "--".
 */
export const ResearchDiagnosticsPanel: React.FC<{ initialTab?: DiagTab }> = ({ initialTab = 'pbo_funding' }) => {
  const [tab, setTab] = useState<DiagTab>(initialTab);
  const [overview, setOverview] = useState<ResearchDiagnosticsOverview | null>(null);
  const [pboDetail, setPboDetail] = useState<PboDiagnosticsPayload | null>(null);
  const [statArb, setStatArb] = useState<StatArbScreenPayload | null>(null);
  const [loading, setLoading] = useState(false);
  const [screening, setScreening] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const loadOverview = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [ov, pbo] = await Promise.all([
        fetchResearchDiagnosticsOverview(),
        fetchResearchPboDiagnostics(),
      ]);
      setOverview(ov);
      setPboDetail(pbo);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setLoading(false);
    }
  }, []);

  const runScreen = useCallback(async () => {
    setScreening(true);
    setError(null);
    try {
      const res = await fetchStatArbScreen();
      setStatArb(res);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setScreening(false);
    }
  }, []);

  useEffect(() => {
    void loadOverview();
  }, [loadOverview]);

  const activePbo = pboDetail ?? overview?.pbo_summary ?? null;
  const fundingRuns = overview?.funding_diagnostics_runs ?? [];
  const alphaModels = overview?.non_frozen_ai_benchmark.return_alpha_models ?? [];
  const riskModels = overview?.non_frozen_ai_benchmark.risk_volatility_models ?? [];

  const tabs = (
    <div className="flex flex-wrap items-center gap-1.5" role="tablist" aria-label="研究诊断与基准视图">
      <button
        type="button"
        role="tab"
        aria-selected={tab === 'pbo_funding'}
        className={`sf-btn sf-btn-sm ${tab === 'pbo_funding' ? 'sf-btn-action' : 'sf-btn-secondary'}`}
        onClick={() => setTab('pbo_funding')}
      >
        PBO / Funding 诊断
      </button>
      <button
        type="button"
        role="tab"
        aria-selected={tab === 'stat_arb'}
        className={`sf-btn sf-btn-sm ${tab === 'stat_arb' ? 'sf-btn-action' : 'sf-btn-secondary'}`}
        onClick={() => setTab('stat_arb')}
      >
        Stat-Arb 协整筛查
      </button>
      <button
        type="button"
        role="tab"
        aria-selected={tab === 'benchmark'}
        className={`sf-btn sf-btn-sm ${tab === 'benchmark' ? 'sf-btn-action' : 'sf-btn-secondary'}`}
        onClick={() => setTab('benchmark')}
      >
        非冻结 AI 基准
      </button>
      <button
        type="button"
        onClick={() => void loadOverview()}
        disabled={loading}
        className="sf-btn sf-btn-sm sf-btn-secondary"
        title="刷新只读诊断"
      >
        <RefreshCw className={`w-3.5 h-3.5 ${loading ? 'motion-safe:animate-spin' : ''}`} aria-hidden="true" />
      </button>
    </div>
  );

  return (
    <Panel
      title="研究诊断与多范式基准对照"
      meta="只读探索视图：展示 CSCV PBO、Funding 覆盖诊断、Stat-Arb 协整筛查与非冻结 AI 基准（FREEZE-2026-11-05；不授权下单）。"
      badge={<Tag tone="sim">EXPLORATORY</Tag>}
      actions={tabs}
      className="sf-tabs-inline min-w-0"
      marks
    >
      {error && (
        <div className="sf-notice mb-4" data-tone="down" role="alert">
          <span className="min-w-0 break-words">诊断读取失败：{error}</span>
        </div>
      )}

      {tab === 'pbo_funding' && (
        <div className="space-y-5">
          <Readout label="CSCV PBO 与运行诊断">
            <ReadoutItem
              lead
              label="CSCV PBO"
              value={activePbo?.status === 'EVALUATED' ? fmtPct(activePbo.pbo, 1) : NO_DATA}
              tone={activePbo?.status === 'EVALUATED' ? undefined : 'muted'}
              note={activePbo ? `${activePbo.status} · ${activePbo.n_configs} 配置` : NO_DATA}
            />
            <ReadoutItem
              label="对齐周期数"
              value={activePbo?.aligned_periods ? activePbo.aligned_periods : NO_DATA}
              tone={activePbo?.aligned_periods ? undefined : 'muted'}
              note={`分块 n_blocks=${activePbo?.n_blocks ?? NO_DATA}`}
            />
            <ReadoutItem
              label="已扫运行 / Funding 诊断"
              value={overview ? `${overview.completed_runs_scanned} / ${fundingRuns.length}` : NO_DATA}
              tone={overview ? undefined : 'muted'}
              note={overview?.capabilities.cpcv_available ? 'CPCV & Post-test Embargo 就绪' : NO_DATA}
            />
          </Readout>

          <div className="flex flex-wrap items-center gap-2 text-[13px] text-ink-3">
            <span>PBO 状态：</span>
            <Tag tone={pboTone(activePbo)}>{activePbo?.status ?? NO_DATA}</Tag>
            {activePbo?.reason && <code className="font-code text-[12px] text-ink-4">{activePbo.reason}</code>}
          </div>

          {fundingRuns.length === 0 ? (
            <p className="sf-empty text-left">当前工作区尚无附带 funding_diagnostics 的已完成周度或模型运行记录。</p>
          ) : (
            <div className="overflow-x-auto border-t border-line pt-3">
              <table className="w-full text-left border-collapse text-[13px]">
                <thead>
                  <tr className="border-b border-line text-ink-4 font-code text-[12px]">
                    <th className="py-2 pr-3 font-normal">记录</th>
                    <th className="py-2 pr-3 font-normal">Funding 状态</th>
                    <th className="py-2 pr-3 font-normal">覆盖率</th>
                    <th className="py-2 pr-3 font-normal">静默填零</th>
                    <th className="py-2 pr-3 font-normal">观测周期 (h)</th>
                    <th className="py-2 font-normal">quality_report_hash</th>
                  </tr>
                </thead>
                <tbody>
                  {fundingRuns.map(row => (
                    <tr key={row.record_id} className="border-b border-line/60 text-ink-2">
                      <td className="py-2 pr-3 font-code text-[12px]">{row.record_id}</td>
                      <td className="py-2 pr-3">
                        <Tag tone={fundingTone(row.status)}>{row.status ?? NO_DATA}</Tag>
                      </td>
                      <td className="py-2 pr-3 font-code tabular-nums">{fmtPct(row.coverage_ratio, 1)}</td>
                      <td className="py-2 pr-3">
                        <Tag tone={row.has_silent_zero_fallback ? 'warn' : 'neutral'}>
                          {row.has_silent_zero_fallback == null
                            ? NO_DATA
                            : row.has_silent_zero_fallback
                              ? 'YES'
                              : 'NO'}
                        </Tag>
                      </td>
                      <td className="py-2 pr-3 font-code text-[12px]">
                        {row.observed_intervals_hours.length > 0 ? row.observed_intervals_hours.join(', ') : NO_DATA}
                      </td>
                      <td className="py-2 font-code text-[12px] text-ink-4">
                        {row.quality_report_hash ? shortHash(row.quality_report_hash) : NO_DATA}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      )}

      {tab === 'stat_arb' && (
        <div className="space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="text-[13px] text-ink-3">
              只读扫描本地 <code className="font-code text-[12px]">perp_daily.db</code>（Engle-Granger + KPSS + OU 半衰期 + 滚动稳定性；引擎{' '}
              <code className="font-code text-[12px]">{overview?.capabilities.stat_arb_portfolio_engine ?? 'stat_arb_portfolio/1'}</code>）。
            </div>
            <button
              type="button"
              onClick={() => void runScreen()}
              disabled={screening}
              className="sf-btn sf-btn-sm sf-btn-action"
            >
              {screening ? '筛查中…' : '运行只读协整筛查'}
            </button>
          </div>

          {statArb && (
            <Readout label="协整筛查摘要">
              <ReadoutItem lead label="状态" value={statArb.status} />
              <ReadoutItem label="扫描标的数" value={statArb.symbols_scanned} />
              <ReadoutItem label="入选候选对" value={statArb.candidates.length} />
            </Readout>
          )}

          {!statArb ? (
            <p className="sf-empty text-left">点击「运行只读协整筛查」按需扫描本地研究库（不会写入数据库或触发下单）。</p>
          ) : statArb.candidates.length === 0 ? (
            <p className="sf-empty text-left">
              状态 <code className="font-code text-[12px]">{statArb.status}</code>：当前窗口未检出满足 5% 协整与半衰期约束的候选对。
            </p>
          ) : (
            <div className="overflow-x-auto border-t border-line pt-3">
              <table className="w-full text-left border-collapse text-[13px]">
                <thead>
                  <tr className="border-b border-line text-ink-4 font-code text-[12px]">
                    <th className="py-2 pr-3 font-normal">配对</th>
                    <th className="py-2 pr-3 font-normal">OLS β</th>
                    <th className="py-2 pr-3 font-normal">ADF t 值</th>
                    <th className="py-2 pr-3 font-normal">OU 半衰期 (d)</th>
                    <th className="py-2 pr-3 font-normal">KPSS</th>
                    <th className="py-2 font-normal">滚动稳定性</th>
                  </tr>
                </thead>
                <tbody>
                  {statArb.candidates.map(c => (
                    <tr key={c.pair_id} className="border-b border-line/60 text-ink-2">
                      <td className="py-2 pr-3 font-code text-[12px]">{c.pair_id}</td>
                      <td className="py-2 pr-3 font-code tabular-nums">{fmtNum(c.hedge_ratio, 3)}</td>
                      <td className="py-2 pr-3 font-code tabular-nums">{fmtNum(c.adf_statistic, 3)}</td>
                      <td className="py-2 pr-3 font-code tabular-nums">{fmtNum(c.half_life, 2)}</td>
                      <td className="py-2 pr-3">
                        <Tag tone={c.kpss_stationary_5pct ? 'up' : 'warn'}>
                          {c.kpss_stationary_5pct ? 'STATIONARY' : 'REJECTED'}
                        </Tag>
                      </td>
                      <td className="py-2">
                        <Tag tone={c.rolling_status === 'STABLE' ? 'up' : 'warn'}>
                          {c.rolling_status ?? NO_DATA}
                        </Tag>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      )}

      {tab === 'benchmark' && (
        <div className="space-y-5">
          <div className="flex flex-wrap items-center gap-2 text-[13px] text-ink-3">
            <span>冻结策略：</span>
            <Tag tone="tide">{overview?.freeze_policy ?? 'FREEZE-2026-11-05'}</Tag>
            <span>允许家族：</span>
            <code className="font-code text-[12px] text-ink-2">
              {(overview?.capabilities.non_frozen_ai_families ?? ['weekly_ml_factor', 'deep_sequence_torch', 'har_rv_volatility']).join(' · ')}
            </code>
          </div>

          <div className="border-t border-line pt-3">
            <h4 className="text-[14px] font-medium text-ink mb-2">收益/因子模型（RETURN_ALPHA_FORECAST）</h4>
            {alphaModels.length === 0 ? (
              <p className="sf-empty text-left">尚无已完成的非冻结周频 ML 因子或深度序列运行结果。</p>
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full text-left border-collapse text-[13px]">
                  <thead>
                    <tr className="border-b border-line text-ink-4 font-code text-[12px]">
                      <th className="py-2 pr-3 font-normal">模型</th>
                      <th className="py-2 pr-3 font-normal">家族</th>
                      <th className="py-2 pr-3 font-normal">Rank IC</th>
                      <th className="py-2 pr-3 font-normal">年化 Sharpe</th>
                      <th className="py-2 pr-3 font-normal">总收益</th>
                      <th className="py-2 pr-3 font-normal">DSR</th>
                      <th className="py-2 font-normal">优于朴素基线</th>
                    </tr>
                  </thead>
                  <tbody>
                    {alphaModels.map(m => (
                      <tr key={`${m.family}:${m.record_id ?? m.model_label}`} className="border-b border-line/60 text-ink-2">
                        <td className="py-2 pr-3">{m.model_label}</td>
                        <td className="py-2 pr-3 font-code text-[12px]">{m.family}</td>
                        <td className="py-2 pr-3 font-code tabular-nums">{fmtNum(m.rank_ic, 4)}</td>
                        <td className="py-2 pr-3 font-code tabular-nums">{fmtNum(m.sharpe_annualized, 3)}</td>
                        <td className="py-2 pr-3 font-code tabular-nums">{fmtPct(m.total_return, 2)}</td>
                        <td className="py-2 pr-3">
                          <Tag tone={m.dsr_evaluated ? 'up' : 'neutral'}>{m.dsr_evaluated ? 'EVALUATED' : 'NOT_RUN'}</Tag>
                        </td>
                        <td className="py-2">
                          <Tag tone={m.beats_naive_baseline === true ? 'up' : m.beats_naive_baseline === false ? 'warn' : 'neutral'}>
                            {m.beats_naive_baseline == null ? NO_DATA : m.beats_naive_baseline ? 'YES' : 'NO'}
                          </Tag>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>

          <div className="border-t border-line pt-3">
            <h4 className="text-[14px] font-medium text-ink mb-2">波动率风险模型（RISK_VOLATILITY_FORECAST，与收益指标严格隔离）</h4>
            {riskModels.length === 0 ? (
              <p className="sf-empty text-left">尚无落盘的 HAR-RV 基准快照（离线可通过 ai_model_benchmark.evaluate_har_rv_benchmark 生成）。</p>
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full text-left border-collapse text-[13px]">
                  <thead>
                    <tr className="border-b border-line text-ink-4 font-code text-[12px]">
                      <th className="py-2 pr-3 font-normal">模型</th>
                      <th className="py-2 pr-3 font-normal">OOS 期数</th>
                      <th className="py-2 pr-3 font-normal">QLIKE (HAR)</th>
                      <th className="py-2 pr-3 font-normal">QLIKE (Naive)</th>
                      <th className="py-2 pr-3 font-normal">DM t 值</th>
                      <th className="py-2 font-normal">三时间因果</th>
                    </tr>
                  </thead>
                  <tbody>
                    {riskModels.map(m => (
                      <tr key={`${m.family}:${m.record_id ?? m.model_label}`} className="border-b border-line/60 text-ink-2">
                        <td className="py-2 pr-3">{m.model_label}</td>
                        <td className="py-2 pr-3 font-code tabular-nums">{m.oos_periods}</td>
                        <td className="py-2 pr-3 font-code tabular-nums">{fmtNum(m.qlike_har, 4)}</td>
                        <td className="py-2 pr-3 font-code tabular-nums">{fmtNum(m.qlike_naive, 4)}</td>
                        <td className="py-2 pr-3 font-code tabular-nums">{fmtNum(m.dm_qlike_har_vs_naive, 3)}</td>
                        <td className="py-2">
                          <Tag tone={m.time_hygiene_valid ? 'up' : 'warn'}>
                            {m.time_hygiene_valid == null ? NO_DATA : m.time_hygiene_valid ? 'VALID' : 'VIOLATION'}
                          </Tag>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        </div>
      )}
    </Panel>
  );
};
