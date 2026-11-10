import React, { useState } from 'react';
import { useSigForge } from '../context/SigForgeContext';
import { AuditLogEntry } from '../types';
import { Download } from 'lucide-react';
import { useI18n } from '../i18n';
import { ScreenHead, Panel } from './ui/Panel';
import { Tag } from './ui/Tag';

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
        return <Tag>INFO</Tag>;
      case 'WARN':
        return <Tag tone="warn">WARN</Tag>;
      case 'ERROR':
        return <Tag tone="down">ERROR</Tag>;
      case 'GATE':
        return <Tag>GATE</Tag>;
      case 'EXECUTION':
        return <Tag>EXEC</Tag>;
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
    <div className="space-y-7">
      <ScreenHead title={t('audit.title')} lede={t('audit.subtitle')}>
        <div className="flex flex-wrap items-center gap-2 pb-4">
          {/* Search box */}
          <input
            type="text"
            placeholder={t('audit.searchPlaceholder')}
            value={searchQuery}
            onChange={e => setSearchQuery(e.target.value)}
            className="sf-field w-full sm:w-56"
          />

          {/* Plane filter */}
          <select
            value={planeFilter}
            onChange={e => setPlaneFilter(e.target.value)}
            className="sf-field w-auto"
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
            className="sf-field w-auto"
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
            className="sf-btn sf-btn-secondary sm:ml-auto"
          >
            <Download className="w-3.5 h-3.5" />
            <span>{t('audit.export')}</span>
          </button>
        </div>

        {/* Log Feed Table */}
        {filteredLogs.length === 0 ? (
          <div className="sf-empty">{t('audit.empty')}</div>
        ) : (
          <div className="sf-table-scroll max-h-[600px] overflow-y-auto">
            <table className="sf-table">
              <tbody>
                {filteredLogs.map(log => (
                  <tr key={log.id}>
                    <td className="whitespace-nowrap text-ink-3">{formatTime(log.timestamp)}</td>
                    <td>{getLevelBadge(log.level)}</td>
                    {/* the plane as a plain tag, not a bracketed pseudo-code label (DESIGN.md: The Real-Command Rule) */}
                    <td className="whitespace-nowrap text-ink-3">{log.plane}</td>
                    <td className="min-w-[16rem] text-ink [overflow-wrap:anywhere]">{log.message}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </ScreenHead>
    </div>
  );
};
