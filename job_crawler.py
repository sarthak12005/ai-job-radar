import re
import json
import html
import hashlib
import logging
import datetime
from concurrent.futures import ThreadPoolExecutor, as_completed
from urllib.parse import urlparse
import requests
from bs4 import BeautifulSoup
import config
from logger_config import get_logger
from database import db_instance
from dedup_engine import (
    normalize_url,
    normalize_company_name,
    compute_job_fingerprint,
    are_jobs_near_duplicate,
    classify_application_page,
)
from source_intelligence import SourceIntelligence

logger = get_logger("JobCrawler")

def parse_date_str(val) -> str:
    """Extracts YYYY-MM-DD string from various date formats (ISO, timestamps, strings)."""
    if not val:
        return ""
    val_str = str(val).strip()
    m = re.search(r'(\d{4}-\d{2}-\d{2})', val_str)
    if m:
        return m.group(1)
    return ""

def is_job_fresh(date_str: str, max_days: int = None) -> bool:
    """
    Returns True if the date is within max_days, or if date is unstated/unparseable.
    Filters out stale roles older than cutoff.
    """
    days = max_days if max_days is not None else getattr(config, "MAX_JOB_AGE_DAYS", 14)
    clean_d = parse_date_str(date_str)
    if not clean_d:
        return True  # Fallback if source provides no date
    try:
        job_d = datetime.date.fromisoformat(clean_d)
        cutoff = datetime.date.today() - datetime.timedelta(days=days)
        return job_d >= cutoff
    except Exception:
        return True

def clean_job_description(raw_desc: str, max_chars: int = None) -> str:
    """
    Strips HTML tags, collapses excessive whitespace, and preserves full technical content.
    Prevents truncation of skills/requirements while capping at max_chars.
    """
    limit = max_chars if max_chars is not None else getattr(config, "MAX_JD_CHAR_LIMIT", 5000)
    if not raw_desc:
        return ""
    try:
        if "<" in raw_desc and ">" in raw_desc:
            soup = BeautifulSoup(raw_desc, "html.parser")
            for s in soup(["script", "style", "noscript", "iframe"]):
                s.decompose()
            text = soup.get_text(separator=" ")
        else:
            text = raw_desc
    except Exception:
        text = raw_desc

    clean = re.sub(r'\s+', ' ', text).strip()
    return clean[:limit]


# ── Single-Job Authenticity & Anti-Fraud Validators ───────────────────────────
_LISTICLE_TITLE_RE = re.compile(
    r"(\b\d+\s*\+\s*.*jobs?\b|\bapply\s+to\s+\d+\b|\bjob\s+vacancies\b|"
    r"\bjobs\s+in\s+(pune|india|bangalore|bengaluru|mumbai|hyderabad|delhi|chennai|remote)\b|"
    r"^(top\s+\d+|best\s+\d+|\d+\s+best)\b|"
    r"\b(full\s+course|crash\s+course|tutorial\b|better-auth\s+with)\b)",
    re.IGNORECASE,
)

_CLOSED_JOB_PHRASES = [
    "no longer accepting applications",
    "this job is no longer available",
    "position has been filled",
    "job not found",
    "this posting has expired",
    "application window has closed",
    "we couldn't find that job",
    "404 - page not found",
]


def check_url_and_title_rejection(url: str, title: str = "") -> str:
    """
    Rejects non-job domains (YouTube, tutorials, training spam) and aggregator
    category/search listing pages (Naukri, Indeed, Cutshort /jobs/, Wellfound /role/).
    Returns a reason string if rejected, or empty string if clean.
    """
    if not url:
        return "Empty URL"

    u_lower = url.lower().strip()
    parsed = urlparse(u_lower)
    netloc = parsed.netloc.replace("www.", "")
    path = parsed.path

    for bad_dom in getattr(config, "NON_JOB_DOMAINS", []):
        if netloc == bad_dom or netloc.endswith("." + bad_dom):
            return f"Non-job domain blocked: {netloc}"

    for agg_dom in getattr(config, "AGGREGATOR_LISTING_DOMAINS", []):
        if netloc == agg_dom or netloc.endswith("." + agg_dom):
            return f"Aggregator listing domain blocked: {netloc}"

    # Specific portal rules: allow ONLY individual single-job paths, block category indexes
    if "cutshort.io" in netloc and not path.startswith("/job/"):
        return f"Cutshort category/listing page blocked: {path}"
    if "wellfound.com" in netloc and not re.match(r"^/jobs/\d+", path):
        return f"Wellfound category/role listing blocked: {path}"
    if "instahyre.com" in netloc and not re.match(r"^/job-\d+", path):
        return f"Instahyre category listing blocked: {path}"
    if "linkedin.com" in netloc and "/jobs/view/" not in path and "/jobs-guest/jobs/api/" not in path:
        return f"LinkedIn search/feed listing blocked: {path}"

    # Reject multi-job search pages in generic URLs
    if re.search(r"/(jobs-in-|search\?|q-.*-jobs)", u_lower):
        return "Generic job search index URL blocked"

    # Reject listicle / tutorial titles
    if title and _LISTICLE_TITLE_RE.search(title):
        return f"Category/listicle/tutorial title blocked: {title[:60]}"

    return ""


def detect_fraud_or_closed(title: str, description: str, status_code: int = 200) -> str:
    """
    Checks for closed/expired postings and common recruitment fraud/scam red flags.
    Returns reason string if flagged, or empty string if clean.
    """
    if status_code in (404, 410):
        return f"Dead/expired HTTP {status_code}"

    combined = f"{title} {description}".lower()
    for closed in _CLOSED_JOB_PHRASES:
        if closed in combined[:2000]:
            return f"Closed/expired posting ('{closed}')"

    for scam in getattr(config, "FRAUD_OR_SPAM_PHRASES", []):
        if scam in combined:
            return f"Fraud/spam signal detected ('{scam}')"

    return ""


def extract_json_ld_job(soup: BeautifulSoup) -> dict:
    """
    Extracts structured JobPosting schema from HTML JSON-LD tags.
    Flags pages containing 3+ distinct JobPosting entries as aggregator listings.
    """
    postings = []
    for sc in soup.find_all("script", type="application/ld+json"):
        raw = sc.string or sc.get_text()
        if not raw or "JobPosting" not in raw:
            continue
        try:
            data = json.loads(raw)
        except Exception:
            continue

        items = data if isinstance(data, list) else [data]
        for item in items:
            if not isinstance(item, dict):
                continue
            if item.get("@type") == "JobPosting":
                postings.append(item)
            elif "@graph" in item and isinstance(item["@graph"], list):
                for g in item["@graph"]:
                    if isinstance(g, dict) and g.get("@type") == "JobPosting":
                        postings.append(g)

    if len(postings) >= 3:
        return {"_is_multi_job_aggregator": True, "_count": len(postings)}
    if len(postings) >= 1:
        return postings[0]
    return {}


def is_location_compatible(loc_text: str, target_country: str, target_state: str = None) -> bool:
    """Validates that a verified job's real location aligns with target country and hub."""
    loc_l = (loc_text or "").lower()
    if not loc_l:
        return True

    if target_country and target_country.lower() == "india":
        non_india_only = [
            "united states", "usa only", "us only", "san francisco", "new york",
            "seattle", "austin", "boston", "chicago", "los angeles", "london, uk",
            "berlin, germany", "paris, france", "dublin, ireland", "toronto",
            "canada", "australia", "sydney", "tokyo", "singapore", "madrid", "spain",
            "poland", "amsterdam", "netherlands"
        ]
        if any(ni in loc_l for ni in non_india_only) and "india" not in loc_l and "remote" not in loc_l:
            return False

    if target_state and "pune" in target_state.lower():
        pune_or_flex = [
            "pune", "maharashtra", "hinjewadi", "hinjawadi", "baner", "magarpatta",
            "kharadi", "viman nagar", "wakad", "hadapsar", "remote", "india", "anywhere"
        ]
        other_strict_cities = ["bangalore", "bengaluru", "delhi", "gurgaon", "gurugram", "noida", "hyderabad", "chennai", "kolkata"]
        if any(oc in loc_l for oc in other_strict_cities) and not any(pf in loc_l for pf in ["pune", "remote"]):
            return False

    return True


