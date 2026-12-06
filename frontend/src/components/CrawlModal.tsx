import React, { useState } from 'react';
import { Play, X } from 'lucide-react';
import { api } from '../api';
import { LOCATION_HUBS } from '../types';

interface CrawlModalProps {
  open: boolean;
  onClose: () => void;
  onStarted: (msg: string) => void;
  onError: (msg: string) => void;
}

export const CrawlModal: React.FC<CrawlModalProps> = ({ open, onClose, onStarted, onError }) => {
  const [country, setCountry] = useState('India');
  const [stateHub, setStateHub] = useState('Pune');
  const [minScore, setMinScore] = useState(50);
  const [sendMail, setSendMail] = useState(false);
  const [submitting, setSubmitting] = useState(false);

  if (!open) return null;

  const hubs = LOCATION_HUBS[country] || LOCATION_HUBS.All;

  const handleCountryChange = (nextCountry: string) => {
    setCountry(nextCountry);
    const nextHubs = LOCATION_HUBS[nextCountry] || LOCATION_HUBS.All;
    setStateHub(nextCountry === 'India' ? 'Pune' : nextHubs[0].val);
  };

  const handleLaunch = async () => {
    setSubmitting(true);
    try {
      const res = await api.triggerCrawl({
        country,
        state: stateHub,
        min_score: minScore,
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
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/75 p-4"
      role="dialog"
      aria-modal="true"
      aria-labelledby="crawlModalTitle"
    >
      <div className="animate-sheet-enter bg-[#11141c] border border-[rgba(238,240,245,0.12)] rounded-[16px] max-w-md w-full overflow-hidden">
        <div className="px-6 py-4 bg-[#07080d] border-b border-[rgba(238,240,245,0.08)] flex items-center justify-between">
          <div>
            <h2 id="crawlModalTitle" className="text-[16px] font-medium text-[#eef0f5]">
              Run targeted crawl
            </h2>
            <p className="text-[12px] text-[#7a8296] mt-0.5">
              Scan Greenhouse, Lever, Ashby, SmartRecruiters, LinkedIn, and Firecrawl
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

        <div className="p-6 space-y-4">
          <div>
            <label htmlFor="crawlCountrySelect" className="block text-[12px] text-[#a3a9b8] mb-1">
              Target country
            </label>
            <select
              id="crawlCountrySelect"
              value={country}
              onChange={(e) => handleCountryChange(e.target.value)}
              className="w-full h-9 px-3 rounded-[8px] bg-[#0b0d14] border border-[rgba(238,240,245,0.1)] text-[13px] text-[#eef0f5] focus:outline-none focus:border-[#4cc38a]"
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
              className="w-full h-9 px-3 rounded-[8px] bg-[#0b0d14] border border-[rgba(238,240,245,0.1)] text-[13px] text-[#eef0f5] focus:outline-none focus:border-[#4cc38a]"
            >
              {hubs.map((h) => (
                <option key={h.val} value={h.val}>
                  {h.label}
                </option>
              ))}
            </select>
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
