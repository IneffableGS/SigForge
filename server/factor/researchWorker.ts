import { executeBacktestOnDatasets, runLiveHistoricalBacktestWithSnapshot, type LoadedSymbolData } from '../strategyBacktestEngine';
import type { StrategySpecV1 } from '../strategySpecDsl';
import { PROSPECTIVE_HOLDOUT_LOCK_UTC } from '../researchContracts';
import { runFactorResearchStudy } from './factorResearchEngine';
import { runMultiFactorFusionStudy } from './multiFactorFusionEngine';
import { runM3PortfolioSuite, runSharedCapitalPortfolioBacktest, type PortfolioBacktestConfig } from './portfolioBacktestEngine';
import type { ResearchJobType } from './researchJobManager';
import { runM4aValidationSuite } from './validationSuite';

export type ResearchWork =
  | { type: ResearchJobType; interval: '1d' | '4h' }
  | { type: 'custom_portfolio'; config: PortfolioBacktestConfig }
  | { type: 'bounded_strategy_backtest'; spec: StrategySpecV1; options: BuilderOptions }
  | { type: 'snapshot_strategy_backtest'; spec: StrategySpecV1; options: BuilderOptions; datasets: LoadedSymbolData[] };

type BuilderOptions = Parameters<typeof executeBacktestOnDatasets>[2];

export interface WorkResult {
  resultSummary: Record<string, unknown>;
  artifactPath?: string;
}

export type WorkerReply = { result: WorkResult } | { error: string };

async function runWork(work: ResearchWork): Promise<WorkResult> {
  switch (work.type) {
    case 'm1r_factor_study': {
      const report = runFactorResearchStudy({ interval: work.interval });
      return {
        resultSummary: { interval: work.interval, elapsedMs: report.elapsedMs, nEff: report.trialAccounting.eigenvalueEffectiveDof },
        artifactPath: 'data_runs/research_factors/factor_study_' + work.interval + '.latest.json',
      };
    }
    case 'm2_fusion_eval': {
      const report = runMultiFactorFusionStudy({ intervals: ['1d', '4h'] });
      return {
        resultSummary: { elapsedMs: report.elapsedMs, best1d: report.bestModel1d, best4h: report.bestModel4h },
        artifactPath: 'data_runs/research_factors/m2_fusion_study.latest.json',
      };
    }
    case 'm3_portfolio_suite': {
      const report = runM3PortfolioSuite();
      return {
        resultSummary: { elapsedMs: report.elapsedMs, trials: report.totalTrialsRecorded, top: report.topCandidateIds },
        artifactPath: 'data_runs/research_factors/m3_portfolio_suite.latest.json',
      };
    }
    case 'm4a_validation': {
      const report = runM4aValidationSuite();
      return {
        resultSummary: { elapsedMs: report.elapsedMs, pbo: report.cscvPbo.pbo, verdict: report.overallM4aVerdict },
        artifactPath: 'data_runs/research_factors/m4a_validation.latest.json',
      };
    }
    case 'bounded_strategy_backtest': {
      const result = await runLiveHistoricalBacktestWithSnapshot(work.spec, {
        ...work.options,
        endTimeMs: Math.min(Date.now(), Date.parse(PROSPECTIVE_HOLDOUT_LOCK_UTC)) - 1,
        pitUniverseStatus: 'NON_PIT_PUBLIC_REST_UNIVERSE',
      });
      return { resultSummary: result };
    }
    case 'snapshot_strategy_backtest': {
      return {
        resultSummary: { run: executeBacktestOnDatasets(work.spec, work.datasets, work.options) },
      };
    }
    case 'custom_portfolio': {
      const { dailyReturns: _dailyReturns, ...result } = runSharedCapitalPortfolioBacktest(work.config);
      return { resultSummary: { result } };
    }
  }
}

if (process.send) {
  process.once('message', async (work: ResearchWork) => {
    let reply: WorkerReply;
    try {
      reply = { result: await runWork(work) };
    } catch (err) {
      reply = { error: err instanceof Error ? err.message : String(err) };
    }
    process.send?.(reply, () => process.disconnect?.());
  });
}
