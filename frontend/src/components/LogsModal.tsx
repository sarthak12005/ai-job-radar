import React, { useCallback, useEffect, useState } from 'react';
import { RefreshCw, X } from 'lucide-react';
import { api } from '../api';

interface LogsModalProps {
  open: boolean;
  onClose: () => void;
}

export const LogsModal: React.FC<LogsModalProps> = ({ open, onClose }) => {
  const [logs, setLogs] = useState<string[]>([]);
  const [filter, setFilter] = useState('');
  const [loading, setLoading] = useState(false);

  const loadLogs = useCallback(async () => {
    setLoading(true);
    try {
      const adminKey = localStorage.getItem('job_radar_admin_key') || undefined;
      const res = await api.getLogs(150, adminKey);
      setLogs(res.logs || []);
    } catch (err) {
      setLogs([`[WARNING] ${err instanceof Error ? err.message : 'Unable to load logs'}`]);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    if (!open) return;
    loadLogs();
    const timer = setInterval(loadLogs, 4000);
    return () => clearInterval(timer);
  }, [open, loadLogs]);

  if (!open) return null;

  const filtered = logs.filter(
    (line) => !filter.trim() || line.toLowerCase().includes(filter.trim().toLowerCase())
  );

  return (
    <div
      onClick={(e) => {
        if (e.target === e.currentTarget) onClose();
      }}
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/75 p-4"
      role="dialog"
      aria-modal="true"
      aria-labelledby="logsModalTitle"
    >
      <div className="animate-sheet-enter bg-[#11141c] border border-[rgba(238,240,245,0.12)] rounded-[16px] max-w-4xl w-full max-h-[88vh] flex flex-col overflow-hidden">
        <div className="px-6 py-4 bg-[#07080d] border-b border-[rgba(238,240,245,0.08)] flex items-center justify-between gap-4">
          <div>
            <h2 id="logsModalTitle" className="text-[16px] font-medium text-[#eef0f5]">
              Application logs
            </h2>
            <p className="text-[12px] text-[#7a8296] mt-0.5">
              Polling backend stream every 4 seconds
            </p>
          </div>
          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={loadLogs}
              className="h-8 px-2.5 rounded-[6px] bg-[#1a1e28] border border-[rgba(238,240,245,0.08)] text-[12px] text-[#eef0f5] inline-flex items-center gap-1.5"
            >
              <RefreshCw className={`w-3.5 h-3.5 ${loading ? 'animate-spin' : ''}`} strokeWidth={1.5} />
              <span>Refresh</span>
            </button>
            <button
              type="button"
              onClick={onClose}
              aria-label="Close logs modal"
              className="p-2 rounded-[8px] text-[#a3a9b8] hover:text-[#eef0f5] hover:bg-[#1a1e28] transition-colors"
            >
              <X className="w-4 h-4" strokeWidth={1.5} />
            </button>
          </div>
        </div>

        <div className="p-4 border-b border-[rgba(238,240,245,0.08)] bg-[#0b0d14]">
          <input
            type="text"
            value={filter}
            onChange={(e) => setFilter(e.target.value)}
            placeholder="Filter by keyword (ERROR, LinkedIn, Greenhouse)"
            className="w-full h-9 px-3 rounded-[8px] bg-[#11141c] border border-[rgba(238,240,245,0.1)] text-[12px] font-mono-tabular text-[#eef0f5] placeholder-[#7a8296] focus:border-[#4cc38a]"
          />
        </div>

        <div className="p-4 overflow-y-auto bg-[#07080d] font-mono-tabular text-[12px] leading-relaxed space-y-1 min-h-[300px]">
          {filtered.length === 0 ? (
            <div className="text-[#7a8296]">No matching log lines.</div>
          ) : (
            filtered.map((line, i) => (
              <div
                key={i}
                className={
                  line.includes('[ERROR]')
                    ? 'text-[#e5484d]'
                    : line.includes('[WARNING]')
                      ? 'text-[#e2a336]'
                      : 'text-[#a3a9b8]'
                }
              >
                {line}
              </div>
            ))
          )}
        </div>
      </div>
    </div>
  );
};
