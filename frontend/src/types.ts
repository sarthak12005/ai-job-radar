export type JobStatus =
  | 'new'
  | 'applied'
  | 'contacted'
  | 'interviewing'
  | 'saved'
  | 'not_applied'
  | 'fake_or_not_found'
  | 'rejected';

export interface LinkedInContact {
  name: string;
  role?: string;
  url?: string;
}

export interface Job {
  _id: string;
  url: string;
  title: string;
  company: string;
  location: string;
  country?: string;
  state?: string;
  match_score: number;
  match_summary: string;
  matched_skills: string[];
  contact_email: string;
  contact_type?: string;
  cold_outreach_subject?: string;
  cold_outreach_body?: string;
  source: string;
  date_posted?: string;
  crawled_date?: string;
  first_crawled_date?: string;
  crawled_tag?: string;
  description?: string;
  is_verified?: boolean;
  verification_tier?: string;
  verification_badge?: string;
  linkedin_contacts?: LinkedInContact[];
  linkedin_search_url?: string;
  linkedin_connection_note?: string;
  status: JobStatus;
  notes?: string;
  created_at?: string;
  last_scraped_at?: string;
}

export interface JobsResponse {
  jobs: Job[];
  total: number;
  returned: number;
  page: number;
  limit: number;
  total_pages: number;
  has_next: boolean;
  has_prev: boolean;
}

export interface StatsResponse {
  total_jobs: number;
  high_matches: number;
  new_jobs: number;
  applied_jobs: number;
  contacted_jobs: number;
  interviewing_jobs: number;
  saved_jobs: number;
  not_applied_jobs: number;
  flagged_jobs: number;
  today_jobs?: number;
  yesterday_jobs?: number;
  distinct_companies: number;
}

export interface CrawlStatusResponse {
  is_running: boolean;
  last_run: string | null;
  last_result: {
    success: boolean;
    jobs_count?: number;
    country?: string;
    state?: string;
    report?: string | null;
    error?: string;
  } | null;
  active_country: string;
  active_state: string;
}

export interface InterviewQuestion {
  question: string;
  rationale: string;
  recommended_answer: string;
}

export interface InterviewPrep {
  core_topics: string[];
  questions: InterviewQuestion[];
  architecture_talking_points: string[];
}

export interface OutreachKit {
  initial_pitch: string;
  followup_day3: string;
  followup_day7: string;
  linkedin_note: string;
  interview_prep?: InterviewPrep;
}

export interface JobsFilterState {
  page: number;
  limit: number;
  minScore: number;
  country: string;
  state: string;
  status: string;
  crawlDate: string;
  search: string;
  sortBy: 'match_score' | 'date' | 'company';
}

export interface HealthResponse {
  status: string;
  mongodb_connected: boolean;
  firecrawl_configured: boolean;
  gmail_api_configured: boolean;
  smtp_configured: boolean;
  email_transport: 'gmail_api' | 'smtp' | 'none';
  candidate: string;
  active_resume: string;
  max_job_age_days: number;
}

export interface ResumeItem {
  filename: string;
  size_kb: number;
  updated_at: string;
  is_active: boolean;
}

export interface ResumesResponse {
  active_resume: string;
  core_skills: string[];
  resumes: ResumeItem[];
}

export interface CareerSite {
  company: string;
  url: string;
}

export const LOCATION_HUBS: Record<string, { val: string; label: string }[]> = {
  India: [
    { val: 'All India', label: 'All India' },
    { val: 'Pune', label: 'Pune (MH)' },
    { val: 'Bangalore', label: 'Bangalore (KA)' },
    { val: 'Mumbai', label: 'Mumbai (MH)' },
    { val: 'Hyderabad', label: 'Hyderabad (TS)' },
    { val: 'Delhi NCR', label: 'Delhi NCR' },
    { val: 'Chennai', label: 'Chennai (TN)' },
    { val: 'Remote', label: 'Remote (India)' },
  ],
  'United States': [
    { val: 'All US', label: 'All US' },
    { val: 'San Francisco', label: 'SF / Bay Area' },
    { val: 'New York', label: 'New York' },
    { val: 'Austin', label: 'Austin (TX)' },
    { val: 'Seattle', label: 'Seattle (WA)' },
    { val: 'Remote', label: 'Remote (US)' },
  ],
  Europe: [
    { val: 'All Europe', label: 'All Europe' },
    { val: 'London', label: 'London (UK)' },
    { val: 'Berlin', label: 'Berlin (DE)' },
    { val: 'Amsterdam', label: 'Amsterdam (NL)' },
    { val: 'Remote', label: 'Remote (EU)' },
  ],
  Remote: [
    { val: 'Any Remote', label: 'Worldwide Remote' },
    { val: 'APAC', label: 'APAC Remote' },
    { val: 'EMEA', label: 'EMEA Remote' },
    { val: 'Americas', label: 'Americas Remote' },
  ],
  All: [{ val: 'Any Location', label: 'Any Location' }],
};

export const STATUS_LABELS: Record<JobStatus, string> = {
  new: 'New',
  saved: 'Saved',
  applied: 'Applied',
  contacted: 'Contacted',
  interviewing: 'Interviewing',
  not_applied: 'Not applied',
  fake_or_not_found: 'Flagged',
  rejected: 'Rejected',
};
