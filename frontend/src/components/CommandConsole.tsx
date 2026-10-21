import React, { useState } from 'react';
import { useSigForge } from '../context/SigForgeContext';
import { Terminal, Send, Play, Sparkles, HelpCircle } from 'lucide-react';

export const CommandConsole: React.FC = () => {
  const { runAnalysis, selectedSymbol, generateTradeIntent, councilConsensus, addAuditLog, hypotheses, safetyState } = useSigForge();
  const [command, setCommand] = useState<string>('');
  const [outputHistory, setOutputHistory] = useState<Array<{ cmd: string; result: string; time: string }>>([
    {
      cmd: 'sig-forge serve --no-watch',
      result: 'API & observation runtime listening on 0.0.0.0:8000. Heartbeat active. Lightweight Charts dashboard ready.',
      time: '06:30:12',
    },
  ]);

  const presetCommands = [
    `sig-forge analyze ${selectedSymbol}`,
    `sig-forge ask "Funding carry outlook"`,
    `sig-forge forecast-walkforward ${selectedSymbol}`,
    `sig-forge admin alpha-report`,
    `sig-forge admin ops-gate`,
  ];

  const handleRunCommand = async (cmdToRun: string) => {
    const raw = cmdToRun.trim();
    if (!raw) return;

    const time = new Date().toLocaleTimeString();
    let result = '';

    if (raw.startsWith('sig-forge analyze') || raw.startsWith('sf analyze')) {
      result = `已请求后端决策管线分析 ${selectedSymbol}（结果见 Pipeline 面板；无模型时后端 fail-closed）。\n` +
        `[L4 Council] 当前共识: ${councilConsensus.overallStance} (Conviction: ${councilConsensus.convictionPct}%).`;
      await runAnalysis();
    } else if (raw.includes('ask')) {
      result = `[READONLY SUMMARY - ${selectedSymbol}]\n` +
        `Council stance: ${councilConsensus.overallStance}.\n` +
        `Funding / OI: 本控制台不拉取，见行情面板。`;
      addAuditLog({
        level: 'INFO',
        plane: 'Cognition',
        message: `ReadOnly Ask summary executed: "${raw}"`,
      });
    } else if (raw.includes('forecast')) {
      result = `L2 Forecast Walkforward (${selectedSymbol}):\n` +
        `* 1h Horizon: ${councilConsensus.horizonBpsExpected.h1} bps expected\n` +
        `* 4h Horizon: ${councilConsensus.horizonBpsExpected.h4} bps expected\n` +
        `* 12h Horizon: ${councilConsensus.horizonBpsExpected.h12} bps expected\n` +
        `* 24h Horizon: ${councilConsensus.horizonBpsExpected.h24} bps expected`;
    } else if (raw.includes('alpha-report')) {
      const countBy = (status: string) => hypotheses.filter(h => h.status === status).length;
      result = `Alpha 假设计数（仅前端列表，不代表门禁结论）:\n` +
        `Total: ${hypotheses.length}\n` +
        `backlog: ${countBy('backlog')} / validating: ${countBy('validating')} / passed: ${countBy('passed')}\n` +
        `shadow: ${countBy('shadow')} / small_capital: ${countBy('small_capital')} / production: ${countBy('production')}`;
    } else if (raw.includes('ops-gate')) {
      result = `Safety State（后端 kill switch 状态）: ${safetyState}\n` +
        `运行 python -m sigforge.governance check 获取门禁结论`;
    } else if (raw.includes('trade')) {
      const dir = (councilConsensus.overallStance === 'SHORT' || councilConsensus.compositeScore < -0.05) ? 'SELL' : 'BUY';
      const lev = councilConsensus.recommendedLeverage || 2;
      const intent = generateTradeIntent(dir, 0.05, lev);
      result = intent
        ? `已起草 TradeIntent（未审批）：${dir} ${lev}x，见 Execution 面板。`
        : `TradeIntent 未生成（被前端预检阻止，原因见审计日志）。`;
    } else {
      result = `未识别的命令: "${raw}"。本控制台只是前端快捷面板，未向后端发送任何命令。`;
    }

    setOutputHistory(prev => [{ cmd: raw, result, time }, ...prev]);
    setCommand('');
  };

  return (
    <div className="bg-[#0b101d] border border-slate-800 rounded-xl p-4 shadow-xl font-mono text-xs">
      <div className="flex items-center justify-between pb-2 mb-3 border-b border-slate-800/80">
        <div className="flex items-center space-x-2 text-cyan-400">
          <Terminal className="w-4 h-4" />
          <span className="font-extrabold text-slate-100 tracking-wide uppercase">SigForge Interactive CLI</span>
        </div>
        <span className="text-[10px] text-slate-400">FastAPI & CLI Gateway</span>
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
            <span>{preset}</span>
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
          <span className="absolute left-2.5 top-2 text-cyan-400 font-bold">$</span>
          <input
            type="text"
            placeholder="Enter command (e.g. sig-forge analyze BTC/USDT)..."
            value={command}
            onChange={e => setCommand(e.target.value)}
            className="w-full bg-slate-950 border border-slate-800 rounded-lg pl-7 pr-3 py-1.5 text-slate-100 placeholder-slate-600 focus:outline-none focus:border-cyan-500"
          />
        </div>
        <button
          type="submit"
          className="px-3 py-1.5 bg-cyan-600 hover:bg-cyan-500 text-slate-950 font-bold rounded-lg transition-all"
        >
          <Send className="w-3.5 h-3.5" />
        </button>
      </form>

      {/* Console output display */}
      <div className="space-y-2 max-h-48 overflow-y-auto bg-slate-950/80 p-3 rounded-lg border border-slate-900">
        {outputHistory.map((item, idx) => (
          <div key={idx} className="border-b border-slate-900 pb-2 last:border-0 last:pb-0">
            <div className="flex items-center justify-between text-slate-400 text-[10px]">
              <span className="text-cyan-400 font-bold">$ {item.cmd}</span>
              <span>{item.time}</span>
            </div>
            <pre className="text-slate-300 text-[11px] whitespace-pre-wrap mt-1 leading-relaxed font-mono">
              {item.result}
            </pre>
          </div>
        ))}
      </div>
    </div>
  );
};
