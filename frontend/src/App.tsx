import { useCallback, useEffect, useRef, useState } from 'react';
import {
  AlertCircle,
  Calendar,
  CheckCircle2,
  ChevronLeft,
  ChevronRight,
  Download,
  FileText,
  Menu,
  Play,
  RotateCcw,
  Search,
  Terminal,
  X,
} from 'lucide-react';
import { api } from './api';
import {
  STATUS_LABELS,
  type CrawlStatusResponse,
  type HealthResponse,
  type Job,
  type JobsFilterState,
  type JobStatus,
  type ResumeItem,
  type StatsResponse,
} from './types';
import { Sidebar } from './components/Sidebar';
import { TelemetryStrip } from './components/TelemetryStrip';
import { JobCard } from './components/JobCard';
import { JobDetailModal } from './components/JobDetailModal';
import { OutreachModal } from './components/OutreachModal';
import { InterviewPrepModal } from './components/InterviewPrepModal';
import { CrawlModal } from './components/CrawlModal';
import { LogsModal } from './components/LogsModal';
import { ResumeModal } from './components/ResumeModal';

const DEFAULT_FILTERS: JobsFilterState = {
  page: 1,
  limit: 10,
  minScore: 70,
  country: 'India',
  state: 'Pune',
  status: 'all',
  crawlDate: 'all',
  search: '',
  sortBy: 'match_score',
};

interface ToastState {
  message: string;
  ok: boolean;
  undo?: () => void;
}

