import React, { useState } from 'react';

import { useI18n, type MessageKey } from '../../i18n';
import { apiFetch } from '../../utils/api';
import {
  STATUSES,
  costFigures,
  decisionBody,
  decisionReady,
  isOneOf,
  readRefusal,
  statusTone,
  topSimilarity,
  withdrawBody,
  type DecisionResult,
  type Proposal,
  type ProposalCost,
} from '../../utils/factorProposals';
import { NO_DATA, factorHref, isoDay, num } from '../../utils/researchObjects';
import { Go } from '../ui/Go';
import { Panel } from '../ui/Panel';
import { Tag } from '../ui/Tag';
import { Code, ErrorNotice, jsonBody, refusalText } from './shared';

type Kind = 'approve' | 'decline' | 'withdraw';

const statusText = (t: ReturnType<typeof useI18n>['t'], status: string) =>
  isOneOf(STATUSES, status) ? t(`proposals.status.${status}` as MessageKey) : status;

const DecisionBox: React.FC<{
  proposal: Proposal;
  kind: Kind;
  cost: ProposalCost | null;
  onDone: (result: DecisionResult) => void;
  onCancel: () => void;
}> = ({ proposal, kind, cost, onDone, onCancel }) => {
  const { t } = useI18n();
  const entryId = proposal.entry.id;
  const [typed, setTyped] = useState('');
  const [name, setName] = useState('');
  const [note, setNote] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const withdraw = kind === 'withdraw';
  const ready = (withdraw ? name.trim().length > 0 : decisionReady(entryId, typed, name)) && !busy;
  const figures = kind === 'approve' ? costFigures(cost) : null;

  const submit = async () => {
    setBusy(true);
    setError(null);
    const id = encodeURIComponent(proposal.proposal_id);
    const json = jsonBody(withdraw ? withdrawBody(name, note) : decisionBody(typed, name, note));
    try {
      const res =
        kind === 'approve'
          ? await apiFetch(`/api/research/factor-proposals/${id}/approve`, { method: 'POST', ...json })
          : kind === 'decline'
            ? await apiFetch(`/api/research/factor-proposals/${id}/decline`, { method: 'POST', ...json })
            : await apiFetch(`/api/research/factor-proposals/${id}/withdraw`, { method: 'POST', ...json });
      const body: unknown = await res.json().catch(() => null);
      if (!res.ok) {
        setError(t('proposals.decide.failed', { what: refusalText(t, readRefusal(res.status, body)) }));
        return;
      }
      onDone((body ?? { ok: true, proposal_id: proposal.proposal_id, status: '' }) as DecisionResult);
    } catch (exc) {
      setError(t('proposals.decide.failed', { what: String(exc instanceof Error ? exc.message : exc) }));
    } finally {
      setBusy(false);
    }
  };

  const bodyKey: MessageKey = kind === 'approve' ? 'proposals.decide.approveBody' : kind === 'decline' ? 'proposals.decide.declineBody' : 'proposals.decide.withdrawBody';
  const confirmKey: MessageKey = kind === 'approve' ? 'proposals.decide.confirmApprove' : kind === 'decline' ? 'proposals.decide.confirmDecline' : 'proposals.decide.confirmWithdraw';

  return (
    <div className="sf-notice space-y-2" data-tone="warn">
      <div className="min-w-0 break-words">{t(bodyKey, { id: kind === 'approve' ? entryId : proposal.proposal_id })}</div>
      {figures && (
        <div className="min-w-0 break-words">
          {t('proposals.decide.cost', {
            from: figures.from,
            to: figures.to,
            noiseNow: num(figures.noiseNow, 2),
            noiseAfter: num(figures.noiseAfter, 2),
          })}
        </div>
      )}
      <div className={`grid grid-cols-1 gap-2 ${withdraw ? 'md:grid-cols-2' : 'md:grid-cols-3'}`}>
        {!withdraw && <input className="sf-field" placeholder={t('proposals.decide.typeToConfirm', { id: entryId })} value={typed} onChange={e => setTyped(e.target.value)} />}
        <input className="sf-field" placeholder={withdraw ? t('proposals.decide.withdrawName') : t('proposals.decide.name')} value={name} onChange={e => setName(e.target.value)} />
        <input className="sf-field" placeholder={t('proposals.decide.note')} value={note} onChange={e => setNote(e.target.value)} />
      </div>
      <div className="flex flex-wrap items-center gap-2">
        <button type="button" className="sf-btn sf-btn-action" disabled={!ready} onClick={() => void submit()}>
          {busy ? t('proposals.decide.submitting') : t(confirmKey)}
        </button>
        <button type="button" className="sf-btn sf-btn-secondary" onClick={onCancel}>
          {t('proposals.decide.cancel')}
        </button>
      </div>
      {error && <ErrorNotice>{error}</ErrorNotice>}
    </div>
  );
};

