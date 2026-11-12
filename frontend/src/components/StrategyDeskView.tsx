import React, { useState } from 'react';
import { AlertTriangle, ArrowRight, RefreshCw } from 'lucide-react';

import { useStrategyDesk } from '../hooks/useStrategyDesk';
import { fmt, verdictLabel } from '../utils/experimental';
import {
  BOT_CAPABILITIES,
  automationLoop,
  ladderCriteria,
  stopMechanisms,
  strategyState,
  type CapabilityStatus,
  type StrategyDetail,
} from '../utils/strategyDesk';
import { useI18n, type MessageKey } from '../i18n';
import { CliCommand } from './ui/CliCommand';
import { Panel, ScreenHead } from './ui/Panel';
import { Readout, ReadoutItem } from './ui/Readout';
import { Tag, type TagTone } from './ui/Tag';
import { Go } from './ui/Go';
import { strategyHref } from '../utils/researchObjects';

// 策略运行台（#/models/strategies）：实验交易器在签字风险包络内运行的策略。只读：GET /api/experimental/overview
// 与 /api/experimental/{env}/strategies。这里没有下单、批准、启停或改参数的控件；缺失的数据显示 "--"。

const time = (iso: string | null | undefined) => (iso ? `${iso.replace('T', ' ').slice(0, 16)} UTC` : '--');
const STATE_TONE: Record<string, TagTone> = { in_force: 'up', scheduled: 'neutral', strategy_stopped: 'down', account_stopped: 'down' };
const CAP_TONE: Record<CapabilityStatus, TagTone> = { have: 'up', partial: 'warn', missing: 'neutral', declined: 'neutral' };
const VERDICT_TONE: Record<string, TagTone> = { PROMOTABLE: 'up', OBSERVING: 'neutral', DEMOTE: 'warn', STOPPED: 'down' };
const resultTone = (r: string): TagTone => (r === 'OK' || r === 'ok' ? 'neutral' : r === 'FAILED' || r === 'failed' ? 'down' : 'warn');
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