export function App() {
  const [filters, setFilters] = useState<JobsFilterState>(DEFAULT_FILTERS);
  const [searchDraft, setSearchDraft] = useState('');
  const [stats, setStats] = useState<StatsResponse | null>(null);
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [resumes, setResumes] = useState<ResumeItem[]>([]);
  const [activeResume, setActiveResume] = useState('');
  const [crawlStatus, setCrawlStatus] = useState<CrawlStatusResponse | null>(null);
  const [jobs, setJobs] = useState<Job[]>([]);
  const [totalJobs, setTotalJobs] = useState(0);
  const [totalPages, setTotalPages] = useState(1);
  const [loading, setLoading] = useState(true);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);
  const [detailJob, setDetailJob] = useState<Job | null>(null);
  const [outreachJob, setOutreachJob] = useState<Job | null>(null);
  const [prepJob, setPrepJob] = useState<Job | null>(null);
  const [crawlModalOpen, setCrawlModalOpen] = useState(false);
  const [logsModalOpen, setLogsModalOpen] = useState(false);
  const [resumeModalOpen, setResumeModalOpen] = useState(false);
  const [toast, setToast] = useState<ToastState | null>(null);

  const searchRef = useRef<HTMLInputElement>(null);
  const toastTimerRef = useRef<number | null>(null);

  const showToast = useCallback((message: string, ok = true, undo?: () => void) => {
    if (toastTimerRef.current) window.clearTimeout(toastTimerRef.current);
    setToast({ message, ok, undo });
    toastTimerRef.current = window.setTimeout(() => setToast(null), 4500);
  }, []);

  const fetchStatsAndStatus = useCallback(async () => {
    try {
      const [s, c, h, r] = await Promise.all([
        api.getStats(),
        api.getCrawlStatus(),
        api.getHealth(),
        api.getResumes(),
      ]);
      setStats(s);
      setCrawlStatus(c);
      setHealth(h);
      setResumes(r.resumes || []);
      setActiveResume(r.active_resume || h.active_resume || '');
    } catch {
      // handled by main feed error state if server unreachable
    }
  }, []);

  const fetchJobs = useCallback(async (activeFilters: JobsFilterState) => {
    setLoading(true);
    setErrorMsg(null);
    try {
      const data = await api.getJobs(activeFilters);
      setJobs(data.jobs || []);
      setTotalJobs(data.total ?? 0);
      setTotalPages(data.total_pages || 1);
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : 'Unable to reach FastAPI server');
      setJobs([]);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    fetchStatsAndStatus();
  }, [fetchStatsAndStatus]);

  useEffect(() => {
    fetchJobs(filters);
  }, [filters, fetchJobs]);

  // Debounce search draft -> filters.search
  useEffect(() => {
    const timer = window.setTimeout(() => {
      setFilters((prev) =>
        prev.search === searchDraft.trim()
          ? prev
          : { ...prev, search: searchDraft.trim(), page: 1 }
      );
    }, 240);
    return () => window.clearTimeout(timer);
  }, [searchDraft]);

  // Poll crawl status when running
  useEffect(() => {
    if (!crawlStatus?.is_running) return;
    const timer = window.setInterval(() => {
      fetchStatsAndStatus();
    }, 3500);
    return () => window.clearInterval(timer);
  }, [crawlStatus?.is_running, fetchStatsAndStatus]);

  // '/' shortcut and Escape to close overlays
  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      const tag = (document.activeElement?.tagName || '').toUpperCase();
      if (e.key === '/' && tag !== 'INPUT' && tag !== 'TEXTAREA' && tag !== 'SELECT') {
        e.preventDefault();
        searchRef.current?.focus();
        searchRef.current?.select();
      } else if (e.key === 'Escape') {
        setDetailJob(null);
        setOutreachJob(null);
        setPrepJob(null);
        setCrawlModalOpen(false);
        setLogsModalOpen(false);
        setResumeModalOpen(false);
        setMobileMenuOpen(false);
      }
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, []);

  const updateFilters = useCallback((patch: Partial<JobsFilterState>) => {
    setFilters((prev) => ({ ...prev, ...patch }));
  }, []);

  const resetAllFilters = useCallback(() => {
    setSearchDraft('');
    setFilters(DEFAULT_FILTERS);
    showToast('Filters reset to India (Pune) and 70%+ score');
  }, [showToast]);

  const handleStatusChange = async (jobId: string, nextStatus: JobStatus, notes?: string) => {
    const existing = jobs.find((j) => j._id === jobId);
    const oldStatus = existing?.status || 'new';
    try {
      await api.updateJobStatus(jobId, nextStatus, notes);
      setJobs((prev) =>
        prev.map((j) =>
          j._id === jobId
            ? { ...j, status: nextStatus, ...(notes !== undefined ? { notes } : {}) }
            : j
        )
      );
      setDetailJob((prev) =>
        prev && prev._id === jobId
          ? { ...prev, status: nextStatus, ...(notes !== undefined ? { notes } : {}) }
          : prev
      );
      fetchStatsAndStatus();
      showToast(
        `Status set to ${STATUS_LABELS[nextStatus] || nextStatus}`,
        true,
        notes === undefined ? () => handleStatusChange(jobId, oldStatus) : undefined
      );
    } catch (err) {
      showToast(err instanceof Error ? err.message : 'Status update failed', false);
    }
  };

  const handleEnrichLinkedIn = async (jobId: string) => {
    try {
      const res = await api.enrichLinkedIn(jobId);
      setJobs((prev) =>
        prev.map((j) =>
          j._id === jobId
            ? {
                ...j,
                linkedin_contacts: res.linkedin_contacts,
                linkedin_search_url: res.linkedin_search_url,
                linkedin_connection_note: res.linkedin_connection_note,
              }
            : j
        )
      );
      setDetailJob((prev) =>
        prev && prev._id === jobId
          ? {
              ...prev,
              linkedin_contacts: res.linkedin_contacts,
              linkedin_search_url: res.linkedin_search_url,
              linkedin_connection_note: res.linkedin_connection_note,
            }
          : prev
      );
      showToast('Updated recruiter contacts');
    } catch (err) {
      showToast(err instanceof Error ? err.message : 'LinkedIn search failed', false);
    }
  };

  const handleCopyLinkedInNote = async (job: Job) => {
    const note =
      job.linkedin_connection_note ||
      `Hi, I saw the ${job.title} role at ${job.company}. With 1.8+ yrs scaling NestJS and Node.js systems for 300K+ users, I'd love to connect.`;
    await navigator.clipboard.writeText(note);
    showToast(`Copied LinkedIn note (${note.length} chars)`);
  };

  const startRange = totalJobs > 0 ? (filters.page - 1) * filters.limit + 1 : 0;
  const endRange = Math.min(totalJobs, filters.page * filters.limit);

  const dateQuickChips = [
    { id: 'all', label: 'All dates' },
    { id: 'today', label: `Today (${stats?.today_jobs ?? 0})` },
    { id: 'yesterday', label: `Yesterday (${stats?.yesterday_jobs ?? 0})` },
    { id: 'last_7_days', label: 'Last 7 days' },
  ];

  return (
    <div className="min-h-screen flex bg-[#0b0d14] text-[#eef0f5]">
      <Sidebar
        filters={filters}
        stats={stats}
        onUpdate={updateFilters}
        onReset={resetAllFilters}
        mobileOpen={mobileMenuOpen}
        onCloseMobile={() => setMobileMenuOpen(false)}
      />

      <div className="flex-1 min-w-0 flex flex-col">
        {/* Top Utility Header (56px, quiet chrome) */}
        <header className="h-14 sticky top-0 z-30 bg-[#0b0d14]/95 backdrop-blur border-b border-[rgba(238,240,245,0.08)] px-4 sm:px-8 flex items-center justify-between gap-4">
          <div className="flex items-center gap-3 min-w-0">
            <button
              type="button"
              onClick={() => setMobileMenuOpen(true)}
              aria-label="Open filters"
              className="lg:hidden p-2 -ml-2 rounded-[8px] text-[#a3a9b8] hover:text-[#eef0f5] hover:bg-[#1a1e28] transition-colors"
            >
              <Menu className="w-4 h-4" strokeWidth={1.5} />
            </button>
            <h1 className="text-[15px] font-medium text-[#eef0f5] truncate">
              Verified roles
            </h1>
            <div className="hidden sm:flex items-center gap-2 pl-3 border-l border-[rgba(238,240,245,0.08)] text-[12px] text-[#a3a9b8]">
              <span
                className="w-1.5 h-1.5 rounded-full"
                style={{
                  backgroundColor: crawlStatus?.is_running ? '#e2a336' : '#4cc38a',
                }}
              />
              <span>
                {crawlStatus?.is_running
                  ? `Scanning ${crawlStatus.active_country} (${crawlStatus.active_state})`
                  : 'Crawler ready'}
              </span>
            </div>
          </div>

          <div className="flex items-center gap-2 shrink-0">
            <button
              type="button"
              onClick={() => setResumeModalOpen(true)}
              className="h-9 px-3 rounded-[8px] bg-[#11141c] hover:bg-[#1a1e28] border border-[rgba(238,240,245,0.08)] text-[12px] text-[#eef0f5] inline-flex items-center gap-1.5 transition-colors"
              title={activeResume ? `Active resume: ${activeResume}` : 'Manage resumes'}
            >
              <FileText className="w-3.5 h-3.5 text-[#4cc38a]" strokeWidth={1.5} />
              <span className="hidden md:inline">Resume</span>
            </button>

            <a
              href="/api/export-excel"
              download
              className="h-9 px-3 rounded-[8px] bg-[#11141c] hover:bg-[#1a1e28] border border-[rgba(238,240,245,0.08)] text-[12px] text-[#eef0f5] inline-flex items-center gap-1.5 transition-colors"
            >
              <Download className="w-3.5 h-3.5 text-[#a3a9b8]" strokeWidth={1.5} />
              <span className="hidden sm:inline">Export Excel</span>
            </a>

            <button
              type="button"
              onClick={() => setLogsModalOpen(true)}
              className="h-9 px-3 rounded-[8px] bg-[#11141c] hover:bg-[#1a1e28] border border-[rgba(238,240,245,0.08)] text-[12px] text-[#eef0f5] inline-flex items-center gap-1.5 transition-colors"
            >
              <Terminal className="w-3.5 h-3.5 text-[#a3a9b8]" strokeWidth={1.5} />
              <span className="hidden sm:inline">Logs</span>
            </button>

            <button
              type="button"
              onClick={() => setCrawlModalOpen(true)}
              className="h-9 px-3.5 rounded-[8px] bg-[#eef0f5] hover:bg-white text-[#0b0d14] font-medium text-[12px] inline-flex items-center gap-1.5 transition-colors"
            >
              <Play className="w-3.5 h-3.5" strokeWidth={1.5} />
              <span>Run crawl</span>
            </button>
          </div>
        </header>

        {/* Main Workspace */}
        <main className="max-w-[1440px] w-full mx-auto px-4 sm:px-8 py-6 space-y-6 flex-1">
          <TelemetryStrip
            stats={stats}
            activeStatus={filters.status}
            minScore={filters.minScore}
            onSelectStatus={(status) => updateFilters({ status, page: 1 })}
            onSelectMinScore={(minScore) => updateFilters({ minScore, page: 1 })}
          />

          {/* Search, Crawled Date Quick Filter & Sort Toolbar */}
          <section
            aria-label="Search and date filter"
            className="flex flex-col md:flex-row md:items-center justify-between gap-3"
          >
            <div className="relative flex-1 max-w-md">
              <Search
                className="w-4 h-4 text-[#7a8296] absolute left-3 top-1/2 -translate-y-1/2 pointer-events-none"
                strokeWidth={1.5}
              />
              <input
                ref={searchRef}
                type="text"
                value={searchDraft}
                onChange={(e) => setSearchDraft(e.target.value)}
                placeholder="Search"
                aria-label="Search roles, companies, or skills"
                className="w-full h-9 pl-9 pr-14 rounded-[8px] bg-[#11141c] border border-[rgba(238,240,245,0.08)] text-[13px] text-[#eef0f5] placeholder-[#7a8296] focus:border-[#4cc38a]"
              />
              {searchDraft ? (
                <button
                  type="button"
                  onClick={() => setSearchDraft('')}
                  aria-label="Clear search"
                  className="absolute right-8 top-1/2 -translate-y-1/2 p-1 text-[#7a8296] hover:text-[#eef0f5]"
                >
                  <X className="w-3.5 h-3.5" strokeWidth={1.5} />
                </button>
              ) : null}
              <kbd className="absolute right-2.5 top-1/2 -translate-y-1/2 px-1.5 py-0.5 rounded-[4px] bg-[#1a1e28] border border-[rgba(238,240,245,0.1)] font-mono-tabular text-[11px] text-[#7a8296] pointer-events-none">
                /
              </kbd>
            </div>

            <div className="flex flex-wrap items-center gap-2">
              <div className="flex flex-wrap items-center gap-1 bg-[#11141c] border border-[rgba(238,240,245,0.08)] rounded-[8px] p-1">
                {dateQuickChips.map((chip) => {
                  const active = filters.crawlDate === chip.id;
                  return (
                    <button
                      key={chip.id}
                      type="button"
                      onClick={() => updateFilters({ crawlDate: chip.id, page: 1 })}
                      className={`h-7 px-2.5 rounded-[6px] text-[12px] inline-flex items-center gap-1.5 transition-colors ${
                        active
                          ? 'bg-[#1a1e28] text-[#4cc38a] shadow-[inset_0_1px_0_rgba(255,255,255,0.08)]'
                          : 'text-[#a3a9b8] hover:text-[#eef0f5]'
                      }`}
                    >
                      <Calendar className="w-3 h-3" strokeWidth={1.5} />
                      <span className="font-mono-tabular">{chip.label}</span>
                    </button>
                  );
                })}
              </div>

              <select
                aria-label="Sort openings"
                value={filters.sortBy}
                onChange={(e) =>
                  updateFilters({
                    sortBy: e.target.value as JobsFilterState['sortBy'],
                    page: 1,
                  })
                }
                className="h-9 px-2.5 rounded-[8px] bg-[#11141c] border border-[rgba(238,240,245,0.08)] text-[12px] text-[#eef0f5] focus:border-[#4cc38a]"
              >
                <option value="match_score">Sort: Match score</option>
                <option value="date">Sort: Date crawled</option>
                <option value="company">Sort: Company</option>
              </select>
            </div>
          </section>

          {/* Range / Pagination Header */}
          <div className="flex flex-wrap items-center justify-between gap-2 text-[12px] text-[#7a8296]">
            <div className="flex flex-wrap items-center gap-2">
              <span>
                Showing{' '}
                <span className="font-mono-tabular text-[#eef0f5]">
                  {startRange}–{endRange}
                </span>{' '}
                of <span className="font-mono-tabular text-[#eef0f5]">{totalJobs}</span> roles
              </span>
              <span className="text-[#7a8296]">
                ({filters.country} / {filters.state} / {filters.minScore}%+)
              </span>
              {filters.search ? (
                <button
                  type="button"
                  onClick={() => setSearchDraft('')}
                  className="inline-flex items-center gap-1 h-6 px-2 rounded-[6px] bg-[#4cc38a]/10 border border-[#4cc38a]/30 text-[#4cc38a] hover:bg-[#4cc38a]/15 transition-colors"
                >
                  <span>Filter: {filters.search}</span>
                  <X className="w-3 h-3" strokeWidth={1.5} />
                </button>
              ) : null}
            </div>

            {totalPages > 1 ? (
              <div className="flex items-center gap-1.5 font-mono-tabular">
                <button
                  type="button"
                  disabled={filters.page <= 1}
                  onClick={() => updateFilters({ page: filters.page - 1 })}
                  aria-label="Previous page"
                  className="h-7 w-7 rounded-[6px] bg-[#11141c] border border-[rgba(238,240,245,0.08)] inline-flex items-center justify-center text-[#eef0f5] disabled:opacity-35"
                >
                  <ChevronLeft className="w-3.5 h-3.5" strokeWidth={1.5} />
                </button>
                <span className="px-2 text-[#a3a9b8]">
                  {filters.page} / {totalPages}
                </span>
                <button
                  type="button"
                  disabled={filters.page >= totalPages}
                  onClick={() => updateFilters({ page: filters.page + 1 })}
                  aria-label="Next page"
                  className="h-7 w-7 rounded-[6px] bg-[#11141c] border border-[rgba(238,240,245,0.08)] inline-flex items-center justify-center text-[#eef0f5] disabled:opacity-35"
                >
                  <ChevronRight className="w-3.5 h-3.5" strokeWidth={1.5} />
                </button>
              </div>
            ) : null}
          </div>

          {/* Feed Body */}
          {loading ? (
            <div className="space-y-3">
              {[1, 2, 3, 4].map((n) => (
                <div
                  key={n}
                  className="h-40 rounded-[12px] bg-[#11141c] border border-[rgba(238,240,245,0.08)] p-5 space-y-3"
                >
                  <div className="h-3.5 w-48 rounded bg-[#1a1e28]" />
                  <div className="h-4 w-72 rounded bg-[#1a1e28]" />
                  <div className="h-3 w-full max-w-xl rounded bg-[#1a1e28]" />
                </div>
              ))}
            </div>
          ) : errorMsg ? (
            <div className="bg-[#11141c] border border-[#e5484d]/30 rounded-[12px] p-8 text-center space-y-3">
              <AlertCircle className="w-6 h-6 text-[#e5484d] mx-auto" strokeWidth={1.5} />
              <div className="text-[14px] font-medium text-[#eef0f5]">
                Backend server unreachable
              </div>
              <p className="text-[13px] text-[#a3a9b8] max-w-md mx-auto">
                {errorMsg}. Start FastAPI on port 8000 to load jobs.
              </p>
              <button
                type="button"
                onClick={() => fetchJobs(filters)}
                className="h-9 px-4 rounded-[8px] bg-[#eef0f5] text-[#0b0d14] font-medium text-[12px]"
              >
                Retry connection
              </button>
            </div>
          ) : jobs.length === 0 ? (
            <div className="bg-[#11141c] border border-[rgba(238,240,245,0.08)] rounded-[12px] p-10 text-center space-y-3">
              <div className="text-[14px] font-medium text-[#eef0f5]">
                No matching roles for these filters
              </div>
              <p className="text-[13px] text-[#a3a9b8] max-w-md mx-auto">
                Lower the minimum match score, switch the crawled date to All dates, or reset region filters.
              </p>
              <button
                type="button"
                onClick={resetAllFilters}
                className="h-9 px-4 rounded-[8px] bg-[#eef0f5] hover:bg-white text-[#0b0d14] font-medium text-[12px] inline-flex items-center gap-1.5 transition-colors"
              >
                <RotateCcw className="w-3.5 h-3.5" strokeWidth={1.5} />
                <span>Reset filters</span>
              </button>
            </div>
          ) : (
            <div className="space-y-3">
              {jobs.map((job) => (
                <JobCard
                  key={job._id}
                  job={job}
                  activeSearch={filters.search}
                  onStatusChange={handleStatusChange}
                  onSkillClick={(skill) => setSearchDraft(skill)}
                  onOpenDetails={setDetailJob}
                  onOpenOutreach={setOutreachJob}
                  onOpenPrep={setPrepJob}
                  onCopyLinkedInNote={handleCopyLinkedInNote}
                />
              ))}
            </div>
          )}

          {/* Bottom Pagination */}
          {totalPages > 1 ? (
            <div className="pt-2 flex items-center justify-between border-t border-[rgba(238,240,245,0.08)]">
              <button
                type="button"
                disabled={filters.page <= 1}
                onClick={() => updateFilters({ page: filters.page - 1 })}
                className="h-9 px-3 rounded-[8px] bg-[#11141c] hover:bg-[#1a1e28] border border-[rgba(238,240,245,0.08)] text-[12px] text-[#eef0f5] inline-flex items-center gap-1.5 disabled:opacity-35 transition-colors"
              >
                <ChevronLeft className="w-3.5 h-3.5" strokeWidth={1.5} />
                <span>Previous</span>
              </button>
              <span className="font-mono-tabular text-[12px] text-[#a3a9b8]">
                Page {filters.page} of {totalPages}
              </span>
              <button
                type="button"
                disabled={filters.page >= totalPages}
                onClick={() => updateFilters({ page: filters.page + 1 })}
                className="h-9 px-3 rounded-[8px] bg-[#11141c] hover:bg-[#1a1e28] border border-[rgba(238,240,245,0.08)] text-[12px] text-[#eef0f5] inline-flex items-center gap-1.5 disabled:opacity-35 transition-colors"
              >
                <span>Next</span>
                <ChevronRight className="w-3.5 h-3.5" strokeWidth={1.5} />
              </button>
            </div>
          ) : null}
        </main>
      </div>

      {/* Modals */}
      <JobDetailModal
        key={detailJob?._id || 'none'}
        job={detailJob}
        onClose={() => setDetailJob(null)}
        onStatusAndNotesSave={handleStatusChange}
        onEnrichLinkedIn={handleEnrichLinkedIn}
        onCopyLinkedInNote={handleCopyLinkedInNote}
        onOpenOutreach={setOutreachJob}
        onOpenPrep={setPrepJob}
        onSkillClick={(s) => setSearchDraft(s)}
      />

      <OutreachModal
        job={outreachJob}
        health={health}
        resumes={resumes}
        activeResume={activeResume}
        onOpenResumeManager={() => setResumeModalOpen(true)}
        onClose={() => setOutreachJob(null)}
        onSent={(jobId, msg) => {
          showToast(msg);
          setJobs((prev) =>
            prev.map((j) => (j._id === jobId ? { ...j, status: 'contacted' } : j))
          );
          fetchStatsAndStatus();
        }}
        onError={(msg) => showToast(msg, false)}
        onCopied={(msg) => showToast(msg)}
      />

      <InterviewPrepModal
        job={prepJob}
        onClose={() => setPrepJob(null)}
        onCopied={(msg) => showToast(msg)}
      />

      <CrawlModal
        open={crawlModalOpen}
        onClose={() => setCrawlModalOpen(false)}
        onStarted={(msg) => {
          showToast(msg);
          fetchStatsAndStatus();
        }}
        onError={(msg) => showToast(msg, false)}
      />

      <LogsModal open={logsModalOpen} onClose={() => setLogsModalOpen(false)} />

      <ResumeModal
        open={resumeModalOpen}
        onClose={() => setResumeModalOpen(false)}
        onChanged={(nextActive, msg) => {
          setActiveResume(nextActive);
          fetchStatsAndStatus();
          showToast(msg);
        }}
        onError={(msg) => showToast(msg, false)}
      />

      {/* Toast */}
      {toast ? (
        <div
          role="status"
          className="fixed bottom-5 right-5 z-50 animate-sheet-enter bg-[#1a1e28] border border-[rgba(238,240,245,0.14)] rounded-[10px] px-4 py-2.5 flex items-center gap-3 text-[13px] text-[#eef0f5]"
        >
          {toast.ok ? (
            <CheckCircle2 className="w-4 h-4 text-[#4cc38a] shrink-0" strokeWidth={1.5} />
          ) : (
            <AlertCircle className="w-4 h-4 text-[#e5484d] shrink-0" strokeWidth={1.5} />
          )}
          <span>{toast.message}</span>
          {toast.undo ? (
            <button
              type="button"
              onClick={() => {
                toast.undo?.();
                setToast(null);
              }}
              className="text-[12px] font-medium text-[#4cc38a] hover:underline"
            >
              Undo
            </button>
          ) : null}
        </div>
      ) : null}
    </div>
  );
}

export default App;
