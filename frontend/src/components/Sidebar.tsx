import React from 'react';
import { Calendar, Globe, Radio, RotateCcw, SlidersHorizontal, X } from 'lucide-react';
import { LOCATION_HUBS, type JobsFilterState, type StatsResponse } from '../types';

interface SidebarProps {
  filters: JobsFilterState;
  stats: StatsResponse | null;
  onUpdate: (patch: Partial<JobsFilterState>) => void;
  onReset: () => void;
  mobileOpen: boolean;
  onCloseMobile: () => void;
}

export const Sidebar: React.FC<SidebarProps> = ({
  filters,
  stats,
  onUpdate,
  onReset,
  mobileOpen,
  onCloseMobile,
}) => {
  const statusItems: { id: string; label: string; count: number }[] = [
    { id: 'all', label: 'All openings', count: stats?.total_jobs ?? 0 },
    { id: 'new', label: 'New', count: stats?.new_jobs ?? 0 },
    { id: 'saved', label: 'Saved', count: stats?.saved_jobs ?? 0 },
    { id: 'applied', label: 'Applied', count: stats?.applied_jobs ?? 0 },
    { id: 'contacted', label: 'Contacted', count: stats?.contacted_jobs ?? 0 },
    { id: 'interviewing', label: 'Interviewing', count: stats?.interviewing_jobs ?? 0 },
    { id: 'not_applied', label: 'Not applied', count: stats?.not_applied_jobs ?? 0 },
    { id: 'fake_or_not_found', label: 'Flagged', count: stats?.flagged_jobs ?? 0 },
  ];

  const dateItems: { id: string; label: string; count?: number }[] = [
    { id: 'all', label: 'All dates' },
    { id: 'today', label: 'Today', count: stats?.today_jobs ?? 0 },
    { id: 'yesterday', label: 'Yesterday', count: stats?.yesterday_jobs ?? 0 },
    { id: 'last_7_days', label: 'Last 7 days' },
  ];

  const hubs = LOCATION_HUBS[filters.country] || LOCATION_HUBS.All;
  const isCustomDate =
    filters.crawlDate !== 'all' &&
    filters.crawlDate !== 'today' &&
    filters.crawlDate !== 'yesterday' &&
    filters.crawlDate !== 'last_7_days';

  const handleCountryChange = (country: string) => {
    const nextHubs = LOCATION_HUBS[country] || LOCATION_HUBS.All;
    const nextState = country === 'India' ? 'Pune' : nextHubs[0].val;
    onUpdate({ country, state: nextState, page: 1 });
  };

  const railContent = (
    <div className="flex h-full flex-col bg-[#07080d] border-r border-[rgba(238,240,245,0.08)] px-4 py-5 overflow-y-auto">
      {/* Product Wordmark */}
      <div className="flex items-center justify-between mb-6 px-1">
        <div className="flex items-center gap-2.5">
          <div className="w-7 h-7 rounded-[6px] bg-[#1a1e28] border border-[rgba(238,240,245,0.1)] flex items-center justify-center text-[#4cc38a]">
            <Radio className="w-4 h-4" strokeWidth={1.5} />
          </div>
          <div>
            <div className="text-[15px] font-medium text-[#eef0f5] leading-none tracking-[-0.01em]">
              Job Radar
            </div>
            <div className="text-[12px] text-[#7a8296] mt-1">Sarthak Joshi</div>
          </div>
        </div>
        <button
          type="button"
          onClick={onCloseMobile}
          className="lg:hidden p-1.5 rounded-[6px] text-[#a3a9b8] hover:text-[#eef0f5] hover:bg-[#1a1e28] transition-colors"
          aria-label="Close navigation"
        >
          <X className="w-4 h-4" strokeWidth={1.5} />
        </button>
      </div>

      {/* Pipeline Status */}
      <div className="mb-6">
        <div className="text-[12px] font-medium text-[#7a8296] px-2 mb-2">Pipeline</div>
        <nav className="space-y-0.5" aria-label="Pipeline filter">
          {statusItems.map((item) => {
            const active = filters.status === item.id;
            return (
              <button
                key={item.id}
                type="button"
                onClick={() => {
                  onUpdate({ status: item.id, page: 1 });
                  onCloseMobile();
                }}
                className={`w-full h-9 px-2.5 rounded-[8px] flex items-center justify-between text-[13px] transition-colors ${
                  active
                    ? 'bg-[#1a1e28] text-[#eef0f5] font-medium shadow-[inset_0_1px_0_rgba(255,255,255,0.08)]'
                    : 'text-[#a3a9b8] hover:text-[#eef0f5] hover:bg-[#11141c]'
                }`}
              >
                <span className="truncate">{item.label}</span>
                <span
                  className={`font-mono-tabular text-[12px] ${
                    active ? 'text-[#4cc38a]' : 'text-[#7a8296]'
                  }`}
                >
                  {item.count}
                </span>
              </button>
            );
          })}
        </nav>
      </div>

      {/* Crawled Date */}
      <div className="mb-6">
        <div className="flex items-center gap-2 text-[12px] font-medium text-[#7a8296] px-2 mb-2">
          <Calendar className="w-3.5 h-3.5" strokeWidth={1.5} />
          <span>Crawled date</span>
        </div>
        <div className="space-y-0.5">
          {dateItems.map((item) => {
            const active = filters.crawlDate === item.id;
            return (
              <button
                key={item.id}
                type="button"
                onClick={() => {
                  onUpdate({ crawlDate: item.id, page: 1 });
                  onCloseMobile();
                }}
                className={`w-full h-9 px-2.5 rounded-[8px] flex items-center justify-between text-[13px] transition-colors ${
                  active
                    ? 'bg-[#1a1e28] text-[#eef0f5] font-medium shadow-[inset_0_1px_0_rgba(255,255,255,0.08)]'
                    : 'text-[#a3a9b8] hover:text-[#eef0f5] hover:bg-[#11141c]'
                }`}
              >
                <span>{item.label}</span>
                {item.count !== undefined ? (
                  <span
                    className={`font-mono-tabular text-[12px] ${
                      active ? 'text-[#4cc38a]' : 'text-[#7a8296]'
                    }`}
                  >
                    {item.count}
                  </span>
                ) : null}
              </button>
            );
          })}
          <div className="pt-2 px-1">
            <label htmlFor="sidebarDatePick" className="block text-[11px] text-[#7a8296] mb-1">
              Specific crawl day
            </label>
            <input
              id="sidebarDatePick"
              type="date"
              value={isCustomDate ? filters.crawlDate : ''}
              onChange={(e) => onUpdate({ crawlDate: e.target.value || 'all', page: 1 })}
              className="w-full h-8 px-2 rounded-[6px] bg-[#11141c] border border-[rgba(238,240,245,0.08)] text-[12px] font-mono-tabular text-[#eef0f5] focus:outline-none focus:border-[#4cc38a]"
            />
          </div>
        </div>
      </div>

      {/* Location & Score */}
      <div className="mb-6 space-y-3 px-1">
        <div className="flex items-center gap-2 text-[12px] font-medium text-[#7a8296]">
          <Globe className="w-3.5 h-3.5" strokeWidth={1.5} />
          <span>Target market</span>
        </div>

        <div>
          <label htmlFor="countrySelect" className="block text-[11px] text-[#7a8296] mb-1">
            Country
          </label>
          <select
            id="countrySelect"
            value={filters.country}
            onChange={(e) => handleCountryChange(e.target.value)}
            className="w-full h-9 px-2.5 rounded-[8px] bg-[#11141c] border border-[rgba(238,240,245,0.08)] text-[13px] text-[#eef0f5] focus:outline-none focus:border-[#4cc38a]"
          >
            <option value="India">India</option>
            <option value="United States">United States</option>
            <option value="Europe">Europe / UK</option>
            <option value="Remote">Worldwide Remote</option>
            <option value="All">All locations</option>
          </select>
        </div>

        <div>
          <label htmlFor="hubSelect" className="block text-[11px] text-[#7a8296] mb-1">
            Tech hub
          </label>
          <select
            id="hubSelect"
            value={filters.state}
            onChange={(e) => onUpdate({ state: e.target.value, page: 1 })}
            className="w-full h-9 px-2.5 rounded-[8px] bg-[#11141c] border border-[rgba(238,240,245,0.08)] text-[13px] text-[#eef0f5] focus:outline-none focus:border-[#4cc38a]"
          >
            {hubs.map((h) => (
              <option key={h.val} value={h.val}>
                {h.label}
              </option>
            ))}
          </select>
        </div>

        <div className="pt-1">
          <div className="flex items-center justify-between text-[12px] mb-1.5">
            <span className="flex items-center gap-1.5 text-[#7a8296]">
              <SlidersHorizontal className="w-3.5 h-3.5" strokeWidth={1.5} />
              <span>Minimum score</span>
            </span>
            <span className="font-mono-tabular text-[#eef0f5]">{filters.minScore}%</span>
          </div>
          <input
            type="range"
            min={0}
            max={100}
            step={5}
            value={filters.minScore}
            onChange={(e) => onUpdate({ minScore: Number(e.target.value), page: 1 })}
            aria-label="Minimum match score"
            className="w-full accent-[#4cc38a] cursor-pointer"
          />
          <div className="grid grid-cols-4 gap-1 mt-2">
            {[0, 50, 70, 80].map((val) => {
              const active = filters.minScore === val;
              return (
                <button
                  key={val}
                  type="button"
                  onClick={() => onUpdate({ minScore: val, page: 1 })}
                  className={`h-7 rounded-[6px] text-[11px] font-mono-tabular transition-colors border ${
                    active
                      ? 'bg-[#1a1e28] text-[#4cc38a] border-[rgba(76,195,138,0.35)]'
                      : 'bg-[#11141c] text-[#a3a9b8] border-[rgba(238,240,245,0.08)] hover:text-[#eef0f5]'
                  }`}
                >
                  {val === 0 ? 'All' : `${val}%`}
                </button>
              );
            })}
          </div>
        </div>
      </div>

      {/* Reset at bottom */}
      <div className="mt-auto pt-4 border-t border-[rgba(238,240,245,0.08)]">
        <button
          type="button"
          onClick={() => {
            onReset();
            onCloseMobile();
          }}
          className="w-full h-9 px-3 rounded-[8px] flex items-center justify-center gap-2 text-[13px] text-[#a3a9b8] hover:text-[#eef0f5] bg-[#11141c] border border-[rgba(238,240,245,0.08)] transition-colors"
        >
          <RotateCcw className="w-3.5 h-3.5" strokeWidth={1.5} />
          <span>Reset filters</span>
        </button>
      </div>
    </div>
  );

  return (
    <>
      {/* Desktop rail */}
      <aside className="hidden lg:block w-[260px] shrink-0 sticky top-0 h-screen">
        {railContent}
      </aside>

      {/* Mobile drawer */}
      {mobileOpen ? (
        <div className="fixed inset-0 z-50 lg:hidden flex">
          <div
            className="fixed inset-0 bg-black/70"
            onClick={onCloseMobile}
            aria-hidden="true"
          />
          <aside className="relative w-[272px] max-w-[85vw] h-full z-10">{railContent}</aside>
        </div>
      ) : null}
    </>
  );
};
