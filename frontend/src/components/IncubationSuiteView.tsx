import React from 'react';

import { StrategyDeskView } from './StrategyDeskView';

export type IncubationTab = 'desk' | 'runs' | 'attribution';

/**
 * Strategy performance (#/models/strategies). The page title, environment and the link to OMS
 * sit on the performance readout, which is the only summary on this screen.
 */
export const IncubationSuiteView: React.FC<{ initialTab?: IncubationTab }> = () => <StrategyDeskView embedded />;
