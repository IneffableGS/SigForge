import React, { useState } from 'react';
import { useSigForge } from '../context/SigForgeContext';
import { AuditLogEntry } from '../types';
import {
  Terminal,
  Filter,
  Download,
  ShieldAlert,
  ShieldCheck,
  Activity,
  Layers,
  Cpu,
} from 'lucide-react';
import { useI18n } from '../i18n';

export const AuditTrail: React.FC = () => {
  const { auditLogs } = useSigForge();
  const { t, formatTime } = useI18n();
  const [planeFilter, setPlaneFilter] = useState<string>('all');
  const [levelFilter, setLevelFilter] = useState<string>('all');
  const [searchQuery, setSearchQuery] = useState<string>('');

  const filteredLogs = auditLogs.filter(log => {
    if (planeFilter !== 'all' && log.plane !== planeFilter) return false;
    if (levelFilter !== 'all' && log.level !== levelFilter) return false;
    if (searchQuery && !log.message.toLowerCase().includes(searchQuery.toLowerCase())) return false;
    return true;
  });

  const getLevelBadge = (level: AuditLogEntry['level']) => {
    switch (level) {
      case 'INFO':
        return <span className="px-1.5 py-0.5 rounded text-[11px] font-bold bg-slate-800 text-slate-300 font-mono">INFO</span>;
      case 'WARN':
        return <span className="px-1.5 py-0.5 rounded text-[11px] font-bold bg-amber-950 text-amber-400 border border-amber-800 font-mono">WARN</span>;
      case 'ERROR':
        return <span className="px-1.5 py-0.5 rounded text-[11px] font-bold bg-rose-950 text-rose-300 border border-rose-800 font-mono">ERROR</span>;
      case 'GATE':
        return <span className="px-1.5 py-0.5 rounded text-[11px] font-bold bg-slate-900 text-slate-300 border border-slate-700 font-mono">GATE</span>;
      case 'EXECUTION':
        return <span className="px-1.5 py-0.5 rounded text-[11px] font-bold bg-emerald-950 text-emerald-300 border border-emerald-800 font-mono">EXEC</span>;
    }
  };

  const getPlaneColor = (plane: AuditLogEntry['plane']) => {
    switch (plane) {
      case 'Cognition':
        return 'text-cyan-400';
      case 'Policy':
        return 'text-amber-400';
      case 'Execution':
        return 'text-emerald-400';
      case 'Evolution':
        return 'text-slate-300';
      case 'Control':
        return 'text-slate-400';
    }
  };

  const exportLogsAsJson = () => {
    const dataStr = 'data:text/json;charset=utf-8,' + encodeURIComponent(JSON.stringify(filteredLogs, null, 2));
    const downloadAnchor = document.createElement('a');
    downloadAnchor.setAttribute('href', dataStr);
    downloadAnchor.setAttribute('download', `sigforge_audit_${Date.now()}.json`);
    document.body.appendChild(downloadAnchor);
    downloadAnchor.click();
    downloadAnchor.remove();
  };

  return (
    <div className="bg-surface border border-slate-800 rounded-xl p-5 shadow-xl space-y-4">
      {/* Header and Filter Controls */}
      <div className="flex flex-wrap items-center justify-between gap-4 pb-4 border-b border-slate-800">
        <div className="flex items-center space-x-2.5">
          <Terminal className="w-5 h-5 text-cyan-400" />
          <div>
            <h3 className="font-extrabold text-sm text-slate-100">
              {t('audit.title')}
            </h3>
            <p className="text-xs text-slate-400 mt-0.5">
              {t('audit.subtitle')}
            </p>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          {/* Search box */}
          <input
            type="text"
            placeholder={t('audit.searchPlaceholder')}
            value={searchQuery}
            onChange={e => setSearchQuery(e.target.value)}
            className="bg-slate-900 border border-slate-800 rounded-lg px-2.5 py-1 text-xs text-slate-200 font-mono focus:outline-none focus:border-cyan-500 w-36"
          />

          {/* Plane filter */}
          <select
            value={planeFilter}
            onChange={e => setPlaneFilter(e.target.value)}
            className="bg-slate-900 border border-slate-800 rounded-lg px-2 py-1 text-xs text-slate-300 font-mono focus:outline-none focus:border-cyan-500"
          >
            <option value="all">{t('audit.allPlanes')}</option>
            <option value="Cognition">Cognition</option>
            <option value="Policy">Policy</option>
            <option value="Execution">Execution</option>
            <option value="Evolution">Evolution</option>
            <option value="Control">Control</option>
          </select>

          {/* Level filter */}
          <select
            value={levelFilter}
            onChange={e => setLevelFilter(e.target.value)}
            className="bg-slate-900 border border-slate-800 rounded-lg px-2 py-1 text-xs text-slate-300 font-mono focus:outline-none focus:border-cyan-500"
          >
            <option value="all">{t('audit.allLevels')}</option>
            <option value="INFO">INFO</option>
            <option value="GATE">GATE</option>
            <option value="EXECUTION">EXECUTION</option>
            <option value="WARN">WARN</option>
            <option value="ERROR">ERROR</option>
          </select>

          {/* Export JSON button */}
          <button
            onClick={exportLogsAsJson}
            className="px-2.5 py-1 rounded-lg bg-slate-800 hover:bg-slate-700 text-slate-300 text-xs font-mono flex items-center space-x-1.5 transition-all border border-slate-700"
          >
            <Download className="w-3.5 h-3.5" />
            <span>{t('audit.export')}</span>
          </button>
        </div>
      </div>

      {/* Log Feed Table */}
      <div className="space-y-1.5 max-h-[600px] overflow-y-auto pr-1">
        {filteredLogs.length === 0 ? (
          <div className="py-12 text-center text-slate-400 text-xs font-mono">
            {t('audit.empty')}
          </div>
        ) : (
          filteredLogs.map(log => (
            <div
              key={log.id}
              className="p-2.5 bg-slate-950/70 border border-slate-800/80 rounded-lg text-xs font-mono hover:border-slate-700 transition-all flex items-start space-x-3"
            >
              <span className="text-slate-400 text-[11px] whitespace-nowrap mt-0.5">
                {formatTime(log.timestamp)}
              </span>

              <div className="flex-shrink-0 mt-0.5">{getLevelBadge(log.level)}</div>

              {/* the plane as a plain tag, not a bracketed pseudo-code label (DESIGN.md: The Real-Command Rule) */}
              <span className={`px-1.5 py-0.5 rounded-md bg-slate-900 border border-slate-800 text-[11px] font-semibold whitespace-nowrap ${getPlaneColor(log.plane)}`}>
                {log.plane}
              </span>

              <span className="text-slate-200 flex-1 leading-relaxed">{log.message}</span>
            </div>
          ))
        )}
      </div>
    </div>
  );
};