/** The notice after an approval: the entry is in the library, and the two commands that make it screened. */
const ApprovedNotice: React.FC<{ result: DecisionResult }> = ({ result }) => {
  const { t } = useI18n();
  if (!result.entry_id) return null;
  return (
    <div className="sf-notice space-y-2" data-tone="up" role="status">
      <div className="min-w-0 space-y-2">
        <p className="m-0 font-semibold text-ink">{t('proposals.approved.title', { id: result.entry_id })}</p>
        <p className="m-0 break-words">{t('proposals.approved.body')}</p>
        {!!result.next?.length && (
          <ul className="m-0 list-none space-y-1 p-0">
            {result.next.map(cmd => (
              <li key={cmd}>
                <Code>{cmd}</Code>
              </li>
            ))}
          </ul>
        )}
        <Go to={factorHref(result.entry_id)}>{t('proposals.approved.go')}</Go>
      </div>
    </div>
  );
};

/** The proposal list with the owner's decisions. A pending row offers approve, decline and withdraw. */
export const ProposalTable: React.FC<{ proposals: Proposal[]; cost: ProposalCost | null; onChanged: () => void }> = ({ proposals, cost, onChanged }) => {
  const { t } = useI18n();
  const [acting, setActing] = useState<{ id: string; kind: Kind } | null>(null);
  const [approved, setApproved] = useState<DecisionResult | null>(null);

  return (
    <Panel title={t('proposals.list.title')} meta={t('proposals.list.meta')} className="min-w-0">
      <div className="space-y-4">
        {approved && <ApprovedNotice result={approved} />}
        <div className="sf-table-scroll">
          <table className="sf-table">
            <thead>
              <tr>
                <th>{t('proposals.list.col.proposal')}</th>
                <th>{t('proposals.list.col.entry')}</th>
                <th>{t('proposals.list.col.status')}</th>
                <th>{t('proposals.list.col.by')}</th>
                <th>{t('proposals.list.col.similar')}</th>
                <th>{t('proposals.list.col.decision')}</th>
              </tr>
            </thead>
            <tbody>
              {proposals.map(p => {
                const top = topSimilarity(p.validation);
                const pending = p.status === 'PROPOSED';
                return (
                  <React.Fragment key={p.proposal_id}>
                    <tr>
                      <td className="whitespace-nowrap text-ink">{p.proposal_id}</td>
                      <td className="min-w-[14rem] max-w-[24rem]">
                        {p.status === 'APPROVED' ? <Go to={factorHref(p.entry.id)} arrow={false}>{p.entry.id}</Go> : <span className="text-ink">{p.entry.id}</span>}
                        <div className="text-[12px] text-ink-4">
                          <Code>{p.entry.expression}</Code>
                        </div>
                        {p.entry.expression_set && <div className="text-[12px] text-ink-4">{t('proposals.list.expressionSet', { set: p.entry.expression_set })}</div>}
                      </td>
                      <td>
                        <Tag tone={statusTone(p.status)}>{statusText(t, p.status)}</Tag>
                      </td>
                      <td>
                        {p.submitted_by}
                        <div className="text-[12px] text-ink-4">{isoDay(p.submitted_at)}</div>
                      </td>
                      <td className="min-w-[8rem] break-words">
                        {top ? t('proposals.list.similarValue', { factor: top.entries[0] ?? top.factor, corr: num(top.correlation, 2) }) : NO_DATA}
                      </td>
                      <td className="min-w-[12rem]">
                        {pending ? (
                          <span className="flex flex-wrap gap-2">
                            <button type="button" className="sf-btn sf-btn-action sf-btn-sm" onClick={() => setActing({ id: p.proposal_id, kind: 'approve' })}>
                              {t('proposals.list.approve')}
                            </button>
                            <button type="button" className="sf-btn sf-btn-secondary sf-btn-sm" onClick={() => setActing({ id: p.proposal_id, kind: 'decline' })}>
                              {t('proposals.list.decline')}
                            </button>
                            <button type="button" className="sf-btn sf-btn-secondary sf-btn-sm" onClick={() => setActing({ id: p.proposal_id, kind: 'withdraw' })}>
                              {t('proposals.list.withdraw')}
                            </button>
                          </span>
                        ) : p.decided_by ? (
                          <span className="break-words text-ink-3">
                            {t('proposals.list.decisionValue', { by: p.decided_by, day: isoDay(p.decided_at) })}
                            {p.decision_note && <span className="block text-[12px] text-ink-4">{p.decision_note}</span>}
                          </span>
                        ) : (
                          NO_DATA
                        )}
                      </td>
                    </tr>
                    {acting?.id === p.proposal_id && (
                      <tr>
                        <td colSpan={6}>
                          <DecisionBox
                            proposal={p}
                            kind={acting.kind}
                            cost={cost}
                            onCancel={() => setActing(null)}
                            onDone={result => {
                              setActing(null);
                              setApproved(acting.kind === 'approve' ? result : null);
                              onChanged();
                            }}
                          />
                        </td>
                      </tr>
                    )}
                  </React.Fragment>
                );
              })}
              {!proposals.length && (
                <tr>
                  <td colSpan={6} className="text-ink-3">
                    {t('proposals.list.empty')}
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </div>
    </Panel>
  );
};
