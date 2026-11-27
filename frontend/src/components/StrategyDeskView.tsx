import React, { useState } from 'react';
import { AlertTriangle, ChevronDown, ChevronRight, ExternalLink, RefreshCw } from 'lucide-react';

import { useSigForge } from '../context/SigForgeContext';
import { useStrategyDesk } from '../hooks/useStrategyDesk';
import { fmt, verdictLabel } from '../utils/experimental';
import {
  ladderCriteria,
  strategyState,
  type StrategyDetail,
} from '../utils/strategyDesk';
import { useI18n, type MessageKey } from '../i18n';
import { Panel, ScreenHead } from './ui/Panel';
import { Readout, ReadoutItem } from './ui/Readout';
import { Tag, type TagTone } from './ui/Tag';
import { Go } from './ui/Go';
import { ExperimentalTradingView } from './ExperimentalTradingView';
import { strategyHref } from '../utils/researchObjects';

// 策略实盘结果（#/models/strategies）：专注展示策略执行后的实盘/模拟结果、归因与成本；OMS 持仓、风控与监控收口在 OMS 页。

const time = (iso: string | null | undefined) => (iso ? `${iso.replace('T', ' ').slice(0, 16)} UTC` : '--');
const STATE_TONE: Record<string, TagTone> = { in_force: 'up', scheduled: 'neutral', strategy_stopped: 'down', account_stopped: 'down' };
const VERDICT_TONE: Record<string, TagTone> = { PROMOTABLE: 'up', OBSERVING: 'neutral', DEMOTE: 'warn', STOPPED: 'down' };
const pctText = (v: number | null | undefined, d = 2) => (typeof v === 'number' && Number.isFinite(v) ? (v * 100).toFixed(d) : '--');

const RiskLine: React.FC<{ s: StrategyDetail; env: string }> = ({ s, env }) => {
  const { t } = useI18n();
  const lines: string[] = [];
  if (s.exits && (s.exits.environments ?? []).includes(env)) {
    const legs = s.exits.legs === 'short' || s.exits.legs === 'long' || s.exits.legs === 'both' ? s.exits.legs : null;
    lines.push(
      t('desk.strategies.risk.exits', {
        legs: legs ? t(`desk.strategies.risk.legs.${legs}` as MessageKey) : '--',
        stop: s.exits.stop_sigma ?? null,
        take: s.exits.take_sigma ?? null,
        where: (s.exits.exchange_environments ?? []).includes(env) ? t('desk.strategies.risk.exchange') : t('desk.strategies.risk.monitorMode'),
      }),
    );
  }
  if (typeof s.target_annual_vol === 'number') {
    lines.push(
      t('desk.strategies.risk.volTarget', {
        vol: pctText(s.target_annual_vol, 0),
        mult: s.risk_multiplier ?? null,
        cap: s.max_gross_usdt ?? null,
      }),
    );
  } else if (typeof s.gross_cap_usdt === 'number') {
    lines.push(t('desk.strategies.risk.grossCap', { cap: s.gross_cap_usdt }));
  }
  if (s.event) {
    lines.push(
      t('desk.strategies.risk.event', {
        notional: s.event.notional_usdt ?? null,
        max: s.event.max_concurrent ?? null,
        days: s.event.hold_days ?? null,
        lev: s.event.short_leverage ?? null,
        hedge: s.event.hedge_symbol ?? null,
      }),
    );
  }
  if (s.excluded_symbols?.length) lines.push(t('desk.strategies.risk.excluded', { list: s.excluded_symbols.join(', ') }));
  if (s.requires_demo_promotable?.length) {
    const envs = s.requires_demo_promotable.map(e => (e === 'demo' || e === 'mainnet' ? t(`desk.envShort.${e}`) : e)).join(', ');
    lines.push(t('desk.strategies.risk.promotable', { envs }));
  }
  if (!lines.length) return null;
  return (
    <div className="text-[13px] text-ink-3 space-y-0.5">
      <span className="text-ink-4">{t('desk.strategies.risk.title')}：</span>
      {lines.map(l => (
        <div key={l}>{l}</div>
      ))}
    </div>
  );
};