export const StrategyDeskView: React.FC<{ onOpenDetail?: () => void }> = ({ onOpenDetail }) => {
  const { t } = useI18n();
  const [env, setEnv] = useState<'demo' | 'mainnet'>('mainnet');
  const desk = useStrategyDesk(env);
  const account = desk.accounts.find(a => a.env === env) ?? null;
  const strategies = (desk.view?.strategies ?? []) as StrategyDetail[];
  const status = account?.status ?? null;
  const toStop = status && Number.isFinite(status.pnl_usdt) && Number.isFinite(status.stop_at_usdt) ? status.pnl_usdt - status.stop_at_usdt : null;
  const inForce = strategies.filter(s => strategyState(s, account).state === 'in_force').length;
  const run = account?.last_unattended_run ?? status?.last_unattended_run ?? null;
  const failures = account?.monitor_health?.consecutive_failures ?? null;
  const loop = automationLoop(env, account, desk.view);
  const stops = stopMechanisms(account, desk.scope, strategies, desk.loadedAt);

  const unattendedValue = account?.stop_unattended_file
    ? t('desk.rail.unattendedBroken')
    : env === 'demo' || desk.scope?.mainnet_unattended === true
    ? t('desk.rail.unattendedOn')
    : desk.scope?.mainnet_unattended === false
    ? t('desk.rail.unattendedOff')
    : '--';

  return (
    <div className="space-y-7">
      <ScreenHead
        title={t('desk.title')}
        lede={t('desk.lede')}
        actions={
          <>
            <div className="sf-seg" role="group" aria-label={t('desk.title')}>
              {(['mainnet', 'demo'] as const).map(e => (
                <button key={e} type="button" aria-pressed={env === e} onClick={() => setEnv(e)}>
                  {t(`desk.env.${e}`)}
                </button>
              ))}
            </div>
            <button type="button" onClick={desk.refresh} disabled={desk.loading} className="sf-btn sf-btn-secondary">
              <RefreshCw className={`w-3.5 h-3.5 ${desk.loading ? 'motion-safe:animate-spin' : ''}`} aria-hidden="true" />
              <span>{t('desk.refresh')}</span>
            </button>
          </>
        }
      >
        {desk.error && (
          <div className="sf-notice" data-tone="down" role="alert">
            <AlertTriangle className="w-4 h-4 shrink-0 mt-0.5" aria-hidden="true" />
            <span className="break-all min-w-0">{t('desk.error', { error: desk.error })}</span>
          </div>
        )}
        <Readout
          label={t('desk.title')}
          action={
            onOpenDetail ? (
              <button type="button" onClick={onOpenDetail} className="sf-btn sf-btn-quiet">
                <span>{t('desk.detailLink')}</span>
                <ArrowRight className="w-3.5 h-3.5" aria-hidden="true" />
              </button>
            ) : undefined
          }
        >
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
            label={t('desk.rail.monitor')}
            value={failures === null ? '--' : failures === 0 ? t('desk.rail.monitorOk') : t('desk.rail.monitorFailing', { n: failures })}
            tone={failures === null ? 'muted' : failures === 0 ? undefined : 'warn'}
            note={account?.monitor_health?.last_ok_at ? time(account.monitor_health.last_ok_at) : undefined}
          />
          <ReadoutItem
            label={t('desk.rail.unattended')}
            value={unattendedValue}
            tone={account?.stop_unattended_file ? 'down' : undefined}
            note={desk.scope?.expires_at ? t('desk.rail.expires', { date: desk.scope.expires_at.slice(0, 10) }) : undefined}
          />
        </Readout>
      </ScreenHead>

      {/* One row per strategy: identity and research basis, the ladder, the run */}
      <Panel title={t('desk.strategies.title')} meta={t('desk.strategies.meta')}>
        {!strategies.length ? (
          <p className="sf-empty text-left">{t('desk.strategies.empty')}</p>
        ) : (
          <ul className="sf-rows">
            {strategies.map(s => {
              const st = strategyState(s, account);
              const criteria = ladderCriteria(s.ladder);
              const cost = s.ladder?.cost ?? null;
              const verdict = s.ladder?.verdict ?? null;
              return (
                <li key={s.id} className="py-5 first:pt-0 grid grid-cols-1 lg:grid-cols-[minmax(0,1.5fr)_minmax(0,1.2fr)_minmax(0,0.9fr)] gap-x-8 gap-y-4">
                  <div className="min-w-0 space-y-1.5">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="font-semibold text-ink">{s.id}</span>
                      <code className="font-code text-[13px] text-ink-2 break-all">{s.rule}</code>
                      {s.kind && <span className="text-[13px] text-ink-3">{t(`desk.strategies.kind.${s.kind}` as MessageKey)}</span>}
                    </div>
                    <div className="text-[13px] text-ink-3">{t('desk.strategies.equity', { equity: fmt(s.equity_usdt, 0), stop: fmt(s.stop_usdt, 0) })}</div>
                    {s.expectation && (
                      <div className="text-[13px] text-ink-3 [overflow-wrap:anywhere]">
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
                      <div className="text-[13px] text-ink-4 [overflow-wrap:anywhere]">
                        {t('desk.strategies.evidence')}
                        <code className="font-code">{s.evidence}</code>
                      </div>
                    )}
                    <RiskLine s={s} env={env} />
                    <div className="text-[13px]">
                      <Go to={strategyHref(s.rule)}>{t('desk.strategies.researchEvidence')}</Go>
                    </div>
                  </div>

                  <div className="min-w-0 space-y-2">
                    <div className="flex flex-wrap items-center gap-2">
                      <h4 className="sf-subhead">{t('desk.strategies.ladder')}</h4>
                      <span className="text-[13px] text-ink-2">{t('desk.strategies.tier', { n: s.tier })}</span>
                      {verdict && <Tag tone={VERDICT_TONE[verdict] ?? 'neutral'}>{verdictLabel(verdict)}</Tag>}
                    </div>
                    {s.ladder && typeof s.ladder.weeks === 'number' && typeof s.ladder.weeks_to_go === 'number' && (
                      <div className="text-[13px] text-ink-3">{t('desk.strategies.weeks', { weeks: s.ladder.weeks, togo: s.ladder.weeks_to_go })}</div>
                    )}
                    {s.ladder && typeof s.ladder.events_completed === 'number' && typeof s.ladder.events_to_go === 'number' && (
                      <div className="text-[13px] text-ink-3">{t('desk.strategies.events', { done: s.ladder.events_completed, togo: s.ladder.events_to_go })}</div>
                    )}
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
                    {cost && (
                      <div className="text-[13px] text-ink-3">
                        {t('desk.strategies.cost', {
                          fee: fmt(cost.fee_bps_per_side ?? null, 1),
                          slip: fmt(cost.slippage_bps_per_side ?? null, 1),
                          orders: cost.orders ?? null,
                          notional: fmt(cost.notional_usdt ?? null, 0),
                        })}
                      </div>
                    )}
                    {!s.ladder && <div className="text-[13px] text-ink-4">--</div>}
                  </div>

                  <div className="min-w-0 space-y-1.5">
                    <Tag tone={STATE_TONE[st.state]}>
                      {t(`desk.strategies.state.${st.state}` as MessageKey, { date: s.active_from ?? null })}
                    </Tag>
                    <dl className="sf-kv text-[13px]">
                      <dt>{t('desk.strategies.virtual')}</dt>
                      <dd className="tabular-nums">{s.virtual ? `${fmt(s.virtual.cum_pnl_usdt)} USDT` : '--'}</dd>
                      <dt>{t('desk.strategies.gross')}</dt>
                      <dd className="tabular-nums">{s.virtual ? `${fmt(s.virtual.gross_usdt)} USDT` : '--'}</dd>
                      <dt>{t('desk.strategies.lastAt')}</dt>
                      <dd>{time(s.virtual?.last_at)}</dd>
                    </dl>
                  </div>
                </li>
              );
            })}
          </ul>
        )}
      </Panel>

      {/* The automation loop with the last observed run of each step */}
      <Panel title={t('desk.loop.title')} meta={t('desk.loop.meta')}>
        <div className="sf-table-scroll">
          <table className="sf-table">
            <thead>
              <tr>
                <th>{t('desk.loop.col.step')}</th>
                <th>{t('desk.loop.col.what')}</th>
                <th>{t('desk.loop.col.schedule')}</th>
                <th>{t('desk.loop.col.last')}</th>
              </tr>
            </thead>
            <tbody>
              {loop.map((step, i) => (
                <tr key={step.id}>
                  <td className="whitespace-nowrap font-semibold text-ink">
                    <span className="text-ink-4 tabular-nums mr-1.5">{i + 1}</span>
                    {t(`desk.loop.${step.id}.name` as MessageKey)}
                  </td>
                  <td className="text-[13px] text-ink-2 min-w-[20rem] max-w-[46rem] whitespace-normal">{t(`desk.loop.${step.id}.what` as MessageKey)}</td>
                  <td className="text-[13px] text-ink-3 whitespace-nowrap">{t(`desk.loop.${step.id}.schedule` as MessageKey)}</td>
                  <td className="text-[13px] whitespace-nowrap">
                    {!step.applies ? (
                      <span className="text-ink-4">{t('desk.loop.notApplicable')}</span>
                    ) : (
                      <>
                        <span className="text-ink-2">{time(step.lastAt)}</span>
                        {step.result && (
                          <Tag className="ml-2" tone={resultTone(step.result)}>
                            {step.result}
                          </Tag>
                        )}
                      </>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Panel>

      {/* Every way the strategies stop, and its state now */}
      <Panel title={t('desk.stops.title')} meta={t('desk.stops.meta')}>
        <div className="sf-table-scroll">
          <table className="sf-table">
            <thead>
              <tr>
                <th>{t('desk.stops.col.mechanism')}</th>
                <th>{t('desk.stops.col.trigger')}</th>
                <th>{t('desk.stops.col.effect')}</th>
                <th>{t('desk.stops.col.now')}</th>
              </tr>
            </thead>
            <tbody>
              {stops.map(m => {
                const valueKey = `desk.stops.${m.id}.value` as MessageKey;
                const hasValue = m.id === 'account_stop' || m.id === 'unattended_breaker' || m.id === 'scope_expiry';
                return (
                  <tr key={m.id}>
                    <td className="font-semibold text-ink whitespace-nowrap">{t(`desk.stops.${m.id}.name` as MessageKey)}</td>
                    <td className="text-[13px] text-ink-2 min-w-[14rem] whitespace-normal">{t(`desk.stops.${m.id}.trigger` as MessageKey)}</td>
                    <td className="text-[13px] text-ink-2 min-w-[16rem] whitespace-normal">{t(`desk.stops.${m.id}.effect` as MessageKey)}</td>
                    <td className="text-[13px] whitespace-nowrap">
                      {m.engaged === null ? (
                        <span className="text-ink-4">--</span>
                      ) : (
                        <Tag tone={m.engaged ? 'down' : 'neutral'}>{m.engaged ? t('desk.stops.engaged') : t('desk.stops.clear')}</Tag>
                      )}
                      {m.value !== null && (
                        <span className="ml-2 text-ink-3 tabular-nums">
                          {hasValue
                            ? t(valueKey, { v: m.value })
                            : m.id === 'kill_switch'
                              ? t(`desk.stops.kill_switch.state.${m.value}` as MessageKey)
                              : String(m.value)}
                        </span>
                      )}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
        <div className="mt-5 space-y-3">
          <div className="sf-notice" data-tone="warn">
            <AlertTriangle className="w-4 h-4 shrink-0 mt-0.5" aria-hidden="true" />
            <span className="min-w-0">{t('desk.stops.killSwitch')}</span>
          </div>
          <div className="space-y-1.5">
            <div className="text-[13px] text-ink-3">{t('desk.stops.flattenCli')}</div>
            <CliCommand
              command={`python scripts/ops/experimental_trader.py flatten --env ${env}${env === 'mainnet' ? ' --confirm-live' : ''}`}
            />
          </div>
        </div>
      </Panel>

      {/* Capability comparison with the Binance bots */}
      <Panel title={t('desk.compare.title')} meta={t('desk.compare.meta')}>
        <div className="sf-table-scroll">
          <table className="sf-table">
            <thead>
              <tr>
                <th>{t('desk.compare.col.capability')}</th>
                <th>{t('desk.compare.col.binance')}</th>
                <th>{t('desk.compare.col.sigforge')}</th>
                <th>{t('desk.compare.col.ref')}</th>
              </tr>
            </thead>
            <tbody>
              {BOT_CAPABILITIES.map(row => (
                <tr key={row.id}>
                  <td className="whitespace-nowrap">
                    <div className="font-semibold text-ink">{t(`desk.compare.rows.${row.id}.name` as MessageKey)}</div>
                    <Tag tone={CAP_TONE[row.status]}>{t(`desk.compare.status.${row.status}` as MessageKey)}</Tag>
                  </td>
                  <td className="text-[13px] text-ink-3 min-w-[12rem] whitespace-normal">{t(`desk.compare.rows.${row.id}.binance` as MessageKey)}</td>
                  <td className="text-[13px] text-ink-2 min-w-[16rem] whitespace-normal">{t(`desk.compare.rows.${row.id}.sigforge` as MessageKey)}</td>
                  <td className="font-code text-[12px] text-ink-4 min-w-[10rem] [overflow-wrap:anywhere] whitespace-normal">{row.ref}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Panel>
    </div>
  );
};
