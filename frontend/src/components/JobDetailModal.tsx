import React, { useState } from 'react';
import {
  ArrowUpRight,
  Calendar,
  Copy,
  GraduationCap,
  MapPin,
  Send,
  ShieldCheck,
  UserPlus,
  X,
} from 'lucide-react';
import { STATUS_LABELS, type Job, type JobStatus } from '../types';

interface JobDetailModalProps {
  job: Job | null;
  onClose: () => void;
  onStatusAndNotesSave: (jobId: string, status: JobStatus, notes: string) => Promise<void>;
  onEnrichLinkedIn: (jobId: string) => Promise<void>;
  onCopyLinkedInNote: (job: Job) => void;
  onOpenOutreach: (job: Job) => void;
  onOpenPrep: (job: Job) => void;
  onSkillClick: (skill: string) => void;
}

export const JobDetailModal: React.FC<JobDetailModalProps> = ({
  job,
  onClose,
  onStatusAndNotesSave,
  onEnrichLinkedIn,
  onCopyLinkedInNote,
  onOpenOutreach,
  onOpenPrep,
  onSkillClick,
}) => {
  const [notes, setNotes] = useState(job?.notes || '');
  const [status, setStatus] = useState<JobStatus>(job?.status || 'new');
  const [saving, setSaving] = useState(false);
  const [enriching, setEnriching] = useState(false);

  if (!job) return null;

  const skillCount = (job.matched_skills || []).length;
  const skillPts = Math.min(45, Math.max(15, skillCount * 5));
  const crawledTag =
    job.crawled_tag ||
    (job.crawled_date ? `Crawled ${job.crawled_date}` : 'Crawled recently');

  const handleSave = async () => {
    setSaving(true);
    try {
      await onStatusAndNotesSave(job._id, status, notes);
    } finally {
      setSaving(false);
    }
  };

  const handleEnrich = async () => {
    setEnriching(true);
    try {
      await onEnrichLinkedIn(job._id);
    } finally {
      setEnriching(false);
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
      aria-labelledby="detailTitle"
    >
      <div className="animate-sheet-enter bg-[#11141c] border border-[rgba(238,240,245,0.12)] rounded-[16px] max-w-3xl w-full max-h-[90vh] flex flex-col overflow-hidden">
        {/* Header */}
        <div className="px-6 py-4 bg-[#07080d] border-b border-[rgba(238,240,245,0.08)] flex items-start justify-between gap-4">
          <div className="min-w-0 flex-1 space-y-1">
            <div className="flex flex-wrap items-center gap-2 text-[12px] font-mono-tabular">
              <span className="text-[#4cc38a] font-medium">{job.match_score}% match</span>
              <span className="text-[#7a8296]">/</span>
              <span className="text-[#a3a9b8]">{job.source || 'ATS portal'}</span>
              <span className="text-[#7a8296]">/</span>
              <span className="inline-flex items-center gap-1 text-[#a3a9b8]">
                <ShieldCheck className="w-3.5 h-3.5 text-[#4cc38a]" strokeWidth={1.5} />
                {job.verification_badge || job.verification_tier || 'Verified role'}
              </span>
              <span className="text-[#7a8296]">/</span>
              <span className="inline-flex items-center gap-1 text-[#eef0f5]">
                <Calendar className="w-3.5 h-3.5 text-[#7a8296]" strokeWidth={1.5} />
                {crawledTag}
              </span>
            </div>
            <h2 id="detailTitle" className="text-[18px] font-medium text-[#eef0f5] leading-snug">
              {job.title}
            </h2>
            <div className="flex items-center gap-2 text-[13px] text-[#a3a9b8]">
              <span className="text-[#eef0f5]">{job.company}</span>
              <span className="text-[#7a8296]">•</span>
              <span className="inline-flex items-center gap-1">
                <MapPin className="w-3.5 h-3.5 text-[#7a8296]" strokeWidth={1.5} />
                {job.location || 'Remote'}
              </span>
            </div>
          </div>

          <button
            type="button"
            onClick={onClose}
            aria-label="Close job details"
            className="p-2 rounded-[8px] text-[#a3a9b8] hover:text-[#eef0f5] hover:bg-[#1a1e28] transition-colors"
          >
            <X className="w-4 h-4" strokeWidth={1.5} />
          </button>
        </div>

        {/* Body */}
        <div className="p-6 overflow-y-auto space-y-5">
          {/* Match Breakdown */}
          <div className="bg-[#0b0d14] border border-[rgba(238,240,245,0.08)] rounded-[12px] p-4 space-y-3">
            <div className="flex items-center justify-between text-[13px]">
              <span className="font-medium text-[#eef0f5]">Resume match breakdown</span>
              <span className="text-[12px] text-[#7a8296] font-mono-tabular">
                {job.match_summary}
              </span>
            </div>
            <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
              <div className="bg-[#11141c] border border-[rgba(238,240,245,0.08)] rounded-[8px] p-3">
                <div className="text-[11px] text-[#7a8296]">Role alignment</div>
                <div className="text-[15px] font-mono-tabular text-[#eef0f5] mt-1">30 / 30</div>
                <div className="h-1 bg-[#1a1e28] rounded-full mt-2 overflow-hidden">
                  <div className="h-full bg-[#4cc38a]" style={{ width: '100%' }} />
                </div>
              </div>
              <div className="bg-[#11141c] border border-[rgba(238,240,245,0.08)] rounded-[8px] p-3">
                <div className="text-[11px] text-[#7a8296]">Skills overlap</div>
                <div className="text-[15px] font-mono-tabular text-[#4cc38a] mt-1">
                  {skillPts} / 45
                </div>
                <div className="h-1 bg-[#1a1e28] rounded-full mt-2 overflow-hidden">
                  <div
                    className="h-full bg-[#4cc38a]"
                    style={{ width: `${Math.round((skillPts / 45) * 100)}%` }}
                  />
                </div>
              </div>
              <div className="bg-[#11141c] border border-[rgba(238,240,245,0.08)] rounded-[8px] p-3">
                <div className="text-[11px] text-[#7a8296]">Overall score</div>
                <div className="text-[15px] font-mono-tabular text-[#eef0f5] mt-1">
                  {job.match_score}%
                </div>
                <div className="h-1 bg-[#1a1e28] rounded-full mt-2 overflow-hidden">
                  <div className="h-full bg-[#6ea8fe]" style={{ width: `${job.match_score}%` }} />
                </div>
              </div>
            </div>

            {job.matched_skills?.length ? (
              <div className="flex flex-wrap gap-1.5 pt-1">
                {job.matched_skills.map((s) => (
                  <button
                    key={s}
                    type="button"
                    onClick={() => {
                      onSkillClick(s);
                      onClose();
                    }}
                    className="h-6 px-2.5 rounded-[6px] bg-[#1a1e28] border border-[rgba(238,240,245,0.1)] text-[12px] text-[#eef0f5] hover:border-[rgba(238,240,245,0.24)] transition-colors"
                  >
                    {s}
                  </button>
                ))}
              </div>
            ) : null}
          </div>

          {/* Pipeline Status & Notes */}
          <div className="bg-[#0b0d14] border border-[rgba(238,240,245,0.08)] rounded-[12px] p-4 space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <span className="text-[13px] font-medium text-[#eef0f5]">Status and notes</span>
              <select
                value={status}
                onChange={(e) => setStatus(e.target.value as JobStatus)}
                className="h-8 px-2.5 rounded-[6px] bg-[#11141c] border border-[rgba(238,240,245,0.1)] text-[12px] text-[#eef0f5] focus:border-[#4cc38a]"
              >
                {Object.entries(STATUS_LABELS).map(([val, label]) => (
                  <option key={val} value={val}>
                    {label}
                  </option>
                ))}
              </select>
            </div>
            <textarea
              rows={2}
              value={notes}
              onChange={(e) => setNotes(e.target.value)}
              placeholder="Add recruiter contact notes, referral links, or interview dates"
              className="w-full rounded-[8px] bg-[#11141c] border border-[rgba(238,240,245,0.1)] p-3 text-[13px] text-[#eef0f5] placeholder-[#7a8296] focus:border-[#4cc38a]"
            />
            <button
              type="button"
              disabled={saving}
              onClick={handleSave}
              className="h-8 px-3 rounded-[6px] bg-[#1a1e28] hover:bg-[#232836] border border-[rgba(238,240,245,0.1)] text-[12px] text-[#eef0f5] transition-colors disabled:opacity-50"
            >
              {saving ? 'Saving...' : 'Save changes'}
            </button>
          </div>

          {/* Recruiter Discovery */}
          <div className="bg-[#0b0d14] border border-[rgba(238,240,245,0.08)] rounded-[12px] p-4 space-y-3">
            <div className="flex items-center justify-between gap-2">
              <span className="text-[13px] font-medium text-[#eef0f5]">Recruiter contacts</span>
              <div className="flex items-center gap-2">
                <button
                  type="button"
                  disabled={enriching}
                  onClick={handleEnrich}
                  className="h-8 px-2.5 rounded-[6px] bg-[#1a1e28] hover:bg-[#232836] border border-[rgba(238,240,245,0.1)] text-[12px] text-[#eef0f5] inline-flex items-center gap-1.5 transition-colors disabled:opacity-50"
                >
                  <UserPlus className="w-3.5 h-3.5 text-[#a3a9b8]" strokeWidth={1.5} />
                  <span>{enriching ? 'Searching...' : 'Find recruiters'}</span>
                </button>
                <button
                  type="button"
                  onClick={() => onCopyLinkedInNote(job)}
                  className="h-8 px-2.5 rounded-[6px] bg-[#1a1e28] hover:bg-[#232836] border border-[rgba(238,240,245,0.1)] text-[12px] text-[#eef0f5] inline-flex items-center gap-1.5 transition-colors"
                >
                  <Copy className="w-3.5 h-3.5 text-[#a3a9b8]" strokeWidth={1.5} />
                  <span>Copy note</span>
                </button>
              </div>
            </div>

            {job.linkedin_contacts?.length ? (
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
                {job.linkedin_contacts.map((c, idx) => (
                  <a
                    key={idx}
                    href={c.url || '#'}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="flex items-center justify-between p-2.5 rounded-[8px] bg-[#11141c] hover:bg-[#1a1e28] border border-[rgba(238,240,245,0.08)] text-[12px] transition-colors"
                  >
                    <div className="min-w-0">
                      <div className="text-[#eef0f5] font-medium truncate">{c.name}</div>
                      <div className="text-[#7a8296] truncate">{c.role || 'Talent team'}</div>
                    </div>
                    <ArrowUpRight className="w-3.5 h-3.5 text-[#7a8296] shrink-0" strokeWidth={1.5} />
                  </a>
                ))}
              </div>
            ) : (
              <p className="text-[12px] text-[#7a8296]">
                No cached recruiter profiles yet. Run Find recruiters to search LinkedIn contacts.
              </p>
            )}
          </div>

          {/* Full Description */}
          <div className="space-y-2">
            <h3 className="text-[13px] font-medium text-[#eef0f5]">Role description</h3>
            <div className="bg-[#0b0d14] border border-[rgba(238,240,245,0.08)] rounded-[12px] p-4 text-[13px] text-[#a3a9b8] whitespace-pre-wrap leading-relaxed max-w-[75ch]">
              {job.description || 'No detailed description cached for this posting.'}
            </div>
          </div>
        </div>

        {/* Footer */}
        <div className="px-6 py-3.5 bg-[#07080d] border-t border-[rgba(238,240,245,0.08)] flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={() => {
                onClose();
                onOpenPrep(job);
              }}
              className="h-9 px-3 rounded-[8px] bg-[#1a1e28] hover:bg-[#232836] border border-[rgba(238,240,245,0.08)] text-[12px] text-[#eef0f5] inline-flex items-center gap-1.5 transition-colors"
            >
              <GraduationCap className="w-3.5 h-3.5" strokeWidth={1.5} />
              <span>Interview prep</span>
            </button>
            <button
              type="button"
              onClick={() => {
                onClose();
                onOpenOutreach(job);
              }}
              className="h-9 px-3 rounded-[8px] bg-[#1a1e28] hover:bg-[#232836] border border-[rgba(238,240,245,0.08)] text-[12px] text-[#eef0f5] inline-flex items-center gap-1.5 transition-colors"
            >
              <Send className="w-3.5 h-3.5" strokeWidth={1.5} />
              <span>Draft outreach</span>
            </button>
          </div>

          <a
            href={job.url}
            target="_blank"
            rel="noopener noreferrer"
            className="h-9 px-4 rounded-[8px] bg-[#eef0f5] hover:bg-white text-[#0b0d14] font-medium text-[12px] inline-flex items-center gap-1.5 transition-colors"
          >
            <span>Open application</span>
            <ArrowUpRight className="w-3.5 h-3.5" strokeWidth={1.5} />
          </a>
        </div>
      </div>
    </div>
  );
};
