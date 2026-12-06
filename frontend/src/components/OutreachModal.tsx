import React, { useEffect, useState } from 'react';
import { Copy, FileText, RefreshCw, Send, Shield, X } from 'lucide-react';
import { api } from '../api';
import type { HealthResponse, Job, OutreachKit, ResumeItem } from '../types';

interface OutreachModalProps {
  job: Job | null;
  health: HealthResponse | null;
  resumes: ResumeItem[];
  activeResume: string;
  onOpenResumeManager: () => void;
  onClose: () => void;
  onSent: (jobId: string, msg: string) => void;
  onError: (msg: string) => void;
  onCopied: (msg: string) => void;
}

type SequenceTab = 'initial' | 'day3' | 'day7' | 'linkedin';

export const OutreachModal: React.FC<OutreachModalProps> = ({
  job,
  health,
  resumes,
  activeResume,
  onOpenResumeManager,
  onClose,
  onSent,
  onError,
  onCopied,
}) => {
  const [kit, setKit] = useState<OutreachKit | null>(null);
  const [activeTab, setActiveTab] = useState<SequenceTab>('initial');
  const [loading, setLoading] = useState(false);
  const [sending, setSending] = useState(false);

  const [recipient, setRecipient] = useState('');
  const [subject, setSubject] = useState('');
  const [body, setBody] = useState('');
  const [selectedResume, setSelectedResume] = useState(activeResume);
  const [adminKey, setAdminKey] = useState(() => localStorage.getItem('job_radar_admin_key') || '');

  const loadKit = async (target: Job) => {
    setLoading(true);
    try {
      const data = await api.getOutreachKit(target._id);
      setKit(data);
      setActiveTab('initial');
      setSubject(`Application: ${target.title} — Sarthak Joshi`);
      setBody(data.initial_pitch || target.cold_outreach_body || '');
    } catch {
      setSubject(target.cold_outreach_subject || `Application: ${target.title} — Sarthak Joshi`);
      setBody(target.cold_outreach_body || '');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    setSelectedResume(activeResume);
  }, [activeResume]);

  useEffect(() => {
    if (!job) return;
    setRecipient(
      job.contact_email ||
        `careers@${job.company.toLowerCase().replace(/[^a-z0-9]/g, '')}.com`
    );
    loadKit(job);
  }, [job]);

  if (!job) return null;

  const switchTab = (tab: SequenceTab) => {
    setActiveTab(tab);
    if (!kit) return;
    if (tab === 'initial') {
      setSubject(`Application: ${job.title} — Sarthak Joshi`);
      setBody(kit.initial_pitch || '');
    } else if (tab === 'day3') {
      setSubject(`Re: Application: ${job.title} — Sarthak Joshi (Follow-up)`);
      setBody(kit.followup_day3 || '');
    } else if (tab === 'day7') {
      setSubject(`Re: Application: ${job.title} — Sarthak Joshi (Final Check-in)`);
      setBody(kit.followup_day7 || '');
    } else {
      setSubject(`LinkedIn note (${job.company})`);
      setBody(kit.linkedin_note || '');
    }
  };

  const handleSend = async () => {
    if (!recipient.trim() || !subject.trim() || !body.trim()) {
      onError('Recipient, subject, and message body are required.');
      return;
    }
    if (adminKey) {
      localStorage.setItem('job_radar_admin_key', adminKey);
    }
    setSending(true);
    try {
      const res = await api.sendColdEmail(
        job._id,
        {
          recipient_email: recipient.trim(),
          subject: subject.trim(),
          body: body.trim(),
          resume_filename: selectedResume || undefined,
        },
        adminKey.trim() || undefined
      );
      onSent(job._id, res.message || `Sent cold outreach to ${recipient}`);
      onClose();
    } catch (err) {
      onError(err instanceof Error ? err.message : 'Failed to send email');
    } finally {
      setSending(false);
    }
  };

  const handleCopy = async () => {
    await navigator.clipboard.writeText(body);
    onCopied('Pitch text copied to clipboard');
  };

  return (
    <div
      onClick={(e) => {
        if (e.target === e.currentTarget) onClose();
      }}
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/75 p-4"
      role="dialog"
      aria-modal="true"
      aria-labelledby="outreachTitle"
    >
      <div className="animate-sheet-enter bg-[#11141c] border border-[rgba(238,240,245,0.12)] rounded-[16px] max-w-2xl w-full max-h-[90vh] flex flex-col overflow-hidden">
        {/* Header */}
        <div className="px-6 py-4 bg-[#07080d] border-b border-[rgba(238,240,245,0.08)] flex items-center justify-between gap-4">
          <div className="min-w-0">
            <h2 id="outreachTitle" className="text-[16px] font-medium text-[#eef0f5] truncate">
              Outreach: {job.company} — {job.title}
            </h2>
            <p className="text-[12px] text-[#7a8296] mt-0.5 font-mono-tabular">
              Transport:{' '}
              <span className="text-[#eef0f5]">
                {health?.email_transport === 'gmail_api'
                  ? 'Gmail API (OAuth2)'
                  : health?.email_transport === 'smtp'
                    ? 'Gmail SMTP'
                    : 'Not configured'}
              </span>
            </p>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close outreach modal"
            className="p-2 rounded-[8px] text-[#a3a9b8] hover:text-[#eef0f5] hover:bg-[#1a1e28] transition-colors"
          >
            <X className="w-4 h-4" strokeWidth={1.5} />
          </button>
        </div>

        {/* Sequence Switcher */}
        <div className="px-6 py-3 bg-[#0b0d14] border-b border-[rgba(238,240,245,0.08)] flex flex-wrap items-center justify-between gap-2">
          <div className="flex flex-wrap items-center gap-1.5">
            {(
              [
                { id: 'initial', label: 'Day 0 pitch' },
                { id: 'day3', label: 'Day 3 bump' },
                { id: 'day7', label: 'Day 7 final' },
                { id: 'linkedin', label: 'LinkedIn note' },
              ] as { id: SequenceTab; label: string }[]
            ).map((t) => {
              const active = activeTab === t.id;
              return (
                <button
                  key={t.id}
                  type="button"
                  onClick={() => switchTab(t.id)}
                  className={`h-8 px-3 rounded-[6px] text-[12px] transition-colors border ${
                    active
                      ? 'bg-[#1a1e28] text-[#eef0f5] border-[rgba(238,240,245,0.16)]'
                      : 'bg-transparent text-[#a3a9b8] border-transparent hover:text-[#eef0f5]'
                  }`}
                >
                  {t.label}
                </button>
              );
            })}
          </div>

          <button
            type="button"
            disabled={loading}
            onClick={() => loadKit(job)}
            className="h-8 px-2.5 rounded-[6px] bg-[#1a1e28] hover:bg-[#232836] border border-[rgba(238,240,245,0.08)] text-[12px] text-[#a3a9b8] hover:text-[#eef0f5] inline-flex items-center gap-1.5 transition-colors disabled:opacity-50"
          >
            <RefreshCw className={`w-3.5 h-3.5 ${loading ? 'animate-spin' : ''}`} strokeWidth={1.5} />
            <span>Regenerate</span>
          </button>
        </div>

        {/* Form */}
        <div className="p-6 overflow-y-auto space-y-4">
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <div>
              <label htmlFor="outreachEmail" className="block text-[12px] text-[#a3a9b8] mb-1">
                Recipient email
              </label>
              <input
                id="outreachEmail"
                type="email"
                value={recipient}
                onChange={(e) => setRecipient(e.target.value)}
                className="w-full h-9 px-3 rounded-[8px] bg-[#0b0d14] border border-[rgba(238,240,245,0.1)] text-[13px] text-[#eef0f5] focus:border-[#4cc38a]"
              />
            </div>
            <div>
              <label htmlFor="outreachAdminKey" className="block text-[12px] text-[#a3a9b8] mb-1">
                Admin key (if configured)
              </label>
              <div className="relative">
                <Shield
                  className="w-3.5 h-3.5 text-[#7a8296] absolute left-3 top-1/2 -translate-y-1/2"
                  strokeWidth={1.5}
                />
                <input
                  id="outreachAdminKey"
                  type="password"
                  value={adminKey}
                  onChange={(e) => setAdminKey(e.target.value)}
                  placeholder="Optional X-Admin-Key"
                  className="w-full h-9 pl-8 pr-3 rounded-[8px] bg-[#0b0d14] border border-[rgba(238,240,245,0.1)] text-[13px] text-[#eef0f5] placeholder-[#7a8296] focus:border-[#4cc38a]"
                />
              </div>
            </div>
          </div>

          <div>
            <label htmlFor="outreachSubject" className="block text-[12px] text-[#a3a9b8] mb-1">
              Subject
            </label>
            <input
              id="outreachSubject"
              type="text"
              value={subject}
              onChange={(e) => setSubject(e.target.value)}
              className="w-full h-9 px-3 rounded-[8px] bg-[#0b0d14] border border-[rgba(238,240,245,0.1)] text-[13px] text-[#eef0f5] focus:outline-none focus:border-[#4cc38a]"
            />
          </div>

          <div>
            <div className="flex items-center justify-between mb-1">
              <label htmlFor="outreachBody" className="text-[12px] text-[#a3a9b8]">
                Message body
              </label>
              {activeTab === 'linkedin' ? (
                <span className="font-mono-tabular text-[11px] text-[#7a8296]">
                  {body.length} / 300
                </span>
              ) : null}
            </div>
            <textarea
              id="outreachBody"
              rows={8}
              value={body}
              onChange={(e) => setBody(e.target.value)}
              className="w-full rounded-[8px] bg-[#0b0d14] border border-[rgba(238,240,245,0.1)] p-3 text-[13px] font-mono-tabular text-[#eef0f5] leading-relaxed focus:border-[#4cc38a]"
            />
          </div>

          <div className="flex flex-wrap items-center justify-between gap-2 p-3 rounded-[8px] bg-[#0b0d14] border border-[rgba(238,240,245,0.08)]">
            <div className="flex items-center gap-2 min-w-0 flex-1">
              <FileText className="w-4 h-4 text-[#4cc38a] shrink-0" strokeWidth={1.5} />
              <span className="text-[12px] text-[#a3a9b8] shrink-0">Attachment:</span>
              <select
                aria-label="Resume attachment"
                value={selectedResume}
                onChange={(e) => setSelectedResume(e.target.value)}
                className="flex-1 min-w-0 h-8 px-2 rounded-[6px] bg-[#11141c] border border-[rgba(238,240,245,0.08)] text-[12px] font-mono-tabular text-[#eef0f5] focus:border-[#4cc38a]"
              >
                {resumes.length > 0 ? (
                  resumes.map((r) => (
                    <option key={r.filename} value={r.filename}>
                      {r.filename}
                    </option>
                  ))
                ) : (
                  <option value={activeResume}>{activeResume || 'Default resume'}</option>
                )}
              </select>
            </div>
            <button
              type="button"
              onClick={onOpenResumeManager}
              className="h-8 px-2.5 rounded-[6px] bg-[#1a1e28] hover:bg-[#232836] border border-[rgba(238,240,245,0.08)] text-[12px] text-[#eef0f5] transition-colors shrink-0"
            >
              Upload / manage
            </button>
          </div>
        </div>

        {/* Footer */}
        <div className="px-6 py-3.5 bg-[#07080d] border-t border-[rgba(238,240,245,0.08)] flex items-center justify-between gap-3">
          <button
            type="button"
            onClick={handleCopy}
            className="h-9 px-3 rounded-[8px] bg-[#1a1e28] hover:bg-[#232836] border border-[rgba(238,240,245,0.08)] text-[12px] text-[#eef0f5] inline-flex items-center gap-1.5 transition-colors"
          >
            <Copy className="w-3.5 h-3.5 text-[#a3a9b8]" strokeWidth={1.5} />
            <span>Copy text</span>
          </button>

          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={onClose}
              className="h-9 px-3 rounded-[8px] text-[12px] text-[#a3a9b8] hover:text-[#eef0f5] transition-colors"
            >
              Cancel
            </button>
            <button
              type="button"
              disabled={sending}
              onClick={handleSend}
              className="h-9 px-4 rounded-[8px] bg-[#eef0f5] hover:bg-white text-[#0b0d14] font-medium text-[12px] inline-flex items-center gap-1.5 transition-colors disabled:opacity-50"
            >
              <Send className="w-3.5 h-3.5" strokeWidth={1.5} />
              <span>{sending ? 'Sending...' : 'Send email'}</span>
            </button>
          </div>
        </div>
      </div>
    </div>
  );
};
