import React from 'react';
import {
  ArrowUpRight,
  Calendar,
  Copy,
  FileText,
  GraduationCap,
  MapPin,
  Send,
  ShieldCheck,
} from 'lucide-react';
import { STATUS_LABELS, type Job, type JobStatus } from '../types';

interface JobCardProps {
  job: Job;
  activeSearch?: string;
  onStatusChange: (jobId: string, nextStatus: JobStatus) => void;
  onSkillClick: (skill: string) => void;
  onOpenDetails: (job: Job) => void;
  onOpenOutreach: (job: Job) => void;
  onOpenPrep: (job: Job) => void;
  onCopyLinkedInNote: (job: Job) => void;
}

const CORE_STACK = new Set([
  'nestjs',
  'node.js',
  'nodejs',
  'typescript',
  'postgresql',
  'redis',
  'bullmq',
  'docker',
  'mongodb',
]);

export const JobCard: React.FC<JobCardProps> = ({
  job,
  activeSearch = '',
  onStatusChange,
  onSkillClick,
  onOpenDetails,
  onOpenOutreach,
  onOpenPrep,
  onCopyLinkedInNote,
}) => {
  const score = job.match_score || 0;
  const initial = (job.company || 'C').trim().charAt(0).toUpperCase();
  const crawledIso =
    job.crawled_date || (job.last_scraped_at || job.created_at || '').slice(0, 10);
  const crawledTag =
    job.crawled_tag || (crawledIso ? `Crawled ${crawledIso}` : 'Crawled recently');

  const isToday = crawledTag === 'Crawled Today';
  const isYesterday = crawledTag === 'Crawled Yesterday';

  const contacts = job.linkedin_contacts || [];
  const searchUrl =
    job.linkedin_search_url ||
    `https://www.linkedin.com/search/results/people/?keywords=${encodeURIComponent(
      job.company
    )}+technical+recruiter`;

  return (
    <article className="bg-[#11141c] hover:bg-[#141822] border border-[rgba(238,240,245,0.08)] hover:border-[rgba(238,240,245,0.14)] rounded-[12px] p-5 transition-colors space-y-4">
      <div className="flex flex-col md:flex-row md:items-start justify-between gap-4">
        {/* Left: Monogram + Job Metadata */}
        <div className="flex items-start gap-3.5 min-w-0 flex-1">
          <div className="w-10 h-10 rounded-[8px] bg-[#1a1e28] border border-[rgba(238,240,245,0.08)] flex items-center justify-center text-[14px] font-medium text-[#eef0f5] shrink-0">
            {initial}
          </div>

          <div className="min-w-0 flex-1 space-y-1.5">
            {/* Meta Line (quiet mono + tabular match figure) */}
            <div className="flex flex-wrap items-center gap-x-2.5 gap-y-1 text-[12px]">
              <span
                className={`inline-flex items-center gap-1.5 font-mono-tabular font-medium ${
                  score >= 80
                    ? 'text-[#4cc38a]'
                    : score >= 70
                      ? 'text-[#6ea8fe]'
                      : 'text-[#e2a336]'
                }`}
              >
                <span
                  className="w-1.5 h-1.5 rounded-full"
                  style={{
                    backgroundColor:
                      score >= 80 ? '#4cc38a' : score >= 70 ? '#6ea8fe' : '#e2a336',
                  }}
                />
                {score}% match
              </span>

              <span className="text-[#7a8296]">/</span>
              <span className="text-[#a3a9b8] font-mono-tabular">
                {job.source || 'ATS portal'}
              </span>

              {job.is_verified !== false ? (
                <>
                  <span className="text-[#7a8296]">/</span>
                  <span
                    className="inline-flex items-center gap-1 text-[#a3a9b8]"
                    title={job.verification_badge || 'Verified single role'}
                  >
                    <ShieldCheck className="w-3.5 h-3.5 text-[#4cc38a]" strokeWidth={1.5} />
                    <span>{job.verification_tier || 'Verified direct'}</span>
                  </span>
                </>
              ) : null}

              <span className="text-[#7a8296]">/</span>
              <span
                className={`inline-flex items-center gap-1 font-mono-tabular px-2 py-0.5 rounded-[6px] border ${
                  isToday
                    ? 'text-[#4cc38a] bg-[#4cc38a]/10 border-[#4cc38a]/25'
                    : isYesterday
                      ? 'text-[#6ea8fe] bg-[#6ea8fe]/10 border-[#6ea8fe]/25'
                      : 'text-[#a3a9b8] bg-[#1a1e28] border-[rgba(238,240,245,0.08)]'
                }`}
                title={crawledIso ? `Crawled on ${crawledIso}` : undefined}
              >
                <Calendar className="w-3 h-3" strokeWidth={1.5} />
                <span>{crawledTag}</span>
              </span>
            </div>

            {/* Title & Company */}
            <div>
              <h3 className="text-[15px] font-medium text-[#eef0f5] leading-snug">
                <a
                  href={job.url}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="hover:underline underline-offset-2"
                >
                  {job.title}
                </a>
              </h3>
              <div className="flex flex-wrap items-center gap-x-2 gap-y-1 text-[13px] text-[#a3a9b8] mt-0.5">
                <span className="text-[#eef0f5]">{job.company}</span>
                <span className="text-[#7a8296]">•</span>
                <span className="inline-flex items-center gap-1 text-[#a3a9b8]">
                  <MapPin className="w-3.5 h-3.5 text-[#7a8296]" strokeWidth={1.5} />
                  <span>{job.location || 'Remote'}</span>
                </span>
                {job.date_posted ? (
                  <>
                    <span className="text-[#7a8296]">•</span>
                    <span className="font-mono-tabular text-[12px] text-[#7a8296]">
                      Posted {job.date_posted}
                    </span>
                  </>
                ) : null}
              </div>
            </div>

            {/* Match Summary */}
            {job.match_summary ? (
              <p className="text-[13px] text-[#a3a9b8] leading-relaxed line-clamp-2 max-w-[75ch]">
                {job.match_summary}
              </p>
            ) : null}

            {/* Skill Chips */}
            {job.matched_skills && job.matched_skills.length > 0 ? (
              <div className="flex flex-wrap gap-1.5 pt-1">
                {job.matched_skills.map((skill) => {
                  const isCore = CORE_STACK.has(skill.toLowerCase());
                  const isMatchedFilter =
                    activeSearch.trim().length > 0 &&
                    skill.toLowerCase() === activeSearch.trim().toLowerCase();
                  return (
                    <button
                      key={skill}
                      type="button"
                      onClick={() => onSkillClick(skill)}
                      className={`h-7 sm:h-6 px-2.5 sm:px-2 rounded-[6px] text-[12px] border transition-colors ${
                        isMatchedFilter
                          ? 'bg-[#4cc38a]/15 text-[#4cc38a] border-[#4cc38a]/35'
                          : isCore
                            ? 'bg-[#1a1e28] text-[#eef0f5] border-[rgba(238,240,245,0.14)] hover:border-[rgba(238,240,245,0.28)]'
                            : 'bg-[#0b0d14] text-[#7a8296] border-[rgba(238,240,245,0.08)] hover:text-[#eef0f5]'
                      }`}
                    >
                      {skill}
                    </button>
                  );
                })}
              </div>
            ) : null}
          </div>
        </div>

        {/* Right: Actions */}
        <div className="flex flex-wrap items-center gap-2 shrink-0">
          <select
            aria-label={`Update status for ${job.title}`}
            value={job.status || 'new'}
            onChange={(e) => onStatusChange(job._id, e.target.value as JobStatus)}
            className="min-h-[40px] sm:min-h-0 h-9 px-2.5 rounded-[8px] bg-[#0b0d14] border border-[rgba(238,240,245,0.1)] text-[12px] text-[#eef0f5] focus:border-[#4cc38a]"
          >
            {Object.entries(STATUS_LABELS).map(([val, label]) => (
              <option key={val} value={val}>
                {label}
              </option>
            ))}
          </select>

          <button
            type="button"
            onClick={() => onOpenDetails(job)}
            className="min-h-[40px] sm:min-h-0 h-9 px-3 rounded-[8px] bg-[#1a1e28] hover:bg-[#232836] border border-[rgba(238,240,245,0.08)] text-[12px] text-[#eef0f5] inline-flex items-center gap-1.5 transition-colors active:scale-[0.98]"
          >
            <FileText className="w-3.5 h-3.5 text-[#a3a9b8]" strokeWidth={1.5} />
            <span>View JD</span>
          </button>

          <button
            type="button"
            onClick={() => onOpenPrep(job)}
            className="min-h-[40px] sm:min-h-0 h-9 px-3 rounded-[8px] bg-[#1a1e28] hover:bg-[#232836] border border-[rgba(238,240,245,0.08)] text-[12px] text-[#eef0f5] inline-flex items-center gap-1.5 transition-colors active:scale-[0.98]"
          >
            <GraduationCap className="w-3.5 h-3.5 text-[#a3a9b8]" strokeWidth={1.5} />
            <span>Prep</span>
          </button>

          <button
            type="button"
            onClick={() => onOpenOutreach(job)}
            className="min-h-[40px] sm:min-h-0 h-9 px-3 rounded-[8px] bg-[#eef0f5] hover:bg-white text-[#0b0d14] font-medium text-[12px] inline-flex items-center gap-1.5 transition-colors active:scale-[0.98]"
          >
            <Send className="w-3.5 h-3.5" strokeWidth={1.5} />
            <span>Outreach</span>
          </button>

          <a
            href={job.url}
            target="_blank"
            rel="noopener noreferrer"
            className="min-h-[40px] sm:min-h-0 h-9 px-2.5 rounded-[8px] bg-transparent hover:bg-[#1a1e28] border border-[rgba(238,240,245,0.08)] text-[12px] text-[#a3a9b8] hover:text-[#eef0f5] inline-flex items-center gap-1 transition-colors active:scale-[0.98]"
            title="Open official application page"
          >
            <span>Apply</span>
            <ArrowUpRight className="w-3.5 h-3.5" strokeWidth={1.5} />
          </a>
        </div>
      </div>

      {/* Footer: Recruiter Contacts */}
      <div className="pt-3 border-t border-[rgba(238,240,245,0.08)] flex flex-wrap items-center justify-between gap-2 text-[12px]">
        <div className="flex flex-wrap items-center gap-2">
          <span className="text-[#7a8296]">Recruiters:</span>
          {contacts.length > 0 ? (
            contacts.map((c, idx) => (
              <a
                key={idx}
                href={c.url || searchUrl}
                target="_blank"
                rel="noopener noreferrer"
                className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-[6px] bg-[#0b0d14] hover:bg-[#1a1e28] border border-[rgba(238,240,245,0.08)] text-[#eef0f5] transition-colors"
              >
                <span>{c.name}</span>
                {c.role ? (
                  <span className="text-[#7a8296]">({c.role.split('at')[0].trim()})</span>
                ) : null}
                <ArrowUpRight className="w-3 h-3 text-[#7a8296]" strokeWidth={1.5} />
              </a>
            ))
          ) : (
            <a
              href={searchUrl}
              target="_blank"
              rel="noopener noreferrer"
              className="inline-flex items-center gap-1 text-[#a3a9b8] hover:text-[#eef0f5] transition-colors"
            >
              <span>Search {job.company} recruiters</span>
              <ArrowUpRight className="w-3 h-3" strokeWidth={1.5} />
            </a>
          )}
        </div>

        <button
          type="button"
          onClick={() => onCopyLinkedInNote(job)}
          className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-[6px] text-[#a3a9b8] hover:text-[#eef0f5] hover:bg-[#1a1e28] transition-colors"
        >
          <Copy className="w-3.5 h-3.5" strokeWidth={1.5} />
          <span>Copy note</span>
        </button>
      </div>
    </article>
  );
};
