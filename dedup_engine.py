"""
dedup_engine.py
===============
Multi-level job deduplication, canonical URL normalization, SHA-256 fingerprinting,
description similarity, employer-vs-aggregator classification, and freshness scoring.
"""

import re
import html
import hashlib
import datetime
from difflib import SequenceMatcher
from typing import Dict, Any, Tuple, Optional, List
from urllib.parse import urlparse, urlunparse, parse_qsl, urlencode

TRACKING_QUERY_PARAMS = {
    "utm_source", "utm_medium", "utm_campaign", "utm_term", "utm_content", "utm_id",
    "fbclid", "gclid", "msclkid", "dclid", "mc_cid", "mc_eid",
    "ref", "refid", "referer", "referrer", "trk", "trkinfo", "trackingid",
    "gh_src", "lever-source", "lever_source", "source", "src", "si",
    "currentjobid", "position", "pagenum", "eBP", "recommendedFlavor",
}

LEGAL_COMPANY_SUFFIXES = re.compile(
    r"\b(inc|incorporated|llc|ltd|limited|pvt|private|corp|corporation|co|gmbh|plc|llp|technologies|technology|tech|solutions|systems|labs|software)\b",
    re.IGNORECASE,
)

TITLE_NOISE_RE = re.compile(r"\([^)]*\)|\[[^\]]*\]", re.IGNORECASE)

ATS_DIRECT_DOMAINS = (
    "boards.greenhouse.io",
    "job-boards.greenhouse.io",
    "jobs.lever.co",
    "jobs.ashbyhq.com",
    "jobs.smartrecruiters.com",
    "apply.workable.com",
    "myworkdayjobs.com",
    "bamboohr.com",
    "ats.rippling.com",
    "recruitee.com",
    "personio.de",
    "personio.com",
)

AGGREGATOR_DOMAINS = (
    "linkedin.com",
    "remotive.com",
    "arbeitnow.com",
    "remoteok.com",
    "naukri.com",
    "indeed.com",
    "glassdoor.com",
    "wellfound.com",
    "instahyre.com",
    "cutshort.io",
    "simplyhired.com",
)


def normalize_url(url: str) -> str:
    """
    Level 1 Deduplication:
    - Lowercases scheme (forces https for http) & host, strips leading 'www.'
    - Removes tracking parameters (utm_*, trk, gh_src, fbclid, gclid, etc.)
    - Normalizes trailing slashes and sorts remaining query parameters
    """
    if not url or not isinstance(url, str):
        return ""
    raw = url.strip()
    if not raw:
        return ""
    try:
        parsed = urlparse(raw)
        scheme = "https" if parsed.scheme in ("http", "https", "") else parsed.scheme.lower()
        netloc = (parsed.netloc or "").lower()
        if netloc.startswith("www."):
            netloc = netloc[4:]

        path = re.sub(r"/+", "/", parsed.path or "/")
        if path != "/" and path.endswith("/"):
            path = path[:-1]

        filtered_params = []
        for k, v in parse_qsl(parsed.query, keep_blank_values=False):
            kl = k.lower()
            if kl.startswith("utm_") or kl in TRACKING_QUERY_PARAMS:
                continue
            filtered_params.append((k, v))
        filtered_params.sort(key=lambda item: (item[0].lower(), item[1]))
        query = urlencode(filtered_params)

        return urlunparse((scheme, netloc, path, "", query, ""))
    except Exception:
        return raw.rstrip("/").lower()


