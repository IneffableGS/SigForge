import React, { useCallback, useEffect, useState } from 'react';
import { AlertTriangle, RefreshCw } from 'lucide-react';

import { apiFetch } from '../utils/api';
import { accountHealth, killSwitchHealth, type Level } from '../utils/experimental';
import type { DeskAccount, ScopeView } from '../utils/strategyDesk';
import { useI18n } from '../i18n';
import { Panel, ScreenHead } from './ui/Panel';
import { Readout, ReadoutItem } from './ui/Readout';
import { Tag, type TagTone } from './ui/Tag';

// 执行通道与风控（#/models/channels）：订单能走的三条通道、各自的风控与批准方式，以及此刻的状态。
// 只读：GET /api/governance/status、/api/execution/risk-limits、/api/experimental/overview。缺失的数据显示 "--"。

interface Reads {
  governance: any | null;
  limits: any | null;
  overview: any | null;
  failures: string[];
}

const LEVEL_TONE: Record<Level, TagTone> = { ok: 'neutral', warn: 'warn', bad: 'down', missing: 'neutral' };
const pct = (v: unknown, d = 0) => (typeof v === 'number' && Number.isFinite(v) ? (v * 100).toFixed(d) : null);
const val = (v: unknown) => (v === null || v === undefined || v === '' ? null : (v as string | number));

