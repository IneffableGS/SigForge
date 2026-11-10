import React, { useState } from 'react';
import { useSigForge } from '../context/SigForgeContext';
import { Terminal, Send, Play, Sparkles, HelpCircle } from 'lucide-react';
import { useI18n } from '../i18n';
import { isNum } from '../utils/math';
import { backendIntentFor } from '../utils/draftIntent';
import { Panel } from './ui/Panel';

export const CommandConsole: React.FC = () => {
  const { runAnalysis, selectedSymbol, generateTradeIntent, councilConsensus, addAuditLog, hypotheses, safetyState, latestAnalysis } = useSigForge();
  // No backend analysis for the selected symbol: stance, conviction and forecasts read "--".
  const hasConsensus = councilConsensus.source === 'backend';
  const bpsOrNull = (bps: number | null | undefined) => (isNum(bps) ? bps : null);
  const { t, formatTime } = useI18n();
  const [command, setCommand] = useState<string>('');
  // Starts empty: only commands actually run here are logged (DESIGN.md: The Bound-Indicator Rule).
  const [outputHistory, setOutputHistory] = useState<Array<{ cmd: string; result: string; time: string }>>([]);

  // The real CLI name (`sf`, pyproject [project.scripts]); each is an existing sf / sf admin subcommand.
  const presetCommands = [
    `sf analyze ${selectedSymbol}`,
    `sf ask "Funding carry outlook"`,
    `sf forecast-walkforward ${selectedSymbol}`,
    `sf admin alpha-report`,
    `sf admin ops-gate`,
  ];

  const handleRunCommand = async (cmdToRun: string) => {
    const raw = cmdToRun.trim();
    if (!raw) return;

    const time = formatTime(new Date());
    let result = '';

    if (raw.startsWith('sig-forge analyze') || raw.startsWith('sf analyze')) {
      result = t('console.analyze', {
        symbol: selectedSymbol,
        stance: hasConsensus ? councilConsensus.overallStance : null,
        conviction: hasConsensus ? councilConsensus.convictionPct : null,
      });
      await runAnalysis();
    } else if (raw.includes('ask')) {
      result = t('console.askSummary', { symbol: selectedSymbol, stance: hasConsensus ? councilConsensus.overallStance : null });
      addAuditLog({
        level: 'INFO',
        plane: 'Cognition',
        message: t('console.askAudit', { cmd: raw }),
      });
    } else if (raw.includes('forecast')) {
      const fc = councilConsensus.forecast;
      result = t('console.forecast', {
        symbol: selectedSymbol,
        bars: fc && isNum(fc.horizonBars) ? fc.horizonBars : null,
        tf: fc?.timeframe ?? null,
        trend: fc?.trend ?? null,
        ret: bpsOrNull(fc?.returnBps),
        conf: fc && isNum(fc.confidence) ? `${(fc.confidence * 100).toFixed(0)}%` : null,
      });
    } else if (raw.includes('alpha-report')) {
      const countBy = (status: string) => hypotheses.filter(h => h.status === status).length;
      result = t('console.alphaReport', {
        total: hypotheses.length,
        backlog: countBy('backlog'),
        validating: countBy('validating'),
        passed: countBy('passed'),
        shadow: countBy('shadow'),
        smallCapital: countBy('small_capital'),
        production: countBy('production'),
      });
    } else if (raw.includes('ops-gate')) {
      result = t('console.opsGate', { state: safetyState });
    } else if (raw.includes('trade') && !hasConsensus) {
      // No analysis means no direction: nothing is drafted from an empty council.
      result = t('console.tradeNoConsensus', { symbol: selectedSymbol });
    } else if (raw.includes('trade')) {
      // Only the backend's execution intent gives a direction; HOLD drafts nothing.
      const backendIntent = backendIntentFor(latestAnalysis, selectedSymbol);
      if (!backendIntent) {
        result = t('console.tradeHold', { symbol: selectedSymbol });
      } else {
        const intent = generateTradeIntent(backendIntent.side, { backend: backendIntent });
        result = intent
          ? t('console.tradeDrafted', { side: intent.direction, lev: intent.leverage })
          : t('console.tradeBlocked');
      }
    } else {
      result = t('console.unknown', { cmd: raw });
    }

    setOutputHistory(prev => [{ cmd: raw, result, time }, ...prev]);
    setCommand('');
  };

  return (
    <Panel title={t('console.title')} meta={t('console.gateway')} className="flex flex-col text-xs">
      {/* The real sf commands, one click each; the command itself is the label */}
      <ul className="flex flex-wrap gap-1.5" aria-label={t('console.title')}>
        {presetCommands.map((preset, idx) => (
          <li key={idx}>
            <button
              type="button"
              onClick={() => handleRunCommand(preset)}
              className="sf-btn sf-btn-secondary sf-btn-sm font-normal"
            >
              <Play className="w-2.5 h-2.5 text-tide fill-current shrink-0" aria-hidden="true" />
              <span className="font-code text-[12px]">{preset}</span>
            </button>
          </li>
        ))}
      </ul>

      <form
        onSubmit={e => {
          e.preventDefault();
          handleRunCommand(command);
        }}
        className="mt-4 flex items-center gap-2"
      >
        <label className="flex-1 relative min-w-0">
          <span className="sr-only">{t('console.placeholder')}</span>
          <Terminal className="absolute left-3 top-1/2 -translate-y-1/2 w-3.5 h-3.5 text-ink-4 pointer-events-none" aria-hidden="true" />
          <input
            type="text"
            placeholder={t('console.placeholder')}
            value={command}
            onChange={e => setCommand(e.target.value)}
            className="sf-field pl-8 font-code text-[13px]"
          />
        </label>
        <button
          type="submit"
          title={t('console.send')}
          aria-label={t('console.send')}
          className="sf-btn sf-btn-action w-9 px-0 shrink-0"
        >
          <Send className="w-3.5 h-3.5" aria-hidden="true" />
        </button>
      </form>

      {/* What ran here, newest first; nothing until a command runs */}
      <div className="mt-4 sf-well max-h-56 overflow-y-auto" aria-live="polite">
        {!outputHistory.length && <p className="text-[13px] text-ink-4">{t('console.empty')}</p>}
        <div className="sf-rows">
          {outputHistory.map((item, idx) => (
            <div key={idx} className="py-2 first:pt-0 last:pb-0">
              <div className="flex items-baseline justify-between gap-3 text-[12px] text-ink-4">
                <span className="text-ink font-semibold font-code break-all">{item.cmd}</span>
                <span className="shrink-0 tabular-nums">{item.time}</span>
              </div>
              <pre className="mt-1 text-ink-2 text-[12px] whitespace-pre-wrap leading-relaxed font-code">{item.result}</pre>
            </div>
          ))}
        </div>
      </div>
    </Panel>
  );
};
