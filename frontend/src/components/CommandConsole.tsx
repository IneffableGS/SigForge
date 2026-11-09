import React, { useState } from 'react';
import { useSigForge } from '../context/SigForgeContext';
import { Terminal, Send, Play, Sparkles, HelpCircle } from 'lucide-react';
import { useI18n } from '../i18n';
import { isNum } from '../utils/math';
import { backendIntentFor } from '../utils/draftIntent';

export const CommandConsole: React.FC = () => {
  const { runAnalysis, selectedSymbol, generateTradeIntent, councilConsensus, addAuditLog, hypotheses, safetyState, latestAnalysis } = useSigForge();
  // No backend analysis for the selected symbol: stance, conviction and forecasts read "--".
  const hasConsensus = councilConsensus.source === 'backend';
  const bpsOrNull = (bps: number) => (isNum(bps) ? bps : null);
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
      result = t('console.forecast', {
        symbol: selectedSymbol,
        h1: bpsOrNull(councilConsensus.horizonBpsExpected.h1),
        h4: bpsOrNull(councilConsensus.horizonBpsExpected.h4),
        h12: bpsOrNull(councilConsensus.horizonBpsExpected.h12),
        h24: bpsOrNull(councilConsensus.horizonBpsExpected.h24),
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
    <div className="bg-surface border border-slate-800 rounded-xl p-4 shadow-xl text-xs">
      <div className="flex items-center justify-between pb-2 mb-3 border-b border-slate-800/80">
        <div className="flex items-center space-x-2 text-cyan-400">
          <Terminal className="w-4 h-4" />
          <span className="font-semibold text-sm text-slate-100">{t('console.title')}</span>
        </div>
        <span className="text-[11px] text-slate-400">{t('console.gateway')}</span>
      </div>

      {/* Preset shortcut buttons */}
      <div className="flex flex-wrap gap-1.5 mb-3">
        {presetCommands.map((preset, idx) => (
          <button
            key={idx}
            onClick={() => handleRunCommand(preset)}
            className="px-2 py-1 bg-slate-900 hover:bg-slate-800 text-slate-300 rounded border border-slate-800 text-[11px] transition-all hover:border-cyan-500/50 flex items-center gap-1"
          >
            <Play className="w-2.5 h-2.5 text-cyan-400 fill-current" />
            <span className="font-code">{preset}</span>
          </button>
        ))}
      </div>

      {/* Input box */}
      <form
        onSubmit={e => {
          e.preventDefault();
          handleRunCommand(command);
        }}
        className="flex items-center space-x-2 mb-3"
      >
        <div className="flex-1 relative">
          <Terminal className="absolute left-2.5 top-1/2 -translate-y-1/2 w-3.5 h-3.5 text-slate-500" aria-hidden="true" />
          <input
            type="text"
            placeholder={t('console.placeholder')}
            value={command}
            onChange={e => setCommand(e.target.value)}
            className="w-full bg-slate-950 border border-slate-800 rounded-lg pl-7 pr-3 py-1.5 text-slate-100 font-code placeholder-slate-500 focus:outline-none focus:border-cyan-500"
          />
        </div>
        <button
          type="submit"
          title={t('console.send')}
          aria-label={t('console.send')}
          className="px-3 py-1.5 bg-cyan-600 hover:bg-cyan-500 text-slate-950 font-bold rounded-lg transition-all"
        >
          <Send className="w-3.5 h-3.5" />
        </button>
      </form>

      {/* Console output display */}
      <div className="space-y-2 max-h-48 overflow-y-auto bg-slate-950/80 p-3 rounded-lg border border-slate-800">
        {!outputHistory.length && <div className="text-[11px] text-slate-500">{t('console.empty')}</div>}
        {outputHistory.map((item, idx) => (
          <div key={idx} className="border-b border-slate-900 pb-2 last:border-0 last:pb-0">
            <div className="flex items-center justify-between text-slate-400 text-[11px]">
              <span className="text-slate-200 font-semibold font-code">{item.cmd}</span>
              <span>{item.time}</span>
            </div>
            <pre className="text-slate-300 text-[11px] whitespace-pre-wrap mt-1 leading-relaxed font-code">
              {item.result}
            </pre>
          </div>
        ))}
      </div>
    </div>
  );
};
