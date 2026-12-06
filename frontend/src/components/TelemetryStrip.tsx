import React from 'react';
import type { StatsResponse } from '../types';

interface TelemetryStripProps {
  stats: StatsResponse | null;
  activeStatus: string;
  minScore: number;
  onSelectStatus: (status: string) => void;
  onSelectMinScore: (score: number) => void;
}

export const TelemetryStrip: React.FC<TelemetryStripProps> = ({
  stats,
  activeStatus,
  minScore,
  onSelectStatus,
  onSelectMinScore,
}) => {
  const total = stats?.total_jobs ?? 0;
  const high = stats?.high_matches ?? 0;
  const contacted = stats?.contacted_jobs ?? 0;
  const interviewing = stats?.interviewing_jobs ?? 0;
  const companies = stats?.distinct_companies ?? 0;

  const isAllActive = activeStatus === 'all' && minScore === 0;
  const isHighActive = minScore >= 70;
  const isContactedActive = activeStatus === 'contacted';
  const isInterviewingActive = activeStatus === 'interviewing';

  const cardClass = (active: boolean) =>
    `text-left rounded-[12px] p-4 border transition-colors active:scale-[0.99] ${
      active
        ? 'bg-[#1a1e28] border-[rgba(238,240,245,0.2)] shadow-[inset_0_1px_0_rgba(255,255,255,0.08)]'
        : 'bg-[#11141c] hover:bg-[#1a1e28] border-[rgba(238,240,245,0.08)]'
    }`;

  const segments = [
    { label: 'New', count: stats?.new_jobs ?? 0, color: '#7a8296' },
    { label: 'Saved', count: stats?.saved_jobs ?? 0, color: '#e2a336' },
    { label: 'Applied', count: stats?.applied_jobs ?? 0, color: '#6ea8fe' },
    { label: 'Contacted', count: contacted, color: '#a3a9b8' },
    { label: 'Interviewing', count: interviewing, color: '#4cc38a' },
  ];
  const segmentSum = Math.max(
    1,
    segments.reduce((acc, s) => acc + s.count, 0)
  );

  return (
    <section aria-label="Pipeline telemetry" className="grid grid-cols-1 xl:grid-cols-12 gap-3">
      {/* 4 Compact Stat Numbers (No decorative icons, clean tabular hierarchy) */}
      <div className="xl:col-span-8 grid grid-cols-2 sm:grid-cols-4 gap-3">
        <button
          type="button"
          onClick={() => onSelectStatus('all')}
          aria-pressed={isAllActive}
          className={cardClass(isAllActive)}
        >
          <div className="text-[12px] text-[#7a8296]">Tracked roles</div>
          <div className="text-[28px] leading-none font-medium text-[#eef0f5] font-mono-tabular mt-2">
            {total}
          </div>
          <div className="text-[12px] text-[#a3a9b8] mt-2 font-mono-tabular">
            {companies} companies
          </div>
        </button>

        <button
          type="button"
          onClick={() => onSelectMinScore(isHighActive ? 0 : 70)}
          aria-pressed={isHighActive}
          className={cardClass(isHighActive)}
        >
          <div className="text-[12px] text-[#7a8296]">High fit (70%+)</div>
          <div className="text-[28px] leading-none font-medium text-[#4cc38a] font-mono-tabular mt-2">
            {high}
          </div>
          <div className="text-[12px] text-[#a3a9b8] mt-2 font-mono-tabular">
            {total > 0 ? `${Math.round((high / total) * 100)}% of feed` : '0% of feed'}
          </div>
        </button>

        <button
          type="button"
          onClick={() => onSelectStatus(isContactedActive ? 'all' : 'contacted')}
          aria-pressed={isContactedActive}
          className={cardClass(isContactedActive)}
        >
          <div className="text-[12px] text-[#7a8296]">Outreach sent</div>
          <div className="text-[28px] leading-none font-medium text-[#eef0f5] font-mono-tabular mt-2">
            {contacted}
          </div>
          <div className="text-[12px] text-[#a3a9b8] mt-2 font-mono-tabular">
            {stats?.applied_jobs ?? 0} applied
          </div>
        </button>

        <button
          type="button"
          onClick={() => onSelectStatus(isInterviewingActive ? 'all' : 'interviewing')}
          aria-pressed={isInterviewingActive}
          className={cardClass(isInterviewingActive)}
        >
          <div className="text-[12px] text-[#7a8296]">Interviewing</div>
          <div className="text-[28px] leading-none font-medium text-[#eef0f5] font-mono-tabular mt-2">
            {interviewing}
          </div>
          <div className="text-[12px] text-[#a3a9b8] mt-2 font-mono-tabular">
            {stats?.today_jobs ?? 0} crawled today
          </div>
        </button>
      </div>

      {/* Asymmetric Pipeline Distribution Block */}
      <div className="xl:col-span-4 bg-[#11141c] border border-[rgba(238,240,245,0.08)] rounded-[12px] p-4 flex flex-col justify-between">
        <div className="flex items-center justify-between text-[12px] mb-3">
          <span className="text-[#a3a9b8]">Pipeline distribution</span>
          <span className="font-mono-tabular text-[#7a8296]">
            {stats?.yesterday_jobs ?? 0} yesterday
          </span>
        </div>

        <div className="h-2.5 w-full rounded-[4px] bg-[#1a1e28] overflow-hidden flex gap-0.5">
          {segments.map((seg) => {
            if (seg.count <= 0) return null;
            const widthPct = (seg.count / segmentSum) * 100;
            return (
              <div
                key={seg.label}
                style={{ width: `${widthPct}%`, backgroundColor: seg.color }}
                title={`${seg.label}: ${seg.count}`}
              />
            );
          })}
        </div>

        <div className="flex flex-wrap items-center gap-x-4 gap-y-1.5 mt-3 text-[12px]">
          {segments.map((seg) => (
            <div key={seg.label} className="flex items-center gap-1.5 text-[#a3a9b8]">
              <span
                className="w-2 h-2 rounded-full shrink-0"
                style={{ backgroundColor: seg.color }}
              />
              <span>{seg.label}</span>
              <span className="font-mono-tabular text-[#7a8296]">{seg.count}</span>
            </div>
          ))}
        </div>
      </div>
    </section>
  );
};
