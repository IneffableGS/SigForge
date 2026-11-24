import React from 'react';
import { AlertTriangle, RefreshCw } from 'lucide-react';

import { useSigForge } from '../../context/SigForgeContext';
import { useStrategyDesk } from '../../hooks/useStrategyDesk';
import { automationLoop, stopMechanisms, type StrategyDetail } from '../../utils/strategyDesk';
import { useI18n, type MessageKey } from '../../i18n';
import { ExperimentalTradingView } from '../ExperimentalTradingView';
import { CliCommand } from '../ui/CliCommand';
import { Panel } from '../ui/Panel';
import { Readout, ReadoutItem } from '../ui/Readout';
import { Tag, type TagTone } from '../ui/Tag';

const time = (iso: string | null | undefined) => (iso ? `${iso.replace('T', ' ').slice(0, 16)} UTC` : '--');
const resultTone = (r: string): TagTone => (r === 'OK' || r === 'ok' ? 'neutral' : r === 'FAILED' || r === 'failed' ? 'down' : 'warn');

export const OmsRuntimeHealthReadout: React.FC = () => {
  const { t } = useI18n();
  const { environment } = useSigForge();
  const env: 'demo' | 'mainnet' = environment === 'mainnet' ? 'mainnet' : 'demo';
  const desk = useStrategyDesk(env);
  const account = desk.accounts.find(a => a.env === env) ?? null;
  const liqRisk = desk.view?.liquidation_risk ?? account?.liquidation_risk ?? null;
  const failures = account?.monitor_health?.consecutive_failures ?? null;

  const unattendedValue = account?.stop_unattended_file
    ? t('desk.rail.unattendedBroken')
    : env === 'demo' || desk.scope?.mainnet_unattended === true
    ? t('desk.rail.unattendedOn')
    : desk.scope?.mainnet_unattended === false
    ? t('desk.rail.unattendedOff')
    : '--';

  return (
    <div className="pt-3 border-t border-line space-y-2">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <span className="text-[12px] font-semibold text-ink-3">{t('desk.ops.title')}</span>
        <button type="button" onClick={desk.refresh} disabled={desk.loading} className="sf-btn sf-btn-secondary sf-btn-sm">
          <RefreshCw className={`w-3 h-3 ${desk.loading ? 'motion-safe:animate-spin' : ''}`} aria-hidden="true" />
          <span>{t('desk.refresh')}</span>
        </button>
      </div>
      <Readout label={t('desk.ops.title')}>
        <ReadoutItem
          lead
          label={t('desk.rail.monitor')}
          value={failures === null ? '--' : failures === 0 ? t('desk.rail.monitorOk') : t('desk.rail.monitorFailing', { n: failures })}
          tone={failures === null ? 'muted' : failures === 0 ? 'up' : 'warn'}
          note={account?.monitor_health?.last_ok_at ? time(account.monitor_health.last_ok_at) : undefined}
        />
        <ReadoutItem
          label={t('desk.rail.unattended')}
          value={unattendedValue}
          tone={account?.stop_unattended_file ? 'down' : undefined}
          note={desk.scope?.expires_at ? t('desk.rail.expires', { date: desk.scope.expires_at.slice(0, 10) }) : undefined}
        />
        <ReadoutItem
          label={t('desk.rail.marginLiq')}
          value={liqRisk?.min_liq_distance_pct != null ? `${liqRisk.min_liq_distance_pct.toFixed(1)}%` : '--'}
          tone={!liqRisk ? 'muted' : liqRisk.risk_level === 'critical' ? 'down' : liqRisk.risk_level === 'elevated' ? 'warn' : 'up'}
          note={
            liqRisk
              ? t('desk.rail.marginLiqNote', {
                  util: liqRisk.margin_utilization_pct != null ? `${liqRisk.margin_utilization_pct.toFixed(1)}%` : '--',
                  lev: liqRisk.scope_leverage,
                })
              : undefined
          }
        />
      </Readout>
    </div>
  );
};

export const LiveDeskOpsPanels: React.FC = () => {
  const { t } = useI18n();
  const { environment } = useSigForge();
  const env: 'demo' | 'mainnet' = environment === 'mainnet' ? 'mainnet' : 'demo';
  const desk = useStrategyDesk(env);
  const account = desk.accounts.find(a => a.env === env) ?? null;
  const strategies = (desk.view?.strategies ?? []) as StrategyDetail[];
  const loop = automationLoop(env, account, desk.view);
  const stops = stopMechanisms(account, desk.scope, strategies, desk.loadedAt);

  return (
    <div className="space-y-7">
      <ExperimentalTradingView mode="operations" />

      <Panel title={`${t('desk.loop.title')} · ${t('desk.stops.title')}`} meta={t('desk.loop.meta')}>
        <div className="space-y-6">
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
                {loop.filter(step => step.id !== 'ladder').map((step, i) => (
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

          <div className="border-t border-line pt-5 space-y-4">
            <div>
              <h4 className="m-0 text-[13px] font-semibold text-ink">{t('desk.stops.title')}</h4>
              <p className="m-0 mt-1 text-[12px] text-ink-3">{t('desk.stops.meta')}</p>
            </div>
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
            <div className="space-y-3">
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
          </div>
        </div>
      </Panel>
    </div>
  );
};
