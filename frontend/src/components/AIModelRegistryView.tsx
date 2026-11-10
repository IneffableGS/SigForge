import React, { useState } from 'react';
import { RotateCcw } from 'lucide-react';
import { Panel, ScreenHead } from './ui/Panel';
import { Readout, ReadoutItem } from './ui/Readout';
import { Tag, type TagTone } from './ui/Tag';
import { isNum, NO_DATA } from '../utils/math';
import { beatsClimatology, skillCount, utcDay } from '../utils/modelEvidence';
import { useModelEvidence } from '../hooks/useModelEvidence';
import { useI18n, type MessageKey } from '../i18n';

/** Model ids with a kind / status line in the models catalogue. */
const KNOWN_KINDS = new Set(['heuristic', 'structural', 'ml-direction', 'kronos-small', 'chronos-2', 'macro-timesfm', 'timegpt', 'event-market']);
const KNOWN_STATUS = new Set(['registered', 'ok', 'disabled', 'not_registered', 'missing_artifact', 'deprecated']);

const statusTone = (s: string | null): TagTone =>
  s === 'registered' || s === 'ok' ? 'up' : s === 'disabled' ? 'neutral' : s === 'deprecated' ? 'down' : 'warn';
const fixed = (v: unknown, d: number) => (isNum(v) ? v.toFixed(d) : NO_DATA);
const pct = (v: unknown, d = 1) => (isNum(v) ? `${(v * 100).toFixed(d)}%` : NO_DATA);

/**
 * Model evaluation (#/models/evaluation): the running forecast layer's registry, the evaluation evidence the
 * workspace holds and the measured analysis latency. Everything is read from the backend as it is; a missing
 * source reads "--" or says what is missing, never a sample value. The strategy lifecycle lives on the research
 * lab (#/research/lifecycle), the running strategies on the strategy desk (#/models/strategies).
 */