def normalize_company_name(company: str) -> str:
    """Normalizes company name for deterministic fingerprinting and blocking."""
    text = html.unescape(company or "").lower().strip()
    text = LEGAL_COMPANY_SUFFIXES.sub(" ", text)
    text = re.sub(r"[^a-z0-9]+", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def normalize_job_title(title: str) -> str:
    """Normalizes job title by stripping parenthetical noise and punctuation."""
    text = html.unescape(title or "").lower().strip()
    text = TITLE_NOISE_RE.sub(" ", text)
    text = re.sub(r"\b(remote|hybrid|onsite|india|pune|bengaluru|bangalore|mumbai|delhi|hyderabad)\b", " ", text)
    text = re.sub(r"[^a-z0-9+#]+", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def normalize_location(location: str) -> str:
    """Normalizes location to primary city/region token."""
    text = html.unescape(location or "remote").lower().strip()
    if not text or "remote" in text or "anywhere" in text or "worldwide" in text:
        return "remote"
    first_part = text.split(",")[0].split("/")[0].strip()
    if first_part in ("bangalore", "bengaluru"):
        return "bengaluru"
    if first_part in ("gurgaon", "gurugram"):
        return "gurugram"
    first_part = re.sub(r"[^a-z0-9]+", " ", first_part).strip()
    return first_part or "remote"


def compute_job_fingerprint(company: str, title: str, location: str = "Remote") -> str:
    """
    Level 2 Deduplication:
    Generates a deterministic SHA-256 fingerprint from normalized
    company_name + job_title + location.
    """
    norm_comp = normalize_company_name(company)
    norm_title = normalize_job_title(title)
    norm_loc = normalize_location(location)
    payload = f"{norm_comp}|{norm_title}|{norm_loc}"
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def _clean_text_tokens(text: str) -> List[str]:
    clean = re.sub(r"<[^>]+>", " ", html.unescape(text or "").lower())
    clean = re.sub(r"[^a-z0-9+#]+", " ", clean)
    return [t for t in clean.split() if len(t) > 1]


def compute_description_similarity(desc_a: str, desc_b: str) -> float:
    """
    Level 3 Deduplication:
    Computes similarity (0.0 - 1.0) between two job descriptions using
    2-word shingle Jaccard similarity blended with SequenceMatcher ratio.
    """
    tokens_a = _clean_text_tokens(desc_a)[:250]
    tokens_b = _clean_text_tokens(desc_b)[:250]
    if len(tokens_a) < 8 or len(tokens_b) < 8:
        return 0.0

    shingles_a = {" ".join(tokens_a[i:i + 2]) for i in range(len(tokens_a) - 1)}
    shingles_b = {" ".join(tokens_b[i:i + 2]) for i in range(len(tokens_b) - 1)}
    if not shingles_a or not shingles_b:
        return 0.0

    jaccard = len(shingles_a & shingles_b) / max(1, len(shingles_a | shingles_b))
    seq_ratio = SequenceMatcher(None, " ".join(tokens_a[:120]), " ".join(tokens_b[:120])).ratio()
    return round((0.4 * jaccard) + (0.6 * seq_ratio), 4)


def compute_title_similarity(title_a: str, title_b: str) -> float:
    """Token-set + sequence similarity for slightly differently phrased titles."""
    ta = normalize_job_title(title_a)
    tb = normalize_job_title(title_b)
    if not ta or not tb:
        return 0.0
    if ta == tb:
        return 1.0
    set_a = set(ta.split())
    set_b = set(tb.split())
    jaccard = len(set_a & set_b) / max(1, len(set_a | set_b))
    seq = SequenceMatcher(None, ta, tb).ratio()
    return round((0.5 * jaccard) + (0.5 * seq), 4)


def are_jobs_near_duplicate(job_a: Dict[str, Any], job_b: Dict[str, Any]) -> Tuple[bool, float, str]:
    """
    Evaluates Levels 1, 2, and 3 deduplication between two job dicts.
    Returns (is_duplicate, duplicate_confidence, match_reason).
    """
    url_a = job_a.get("canonical_url") or normalize_url(job_a.get("url", ""))
    url_b = job_b.get("canonical_url") or normalize_url(job_b.get("url", ""))
    if url_a and url_b and url_a == url_b:
        return True, 1.0, "canonical_url"

    fp_a = job_a.get("fingerprint_sha256") or compute_job_fingerprint(
        job_a.get("company", ""), job_a.get("title", ""), job_a.get("location", "")
    )
    fp_b = job_b.get("fingerprint_sha256") or compute_job_fingerprint(
        job_b.get("company", ""), job_b.get("title", ""), job_b.get("location", "")
    )
    if fp_a == fp_b:
        return True, 0.99, "exact_fingerprint"

    comp_a = normalize_company_name(job_a.get("company", ""))
    comp_b = normalize_company_name(job_b.get("company", ""))
    if not comp_a or comp_a != comp_b:
        return False, 0.0, "distinct_company"

    title_sim = compute_title_similarity(job_a.get("title", ""), job_b.get("title", ""))
    desc_sim = compute_description_similarity(job_a.get("description", ""), job_b.get("description", ""))

    if desc_sim >= 0.80:
        return True, round(max(desc_sim, title_sim), 3), "description_similarity"
    if title_sim >= 0.86 and (desc_sim >= 0.45 or not job_a.get("description") or not job_b.get("description")):
        return True, round(title_sim, 3), "title_similarity"

    return False, round(max(title_sim, desc_sim), 3), "distinct_role"


def classify_application_page(url: str, source: str = "") -> Dict[str, Any]:
    """
    Distinguishes between the actual employer's application page (direct career
    site or company ATS board) and an aggregator/job-board listing.
    """
    low_url = (url or "").lower()
    low_src = (source or "").lower()

    for domain in ATS_DIRECT_DOMAINS:
        if domain in low_url:
            return {"is_direct_employer": True, "application_page_type": "ats_direct"}

    for domain in AGGREGATOR_DOMAINS:
        if domain in low_url:
            if "wellfound.com/company/" in low_url:
                return {"is_direct_employer": True, "application_page_type": "employer_direct"}
            return {"is_direct_employer": False, "application_page_type": "aggregator"}

    if "career" in low_src or "official" in low_src or "custom" in low_src:
        return {"is_direct_employer": True, "application_page_type": "employer_direct"}

    if any(tok in low_url for tok in ("/careers", "/jobs", "careers.", "jobs.")):
        return {"is_direct_employer": True, "application_page_type": "employer_direct"}

    return {"is_direct_employer": False, "application_page_type": "aggregator"}


def compute_freshness_fields(
    date_posted_str: Optional[str] = None,
    first_seen_at: Optional[datetime.datetime] = None,
    now: Optional[datetime.datetime] = None,
    ttl_days: int = 14,
) -> Dict[str, Any]:
    """
    Computes lifecycle timestamps, job_status (NEW, ACTIVE, EXPIRED),
    and a 0-100 freshness_score so newly posted roles outrank stale ones.
    """
    now = now or datetime.datetime.now()
    published_at = now
    if date_posted_str:
        try:
            parsed_d = datetime.date.fromisoformat(str(date_posted_str).strip()[:10])
            published_at = datetime.datetime.combine(parsed_d, datetime.time(hour=9, minute=0))
            if published_at > now:
                published_at = now
        except Exception:
            published_at = now

    first_seen = first_seen_at or now
    expires_at = published_at + datetime.timedelta(days=ttl_days)
    age_hours = max(0.0, (now - published_at).total_seconds() / 3600.0)

    if now > expires_at:
        job_status = "EXPIRED"
        freshness_score = 10
    else:
        if (now - first_seen).total_seconds() <= 86400 and age_hours <= 36:
            job_status = "NEW"
        else:
            job_status = "ACTIVE"

        if age_hours <= 2:
            freshness_score = 100
        elif age_hours <= 24:
            freshness_score = 92
        elif age_hours <= 48:
            freshness_score = 82
        elif age_hours <= 168:
            freshness_score = 60
        else:
            freshness_score = 35

    return {
        "published_at": published_at,
        "first_seen_at": first_seen,
        "last_seen_at": now,
        "last_verified_at": now,
        "expires_at": expires_at,
        "job_status": job_status,
        "freshness_score": freshness_score,
    }