export const ExecutionChannelsView: React.FC = () => {
  const { t } = useI18n();
  const [reads, setReads] = useState<Reads>({ governance: null, limits: null, overview: null, failures: [] });
  const [loading, setLoading] = useState(true);

  const load = useCallback(async () => {
    setLoading(true);
    const failures: string[] = [];
    const read = async (path: string, request: Promise<Response>) => {
      try {
        const res = await request;
        if (!res.ok) {
          failures.push(`${path}: HTTP ${res.status}`);
          return null;
        }
        return await res.json();
      } catch (e) {
        failures.push(`${path}: ${e instanceof Error ? e.message : String(e)}`);
        return null;
      }
    };
    const [governance, limits, overview] = await Promise.all([
      read('/api/governance/status', apiFetch('/api/governance/status')),
      read('/api/execution/risk-limits', apiFetch('/api/execution/risk-limits')),
      read('/api/experimental/overview', apiFetch('/api/experimental/overview')),
    ]);
    setReads({ governance, limits, overview, failures });
    setLoading(false);
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  const g = reads.governance;
  const kill = g?.kill_switch ?? null;
  const killActive = typeof g?.kill_switch_active === 'boolean' ? g.kill_switch_active : null;
  const auths = typeof g?.active_authorizations_count === 'number' ? g.active_authorizations_count : null;
  const attempts = Array.isArray(g?.attempt_ledger) ? g.attempt_ledger.length : null;
  const eligible = g?.production_eligibility_status?.real_trading_eligible;
  const L = reads.limits?.limits ?? null;
  const scope: ScopeView | null = reads.overview?.scope ?? null;
  const accounts: DeskAccount[] = Array.isArray(reads.overview?.accounts) ? reads.overview.accounts : [];
  const killText = killActive === null ? '--' : killActive ? t('channels.rail.killActive') : t('channels.rail.killNormal');

  // The trader's own health reading (status age, STOP), the same as the experimental trading page.
  const loadedAt = Date.now();

  return (
    <div className="space-y-7">
      <ScreenHead
        title={t('channels.title')}
        lede={t('channels.lede')}
        actions={
          <button type="button" onClick={() => void load()} disabled={loading} className="sf-btn sf-btn-secondary">
            <RefreshCw className={`w-3.5 h-3.5 ${loading ? 'motion-safe:animate-spin' : ''}`} aria-hidden="true" />
            <span>{t('channels.refresh')}</span>
          </button>
        }
      >
        {reads.failures.length > 0 && (
          <div className="sf-notice" data-tone="down" role="alert">
            <AlertTriangle className="w-4 h-4 shrink-0 mt-0.5" aria-hidden="true" />
            <span className="break-all min-w-0">{reads.failures.join(' · ')}</span>
          </div>
        )}
        <Readout label={t('channels.title')}>
          <ReadoutItem
            lead
            label={t('channels.rail.kill')}
            value={killText}
            tone={killActive === null ? 'muted' : killActive ? 'down' : undefined}
            note={kill?.state ? <code className="font-code">{kill.state}</code> : undefined}
          />
          <ReadoutItem
            label={t('channels.rail.auths')}
            value={auths ?? '--'}
            tone={auths === null ? 'muted' : undefined}
            note={attempts !== null ? t('channels.rail.attempts', { n: attempts }) : undefined}
          />
          <ReadoutItem
            label={t('channels.rail.eligible')}
            value={eligible === true ? t('channels.rail.eligibleYes') : eligible === false ? t('channels.rail.eligibleNo') : '--'}
            tone={eligible === undefined || eligible === null ? 'muted' : undefined}
          />
          <ReadoutItem
            label={t('channels.rail.scope')}
            value={scope?.exception_id ? <span className="font-code text-[15px] [overflow-wrap:anywhere]">{scope.exception_id}</span> : '--'}
            note={scope?.expires_at ? t('channels.rail.scopeNote', { expires: scope.expires_at.slice(0, 10) }) : undefined}
          />
        </Readout>
      </ScreenHead>

      <Panel title={t('channels.table.title')} meta={t('channels.table.meta')}>
        <div className="sf-table-scroll">
          <table className="sf-table">
            <thead>
              <tr>
                <th>{t('channels.table.col.channel')}</th>
                <th>{t('channels.table.col.source')}</th>
                <th>{t('channels.table.col.risk')}</th>
                <th>{t('channels.table.col.approval')}</th>
                <th>{t('channels.table.col.now')}</th>
              </tr>
            </thead>
            <tbody className="align-top">
              <tr>
                <td className="whitespace-nowrap">
                  <div className="font-semibold text-ink">{t('channels.table.experimental.name')}</div>
                  <div className="font-code text-[12px] text-ink-4 max-w-[14rem] whitespace-normal [overflow-wrap:anywhere]">
                    {t('channels.table.experimental.sub', { id: scope?.exception_id ?? null })}
                  </div>
                </td>
                <td className="text-[13px] text-ink-2 min-w-[12rem] whitespace-normal">{t('channels.table.experimental.source')}</td>
                <td className="text-[13px] text-ink-2 min-w-[20rem] whitespace-normal">
                  {t('channels.table.experimental.risk', {
                    gross: val(scope?.gross_cap_usdt),
                    sym: val(scope?.per_symbol_cap_usdt),
                    lev: val(scope?.symbol_leverage),
                    stop: val(scope?.cumulative_stop_usdt),
                    warn: val(scope?.warning_loss_usdt),
                    runNotional: val(scope?.max_run_notional_usdt),
                    runOrders: val(scope?.max_run_orders),
                    dev: pct(scope?.max_price_deviation),
                    fails: val(scope?.consecutive_failure_limit),
                    age: val(scope?.monitor_max_age_minutes),
                  })}
                </td>
                <td className="text-[13px] text-ink-2 min-w-[14rem] whitespace-normal">{t('channels.table.experimental.approval')}</td>
                <td className="text-[13px] whitespace-nowrap space-y-1">
                  {accounts.length === 0 && <span className="text-ink-4">--</span>}
                  {accounts.map(a => {
                    const health = accountHealth(a, loadedAt);
                    return (
                      <div key={a.env}>
                        <Tag tone={LEVEL_TONE[health.level]}>
                          {t('channels.table.experimental.nowAccount', { env: t(`desk.envShort.${a.env}`), state: health.label })}
                        </Tag>
                        {a.status?.at && <div className="text-[12px] text-ink-4 mt-0.5">{a.status.at.replace('T', ' ').slice(0, 16)} UTC</div>}
                      </div>
                    );
                  })}
                </td>
              </tr>
              <tr>
                <td className="whitespace-nowrap">
                  <div className="font-semibold text-ink">{t('channels.table.production.name')}</div>
                  <div className="font-code text-[12px] text-ink-4">{t('channels.table.production.sub')}</div>
                </td>
                <td className="text-[13px] text-ink-2 min-w-[12rem] whitespace-normal">{t('channels.table.production.source')}</td>
                <td className="text-[13px] text-ink-2 min-w-[20rem] whitespace-normal">
                  {t('channels.table.production.risk', {
                    open: val(L?.maxOpenPositions),
                    pos: pct(L?.maxPositionPct),
                    lev: val(L?.maxLeverage),
                    cap: val(L?.maxNotionalHardCapUsdt),
                    daily: pct(L?.maxDailyLossPct),
                    dd: pct(L?.maxDrawdownPct),
                    file: val(reads.limits?.configFile),
                  })}
                </td>
                <td className="text-[13px] text-ink-2 min-w-[14rem] whitespace-normal">{t('channels.table.production.approval')}</td>
                <td className="text-[13px] whitespace-nowrap">
                  <Tag tone={killActive ? 'down' : 'neutral'}>{t('channels.table.production.now', { kill: killText, auths })}</Tag>
                </td>
              </tr>
              <tr>
                <td className="whitespace-nowrap">
                  <div className="font-semibold text-ink">{t('channels.table.simulation.name')}</div>
                  <div className="font-code text-[12px] text-ink-4">{t('channels.table.simulation.sub')}</div>
                </td>
                <td className="text-[13px] text-ink-2 min-w-[12rem] whitespace-normal">{t('channels.table.simulation.source')}</td>
                <td className="text-[13px] text-ink-2 min-w-[20rem] whitespace-normal">{t('channels.table.simulation.risk')}</td>
                <td className="text-[13px] text-ink-4">{t('channels.table.simulation.approval')}</td>
                <td className="text-[13px] text-ink-3 whitespace-nowrap">
                  <a href="#/governance/simulation" className="underline hover:text-tide">{t('channels.table.simulation.now')}</a>
                </td>
              </tr>
            </tbody>
          </table>
        </div>
      </Panel>

      <Panel title={t('channels.facts.title')}>
        <ul className="sf-rows text-[14px] text-ink-2 leading-relaxed">
          <li className="py-3 first:pt-0 flex items-start gap-2">
            <AlertTriangle className="w-4 h-4 shrink-0 mt-1 text-warn" aria-hidden="true" />
            <div className="min-w-0 space-y-2">
              <span>{t('channels.facts.killSwitch')}</span>
              {/* what the trader last read from it, per environment (status.json kill_switch; CHG-2026-11-064) */}
              <div className="flex flex-wrap gap-2">
                {accounts.map(a => {
                  const ks = killSwitchHealth(a);
                  return (
                    <Tag key={a.env} tone={LEVEL_TONE[ks.level]}>
                      {t('channels.facts.killSwitchNow', { env: t(`desk.envShort.${a.env}`), state: ks.label })}
                    </Tag>
                  );
                })}
              </div>
            </div>
          </li>
          <li className="py-3">{t('channels.facts.browser')}</li>
          <li className="py-3">{t('channels.facts.research')}</li>
          <li className="py-3">
            {t('channels.facts.exception', { path: scope?.path ?? null, expires: scope?.expires_at ? scope.expires_at.slice(0, 10) : null })}
          </li>
        </ul>
        <p className="mt-3 font-code text-[12px] text-ink-4">{t('channels.facts.doc')}</p>
      </Panel>
    </div>
  );
};
