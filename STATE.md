# GSD Execution State: Verified Single-Job Discovery & Anti-Fraud Engine

## Active Phase
**Completed & Verified** — Eliminated YouTube/Aggregator/Category Noise & Deployed Live Single-Job + Anti-Fraud Verification:
1. Added strict URL & title rejection rules (`NON_JOB_DOMAINS`, `AGGREGATOR_LISTING_DOMAINS`, `_LISTICLE_TITLE_RE`) blocking YouTube, Reddit, tutorials, Naukri/Indeed/Glassdoor/Weekday/Cutshort `/jobs/`/Wellfound `/role/`/Instahyre `*-jobs`.
2. Overhauled Firecrawl queries to use strict single-job ATS X-ray patterns (`boards.greenhouse.io/*/jobs/*`, `job-boards.greenhouse.io/*/jobs/*`, `jobs.lever.co/*/*`, `jobs.ashbyhq.com/*/*`, `apply.workable.com/*/j/*`, `jobs.smartrecruiters.com/*/*`, `cutshort.io/job/`, `wellfound.com/jobs/`, `instahyre.com/job-`).
3. Built live single-job verifier (`_verify_and_hydrate_firecrawl_job`) checking Greenhouse, Lever, Workable, SmartRecruiters JSON APIs & live career page HTML + `JobPosting` JSON-LD schemas (rejecting 404/closed jobs and multi-job directory pages) plus `_detect_fraud_or_closed` anti-fraud scanning.
4. Added direct **LinkedIn Guest Jobs API** (`_crawl_linkedin_jobs`) and **SmartRecruiters Pune ATS** (`_crawl_smartrecruiters_boards`).
5. Surfaced `verification_tier` & `verification_badge` shield pills in `frontend/app.js` and `frontend/index.html`, and raised MongoDB stored `description` cap from 1,000 to `MAX_JD_CHAR_LIMIT` (5,000).
6. Purged 49 legacy noise entries and ran verified Pune crawl (`675` verified recent jobs collected, `88` matched >=50%, `13` prime >=75%, `0` junk among >=70%).

## Milestones
- [x] **Milestone 0: Diagnostic Audit of Existing DB & Sources**
- [x] **Milestone 1: Config & Database Schema Updates (`config.py`, `database.py`)**
- [x] **Milestone 2: Live Single-Job Verifier, Anti-Fraud Scanner & Broad Direct Discovery (`job_crawler.py`)**
- [x] **Milestone 3: Frontend Verification Badge UI (`frontend/app.js`, `frontend/index.html`)**
- [x] **Milestone 4: Purge Legacy Junk & End-to-End Verification Gate**