export const AIModelRegistryView: React.FC = () => {
  const { t } = useI18n();
  const ev = useModelEvidence();
  const reg = ev.registry;
  const [reportId, setReportId] = useState<string | null>(null);
  const report = ev.direction.find(r => r.id === reportId) ?? ev.direction[0] ?? null;

  const registered = reg?.models.filter(m => m.registered) ?? [];
  const frozenRegistered = registered.filter(m => m.frozen).length;
  const newestSkill = report ? skillCount(report.rows) : null;
  const newestReport = ev.direction[0] ?? null;
  const newestSkillAll = newestReport ? skillCount(newestReport.rows) : null;
  const vol = ev.volatility?.summary ?? null;
  const kindOf = (id: string) => (KNOWN_KINDS.has(id) ? t(`models.registry.kind.${id}` as MessageKey) : NO_DATA);
  const day = (ms: number | null) => utcDay(ms) ?? NO_DATA;

  return (
    <div className="space-y-7">
      <ScreenHead
        title={t('models.title')}
        lede={t('models.subtitle')}
        actions={
          <button type="button" onClick={() => void ev.refresh()} disabled={ev.loading} className="sf-btn sf-btn-secondary">
            <RotateCcw className={`w-3.5 h-3.5 ${ev.loading ? 'motion-safe:animate-spin' : ''}`} aria-hidden="true" />
            <span>{ev.loading ? t('models.refreshing') : t('models.refresh')}</span>
          </button>
        }
      >
        <Readout label={t('models.title')}>
          <ReadoutItem
            lead
            label={t('models.rail.registered')}
            value={reg ? `${reg.registered.length} / ${reg.configured.length}` : NO_DATA}
            tone={reg ? undefined : 'muted'}
            note={t('models.rail.registeredNote')}
          />
          <ReadoutItem
            label={t('models.rail.qualified')}
            value={!reg ? NO_DATA : reg.directionQualified === null ? t('models.rail.ungated') : reg.directionQualified.length}
            tone={reg ? undefined : 'muted'}
            note={t('models.rail.qualifiedNote')}
          />
          <ReadoutItem
            label={t('models.rail.frozen')}
            value={reg ? `${frozenRegistered} / ${registered.length}` : NO_DATA}
            tone={reg && frozenRegistered > 0 ? 'warn' : reg ? undefined : 'muted'}
            note={reg?.freezeDeadline ? t('models.rail.frozenNote', { date: reg.freezeDeadline }) : undefined}
          />
          <ReadoutItem
            label={t('models.rail.direction')}
            value={newestSkillAll ? `${newestSkillAll.beats} / ${newestSkillAll.known}` : NO_DATA}
            tone={!newestSkillAll ? 'muted' : newestSkillAll.beats === 0 ? 'down' : undefined}
            note={
              newestReport ? (
                <span className="[overflow-wrap:anywhere]">
                  {t('models.rail.directionNote', { report: newestReport.id.replace(/^l2_eval_/, ''), n: newestSkillAll?.total ?? 0 })}
                </span>
              ) : undefined
            }
          />
          <ReadoutItem
            label={t('models.rail.vol')}
            value={vol && isNum(vol.har_beats_naive_qlike) && isNum(vol.symbols) ? `${vol.har_beats_naive_qlike} / ${vol.symbols}` : NO_DATA}
            tone={vol ? 'up' : 'muted'}
            note={vol && isNum(vol.symbols) ? t('models.rail.volNote', { n: vol.symbols }) : undefined}
          />
        </Readout>
        <p className="sf-notice !text-[13px]">{t('models.toStrategy')}</p>
      </ScreenHead>

      {/* Registered forecast models: what the running forecast layer actually holds */}
      <Panel
        title={t('models.registry.title', { registered: reg?.registered.length ?? '--', configured: reg?.configured.length ?? '--' })}
        meta={t('models.registry.meta')}
      >
        {!reg || ev.registryError ? (
          <p className="sf-notice" data-tone="warn">{t('models.registry.unavailable', { error: ev.registryError ?? '--' })}</p>
        ) : (
          <>
            <div className="sf-table-scroll">
              <table className="sf-table">
                <thead>
                  <tr>
                    <th>{t('models.registry.col.model')}</th>
                    <th>{t('models.registry.col.kind')}</th>
                    <th>{t('models.registry.col.status')}</th>
                    <th>{t('models.registry.col.role')}</th>
                    <th>{t('models.registry.col.qualified')}</th>
                    <th className="num">{t('models.registry.col.weight')}</th>
                    <th>{t('models.registry.col.freeze')}</th>
                    <th>{t('models.registry.col.note')}</th>
                  </tr>
                </thead>
                <tbody>
                  {reg.models.map(m => (
                    <tr key={m.modelId}>
                      <td className="font-code text-[13px] font-semibold text-ink whitespace-nowrap">{m.modelId}</td>
                      <td className="text-[13px] text-ink-2 min-w-[14rem]">{kindOf(m.modelId)}</td>
                      <td>
                        <Tag tone={statusTone(m.status)}>
                          {m.status && KNOWN_STATUS.has(m.status) ? t(`models.registry.status.${m.status}` as MessageKey) : m.status ?? NO_DATA}
                        </Tag>
                      </td>
                      <td className="text-[13px] text-ink-2">{m.role ? t(`models.registry.role.${m.role}` as MessageKey) : NO_DATA}</td>
                      <td className="text-[13px]">
                        {!m.registered ? NO_DATA : m.directionQualified === null ? t('models.registry.ungated') : m.directionQualified ? t('models.registry.yes') : t('models.registry.no')}
                      </td>
                      <td className="num">{m.weight === null ? NO_DATA : m.weight}</td>
                      <td className="text-[13px]">
                        {m.frozen && reg.freezeDeadline ? (
                          <span className="text-warn">{t('models.registry.frozenUntil', { date: reg.freezeDeadline })}</span>
                        ) : (
                          NO_DATA
                        )}
                      </td>
                      <td className="text-[13px] text-ink-3 max-w-[22rem] break-words">
                        {m.modelId === 'ml-direction' && isNum(m.artifactCount)
                          ? t('models.registry.mlArtifacts', { n: m.artifactCount })
                          : m.hint ?? NO_DATA}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <p className="mt-3 text-[13px] text-ink-4 [overflow-wrap:anywhere]">
              {t('models.registry.source', { source: reg.source ?? NO_DATA })}
              {reg.freezeRecord && <> · <code className="font-code">{reg.freezeRecord}</code></>}
            </p>
          </>
        )}
      </Panel>

      {/* Direction model walk-forward evidence */}
      <Panel
        title={t('models.direction.title')}
        meta={t('models.direction.meta')}
        actions={
          ev.direction.length > 1 ? (
            <div className="sf-seg" role="group" aria-label={t('models.direction.title')}>
              {ev.direction.map(r => (
                <button key={r.id} type="button" aria-pressed={report?.id === r.id} onClick={() => setReportId(r.id)}>
                  {r.id.replace(/^l2_eval_/, '')}
                </button>
              ))}
            </div>
          ) : undefined
        }
      >
        <p className="sf-notice !text-[13px] mb-5">{t('models.direction.history')}</p>
        {!report ? (
          <p className="sf-empty text-left">{ev.evaluationsError ?? t('models.direction.empty')}</p>
        ) : (
          <div className="space-y-4">
            <div className="flex flex-wrap items-baseline justify-between gap-x-6 gap-y-1">
              <div className="min-w-0 space-y-0.5">
                <div className="text-[13px] text-ink-2">
                  <span className="font-code text-ink">{report.path ?? report.id}</span>
                  {report.generatedAt && (
                    <span className="text-ink-4"> · {t('models.direction.generated', { at: `${report.generatedAt.slice(0, 16).replace('T', ' ')} UTC` })}</span>
                  )}
                </div>
                <div className="text-[13px] text-ink-3">
                  {t('models.direction.params', {
                    days: String(report.params.days ?? NO_DATA),
                    interval: String(report.params.interval ?? NO_DATA),
                    backend: String(report.params.backend ?? NO_DATA),
                    features: String(report.params.feature_set ?? NO_DATA),
                    calibrate: report.params.calibrate === true ? t('models.direction.calibrated') : t('models.direction.uncalibrated'),
                  })}
                </div>
                {Object.entries(report.datasets).map(([sym, d]) => (
                  <div key={sym} className="text-[13px] text-ink-4">
                    {t('models.direction.window', { symbol: sym, from: day(d.firstMs), to: day(d.lastMs), bars: d.bars ?? NO_DATA })}
                  </div>
                ))}
              </div>
              {newestSkill && (
                <Tag tone={newestSkill.beats === 0 ? 'down' : newestSkill.beats === newestSkill.known ? 'up' : 'warn'}>
                  {t('models.direction.verdict', { beats: newestSkill.beats, known: newestSkill.known })}
                </Tag>
              )}
            </div>
            <div className="sf-table-scroll">
              <table className="sf-table">
                <thead>
                  <tr>
                    <th>{t('models.direction.col.symbol')}</th>
                    <th className="num">{t('models.direction.col.horizon')}</th>
                    <th>{t('models.direction.col.features')}</th>
                    <th>{t('models.direction.col.oos')}</th>
                    <th className="num">{t('models.direction.col.acc')}</th>
                    <th className="num">{t('models.direction.col.base')}</th>
                    <th className="num">{t('models.direction.col.brier')}</th>
                    <th>{t('models.direction.col.skill')}</th>
                    <th className="num">{t('models.direction.col.p')}</th>
                  </tr>
                </thead>
                <tbody>
                  {report.rows.map((r, i) => {
                    const skill = beatsClimatology(r);
                    return (
                      <tr key={`${r.symbol}-${r.horizon}-${r.featureSet}-${i}`}>
                        <td className="font-semibold text-ink">{r.symbol}</td>
                        <td className="num">{r.horizon ?? NO_DATA}</td>
                        <td className="text-ink-3">{r.featureSet ?? NO_DATA}</td>
                        <td className="text-[13px] text-ink-3 whitespace-nowrap">
                          {t('models.direction.oos', { n: r.oosPoints ?? NO_DATA, from: day(r.firstOosMs), to: day(r.lastOosMs) })}
                        </td>
                        <td className="num whitespace-nowrap">
                          {pct(r.accuracy)}
                          {r.accuracyCi && <span className="block text-[12px] text-ink-4">{pct(r.accuracyCi[0])}–{pct(r.accuracyCi[1])}</span>}
                        </td>
                        <td className="num whitespace-nowrap">
                          {pct(r.bestBaselineAccuracy)}
                          <span className="block text-[12px] text-ink-4">{r.bestBaseline ?? NO_DATA}</span>
                        </td>
                        <td className="num whitespace-nowrap tabular-nums">
                          {fixed(r.brierModel, 4)} / {fixed(r.brierClimatology, 4)} / {fixed(r.brierCalibrated, 4)}
                        </td>
                        <td>
                          <Tag tone={skill === null ? 'neutral' : skill ? 'up' : 'down'}>
                            {skill === null ? NO_DATA : skill ? t('models.registry.yes') : t('models.registry.no')}
                          </Tag>
                        </td>
                        <td className="num">{fixed(r.mcnemarP, 3)}</td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          </div>
        )}
      </Panel>

      {/* Other evaluations: one wide section, three columns */}
      <Panel title={t('models.other.title')} meta={t('models.other.meta')}>
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-x-8 gap-y-7">
          {/* HAR-RV */}
          <section className="min-w-0 space-y-3">
            <h4 className="sf-subhead">{t('models.other.vol.title')}</h4>
            {!ev.volatility ? (
              <p className="sf-empty text-left">{t('models.other.empty')}</p>
            ) : (
              <>
                <p className="text-[13px] text-ink-3">{ev.volatility.model}</p>
                <dl className="sf-kv text-xs">
                  <dt>{t('models.other.vol.symbols')}</dt>
                  <dd>{vol?.symbols ?? NO_DATA}</dd>
                  <dt>{t('models.other.vol.beatsNaive')}</dt>
                  <dd className="text-up">{vol?.har_beats_naive_qlike ?? NO_DATA} / {vol?.symbols ?? NO_DATA}</dd>
                  <dt>{t('models.other.vol.beatsMonthly')}</dt>
                  <dd>{vol?.har_beats_monthly_qlike ?? NO_DATA} / {vol?.symbols ?? NO_DATA}</dd>
                  <dt>{t('models.other.vol.dm')}</dt>
                  <dd>{vol?.dm_mse_significant_better ?? NO_DATA} / {vol?.symbols ?? NO_DATA}</dd>
                  <dt>{t('models.other.vol.qlike')}</dt>
                  <dd className="tabular-nums">
                    {fixed(vol?.median_qlike_har, 3)} / {fixed(vol?.median_qlike_naive, 3)} / {fixed(vol?.median_qlike_monthly, 3)}
                  </dd>
                </dl>
                <p className="text-[12px] text-ink-4 [overflow-wrap:anywhere]">
                  {ev.volatility.kind} · {t('models.other.file', { path: ev.volatility.path ?? NO_DATA })}
                </p>
              </>
            )}
          </section>

          {/* Cross-sectional ranker */}
          <section className="min-w-0 space-y-3 lg:border-l lg:border-line lg:pl-8">
            <div className="flex flex-wrap items-baseline justify-between gap-2">
              <h4 className="sf-subhead">{t('models.other.ranker.title')}</h4>
              {ev.ranker && (
                <Tag tone={ev.ranker.governed ? 'up' : 'neutral'}>
                  {ev.ranker.governed ? t('models.other.ranker.governed') : t('models.other.ranker.exploratory')}
                </Tag>
              )}
            </div>
            {!ev.ranker ? (
              <p className="sf-empty text-left">{t('models.other.empty')}</p>
            ) : (
              <>
                <div className="sf-table-scroll">
                  <table className="sf-table">
                    <thead>
                      <tr>
                        <th>{t('models.other.ranker.col.timeframe')}</th>
                        <th className="num">{t('models.other.ranker.col.gross')}</th>
                        <th className="num">{t('models.other.ranker.col.net')}</th>
                        <th className="num">{t('models.other.ranker.col.ic')}</th>
                      </tr>
                    </thead>
                    <tbody>
                      {(ev.ranker.panels ?? []).map((p: any) => {
                        const net = p?.ranker?.net_full_turnover_bps;
                        const ci = p?.ranker?.net_ci_full_turnover_bps;
                        return (
                          <tr key={p.timeframe}>
                            <td className="whitespace-nowrap">
                              {p.timeframe}
                              <span className="block text-[12px] text-ink-4">{typeof p.oos_from === 'string' ? p.oos_from.slice(0, 10) : NO_DATA}</span>
                            </td>
                            <td className="num">{fixed(p?.ranker?.gross_bps, 2)}</td>
                            <td className={`num ${isNum(net) && net < 0 ? 'text-down' : 'text-up'}`}>
                              {fixed(net, 2)}
                              {Array.isArray(ci) && <span className="block text-[12px] text-ink-4">{fixed(ci[0], 1)}–{fixed(ci[1], 1)}</span>}
                            </td>
                            <td className="num">{fixed(p?.ranker?.ic_mean, 4)} ({fixed(p?.ranker?.ic_t, 1)})</td>
                          </tr>
                        );
                      })}
                    </tbody>
                  </table>
                </div>
                <p className="text-[12px] text-ink-4 [overflow-wrap:anywhere]">
                  {t('models.other.ranker.cost', { bps: ev.ranker.cost_bps_per_period_full_turnover ?? NO_DATA })} ·{' '}
                  {t('models.other.file', { path: ev.ranker.path ?? NO_DATA })}
                </p>
              </>
            )}
          </section>

          {/* Skill scan */}
          <section className="min-w-0 space-y-3 lg:border-l lg:border-line lg:pl-8">
            <h4 className="sf-subhead">{t('models.other.skill.title')}</h4>
            {!ev.skill ? (
              <p className="sf-empty text-left">{t('models.other.empty')}</p>
            ) : (
              <>
                <p className="text-[13px] text-ink-2">
                  {t('models.other.skill.vol', {
                    s: fixed(ev.skill.volatility_24h?.median_spearman, 3),
                    r2: fixed(ev.skill.volatility_24h?.median_oos_r2, 3),
                    n: ev.skill.volatility_24h?.symbols ?? NO_DATA,
                  })}
                </p>
                <div className="text-[13px] text-ink-2">
                  <span>{t('models.other.skill.xs')}</span>
                  <ul className="mt-1 space-y-0.5 tabular-nums">
                    {Object.entries(ev.skill.cross_section_4h_ic ?? {}).map(([name, v]: [string, any]) => (
                      <li key={name} className={isNum(v?.mean_ic) && v.mean_ic < 0 ? 'text-down' : 'text-ink-2'}>
                        {t('models.other.skill.factor', { name, ic: fixed(v?.mean_ic, 4), t: fixed(v?.t_stat, 1) })}
                      </li>
                    ))}
                  </ul>
                </div>
                <p className="text-[12px] text-ink-4 [overflow-wrap:anywhere]">
                  {ev.skill.kind} · {t('models.other.file', { path: ev.skill.path ?? NO_DATA })}
                </p>
              </>
            )}
          </section>
        </div>
      </Panel>

      {/* Measured analysis latency (compute) */}
      <Panel title={t('models.latency.title')} meta={t('models.latency.meta')}>
        {ev.latency.length === 0 ? (
          <p className="sf-empty text-left">{t('models.latency.empty')}</p>
        ) : (
          <div className="sf-table-scroll">
            <table className="sf-table">
              <thead>
                <tr>
                  <th>{t('models.latency.col.file')}</th>
                  <th className="num">{t('models.latency.col.run')}</th>
                  <th>{t('models.latency.col.result')}</th>
                  <th className="num">{t('models.latency.col.wall')}</th>
                  <th className="num">{t('models.latency.col.l2')}</th>
                  <th>{t('models.latency.col.health')}</th>
                </tr>
              </thead>
              <tbody>
                {ev.latency.map(r => (
                  <tr key={`${r.file}-${r.run}`}>
                    <td className="font-code text-[13px] text-ink">{r.file}</td>
                    <td className="num">{r.run ?? NO_DATA}</td>
                    <td>
                      <Tag tone={r.rc === 0 ? 'up' : 'down'}>{r.rc === 0 ? t('models.latency.ok') : t('models.latency.failed', { rc: r.rc ?? NO_DATA })}</Tag>
                    </td>
                    <td className="num">{fixed(r.wallS, 1)}</td>
                    <td className="num">{fixed(r.l2S, 1)}</td>
                    <td className="text-[13px] text-ink-3 break-words max-w-[28rem]">{r.modelHealth ?? NO_DATA}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Panel>

    </div>
  );
};
