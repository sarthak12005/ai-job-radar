import type {
  CareerSite,
  CrawlStatusResponse,
  HealthResponse,
  InterviewPrep,
  Job,
  JobsFilterState,
  JobsResponse,
  JobStatus,
  OutreachKit,
  ResumesResponse,
  StatsResponse,
} from './types';

async function fetchJson<T>(url: string, init?: RequestInit): Promise<T> {
  const res = await fetch(url, init);
  const text = await res.text();
  let data: unknown = {};
  if (text) {
    try {
      data = JSON.parse(text);
    } catch {
      data = { detail: text };
    }
  }
  if (!res.ok) {
    const msg =
      (data as { detail?: string; message?: string })?.detail ||
      (data as { message?: string })?.message ||
      `Request failed with status ${res.status}`;
    throw new Error(msg);
  }
  return data as T;
}

export const api = {
  getHealth(): Promise<HealthResponse> {
    return fetchJson<HealthResponse>('/api/health');
  },

  getStats(): Promise<StatsResponse> {
    return fetchJson<StatsResponse>('/api/stats');
  },

  getCrawlStatus(): Promise<CrawlStatusResponse> {
    return fetchJson<CrawlStatusResponse>('/api/crawl-status');
  },

  getJobs(filters: JobsFilterState): Promise<JobsResponse> {
    const qs = new URLSearchParams();
    qs.set('page', String(filters.page));
    qs.set('limit', String(filters.limit));
    qs.set('min_score', String(filters.minScore));
    qs.set('sort_by', filters.sortBy);
    if (filters.status && filters.status !== 'all') qs.set('status', filters.status);
    if (filters.crawlDate && filters.crawlDate !== 'all') {
      qs.set('crawl_date', filters.crawlDate);
    }
    if (filters.country && filters.country !== 'All') {
      qs.set('country', filters.country);
    }
    if (
      filters.state &&
      !filters.state.toLowerCase().startsWith('all') &&
      filters.state !== 'Any Location' &&
      filters.state !== 'Any Remote'
    ) {
      qs.set('state', filters.state);
    }
    if (filters.search.trim()) {
      qs.set('search', filters.search.trim());
    }
    return fetchJson<JobsResponse>(`/api/jobs?${qs.toString()}`);
  },

  updateJobStatus(jobId: string, status: JobStatus, notes?: string): Promise<{ success: boolean }> {
    return fetchJson(`/api/jobs/${encodeURIComponent(jobId)}/status`, {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ status, ...(notes !== undefined ? { notes } : {}) }),
    });
  },

  enrichLinkedIn(jobId: string): Promise<{
    success: boolean;
    linkedin_contacts: Job['linkedin_contacts'];
    linkedin_search_url: string;
    linkedin_connection_note: string;
  }> {
    return fetchJson(`/api/jobs/${encodeURIComponent(jobId)}/enrich-linkedin`, {
      method: 'POST',
    });
  },

  getOutreachKit(jobId: string): Promise<OutreachKit> {
    return fetchJson<OutreachKit>(`/api/jobs/${encodeURIComponent(jobId)}/outreach-kit`);
  },

  async getInterviewPrep(jobId: string): Promise<InterviewPrep> {
    const payload = await fetchJson<{ prep?: InterviewPrep } & InterviewPrep>(
      `/api/jobs/${encodeURIComponent(jobId)}/interview-prep`
    );
    return payload.prep ?? payload;
  },

  sendColdEmail(
    jobId: string,
    body: { recipient_email: string; subject: string; body: string; resume_filename?: string },
    adminKey?: string
  ): Promise<{ success: boolean; transport?: string; resume_used?: string; message: string }> {
    return fetchJson(`/api/jobs/${encodeURIComponent(jobId)}/send-cold-email`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        ...(adminKey ? { 'X-Admin-Key': adminKey } : {}),
      },
      body: JSON.stringify(body),
    });
  },

  triggerCrawl(payload: {
    country: string;
    state: string;
    min_score: number;
    days_back: number;
    send_mail: boolean;
  }): Promise<{ status: string; message: string }> {
    return fetchJson('/api/crawl', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    });
  },

  getResumes(): Promise<ResumesResponse> {
    return fetchJson<ResumesResponse>('/api/resumes');
  },

  setActiveResume(filename: string): Promise<{ success: boolean; active_resume: string }> {
    return fetchJson('/api/resumes/active', {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ filename }),
    });
  },

  uploadResume(
    filename: string,
    content_base64: string,
    set_active = true
  ): Promise<{ success: boolean; filename: string; active_resume: string }> {
    return fetchJson('/api/resumes/upload', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ filename, content_base64, set_active }),
    });
  },

  getCareerSites(): Promise<{ sites: CareerSite[] }> {
    return fetchJson<{ sites: CareerSite[] }>('/api/career-sites');
  },

  addCareerSite(company: string, url: string): Promise<{ success: boolean; sites: CareerSite[] }> {
    return fetchJson('/api/career-sites', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ company, url }),
    });
  },

  deleteCareerSite(url: string): Promise<{ success: boolean; sites: CareerSite[] }> {
    return fetchJson(`/api/career-sites?url=${encodeURIComponent(url)}`, {
      method: 'DELETE',
    });
  },

  getLogs(lines = 150, adminKey?: string): Promise<{ logs: string[] }> {
    return fetchJson(`/api/logs?lines=${lines}`, {
      headers: adminKey ? { 'X-Admin-Key': adminKey } : undefined,
    });
  },
};
