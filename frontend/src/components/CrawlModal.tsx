import React, { useEffect, useState } from 'react';
import { Globe, Play, Plus, Trash2, X } from 'lucide-react';
import { api } from '../api';
import { LOCATION_HUBS, type CareerSite } from '../types';

interface CrawlModalProps {
  open: boolean;
  onClose: () => void;
  onStarted: (msg: string) => void;
  onError: (msg: string) => void;
}

const FRESHNESS_OPTIONS = [
  { days: 1, label: 'Last 24h' },
  { days: 2, label: 'Last 2 days' },
  { days: 7, label: 'Last 7 days' },
  { days: 14, label: 'Last 14 days' },
];

export const CrawlModal: React.FC<CrawlModalProps> = ({ open, onClose, onStarted, onError }) => {
  const [country, setCountry] = useState('India');
  const [stateHub, setStateHub] = useState('Pune');
  const [minScore, setMinScore] = useState(50);
  const [daysBack, setDaysBack] = useState(2);
  const [sendMail, setSendMail] = useState(false);
  const [submitting, setSubmitting] = useState(false);

  const [sites, setSites] = useState<CareerSite[]>([]);
  const [newCompany, setNewCompany] = useState('');
  const [newUrl, setNewUrl] = useState('');

  useEffect(() => {
    if (!open) return;
    api
      .getCareerSites()
      .then((res) => setSites(res.sites || []))
      .catch(() => {});
  }, [open]);

  if (!open) return null;

  const hubs = LOCATION_HUBS[country] || LOCATION_HUBS.All;

  const handleCountryChange = (nextCountry: string) => {
    setCountry(nextCountry);
    const nextHubs = LOCATION_HUBS[nextCountry] || LOCATION_HUBS.All;
    setStateHub(nextCountry === 'India' ? 'Pune' : nextHubs[0].val);
  };

  const handleAddSite = async () => {
    if (!newUrl.trim()) return;
    try {
      const res = await api.addCareerSite(newCompany.trim() || 'Company', newUrl.trim());
      setSites(res.sites || []);
      setNewCompany('');
      setNewUrl('');
    } catch (err) {
      onError(err instanceof Error ? err.message : 'Failed to add career page');
    }
  };

  const handleRemoveSite = async (url: string) => {
    try {
      const res = await api.deleteCareerSite(url);
      setSites(res.sites || []);
    } catch (err) {
      onError(err instanceof Error ? err.message : 'Failed to remove career page');
    }
  };

  const handleLaunch = async () => {
    setSubmitting(true);
    try {
      const res = await api.triggerCrawl({
        country,
        state: stateHub,
        min_score: minScore,
        days_back: daysBack,
        send_mail: sendMail,
      });
      onStarted(res.message || `Started crawl for ${country} (${stateHub})`);
      onClose();
    } catch (err) {
      onError(err instanceof Error ? err.message : 'Failed to start crawler');
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div
      onClick={(e) => {
        if (e.target === e.currentTarget) onClose();
      }}
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/75 p-4"
      role="dialog"
      aria-modal="true"
      aria-labelledby="crawlModalTitle"
    >
      <div className="animate-sheet-enter bg-[#11141c] border border-[rgba(238,240,245,0.12)] rounded-[16px] max-w-lg w-full max-h-[90vh] flex flex-col overflow-hidden">
        <div className="px-6 py-4 bg-[#07080d] border-b border-[rgba(238,240,245,0.08)] flex items-center justify-between">
          <div>
            <h2 id="crawlModalTitle" className="text-[16px] font-medium text-[#eef0f5]">
              Run targeted crawl
            </h2>
            <p className="text-[12px] text-[#7a8296] mt-0.5">
              Scans ATS APIs, LinkedIn, Firecrawl, and your saved company career pages
            </p>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close crawl modal"
            className="p-2 rounded-[8px] text-[#a3a9b8] hover:text-[#eef0f5] hover:bg-[#1a1e28] transition-colors"
          >
            <X className="w-4 h-4" strokeWidth={1.5} />
          </button>
        </div>

        <div className="p-6 overflow-y-auto space-y-4">
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <div>
              <label htmlFor="crawlCountrySelect" className="block text-[12px] text-[#a3a9b8] mb-1">
                Target country
              </label>
              <select
                id="crawlCountrySelect"
                value={country}
                onChange={(e) => handleCountryChange(e.target.value)}
                className="w-full h-9 px-3 rounded-[8px] bg-[#0b0d14] border border-[rgba(238,240,245,0.1)] text-[13px] text-[#eef0f5] focus:border-[#4cc38a]"
              >
                <option value="India">India</option>
                <option value="United States">United States</option>
                <option value="Europe">Europe / UK</option>
                <option value="Remote">Worldwide Remote</option>
                <option value="All">All locations</option>
              </select>
            </div>

            <div>
              <label htmlFor="crawlHubSelect" className="block text-[12px] text-[#a3a9b8] mb-1">
                Tech hub
              </label>
              <select
                id="crawlHubSelect"
                value={stateHub}
                onChange={(e) => setStateHub(e.target.value)}
                className="w-full h-9 px-3 rounded-[8px] bg-[#0b0d14] border border-[rgba(238,240,245,0.1)] text-[13px] text-[#eef0f5] focus:border-[#4cc38a]"
              >
                {hubs.map((h) => (
                  <option key={h.val} value={h.val}>
                    {h.label}
                  </option>
                ))}
              </select>
            </div>
          </div>

          {/* Freshness Window */}
          <div>
            <div className="text-[12px] text-[#a3a9b8] mb-1.5">Posted within</div>
            <div className="grid grid-cols-4 gap-1.5">
              {FRESHNESS_OPTIONS.map((opt) => {
                const active = daysBack === opt.days;
                return (
                  <button
                    key={opt.days}
                    type="button"
                    onClick={() => setDaysBack(opt.days)}
                    className={`h-8 rounded-[6px] text-[12px] font-mono-tabular border transition-colors ${
                      active
                        ? 'bg-[#1a1e28] text-[#4cc38a] border-[rgba(76,195,138,0.4)]'
                        : 'bg-[#0b0d14] text-[#a3a9b8] border-[rgba(238,240,245,0.08)] hover:text-[#eef0f5]'
                    }`}
                  >
                    {opt.label}
                  </button>
                );
              })}
            </div>
          </div>

          <div>
            <div className="flex items-center justify-between text-[12px] mb-1.5">
              <span className="text-[#a3a9b8]">Minimum match score</span>
              <span className="font-mono-tabular text-[#eef0f5]">{minScore}%</span>
            </div>
            <input
              type="range"
              min={0}
              max={90}
              step={5}
              value={minScore}
              onChange={(e) => setMinScore(Number(e.target.value))}
              className="w-full accent-[#4cc38a] cursor-pointer"
            />
          </div>

          {/* Custom Company Career Pages */}
          <div className="pt-2 border-t border-[rgba(238,240,245,0.08)] space-y-2.5">
            <div className="flex items-center gap-1.5 text-[12px] text-[#a3a9b8]">
              <Globe className="w-3.5 h-3.5 text-[#7a8296]" strokeWidth={1.5} />
              <span>Direct company career pages ({sites.length})</span>
            </div>

            <div className="flex gap-1.5">
              <input
                type="text"
                value={newCompany}
                onChange={(e) => setNewCompany(e.target.value)}
                placeholder="Company"
                className="w-28 h-8 px-2.5 rounded-[6px] bg-[#0b0d14] border border-[rgba(238,240,245,0.1)] text-[12px] text-[#eef0f5] placeholder-[#7a8296] focus:border-[#4cc38a]"
              />
              <input
                type="url"
                value={newUrl}
                onChange={(e) => setNewUrl(e.target.value)}
                placeholder="https://company.com/careers"
                className="flex-1 h-8 px-2.5 rounded-[6px] bg-[#0b0d14] border border-[rgba(238,240,245,0.1)] text-[12px] text-[#eef0f5] placeholder-[#7a8296] focus:border-[#4cc38a]"
              />
              <button
                type="button"
                onClick={handleAddSite}
                className="h-8 px-2.5 rounded-[6px] bg-[#1a1e28] hover:bg-[#232836] border border-[rgba(238,240,245,0.08)] text-[12px] text-[#eef0f5] inline-flex items-center gap-1"
              >
                <Plus className="w-3.5 h-3.5" strokeWidth={1.5} />
                <span>Add</span>
              </button>
            </div>

            {sites.length > 0 ? (
              <div className="space-y-1 max-h-28 overflow-y-auto">
                {sites.map((s) => (
                  <div
                    key={s.url}
                    className="flex items-center justify-between gap-2 px-2.5 py-1.5 rounded-[6px] bg-[#0b0d14] border border-[rgba(238,240,245,0.06)] text-[12px]"
                  >
                    <div className="min-w-0 truncate">
                      <span className="text-[#eef0f5]">{s.company}</span>
                      <span className="text-[#7a8296] ml-2 font-mono-tabular">{s.url}</span>
                    </div>
                    <button
                      type="button"
                      onClick={() => handleRemoveSite(s.url)}
                      aria-label={`Remove ${s.company}`}
                      className="text-[#7a8296] hover:text-[#e5484d] p-0.5"
                    >
                      <Trash2 className="w-3.5 h-3.5" strokeWidth={1.5} />
                    </button>
                  </div>
                ))}
              </div>
            ) : null}
          </div>

          <label className="flex items-center gap-2.5 text-[13px] text-[#a3a9b8] cursor-pointer pt-1">
            <input
              type="checkbox"
              checked={sendMail}
              onChange={(e) => setSendMail(e.target.checked)}
              className="rounded border-[rgba(238,240,245,0.2)] bg-[#0b0d14] accent-[#4cc38a]"
            />
            <span>Send daily briefing email after crawl finishes</span>
          </label>
        </div>

        <div className="px-6 py-3.5 bg-[#07080d] border-t border-[rgba(238,240,245,0.08)] flex items-center justify-end gap-2">
          <button
            type="button"
            onClick={onClose}
            className="h-9 px-3 rounded-[8px] text-[12px] text-[#a3a9b8] hover:text-[#eef0f5] transition-colors"
          >
            Cancel
          </button>
          <button
            type="button"
            disabled={submitting}
            onClick={handleLaunch}
            className="h-9 px-4 rounded-[8px] bg-[#eef0f5] hover:bg-white text-[#0b0d14] font-medium text-[12px] inline-flex items-center gap-1.5 transition-colors disabled:opacity-50"
          >
            <Play className="w-3.5 h-3.5" strokeWidth={1.5} />
            <span>{submitting ? 'Starting...' : 'Start crawl'}</span>
          </button>
        </div>
      </div>
    </div>
  );
};