export const StrategyDeskView: React.FC<{ onOpenDetail?: () => void; embedded?: boolean }> = ({
  onOpenDetail: _onOpenDetail,
  embedded = false,
}) => {
  const { t } = useI18n();
  const { environment } = useSigForge();
  const env: 'demo' | 'mainnet' = environment === 'mainnet' ? 'mainnet' : 'demo';
  const desk = useStrategyDesk(env);
  const [expanded, setExpanded] = useState<Record<string, boolean>>({});
  const account = desk.accounts.find(a => a.env === env) ?? null;
  const strategies = (desk.view?.strategies ?? []) as StrategyDetail[];
  const status = account?.status ?? null;
  const drift = desk.view?.rebalance_drift ?? null;
  const toStop = status && Number.isFinite(status.pnl_usdt) && Number.isFinite(status.stop_at_usdt) ? status.pnl_usdt - status.stop_at_usdt : null;
  const inForce = strategies.filter(s => strategyState(s, account).state === 'in_force').length;
  const run = account?.last_unattended_run ?? status?.last_unattended_run ?? null;

  const kpiReadout = (
    <div className="space-y-3">
      {desk.error && (
        <div className="sf-notice" data-tone="down" role="alert">
          <AlertTriangle className="w-4 h-4 shrink-0 mt-0.5" aria-hidden="true" />
          <span className="break-all min-w-0">{t('desk.error', { error: desk.error })}</span>
        </div>
      )}
      <Readout label={t('app.models.strategies')}>
        <ReadoutItem
          lead
          label={t('desk.rail.pnl')}
          value={status ? fmt(status.pnl_usdt) : '--'}
          tone={!status ? 'muted' : status.pnl_usdt > 0 ? 'up' : status.pnl_usdt < 0 ? 'down' : undefined}
          note={status ? t('desk.rail.pnlNote', { stop: fmt(status.stop_at_usdt, 0), left: fmt(toStop) }) : undefined}
        />
        <ReadoutItem
          label={t('desk.rail.inForce')}
          value={desk.view ? inForce : '--'}
          tone={desk.view ? undefined : 'muted'}
          note={desk.view ? t('desk.rail.inForceNote', { n: strategies.length }) : undefined}
        />
        <ReadoutItem
          label={t('desk.rail.lastRebalance')}
          value={run ? run.result : '--'}
          tone={!run ? 'muted' : run.result === 'OK' ? undefined : 'warn'}
          note={run ? time(run.at) : undefined}
        />
        <ReadoutItem
          label={t('desk.rail.drift')}
          value={drift?.has_targets ? `${drift.gross_drift_pct.toFixed(1)}%` : '--'}
          tone={!drift?.has_targets ? 'muted' : drift.threshold_breached ? 'warn' : undefined}
          note={
            drift?.has_targets
              ? t('desk.rail.driftNote', { thresh: drift.threshold_pct.toFixed(0), diff: fmt(drift.total_abs_diff_usdt, 0) })
              : undefined
          }
        />
      </Readout>
    </div>
  );

  return (
    <div className="space-y-6">
      {embedded ? (
        <Panel
          title={t('app.models.desk')}
          marks
          badge={<Tag tone={env === 'mainnet' ? 'down' : 'warn'}>{env === 'mainnet' ? t('header.envMainnet') : t('header.envDemo')}</Tag>}
          actions={
            <>
              <a href="#/trading/execution" className="sf-btn sf-btn-secondary">
                <ExternalLink className="w-3.5 h-3.5" aria-hidden="true" />
                <span>{t('desk.gotoOms')}</span>
              </a>
              <button type="button" onClick={desk.refresh} disabled={desk.loading} className="sf-btn sf-btn-secondary">
                <RefreshCw className={`w-3.5 h-3.5 ${desk.loading ? 'motion-safe:animate-spin' : ''}`} aria-hidden="true" />
                <span>{t('desk.refresh')}</span>
              </button>
            </>
          }
        >
          {kpiReadout}
        </Panel>
      ) : (
        <ScreenHead
          title={t('app.models.strategies')}
          lede={t('desk.lede')}
          actions={
            <>
              <Tag tone={env === 'mainnet' ? 'down' : 'warn'}>{t(`desk.env.${env}`)}</Tag>
              <button type="button" onClick={desk.refresh} disabled={desk.loading} className="sf-btn sf-btn-secondary">
                <RefreshCw className={`w-3.5 h-3.5 ${desk.loading ? 'motion-safe:animate-spin' : ''}`} aria-hidden="true" />
                <span>{t('desk.refresh')}</span>
              </button>
            </>
          }
        >
          {kpiReadout}
        </ScreenHead>
      )}

      {/* Concise Strategy Performance Table */}
      <Panel title={t('desk.strategies.title')} meta={t('desk.strategies.meta')} marks>
        {!strategies.length ? (
          <p className="sf-empty text-left">{t('desk.strategies.empty')}</p>
        ) : (
          <div className="sf-table-scroll">
            <table className="sf-table">
              <thead>
                <tr>
                  <th>{t('desk.strategies.colStrategy')}</th>
                  <th>{t('desk.strategies.colStatus')}</th>
                  <th className="num">{t('desk.strategies.colPnl')}</th>
                  <th className="num">{t('desk.strategies.colExposure')}</th>
                  <th>{t('desk.strategies.colCost')}</th>
                  <th>{t('desk.strategies.colLastAt')}</th>
                  <th className="w-20" />
                </tr>
              </thead>
              <tbody>
                {strategies.map(s => {
                  const st = strategyState(s, account);
                  const criteria = ladderCriteria(s.ladder).filter(c => c.key !== 'weeks' && c.key !== 'events');
                  const cost = s.ladder?.cost ?? null;
                  const verdict = s.ladder?.verdict ?? null;
                  const cumPnl = s.virtual?.cum_pnl_usdt;
                  const pnlTone =
                    typeof cumPnl === 'number' && Number.isFinite(cumPnl)
                      ? cumPnl > 0
                        ? 'text-up'
                        : cumPnl < 0
                        ? 'text-down'
                        : 'text-ink-2'
                      : 'text-ink-4';
                  const isOpen = Boolean(expanded[s.id]);
                  return (
                    <React.Fragment key={s.id}>
                      <tr>
                        <td>
                          <div className="flex flex-wrap items-center gap-1.5">
                            <code className="font-code text-[13px] font-semibold text-ink">{s.rule}</code>
                            {s.kind && <span className="text-[12px] text-ink-3">{t(`desk.strategies.kind.${s.kind}` as MessageKey)}</span>}
                          </div>
                          <div className="text-[12px] text-ink-4">
                            {t('desk.strategies.equity', { equity: fmt(s.equity_usdt, 0), stop: fmt(s.stop_usdt, 0) })}
                          </div>
                        </td>
                        <td>
                          <div className="flex flex-wrap items-center gap-1.5">
                            <Tag tone={STATE_TONE[st.state]}>
                              {t(`desk.strategies.state.${st.state}` as MessageKey, { date: s.active_from ?? null })}
                            </Tag>
                            {verdict && <Tag tone={VERDICT_TONE[verdict] ?? 'neutral'}>{verdictLabel(verdict)}</Tag>}
                          </div>
                        </td>
                        <td className={`num font-semibold ${pnlTone}`}>
                          {s.virtual ? `${fmt(s.virtual.cum_pnl_usdt)} USDT` : '--'}
                        </td>
                        <td className="num text-ink-2">
                          {s.virtual ? `${fmt(s.virtual.gross_usdt)} USDT` : '--'}
                        </td>
                        <td className="text-[12px] text-ink-3">
                          {cost ? (
                            <span>
                              {t('desk.strategies.cost', {
                                fee: fmt(cost.fee_bps_per_side ?? null, 1),
                                slip: fmt(cost.slippage_bps_per_side ?? null, 1),
                                orders: cost.orders ?? null,
                                notional: fmt(cost.notional_usdt ?? null, 0),
                              })}
                            </span>
                          ) : (
                            '--'
                          )}
                        </td>
                        <td className="text-[12px] text-ink-3 whitespace-nowrap">{time(s.virtual?.last_at)}</td>
                        <td>
                          <button
                            type="button"
                            className="sf-btn sf-btn-secondary py-0.5 px-2 text-[12px] inline-flex items-center gap-1"
                            onClick={() => setExpanded(p => ({ ...p, [s.id]: !isOpen }))}
                            aria-expanded={isOpen}
                          >
                            {isOpen ? (
                              <ChevronDown className="w-3.5 h-3.5" aria-hidden="true" />
                            ) : (
                              <ChevronRight className="w-3.5 h-3.5" aria-hidden="true" />
                            )}
                            <span>{t(isOpen ? 'desk.strategies.detailsHide' : 'desk.strategies.detailsShow')}</span>
                          </button>
                        </td>
                      </tr>
                      {isOpen && (
                        <tr>
                          <td colSpan={7} className="bg-inset/40 px-4 py-3">
                            <div className="space-y-2 text-[13px]">
                              {criteria.length > 0 && (
                                <div className="flex flex-wrap gap-1.5">
                                  {criteria.map(c => (
                                    <Tag key={c.key} tone={c.met ? 'up' : 'neutral'}>
                                      {t(`desk.strategies.criteria.${c.key}` as MessageKey)}
                                      {' · '}
                                      {c.met ? t('desk.strategies.met') : t('desk.strategies.notMet')}
                                    </Tag>
                                  ))}
                                </div>
                              )}
                              {s.expectation && (
                                <div className="text-ink-3 [overflow-wrap:anywhere]">
                                  {typeof s.expectation.event_return === 'number'
                                    ? t('desk.strategies.expectationEvent', {
                                        mean: pctText(s.expectation.event_return, 2),
                                        std: pctText(s.expectation.event_std, 1),
                                        source: s.expectation.source ?? '--',
                                      })
                                    : t('desk.strategies.expectation', {
                                        mean: pctText(s.expectation.weekly_return, 3),
                                        std: pctText(s.expectation.weekly_std, 2),
                                        source: s.expectation.source ?? '--',
                                      })}
                                </div>
                              )}
                              {s.evidence && (
                                <div className="text-ink-4 [overflow-wrap:anywhere]">
                                  {t('desk.strategies.evidence')}
                                  <code className="font-code">{s.evidence}</code>
                                </div>
                              )}
                              <RiskLine s={s} env={env} />
                              <div>
                                <Go to={strategyHref(s.rule)}>{t('desk.strategies.researchEvidence')}</Go>
                              </div>
                            </div>
                          </td>
                        </tr>
                      )}
                    </React.Fragment>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </Panel>

      {/* Post-execution strategy runs */}
      <ExperimentalTradingView mode="results" hideEmptyS4 />
    </div>
  );
};
