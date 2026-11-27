import React from 'react';

import { useI18n } from '../i18n';
import type { ReadState } from '../hooks/useResearchObjects';
import type { FactorProposals } from '../utils/factorProposals';
import { ProposalForm, type ProposalPrefill } from './proposals/ProposalForm';
import { ProposalTable } from './proposals/ProposalTable';
import { ErrorNotice } from './proposals/shared';

// Factor proposals on the discovery page: the form with its check, and the list with the owner's decisions.
// The proposal read is GET /api/research/factor-proposals; the writes are the POSTs inside the two parts.

export const FactorProposalSection: React.FC<{
  proposals: ReadState<FactorProposals>;
  onLibraryChanged: () => void;
  prefill?: ProposalPrefill | null;
  existingEntryIds?: ReadonlySet<string>;
  existingFactorIds?: ReadonlySet<string>;
}> = ({ proposals, onLibraryChanged, prefill, existingEntryIds, existingFactorIds }) => {
  const { t } = useI18n();
  const data = proposals.data;
  return (
    <div id="factor-proposal-form" className="space-y-6">
      {proposals.error && <ErrorNotice>{t('proposals.readFailed', { error: proposals.error })}</ErrorNotice>}
      {data?.detail && <ErrorNotice>{t('proposals.storeUnreadable', { detail: data.detail })}</ErrorNotice>}
      <ProposalForm
        data={data}
        onSubmitted={() => void proposals.refresh()}
        prefill={prefill}
        existingEntryIds={existingEntryIds}
        existingFactorIds={existingFactorIds}
      />
      {data && (
        <ProposalTable
          proposals={data.proposals}
          cost={data.cost}
          onChanged={() => {
            void proposals.refresh();
            onLibraryChanged();
          }}
        />
      )}
    </div>
  );
};