class JobCrawler:
    def __init__(self, firecrawl_key=None):
        self.firecrawl_key = firecrawl_key or config.FIRECRAWL_API_KEY
        self.session = requests.Session()
        self.session.headers.update({
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
            "Accept": "application/json, text/html, */*"
        })
        self.company_linkedin_cache = {}

    def crawl_all(self, target_roles=None, days_back=2, target_country="India", target_state=None, respect_schedule: bool = False) -> list:
        """
        Crawls sources concurrently for jobs matching target country, state, and roles.
        Uses SourceIntelligence for adaptive intervals, Retry-After compliance, and circuit breakers,
        and 3-level deduplication (canonical URL, SHA-256 fingerprint, description similarity).
        """
        roles = target_roles or config.TARGET_ROLES
        all_jobs = []
        source_intel = SourceIntelligence(db_instance=db_instance)

        logger.info(f"Starting concurrent job crawl: country={target_country}, state={target_state or 'All'}, max_age={days_back}d across verified sources...")
        raw_tasks = [
            ("Remotive", "search_discovery", lambda: self._crawl_remotive(target_country=target_country)),
            ("Jobicy", "search_discovery", lambda: self._crawl_jobicy(target_country=target_country)),
            ("RemoteOK", "search_discovery", lambda: self._crawl_remoteok(target_country=target_country)),
            ("ATS Career Pages", "ats_board", lambda: self._crawl_ats_career_pages(target_country=target_country, target_state=target_state, days_back=days_back)),
            ("SmartRecruiters ATS", "ats_board", lambda: self._crawl_smartrecruiters_boards(target_country=target_country, target_state=target_state, days_back=days_back)),
            ("LinkedIn Direct Jobs", "search_discovery", lambda: self._crawl_linkedin_jobs(target_country=target_country, target_state=target_state, days_back=days_back)),
            ("Company Career Sites", "active_career_page", lambda: self._crawl_custom_career_sites(target_country=target_country, target_state=target_state, days_back=days_back)),
        ]

        if self.firecrawl_key:
            raw_tasks.append(("Firecrawl Verified Radar", "search_discovery", lambda: self._crawl_with_firecrawl(target_country=target_country, target_state=target_state, days_back=days_back)))

        tasks = [
            (name, stype, fn)
            for name, stype, fn in raw_tasks
            if source_intel.should_crawl(name, source_type=stype, force=not respect_schedule)
        ]

        with ThreadPoolExecutor(max_workers=7) as executor:
            future_to_source = {executor.submit(func): (name, stype) for name, stype, func in tasks}
            for future in as_completed(future_to_source):
                src_name, src_type = future_to_source[future]
                try:
                    res = future.result()
                    all_jobs.extend(res)
                    payload_sig = "|".join(sorted(normalize_url(j.get("url", "")) for j in res))
                    content_hash = hashlib.sha256(payload_sig.encode("utf-8")).hexdigest() if payload_sig else "empty"
                    source_intel.record_result(
                        source_id=src_name,
                        source_type=src_type,
                        content_hash=content_hash,
                        new_jobs_count=len(res),
                        status_code=200,
                    )
                    logger.info(f"{src_name} crawled: {len(res)} verified jobs")
                except Exception as e:
                    err_str = str(e)
                    status_code = 429 if "429" in err_str else 500
                    source_intel.record_result(
                        source_id=src_name,
                        source_type=src_type,
                        status_code=status_code,
                    )
                    logger.warning(f"{src_name} crawl error: {e}")

        # 3-Level Deduplication + Anti-Noise/Anti-Fraud Guard + Enrichment
        deduped = []
        by_canonical_url = {}
        by_fingerprint = {}
        by_company = {}
        rejected_count = 0
        merged_dups = 0
        now_iso = datetime.datetime.now().isoformat()

        for j in all_jobs:
            title_val = (j.get("title") or "").strip()
            url_val = (j.get("url") or "").strip()
            desc_val = (j.get("description") or "").strip()

            # Hard safety gate across ALL sources
            rej_url = check_url_and_title_rejection(url_val, title_val)
            if rej_url:
                rejected_count += 1
                continue
            rej_fraud = detect_fraud_or_closed(title_val, desc_val)
            if rej_fraud:
                rejected_count += 1
                continue

            raw_comp = html.unescape(j.get("company", "").strip())
            loc_val = j.get("location", "Remote")
            j["company"] = raw_comp
            j["canonical_url"] = normalize_url(url_val)
            j["fingerprint_sha256"] = compute_job_fingerprint(raw_comp, title_val, loc_val)
            norm_comp = normalize_company_name(raw_comp)
            page_cls = classify_application_page(url_val, j.get("source", ""))
            j["is_direct_employer"] = page_cls["is_direct_employer"]
            j["application_page_type"] = page_cls["application_page_type"]

            # Check Level 1 (URL), Level 2 (SHA-256), Level 3 (Similarity)
            matched_primary = None
            dup_conf = 1.0
            if j["canonical_url"] and j["canonical_url"] in by_canonical_url:
                matched_primary = by_canonical_url[j["canonical_url"]]
                dup_conf = 1.0
            elif j["fingerprint_sha256"] in by_fingerprint:
                matched_primary = by_fingerprint[j["fingerprint_sha256"]]
                dup_conf = 0.99
            elif norm_comp and norm_comp in by_company:
                for cand in by_company[norm_comp]:
                    is_dup, conf, _ = are_jobs_near_duplicate(j, cand)
                    if is_dup:
                        matched_primary = cand
                        dup_conf = conf
                        break

            src_entry = {"url": url_val, "source": j.get("source", "Web"), "discovered_at": now_iso}

            if matched_primary is not None:
                merged_dups += 1
                matched_primary.setdefault("source_urls", [])
                if not any(normalize_url(s.get("url", "")) == j["canonical_url"] for s in matched_primary["source_urls"]):
                    matched_primary["source_urls"].append(src_entry)
                matched_primary["duplicate_confidence"] = max(
                    float(matched_primary.get("duplicate_confidence", 1.0)), dup_conf
                )
                # Prefer direct employer application URL over aggregator URL
                if j["is_direct_employer"] and not matched_primary.get("is_direct_employer", False):
                    matched_primary["url"] = url_val
                    matched_primary["canonical_url"] = j["canonical_url"]
                    matched_primary["is_direct_employer"] = True
                    matched_primary["application_page_type"] = j["application_page_type"]
                continue

            j["source_urls"] = [src_entry]
            j["duplicate_confidence"] = 1.0

            # Assign normalized country if not present
            if not j.get("country"):
                j["country"] = config.detect_country(loc_val)

            # Default verification fields if not set by source
            j.setdefault("is_verified", True)
            j.setdefault("verification_tier", "Verified Source")
            j.setdefault("verification_badge", "Verified Single Role • 0 Fraud Flags")

            # Enrich with HR / Recruiter email contact if missing
            self._enrich_contact_email(j)

            # Enrich with key company contacts & recruiters on LinkedIn
            self._enrich_linkedin_contacts(j)

            deduped.append(j)
            if j["canonical_url"]:
                by_canonical_url[j["canonical_url"]] = j
            by_fingerprint[j["fingerprint_sha256"]] = j
            if norm_comp:
                by_company.setdefault(norm_comp, []).append(j)

        if rejected_count:
            logger.info(f"Global verification guard rejected {rejected_count} noisy/aggregator/suspicious entries.")
        if merged_dups:
            logger.info(f"3-level deduplication merged {merged_dups} cross-platform duplicate postings.")
        logger.info(f"Total unique verified recent jobs collected: {len(deduped)}")
        return deduped

    def _crawl_remotive(self, target_country: str = "India") -> list:
        """Fetches software-dev jobs from Remotive, filtering geo-restrictions and stale postings."""
        jobs = []
        url = "https://remotive.com/api/remote-jobs?category=software-dev&limit=50"
        resp = self.session.get(url, timeout=12)
        if resp.status_code == 200:
            data = resp.json().get("jobs", [])
            for item in data:
                title = item.get("title", "")
                tags = [t.lower() for t in item.get("tags", [])]
                desc = item.get("description", "")
                company = item.get("company_name", "")
                pub_date = parse_date_str(item.get("publication_date", ""))
                loc = item.get("candidate_required_location", "Remote")
                loc_l = loc.lower()

                # Filter out stale jobs older than MAX_JOB_AGE_DAYS
                if pub_date and not is_job_fresh(pub_date):
                    continue

                # If user targets India, exclude roles strictly restricted to non-India regions
                if target_country and target_country.lower() == "india":
                    if any(c in loc_l for c in ["usa only", "us only", "europe only", "uk only", "americas only", "canada only", "latam only", "eu only"]):
                        continue
                
                # Check keyword relevance
                t_lower = title.lower()
                if any(k in t_lower or k in tags for k in ["node", "nest", "backend", "typescript", "fullstack", "full stack", "api", "postgres"]):
                    jobs.append({
                        "title": title,
                        "company": company,
                        "location": loc,
                        "country": config.detect_country(loc),
                        "url": item.get("url", ""),
                        "date_posted": pub_date or datetime.date.today().isoformat(),
                        "description": clean_job_description(desc),
                        "source": "Remotive Career Board"
                    })
        return jobs

    def _crawl_jobicy(self, target_country: str = "India") -> list:
        """Fetches jobs from Jobicy API, filtering geo-restrictions and stale postings."""
        jobs = []
        url = "https://jobicy.com/api/v2/remote-jobs?count=50&industry=engineering"
        resp = self.session.get(url, timeout=12)
        if resp.status_code == 200:
            data = resp.json().get("jobs", [])
            for item in data:
                title = item.get("jobTitle", "")
                desc = item.get("jobDescription", "")
                company = item.get("companyName", "")
                pub_date = parse_date_str(item.get("pubDate", ""))
                loc = item.get("jobGeo", "Remote")
                loc_l = loc.lower()

                # Filter out stale jobs older than MAX_JOB_AGE_DAYS
                if pub_date and not is_job_fresh(pub_date):
                    continue

                if target_country and target_country.lower() == "india":
                    if any(c in loc_l for c in ["usa", "europe", "uk", "canada", "emea", "latam"]) and "anywhere" not in loc_l:
                        continue

                t_lower = title.lower()
                if any(k in t_lower for k in ["node", "nest", "backend", "typescript", "full stack", "fullstack", "software engineer", "developer"]):
                    jobs.append({
                        "title": title,
                        "company": company,
                        "location": loc,
                        "country": config.detect_country(loc),
                        "url": item.get("url", ""),
                        "date_posted": pub_date or datetime.date.today().isoformat(),
                        "description": clean_job_description(desc),
                        "source": "Jobicy Career Hub"
                    })
        return jobs

    def _crawl_remoteok(self, target_country: str = "India") -> list:
        """Fetches jobs from RemoteOK API, filtering out non-target locations and stale postings."""
        jobs = []
        url = "https://remoteok.com/api"
        resp = self.session.get(url, timeout=12)
        if resp.status_code == 200:
            data = resp.json()
            if isinstance(data, list):
                for item in data[1:50]:
                    title = item.get("position", "")
                    tags = [t.lower() for t in item.get("tags", [])]
                    desc = item.get("description", "")
                    company = item.get("company", "")
                    pub_date = parse_date_str(item.get("date", ""))
                    loc = item.get("location", "Remote")
                    loc_l = loc.lower()

                    # Filter out stale jobs older than MAX_JOB_AGE_DAYS
                    if pub_date and not is_job_fresh(pub_date):
                        continue

                    if target_country and target_country.lower() == "india":
                        if any(c in loc_l for c in ["spain", "poland", "london", "costa rica", "canada", "toronto", "germany", "berlin", "us-remote", "chicago", "seattle"]):
                            continue

                    t_lower = title.lower()
                    if any(k in t_lower or k in tags for k in ["node", "nest", "backend", "typescript", "fullstack", "postgres"]):
                        jobs.append({
                            "title": title,
                            "company": company,
                            "location": loc,
                            "country": config.detect_country(loc),
                            "url": item.get("url", ""),
                            "date_posted": pub_date or datetime.date.today().isoformat(),
                            "description": clean_job_description(desc),
                            "source": "RemoteOK"
                        })
        return jobs

    def _crawl_ats_career_pages(self, target_country: str = "India", target_state: str = None, days_back: int = 2) -> list:
        """
        Crawls popular company career pages using Greenhouse and Ashby ATS endpoints,
        prioritizing Pune engineering centers, India tech hubs, and remote startups.
        """
        ats_targets = [
            # Pune Tech Centers & Enterprise Engineering
            {"type": "greenhouse", "company": "Druva", "url": "https://boards-api.greenhouse.io/v1/boards/druva/jobs?content=true"},
            {"type": "greenhouse", "company": "PubMatic", "url": "https://boards-api.greenhouse.io/v1/boards/pubmatic/jobs?content=true"},
            {"type": "greenhouse", "company": "NICE", "url": "https://boards-api.greenhouse.io/v1/boards/nice/jobs?content=true"},
            {"type": "greenhouse", "company": "SymphonyAI", "url": "https://boards-api.greenhouse.io/v1/boards/symphony/jobs?content=true"},
            {"type": "lever", "company": "Mindtickle", "url": "https://api.lever.co/v0/postings/mindtickle?mode=json"},
            
            # Top Indian Tech Unicorns & Startups
            {"type": "lever", "company": "Paytm", "url": "https://api.lever.co/v0/postings/paytm?mode=json"},
            {"type": "lever", "company": "CRED", "url": "https://api.lever.co/v0/postings/cred?mode=json"},
            {"type": "lever", "company": "Meesho", "url": "https://api.lever.co/v0/postings/meesho?mode=json"},
            {"type": "lever", "company": "Zeta", "url": "https://api.lever.co/v0/postings/zeta?mode=json"},
            {"type": "greenhouse", "company": "InMobi", "url": "https://boards-api.greenhouse.io/v1/boards/inmobi/jobs?content=true"},
            {"type": "greenhouse", "company": "Slice", "url": "https://boards-api.greenhouse.io/v1/boards/slice/jobs?content=true"},
            {"type": "greenhouse", "company": "Groww", "url": "https://boards-api.greenhouse.io/v1/boards/groww/jobs?content=true"},
            {"type": "ashby", "company": "Atlan", "url": "https://api.ashbyhq.com/posting-api/job-board/atlan"},
            {"type": "ashby", "company": "Navi", "url": "https://api.ashbyhq.com/posting-api/job-board/navi"},

            # Top Global DevTools & High-Scale Cloud Companies
            {"type": "greenhouse", "company": "Branch", "url": "https://boards-api.greenhouse.io/v1/boards/branch/jobs?content=true"},
            {"type": "greenhouse", "company": "Elastic", "url": "https://boards-api.greenhouse.io/v1/boards/elastic/jobs?content=true"},
            {"type": "greenhouse", "company": "Stripe", "url": "https://boards-api.greenhouse.io/v1/boards/stripe/jobs?content=true"},
            {"type": "greenhouse", "company": "Cloudflare", "url": "https://boards-api.greenhouse.io/v1/boards/cloudflare/jobs?content=true"},
            {"type": "greenhouse", "company": "GitLab", "url": "https://boards-api.greenhouse.io/v1/boards/gitlab/jobs?content=true"},
            {"type": "greenhouse", "company": "Datadog", "url": "https://boards-api.greenhouse.io/v1/boards/datadog/jobs?content=true"},
            {"type": "greenhouse", "company": "Coinbase", "url": "https://boards-api.greenhouse.io/v1/boards/coinbase/jobs?content=true"},
            {"type": "greenhouse", "company": "Affirm", "url": "https://boards-api.greenhouse.io/v1/boards/affirm/jobs?content=true"},
            {"type": "greenhouse", "company": "Figma", "url": "https://boards-api.greenhouse.io/v1/boards/figma/jobs?content=true"},
            {"type": "greenhouse", "company": "Brex", "url": "https://boards-api.greenhouse.io/v1/boards/brex/jobs?content=true"},
            {"type": "ashby", "company": "Linear", "url": "https://api.ashbyhq.com/posting-api/job-board/linear"},
            {"type": "ashby", "company": "Supabase", "url": "https://api.ashbyhq.com/posting-api/job-board/supabase"},
            {"type": "ashby", "company": "PostHog", "url": "https://api.ashbyhq.com/posting-api/job-board/posthog"},
            {"type": "ashby", "company": "Replit", "url": "https://api.ashbyhq.com/posting-api/job-board/replit"},
            {"type": "ashby", "company": "Perplexity", "url": "https://api.ashbyhq.com/posting-api/job-board/perplexity"},
            {"type": "ashby", "company": "Resend", "url": "https://api.ashbyhq.com/posting-api/job-board/resend"}
        ]

        is_pune_targeted = target_state and "pune" in target_state.lower()

        def _fetch_target(target):
            target_jobs = []
            try:
                resp = self.session.get(target["url"], timeout=10)
                if resp.status_code == 200:
                    raw_data = resp.json()
                    t_type = target.get("type", "greenhouse")

                    if t_type == "lever":
                        job_items = raw_data if isinstance(raw_data, list) else []
                    else:
                        job_items = raw_data.get("jobs", []) if isinstance(raw_data, dict) else []

                    for item in job_items:
                        if t_type == "greenhouse":
                            title = item.get("title", "")
                            loc = item.get("location", {}).get("name", "India / Remote")
                            job_url = item.get("absolute_url", "")
                            raw_desc = item.get("content", "")
                            date_posted = parse_date_str(item.get("updated_at") or item.get("first_published"))
                        elif t_type == "ashby":
                            title = item.get("title", "")
                            loc = item.get("location", "Remote")
                            job_url = item.get("jobUrl", "")
                            raw_desc = item.get("descriptionPlain") or item.get("descriptionHtml") or ""
                            date_posted = parse_date_str(item.get("publishedAt"))
                        elif t_type == "lever":
                            title = item.get("text", "")
                            loc = item.get("categories", {}).get("location", "India / Remote")
                            job_url = item.get("hostedUrl", "")
                            raw_desc = item.get("descriptionPlain") or item.get("description") or ""
                            created_ms = item.get("createdAt")
                            date_posted = ""
                            if created_ms:
                                try:
                                    date_posted = datetime.date.fromtimestamp(created_ms / 1000).isoformat()
                                except:
                                    date_posted = ""
                        else:
                            title = item.get("title", "")
                            loc = "India / Remote"
                            job_url = ""
                            raw_desc = ""
                            date_posted = ""

                        # Filter out stale jobs older than days_back
                        max_age = days_back if days_back is not None else getattr(config, "MAX_ATS_JOB_AGE_DAYS", 2)
                        if date_posted and not is_job_fresh(date_posted, max_days=max_age):
                            continue

                        loc_l = (loc or "").lower()
                        t_lower = title.lower()

                        if target_country and target_country.lower() == "india":
                            if any(c in loc_l for c in ["san francisco", "new york", "seattle", "austin", "london", "dublin", "paris", "berlin", "tokyo", "sydney", "madrid", "toronto"]) and "india" not in loc_l and "remote" not in loc_l:
                                continue

                        if is_pune_targeted:
                            pune_terms = ["pune", "maharashtra", "hinjewadi", "baner", "magarpatta", "kharadi", "remote", "india"]
                            if not any(pt in loc_l for pt in pune_terms) and not any(pt in t_lower for pt in ["pune", "remote"]):
                                if any(other_c in loc_l for other_c in ["bangalore", "delhi", "gurgaon", "noida", "hyderabad", "chennai"]):
                                    continue

                        if any(k in t_lower for k in ["backend", "node", "nest", "typescript", "full stack", "fullstack", "software engineer", "api developer", "engineer"]):
                            clean_desc = clean_job_description(raw_desc) or f"Position: {title} at {target['company']} ({loc})"
                            target_jobs.append({
                                "title": title,
                                "company": target["company"],
                                "location": loc,
                                "country": config.detect_country(loc),
                                "url": job_url,
                                "date_posted": date_posted or datetime.date.today().isoformat(),
                                "description": clean_desc,
                                "source": f"{target['company']} Career {t_type.capitalize()}",
                                "is_verified": True,
                                "verification_tier": "ATS Live API Verified",
                                "verification_badge": f"Live {t_type.capitalize()} API • Open Role • 0 Fraud Flags"
                            })
            except Exception as ex:
                logger.debug(f"ATS crawl {target['company']} skipped: {ex}")
            return target_jobs

        all_ats = []
        with ThreadPoolExecutor(max_workers=10) as ex:
            futures = [ex.submit(_fetch_target, t) for t in ats_targets]
            for f in as_completed(futures):
                all_ats.extend(f.result())
        return all_ats

    def _crawl_smartrecruiters_boards(self, target_country: str = "India", target_state: str = None, days_back: int = 2) -> list:
        """Queries verified SmartRecruiters corporate ATS APIs directly (Pune & India engineering hubs)."""
        sr_targets = [
            {"company": "PhonePe", "slug": "PHONEPELIMITED"},
            {"company": "QAD Inc", "slug": "QADInc"},
            {"company": "Bosch Global", "slug": "BoschGroup"},
            {"company": "Publicis Sapient", "slug": "PublicisSapient"},
            {"company": "StackAvenue", "slug": "StackAvenueTechnologies"},
            {"company": "Siemens", "slug": "Siemens"},
            {"company": "Visa", "slug": "Visa"},
        ]
        is_pune = target_state and "pune" in target_state.lower()
        city_param = "Pune" if is_pune else ""

        def _fetch_sr(t):
            out = []
            try:
                api_url = f"https://api.smartrecruiters.com/v1/companies/{t['slug']}/postings?limit=25"
                if city_param:
                    api_url += f"&city={city_param}"
                resp = self.session.get(api_url, timeout=8)
                if resp.status_code != 200:
                    return out
                for item in resp.json().get("content", []):
                    title = item.get("name", "")
                    t_lower = title.lower()
                    if not any(k in t_lower for k in ["backend", "node", "nest", "typescript", "full stack", "fullstack", "software engineer", "developer"]):
                        continue
                    loc_obj = item.get("location", {}) or {}
                    loc_str = loc_obj.get("fullLocation") or f"{loc_obj.get('city', '')}, {loc_obj.get('country', '')}".strip(", ")
                    if not is_location_compatible(loc_str, target_country, target_state):
                        continue
                    post_id = item.get("id", "")
                    date_posted = parse_date_str(item.get("releasedDate"))
                    max_age = days_back if days_back is not None else getattr(config, "MAX_ATS_JOB_AGE_DAYS", 2)
                    if date_posted and not is_job_fresh(date_posted, max_days=max_age):
                        continue
                    # Fetch single posting detail to hydrate full JD
                    full_desc = ""
                    apply_url = f"https://jobs.smartrecruiters.com/{t['slug']}/{post_id}"
                    if post_id:
                        try:
                            d_resp = self.session.get(f"https://api.smartrecruiters.com/v1/companies/{t['slug']}/postings/{post_id}", timeout=6)
                            if d_resp.status_code == 200:
                                detail = d_resp.json()
                                apply_url = detail.get("postingUrl") or apply_url
                                sections = detail.get("jobAd", {}).get("sections", {}) or {}
                                raw_parts = [
                                    sections.get("jobDescription", {}).get("text", ""),
                                    sections.get("qualifications", {}).get("text", ""),
                                    sections.get("companyDescription", {}).get("text", "")
                                ]
                                full_desc = clean_job_description(" ".join(raw_parts))
                        except Exception:
                            pass
                    out.append({
                        "title": title,
                        "company": t["company"],
                        "location": loc_str or "Pune, India",
                        "country": config.detect_country(loc_str),
                        "url": apply_url,
                        "date_posted": date_posted or datetime.date.today().isoformat(),
                        "description": full_desc or f"Role: {title} at {t['company']} ({loc_str})",
                        "source": f"{t['company']} SmartRecruiters ATS",
                        "is_verified": True,
                        "verification_tier": "ATS Live API Verified",
                        "verification_badge": "Live SmartRecruiters API • Open Role • 0 Fraud Flags"
                    })
            except Exception as ex:
                logger.debug(f"SmartRecruiters {t['company']} skipped: {ex}")
            return out

        results = []
        with ThreadPoolExecutor(max_workers=7) as ex:
            for f in as_completed([ex.submit(_fetch_sr, t) for t in sr_targets]):
                results.extend(f.result())
        return results

    def _crawl_linkedin_jobs(self, target_country: str = "India", target_state: str = None, days_back: int = 2) -> list:
        """
        Queries LinkedIn's official public guest job postings API for verified individual roles,
        fetches full JD text from jobPosting/{id}, and validates location + anti-fraud signals.
        """
        is_pune = (target_state and "pune" in target_state.lower())
        loc_query = "Pune, Maharashtra, India" if is_pune else (f"{target_state}, {target_country}" if target_state and "all" not in target_state.lower() else target_country)
        kw_queries = [
            "Node.js OR NestJS Backend Developer",
            "Full Stack Developer Node.js TypeScript"
        ]
        # Map requested freshness window to LinkedIn's f_TPR seconds filter
        if days_back <= 1:
            tpr_param = "r86400"
        elif days_back <= 2:
            tpr_param = "r172800"
        elif days_back <= 7:
            tpr_param = "r604800"
        else:
            tpr_param = "r1209600"
        discovered = {}

        for kw in kw_queries:
            try:
                api_url = (
                    f"https://www.linkedin.com/jobs-guest/jobs/api/seeMoreJobPostings/search"
                    f"?keywords={requests.utils.quote(kw)}&location={requests.utils.quote(loc_query)}&f_TPR={tpr_param}&start=0"
                )
                resp = self.session.get(api_url, timeout=10)
                if resp.status_code != 200:
                    continue
                soup = BeautifulSoup(resp.text, "html.parser")
                for card in soup.find_all("li")[:12]:
                    t_el = card.find("h3", class_="base-search-card__title")
                    c_el = card.find("h4", class_="base-search-card__subtitle")
                    l_el = card.find("span", class_="job-search-card__location")
                    a_el = card.find("a", class_="base-card__full-link")
                    tm_el = card.find("time")

                    title = t_el.get_text(strip=True) if t_el else ""
                    company = c_el.get_text(strip=True) if c_el else ""
                    loc = l_el.get_text(strip=True) if l_el else loc_query
                    job_url = (a_el.get("href", "").split("?")[0]) if a_el else ""
                    pub_date = parse_date_str(tm_el.get("datetime") if tm_el else "")

                    if not title or not job_url or "/jobs/view/" not in job_url:
                        continue
                    if not is_location_compatible(loc, target_country, target_state):
                        continue
                    if pub_date and not is_job_fresh(pub_date, max_days=days_back):
                        continue

                    m_id = re.search(r"-(\d+)/?$", job_url)
                    if not m_id:
                        m_id = re.search(r"/jobs/view/(\d+)", job_url)
                    job_id = m_id.group(1) if m_id else ""

                    if job_url not in discovered:
                        discovered[job_url] = {
                            "job_id": job_id,
                            "title": title,
                            "company": company or "Company",
                            "location": loc,
                            "url": job_url,
                            "date_posted": pub_date or datetime.date.today().isoformat(),
                        }
            except Exception as ex:
                logger.debug(f"LinkedIn guest search warning: {ex}")

        def _hydrate_li(item):
            jid = item.pop("job_id", "")
            desc = ""
            if jid:
                try:
                    dr = self.session.get(f"https://www.linkedin.com/jobs-guest/jobs/api/jobPosting/{jid}", timeout=8)
                    if dr.status_code == 200:
                        dsoup = BeautifulSoup(dr.text, "html.parser")
                        markup = dsoup.find("div", class_="show-more-less-html__markup")
                        if markup:
                            desc = clean_job_description(str(markup))
                except Exception:
                    pass
            if not desc:
                desc = f"{item['title']} at {item['company']} ({item['location']})"
            if detect_fraud_or_closed(item["title"], desc):
                return None
            item["description"] = desc
            item["country"] = config.detect_country(item["location"])
            item["source"] = "LinkedIn Direct Role"
            item["is_verified"] = True
            item["verification_tier"] = "LinkedIn Verified Single Role"
            item["verification_badge"] = "LinkedIn Direct Job • Full JD • 0 Fraud Flags"
            return item

        verified_li = []
        with ThreadPoolExecutor(max_workers=6) as ex:
            for f in as_completed([ex.submit(_hydrate_li, v) for v in discovered.values()]):
                res = f.result()
                if res:
                    verified_li.append(res)
        return verified_li

    def _scrape_with_firecrawl(self, url: str) -> str:
        """Uses Firecrawl /v1/scrape to render JS-heavy or bot-protected career pages."""
        if not self.firecrawl_key:
            return ""
        try:
            headers = {
                "Authorization": f"Bearer {self.firecrawl_key}",
                "Content-Type": "application/json",
            }
            resp = self.session.post(
                f"{config.FIRECRAWL_API_URL}/v1/scrape",
                json={"url": url, "formats": ["markdown"], "onlyMainContent": True},
                headers=headers,
                timeout=22,
            )
            if resp.status_code == 200:
                data = resp.json().get("data", {}) or {}
                return clean_job_description(data.get("markdown") or data.get("content") or "")
        except Exception as ex:
            logger.debug(f"Firecrawl scrape fallback skipped for {url}: {ex}")
        return ""

    def _crawl_custom_career_sites(self, target_country: str = "India", target_state: str = None, days_back: int = 2) -> list:
        """Discovers & verifies individual roles directly from saved company career URLs."""
        sites_file = getattr(config, "CAREER_SITES_FILE", None)
        if not sites_file or not sites_file.exists():
            return []
        try:
            sites = json.loads(sites_file.read_text(encoding="utf-8"))
        except Exception:
            return []
        if not isinstance(sites, list) or not sites:
            return []

        is_pune = (target_state and "pune" in target_state.lower()) or (not target_state and target_country == "India")
        role_kw = ("backend", "node", "nest", "typescript", "full stack", "fullstack", "software", "developer", "engineer", "api")
        candidates = []

        for site in sites[:15]:
            base_url = (site.get("url") if isinstance(site, dict) else str(site)).strip()
            comp_name = (site.get("company") if isinstance(site, dict) else "") or self._extract_company_from_url(base_url)
            if not base_url:
                continue

            discovered_links = []
            # Prefer Firecrawl /v1/map for JS-rendered career portals
            if self.firecrawl_key:
                try:
                    headers = {"Authorization": f"Bearer {self.firecrawl_key}", "Content-Type": "application/json"}
                    m_resp = self.session.post(
                        f"{config.FIRECRAWL_API_URL}/v1/map",
                        json={"url": base_url, "search": "backend node typescript developer engineer", "limit": 25},
                        headers=headers,
                        timeout=18,
                    )
                    if m_resp.status_code == 200:
                        discovered_links = m_resp.json().get("links", []) or []
                except Exception as ex:
                    logger.debug(f"Career map note for {base_url}: {ex}")

            # Fallback: static HTML <a href> extraction
            if not discovered_links:
                try:
                    r = self.session.get(base_url, timeout=10)
                    if r.status_code == 200:
                        soup = BeautifulSoup(r.text, "html.parser")
                        parsed_base = urlparse(base_url)
                        for a in soup.find_all("a", href=True):
                            href = a["href"].strip()
                            txt = a.get_text(" ", strip=True)
                            if href.startswith("/"):
                                href = f"{parsed_base.scheme}://{parsed_base.netloc}{href}"
                            if href.startswith("http") and any(k in (href + " " + txt).lower() for k in role_kw):
                                discovered_links.append(href)
                except Exception:
                    pass

            for link in discovered_links[:12]:
                if link.rstrip("/") == base_url.rstrip("/"):
                    continue
                if check_url_and_title_rejection(link, ""):
                    continue
                candidates.append({"url": link, "title": f"{comp_name} Role", "description": ""})

        verified = []
        if candidates:
            with ThreadPoolExecutor(max_workers=6) as pool:
                for fut in as_completed([pool.submit(self._verify_and_hydrate_firecrawl_job, c, target_country, target_state, is_pune, days_back) for c in candidates]):
                    res = fut.result()
                    if res:
                        verified.append(res)
        return verified

    def _verify_and_hydrate_firecrawl_job(self, item: dict, target_country: str, target_state: str, is_pune: bool, days_back: int = None) -> dict:
        """
        Verifies a Firecrawl search candidate directly against its live ATS API or career page:
        1. Rejects non-job domains (YouTube, blogs) & aggregator search listings (Naukri, 120+ Jobs).
        2. Calls live Greenhouse / Lever / Workable / SmartRecruiters JSON APIs or fetches live HTML + JSON-LD.
        3. Confirms open status (not 404/closed), full description, compatible location, and zero fraud flags.
        """
        raw_title = (item.get("title") or "").strip()
        raw_url = (item.get("url") or "").strip()
        snippet_desc = (item.get("description") or "").strip()

        clean_url = re.sub(r'/apply/?$', '', raw_url).strip()
        if check_url_and_title_rejection(clean_url, raw_title):
            return None

        parsed = urlparse(clean_url)
        netloc = parsed.netloc.lower()
        parts = [p for p in parsed.path.strip("/").split("/") if p]

        title = re.sub(r'^(Job Application for |Careers at |Apply for )', '', raw_title, flags=re.IGNORECASE)
        title = title.split(" | ")[0].strip() or "Backend Developer"
        company = self._extract_company_from_url(clean_url, raw_title)
        loc_display = "Pune, Maharashtra / Remote" if is_pune else (f"{target_state or 'India'} / Remote" if target_country == "India" else "Remote / Global")
        item_date = parse_date_str(item.get("date") or item.get("published_date") or item.get("date_posted"))
        full_desc = clean_job_description(snippet_desc)
        verification_tier = "Verified Single Job"
        verification_badge = "Single Role URL • 0 Fraud Flags"

        # ── Route A: Greenhouse Single-Job API ─────────────────────────────────
        if "greenhouse.io" in netloc and "jobs" in parts:
            try:
                idx = parts.index("jobs")
                slug = parts[0] if idx >= 1 else ""
                jid = parts[idx + 1] if len(parts) > idx + 1 else ""
                if slug and jid.isdigit():
                    r = self.session.get(f"https://boards-api.greenhouse.io/v1/boards/{slug}/jobs/{jid}", timeout=7)
                    if r.status_code in (404, 410):
                        return None
                    if r.status_code == 200:
                        d = r.json()
                        title = d.get("title") or title
                        loc_display = (d.get("location") or {}).get("name") or loc_display
                        company = d.get("company_name") or company
                        item_date = parse_date_str(d.get("updated_at") or d.get("first_published")) or item_date
                        full_desc = clean_job_description(d.get("content", "")) or full_desc
                        verification_tier = "ATS Live API Verified"
                        verification_badge = "Live Greenhouse API • Open Role • 0 Fraud Flags"
            except Exception:
                pass

        # ── Route B: Lever Single-Job API ──────────────────────────────────────
        elif "jobs.lever.co" in netloc and len(parts) >= 2:
            slug, uuid_part = parts[0], parts[1]
            try:
                r = self.session.get(f"https://api.lever.co/v0/postings/{slug}/{uuid_part}", timeout=7)
                if r.status_code in (404, 410):
                    return None
                if r.status_code == 200:
                    d = r.json()
                    title = d.get("text") or title
                    loc_display = (d.get("categories") or {}).get("location") or loc_display
                    created_ms = d.get("createdAt")
                    if created_ms:
                        try:
                            item_date = datetime.date.fromtimestamp(created_ms / 1000).isoformat()
                        except Exception:
                            pass
                    extra_lists = " ".join(l.get("content", "") for l in (d.get("lists") or []) if isinstance(l, dict))
                    full_desc = clean_job_description((d.get("descriptionPlain") or d.get("description") or "") + " " + extra_lists) or full_desc
                    verification_tier = "ATS Live API Verified"
                    verification_badge = "Live Lever API • Open Role • 0 Fraud Flags"
            except Exception:
                pass

        # ── Route C: Workable Single-Job API ───────────────────────────────────
        elif "apply.workable.com" in netloc and "j" in parts:
            try:
                j_idx = parts.index("j")
                slug = parts[0] if j_idx >= 1 else ""
                code = parts[j_idx + 1] if len(parts) > j_idx + 1 else ""
                if slug and code:
                    r = self.session.get(f"https://apply.workable.com/api/v2/accounts/{slug}/jobs/{code}", timeout=7)
                    if r.status_code in (404, 410):
                        return None
                    if r.status_code == 200:
                        d = r.json()
                        title = d.get("title") or title
                        loc_obj = d.get("location") or {}
                        city = loc_obj.get("city", "")
                        ctry = loc_obj.get("country", "")
                        if city or ctry:
                            loc_display = f"{city}, {ctry}".strip(", ")
                        if d.get("remote") and "remote" not in loc_display.lower():
                            loc_display = f"{loc_display} / Remote".strip(" /")
                        item_date = parse_date_str(d.get("published")) or item_date
                        full_desc = clean_job_description((d.get("description") or "") + " " + (d.get("requirements") or "")) or full_desc
                        verification_tier = "ATS Live API Verified"
                        verification_badge = "Live Workable API • Open Role • 0 Fraud Flags"
            except Exception:
                pass

        # ── Route D: SmartRecruiters Single-Job API ────────────────────────────
        elif "jobs.smartrecruiters.com" in netloc and len(parts) >= 2:
            slug = parts[0]
            m_id = re.match(r"^(\d+)", parts[1])
            if m_id:
                pid = m_id.group(1)
                try:
                    r = self.session.get(f"https://api.smartrecruiters.com/v1/companies/{slug}/postings/{pid}", timeout=7)
                    if r.status_code in (404, 410):
                        return None
                    if r.status_code == 200:
                        d = r.json()
                        title = d.get("name") or title
                        company = (d.get("company") or {}).get("name") or company
                        loc_display = (d.get("location") or {}).get("fullLocation") or loc_display
                        item_date = parse_date_str(d.get("releasedDate")) or item_date
                        sections = (d.get("jobAd") or {}).get("sections") or {}
                        raw_parts = [
                            (sections.get("jobDescription") or {}).get("text", ""),
                            (sections.get("qualifications") or {}).get("text", "")
                        ]
                        full_desc = clean_job_description(" ".join(raw_parts)) or full_desc
                        verification_tier = "ATS Live API Verified"
                        verification_badge = "Live SmartRecruiters API • Open Role • 0 Fraud Flags"
                except Exception:
                    pass

        # ── Route E: Live HTML + JSON-LD Check for Career Pages & Other Portals
        else:
            is_known_single_portal = any(p in netloc for p in ["wellfound.com", "instahyre.com", "cutshort.io", "ashbyhq.com"])
            try:
                r = self.session.get(clean_url, timeout=8, allow_redirects=True)
                if r.status_code in (404, 410):
                    return None
                if r.status_code == 200 and len(r.text) > 300:
                    soup = BeautifulSoup(r.text, "html.parser")
                    ld = extract_json_ld_job(soup)
                    if ld.get("_is_multi_job_aggregator"):
                        return None  # Reject multi-job category pages detected via DOM JSON-LD!
                    if ld:
                        ld_title = ld.get("title")
                        if ld_title:
                            title = ld_title
                        org = ld.get("hiringOrganization")
                        if isinstance(org, dict) and org.get("name"):
                            company = org["name"]
                        ld_date = parse_date_str(ld.get("datePosted"))
                        if ld_date:
                            item_date = ld_date
                        ld_desc = clean_job_description(ld.get("description", ""))
                        if len(ld_desc) > len(full_desc):
                            full_desc = ld_desc
                        verification_tier = "Official Career Page Verified"
                        verification_badge = "Live 200 OK • JSON-LD Single Role • 0 Fraud Flags"
                    else:
                        body_txt = clean_job_description(r.text)
                        if len(body_txt) > 350:
                            full_desc = body_txt
                        if not is_known_single_portal:
                            verification_tier = "Official Career Page Verified"
                            verification_badge = "Live 200 OK • Career Portal • 0 Fraud Flags"
                elif not is_known_single_portal:
                    # Fallback to Firecrawl JS-rendered scrape for 403 / SPA career portals
                    fc_desc = self._scrape_with_firecrawl(clean_url)
                    if len(fc_desc) >= 250:
                        full_desc = fc_desc
                        verification_tier = "Official Career Page (JS Rendered)"
                        verification_badge = "Firecrawl JS Scrape • Open Role • 0 Fraud Flags"
                    else:
                        return None
            except Exception:
                fc_desc = self._scrape_with_firecrawl(clean_url) if not is_known_single_portal else ""
                if len(fc_desc) >= 250:
                    full_desc = fc_desc
                    verification_tier = "Official Career Page (JS Rendered)"
                    verification_badge = "Firecrawl JS Scrape • Open Role • 0 Fraud Flags"
                elif not is_known_single_portal:
                    return None

        # Also upgrade short JS-shell descriptions with Firecrawl scrape if available
        if len(full_desc) < 200 and self.firecrawl_key:
            fc_desc = self._scrape_with_firecrawl(clean_url)
            if len(fc_desc) > len(full_desc):
                full_desc = fc_desc

        # Post-hydration validation gates
        if check_url_and_title_rejection(clean_url, title):
            return None
        if detect_fraud_or_closed(title, full_desc):
            return None
        if not is_location_compatible(loc_display, target_country, target_state):
            return None

        default_age = getattr(config, "MAX_ATS_JOB_AGE_DAYS", 2) if "ATS" in verification_tier else getattr(config, "MAX_JOB_AGE_DAYS", 2)
        max_age = days_back if days_back is not None else default_age
        if item_date and not is_job_fresh(item_date, max_days=max_age):
            return None

        if not any(k in (title + " " + full_desc).lower() for k in ["node", "nest", "typescript", "backend", "full stack", "fullstack", "software", "developer", "engineer"]):
            return None

        return {
            "title": title,
            "company": company,
            "location": loc_display,
            "country": "India" if is_pune or target_country == "India" else config.detect_country(loc_display),
            "url": clean_url,
            "date_posted": item_date or datetime.date.today().isoformat(),
            "description": full_desc,
            "source": f"Verified Direct ({verification_tier.split()[0]})",
            "is_verified": True,
            "verification_tier": verification_tier,
            "verification_badge": verification_badge
        }

    def _crawl_with_firecrawl(self, target_country: str = "India", target_state: str = None, days_back: int = 2) -> list:
        """
        Runs strict single-job ATS X-ray queries (Greenhouse, Lever, Ashby, Workable,
        SmartRecruiters, single startup postings) and verifies every candidate live.
        """
        headers = {
            "Authorization": f"Bearer {self.firecrawl_key}",
            "Content-Type": "application/json"
        }

        is_pune = (target_state and "pune" in target_state.lower()) or (not target_state and target_country == "India")
        excl = "-site:youtube.com -site:naukri.com -site:indeed.com -site:glassdoor.co.in -site:weekday.works -site:ambitionbox.com -site:simplyhired.co.in -site:medium.com"

        if is_pune:
            queries = [
                'site:boards.greenhouse.io/*/jobs/* "Pune" ("Node.js" OR "NestJS" OR "Backend" OR "Full Stack" OR "TypeScript")',
                'site:job-boards.greenhouse.io/*/jobs/* "Pune" ("Node.js" OR "NestJS" OR "Backend" OR "Full Stack" OR "TypeScript")',
                'site:jobs.lever.co/*/* "Pune" ("Node.js" OR "NestJS" OR "Backend" OR "Full Stack" OR "TypeScript")',
                'site:jobs.ashbyhq.com/*/* "Pune" ("Backend" OR "Node" OR "Full Stack" OR "TypeScript")',
                'site:apply.workable.com/*/j/* "Pune" ("Node" OR "Backend" OR "Full Stack" OR "TypeScript")',
                'site:jobs.smartrecruiters.com/*/* "Pune" ("Node" OR "Backend" OR "Full Stack" OR "Software Engineer")',
                'site:cutshort.io/job/ "Pune" ("Node.js" OR "NestJS" OR "Backend" OR "Full Stack" OR "TypeScript")',
                'site:wellfound.com/jobs/ "Pune" ("Node.js" OR "NestJS" OR "Backend" OR "Full Stack")',
                'site:instahyre.com/job- "Pune" ("Node.js" OR "NestJS" OR "Backend" OR "Full Stack")',
                f'(inurl:/careers/ OR inurl:/current-job-opening/ OR site:careers.*) ("Node.js" OR "NestJS" OR "Backend Developer") "Pune" {excl}',
            ]
        elif target_country and target_country.lower() == "india":
            hub_kw = "India OR Pune OR Bangalore OR Bengaluru OR Mumbai OR Hyderabad OR Remote"
            if target_state and target_state.lower() not in ["all", "all india", "any location", "any remote"]:
                clean_s = target_state.split("(")[0].strip()
                if clean_s:
                    hub_kw = f'"{clean_s}" OR India'
            queries = [
                f'site:jobs.lever.co/*/* ("Node.js" OR "NestJS" OR "Backend Developer") ({hub_kw})',
                f'site:job-boards.greenhouse.io/*/jobs/* ("Backend" OR "TypeScript" OR "Node.js") ({hub_kw})',
                f'site:jobs.ashbyhq.com/*/* ("Backend" OR "Software Engineer" OR "Node.js") ({hub_kw})',
                f'site:apply.workable.com/*/j/* ("Backend" OR "Node.js" OR "Full Stack") ({hub_kw})',
                f'site:jobs.smartrecruiters.com/*/* ("Backend" OR "Node.js" OR "Full Stack") ({hub_kw})',
                f'site:cutshort.io/job/ ("Node.js" OR "NestJS" OR "Backend") ({hub_kw})',
                f'site:wellfound.com/jobs/ ("Backend" OR "Node.js") ({hub_kw})',
                f'(inurl:/careers/ OR inurl:/jobs/ OR site:careers.*) ("Node.js" OR "NestJS" OR "Backend Developer") ({hub_kw}) {excl}',
            ]
        elif target_country and target_country.lower() in ["united states", "us"]:
            queries = [
                'site:jobs.lever.co/*/* ("Node.js" OR "NestJS") ("United States" OR "Remote US")',
                'site:job-boards.greenhouse.io/*/jobs/* ("Backend" OR "TypeScript") ("United States" OR "Remote")',
                'site:jobs.ashbyhq.com/*/* ("Backend" OR "Node.js") ("United States" OR "Remote")'
            ]
        elif target_country and target_country.lower() in ["europe", "eu", "uk"]:
            queries = [
                'site:jobs.lever.co/*/* ("Node.js" OR "NestJS") ("Europe" OR "UK" OR "London")',
                'site:job-boards.greenhouse.io/*/jobs/* ("Backend" OR "TypeScript") ("Europe" OR "UK")',
                'site:jobs.ashbyhq.com/*/* ("Backend" OR "Node.js") ("Europe" OR "Remote")'
            ]
        else:
            queries = [
                'site:jobs.lever.co/*/* ("Node.js" OR "NestJS") developer',
                'site:job-boards.greenhouse.io/*/jobs/* ("Backend" OR "TypeScript") Remote',
                'site:jobs.ashbyhq.com/*/* ("Backend" OR "Node.js") Remote'
            ]

        raw_candidates = {}

        tbs_filter = "qdr:d" if (days_back is not None and days_back <= 1) else ("qdr:w" if (days_back is None or days_back <= 7) else "qdr:m")

        def _execute_query(q):
            items = []
            try:
                resp = self.session.post(
                    f"{config.FIRECRAWL_API_URL}/v1/search",
                    json={"query": q, "limit": 15, "tbs": tbs_filter},
                    headers=headers,
                    timeout=25,
                )
                if resp.status_code == 200:
                    items = resp.json().get("data", [])
            except Exception as e:
                logger.warning(f"Firecrawl query error for '{q[:40]}...': {e}")
            return items

        with ThreadPoolExecutor(max_workers=5) as executor:
            for f in as_completed([executor.submit(_execute_query, q) for q in queries]):
                for item in f.result():
                    u = re.sub(r'/apply/?$', '', (item.get("url") or "").strip())
                    t = (item.get("title") or "").strip()
                    if u and not check_url_and_title_rejection(u, t):
                        raw_candidates.setdefault(u, item)

        logger.info(f"Firecrawl pre-screened {len(raw_candidates)} unique candidate URLs; running live verification...")

        verified_jobs = []
        with ThreadPoolExecutor(max_workers=8) as verifier_pool:
            futures = [
                verifier_pool.submit(self._verify_and_hydrate_firecrawl_job, item, target_country, target_state, is_pune, days_back)
                for item in raw_candidates.values()
            ]
            for f in as_completed(futures):
                try:
                    res = f.result()
                    if res:
                        verified_jobs.append(res)
                except Exception as ex:
                    logger.debug(f"Verification worker note: {ex}")

        return verified_jobs

    def _extract_company_from_url(self, url: str, raw_title: str = "") -> str:
        try:
            parsed = urlparse(url)
            parts = [p for p in parsed.path.strip("/").split("/") if p]
            netloc = parsed.netloc.lower()

            # Check Cutshort slug or "is hiring" pattern: "Accucia Softwares is hiring ..."
            if raw_title and "is hiring" in raw_title.lower():
                c_part = re.split(r"\s+is hiring\s+", raw_title, flags=re.IGNORECASE)[0].strip()
                if 1 < len(c_part) < 60:
                    return c_part

            # Check title for "at Company" or "@ Company" pattern (handles Wellfound bullet: "at ValarDigital • Pune")
            if raw_title:
                m = re.search(r'(?:at|@)\s+([A-Za-z0-9\s\.\-&]+?)(?:\s*[•|\|\-\(\n]|$)', raw_title)
                if m and len(m.group(1).strip()) > 1:
                    clean_c = m.group(1).strip()
                    if clean_c.lower() not in ["lever", "greenhouse", "ashby", "jobs", "careers", "instahyre", "cutshort", "wellfound"]:
                        return clean_c

            if any(ats in netloc for ats in ["lever.co", "greenhouse.io", "ashbyhq.com", "workable.com", "smartrecruiters.com"]) and len(parts) >= 1:
                return parts[0].replace("-", " ").title()

            if "cutshort.io" in netloc and len(parts) >= 2:
                # Try to pick clean company from slug before final short code
                slug_tokens = parts[1].split("-")
                if "Pune" in slug_tokens:
                    idx = len(slug_tokens) - 1 - slug_tokens[::-1].index("Pune")
                    if idx + 1 < len(slug_tokens) - 1:
                        return " ".join(slug_tokens[idx + 1:-1]).title()

            domain = netloc.replace("www.", "").split(".")[0]
            if domain and domain.lower() not in ["jobs", "careers", "apply", "wellfound", "cutshort", "instahyre", "hire"]:
                return domain.title()
            return "Tech Company"
        except Exception:
            return "Tech Company"

    def _enrich_contact_email(self, job: dict):
        """
        Extracts HR / Recruiter email if found in job description,
        or generates the high-probability cold outreach email address.
        """
        desc = job.get("description", "")
        # Find explicit emails in description
        email_pattern = r'[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}'
        found_emails = re.findall(email_pattern, desc)
        valid_emails = [
            e for e in found_emails 
            if not any(skip in e.lower() for skip in ["example", "sentry", "github", "w3.org", "support@"])
        ]

        if valid_emails:
            job["contact_email"] = valid_emails[0]
            job["contact_type"] = "Direct HR/Recruiter Email"
            return

        # Infer company domain from URL
        url = job.get("url", "")
        parsed = urlparse(url)
        domain = ""
        company = job.get("company", "").strip().lower()

        if "lever.co" in parsed.netloc:
            path_parts = parsed.path.strip("/").split("/")
            if len(path_parts) >= 1:
                domain = f"{path_parts[0]}.com"
        elif "greenhouse.io" in parsed.netloc:
            path_parts = parsed.path.strip("/").split("/")
            if len(path_parts) >= 1:
                domain = f"{path_parts[0]}.com"
        elif parsed.netloc and not any(p in parsed.netloc for p in ["remotive", "jobicy", "remoteok", "linkedin", "naukri"]):
            domain = parsed.netloc.replace("www.", "")
        
        if not domain and company:
            clean_company = re.sub(r'[^a-zA-Z0-9]', '', company)
            domain = f"{clean_company}.com"

        if domain:
            job["contact_email"] = f"careers@{domain}"
            job["contact_type"] = f"Standard Company Careers Desk (careers@{domain})"
        else:
            job["contact_email"] = "careers@company.com"
            job["contact_type"] = "Careers Desk"

    def _enrich_linkedin_contacts(self, job: dict):
        """
        Crawls and discovers key LinkedIn recruiter and engineering lead contacts
        for the job's company, generating a tailored 300-char LinkedIn pitch.
        """
        company = job.get("company", "").strip()
        if not company or company.lower() in ["tech company", "stealth", "confidential"]:
            search_query_url = "https://www.linkedin.com/search/results/people/?keywords=technical+recruiter"
            job["linkedin_contacts"] = [{
                "name": "Technical Recruiter",
                "role": "Talent Acquisition",
                "url": search_query_url
            }]
            job["linkedin_search_url"] = search_query_url
            job["linkedin_connection_note"] = self._generate_linkedin_note(job, [])
            return

        # Check in-memory cache to prevent duplicate queries for the same company
        if company in self.company_linkedin_cache:
            cached = self.company_linkedin_cache[company]
            job["linkedin_contacts"] = cached.get("contacts", [])
            job["linkedin_search_url"] = cached.get("search_url", "")
            job["linkedin_connection_note"] = self._generate_linkedin_note(job, cached.get("contacts", []))
            return

        search_query_url = f"https://www.linkedin.com/search/results/people/?keywords={requests.utils.quote(company)}+technical+recruiter"
        discovered_contacts = []

        if self.firecrawl_key:
            # Query Firecrawl for live LinkedIn profiles at this company
            query = f'site:linkedin.com/in/ "{company}" ("Technical Recruiter" OR "Talent Acquisition" OR "Engineering Manager" OR "CTO")'
            headers = {
                "Authorization": f"Bearer {self.firecrawl_key}",
                "Content-Type": "application/json"
            }
            try:
                resp = self.session.post(
                    f"{config.FIRECRAWL_API_URL}/v1/search",
                    json={"query": query, "limit": 3},
                    headers=headers,
                    timeout=8
                )
                if resp.status_code == 200:
                    results = resp.json().get("data", [])
                    for item in results:
                        u = item.get("url", "")
                        t = item.get("title", "")
                        if "linkedin.com/in/" in u and t:
                            name, role = self._parse_linkedin_title(t, company)
                            if name:
                                discovered_contacts.append({
                                    "name": name,
                                    "role": role,
                                    "url": u
                                })
            except Exception as e:
                logger.debug(f"LinkedIn search error for {company}: {e}")

        # If no specific profile was found, provide default team search entry
        if not discovered_contacts:
            discovered_contacts.append({
                "name": f"{company} Recruiting Team",
                "role": "Technical Recruiting & Talent Acquisition",
                "url": search_query_url
            })

        self.company_linkedin_cache[company] = {
            "contacts": discovered_contacts,
            "search_url": search_query_url
        }

        job["linkedin_contacts"] = discovered_contacts
        job["linkedin_search_url"] = search_query_url
        job["linkedin_connection_note"] = self._generate_linkedin_note(job, discovered_contacts)

    def _parse_linkedin_title(self, raw_title: str, company: str) -> tuple:
        """Parses LinkedIn title string into (Name, Role)."""
        clean = raw_title.replace(" | LinkedIn", "").replace(" - LinkedIn", "").strip()
        parts = re.split(r'\s*[-–—|]\s*', clean)
        name = parts[0].strip() if len(parts) >= 1 else ""
        role = parts[1].strip() if len(parts) >= 2 else f"Talent Acquisition at {company}"
        # Avoid generic or invalid titles
        if len(name.split()) > 4 or any(w in name.lower() for w in ["jobs", "careers", "linkedin", "hiring"]):
            name = f"{company} Recruiter"
        return name, role

    def _generate_linkedin_note(self, job: dict, contacts: list = None) -> str:
        """Generates a high-conversion 300-char LinkedIn connection request note."""
        company = job.get("company", "the team")
        role = job.get("title", "Backend Developer")
        first_name = "there"
        if contacts and len(contacts) > 0:
            first_raw = contacts[0].get("name", "").split()[0]
            if first_raw and "Team" not in first_raw and "Recruiter" not in first_raw:
                first_name = first_raw

        note = (
            f"Hi {first_name}, saw the {role} opening at {company}. "
            f"With 1.8+ yrs building high-scale NestJS/Node.js/PostgreSQL APIs (300K+ users at PRYM), "
            f"I'd love to connect and share how my backend background fits your team's goals!"
        )
        return note[:298]

    def verify_active_jobs(self, db=None, limit: int = 25) -> dict:
        """
        Periodically verifies active jobs' original application URLs and updates
        job_status (ACTIVE, CLOSED, EXPIRED, UNVERIFIED) and last_verified_at.
        """
        target_db = db or db_instance
        jobs = target_db.get_jobs_to_verify(limit=limit)
        checked = 0
        closed = 0
        active = 0
        unverified = 0
        closed_markers = (
            "no longer accepting applications",
            "this job has expired",
            "position has been filled",
            "job you are looking for is no longer available",
            "listing has been closed",
        )

        for job in jobs:
            url = job.get("url")
            jid = job.get("_id")
            if not url or not jid:
                continue
            checked += 1
            now = datetime.datetime.now()
            next_status = "ACTIVE"
            try:
                resp = self.session.head(url, allow_redirects=True, timeout=7)
                if resp.status_code in (404, 410):
                    next_status = "CLOSED"
                elif resp.status_code == 405 or resp.status_code >= 400:
                    resp_get = self.session.get(url, allow_redirects=True, timeout=9)
                    if resp_get.status_code in (404, 410):
                        next_status = "CLOSED"
                    elif resp_get.status_code >= 500:
                        next_status = "UNVERIFIED"
                    elif any(m in resp_get.text.lower()[:8000] for m in closed_markers):
                        next_status = "CLOSED"
            except Exception:
                next_status = "UNVERIFIED"

            target_db.update_job_lifecycle(jid, next_status, last_verified_at=now)
            if next_status == "CLOSED":
                closed += 1
            elif next_status == "UNVERIFIED":
                unverified += 1
            else:
                active += 1

        return {"checked": checked, "active": active, "closed": closed, "unverified": unverified}
