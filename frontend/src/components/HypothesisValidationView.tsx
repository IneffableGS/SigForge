import React from 'react';
import { HypothesisSection } from './hypotheses/HypothesisSection';

/**
 * Research hypotheses (#/research/validation). A hypothesis is written down here, with the condition
 * that would refute it and the path it is meant to take. The test itself runs on the page that path
 * opens (factor discovery, a backtest, a preregistered unit), so this screen only keeps the record
 * and how far each idea has gone.
 */
export const HypothesisValidationView: React.FC = () => (
  <div className="space-y-6">
    <HypothesisSection onChanged={() => undefined} />
  </div>
);
