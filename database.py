import os
import re
import datetime
import logging
from typing import List, Dict, Any, Optional
from bson import ObjectId
import pymongo
from pymongo import MongoClient, UpdateOne

import config
from logger_config import get_logger
from dedup_engine import (
    normalize_url,
    normalize_company_name,
    compute_job_fingerprint,
    are_jobs_near_duplicate,
    classify_application_page,
    compute_freshness_fields,
)

logger = get_logger("Database")

class Database:
    def __init__(self, uri: str = None, db_name: str = "job_crawler_db"):
        self.uri = uri or os.getenv("MONGODB_URI", "mongodb://127.0.0.1:27017")
        self.db_name = db_name or os.getenv("MONGODB_DB_NAME", "job_crawler_db")
        self.client = None
        self.db = None
        self.jobs_col = None
        self.runs_col = None
        self.outreach_col = None
        self.telegram_col = None
        self.connect()

    def connect(self):
        try:
            self.client = MongoClient(self.uri, serverSelectionTimeoutMS=3000)
            self.db = self.client[self.db_name]
            self.jobs_col = self.db["jobs"]
            self.runs_col = self.db["crawler_runs"]
            self.outreach_col = self.db["outreach_logs"]
            self.telegram_col = self.db["telegram_messages"]
            
            # Create indexes
            self.jobs_col.create_index([("url", pymongo.ASCENDING)], unique=True)
            self.jobs_col.create_index([("canonical_url", pymongo.ASCENDING)])
            self.jobs_col.create_index([("fingerprint_sha256", pymongo.ASCENDING)])
            self.jobs_col.create_index([("normalized_company", pymongo.ASCENDING)])
            self.jobs_col.create_index([("job_status", pymongo.ASCENDING)])
            self.jobs_col.create_index([("ranking_score", pymongo.DESCENDING)])
            self.jobs_col.create_index([("match_score", pymongo.DESCENDING)])
            self.jobs_col.create_index([("country", pymongo.ASCENDING)])
            self.jobs_col.create_index([("company", pymongo.ASCENDING)])
            self.jobs_col.create_index([("status", pymongo.ASCENDING)])
            self.jobs_col.create_index([("created_at", pymongo.DESCENDING)])
            self.jobs_col.create_index([("crawled_date", pymongo.DESCENDING)])
            self.jobs_col.create_index([("last_scraped_at", pymongo.DESCENDING)])
            self.jobs_col.create_index([("expires_at", pymongo.ASCENDING)])
            self.telegram_col.create_index([("deleted", pymongo.ASCENDING), ("delete_at", pymongo.ASCENDING)])
            logger.info(f"Connected to MongoDB database '{self.db_name}' successfully.")
            self._backfill_countries()
            self._backfill_crawled_dates()
        except Exception as e:
            logger.error(f"Failed to connect to MongoDB: {e}")

    def _backfill_countries(self):
        """Backfills country field for any documents missing normalized country categorization."""
        try:
            if self.jobs_col is None:
                return
            missing = list(self.jobs_col.find({"country": {"$exists": False}}, {"_id": 1, "location": 1}))
            if missing:
                updates = []
                for doc in missing:
                    c = config.detect_country(doc.get("location", ""))
                    updates.append(UpdateOne({"_id": doc["_id"]}, {"$set": {"country": c}}))
                if updates:
                    self.jobs_col.bulk_write(updates, ordered=False)
                    logger.info(f"Backfilled country field for {len(updates)} existing jobs.")
            
            # Backfill default LinkedIn search metadata for existing documents
            self._backfill_linkedin_metadata()
        except Exception as e:
            logger.debug(f"Country backfill note: {e}")

    def _backfill_linkedin_metadata(self):
        """Ensures all existing jobs have valid LinkedIn search URLs and connection templates."""
        try:
            if self.jobs_col is None:
                return
            missing = list(self.jobs_col.find(
                {"$or": [{"linkedin_search_url": {"$exists": False}}, {"linkedin_search_url": ""}]},
                {"_id": 1, "company": 1, "title": 1}
            ))
            if missing:
                updates = []
                for doc in missing:
                    comp = doc.get("company", "Tech Company").strip()
                    title = doc.get("title", "Backend Developer").strip()
                    search_url = f"https://www.linkedin.com/search/results/people/?keywords={comp.replace(' ', '+')}+technical+recruiter"
                    note = (
                        f"Hi there, saw the {title} opening at {comp}. "
                        f"With 1.8+ yrs building high-scale NestJS/Node.js/PostgreSQL APIs (300K+ users at PRYM), "
                        f"I'd love to connect and share how my backend background fits your team's goals!"
                    )[:298]
                    contacts = [{
                        "name": f"{comp} Recruiting Team",
                        "role": "Technical Recruiting & Talent Acquisition",
                        "url": search_url
                    }]
                    updates.append(UpdateOne(
                        {"_id": doc["_id"]},
                        {"$set": {
                            "linkedin_search_url": search_url,
                            "linkedin_connection_note": note,
                            "linkedin_contacts": contacts
                        }}
                    ))
                if updates:
                    self.jobs_col.bulk_write(updates, ordered=False)
                    logger.info(f"Backfilled LinkedIn search and contact metadata for {len(updates)} existing jobs.")
        except Exception as e:
            logger.debug(f"LinkedIn metadata backfill note: {e}")

    def _backfill_crawled_dates(self):
        """Backfills normalized YYYY-MM-DD crawled_date for existing documents missing it."""
        try:
            if self.jobs_col is None:
                return
            missing = list(
                self.jobs_col.find(
                    {"$or": [{"crawled_date": {"$exists": False}}, {"crawled_date": ""}]},
                    {"_id": 1, "last_scraped_at": 1, "created_at": 1, "date_posted": 1}
                )
            )
            if not missing:
                return
            updates = []
            today_str = datetime.date.today().isoformat()
            for doc in missing:
                dt = doc.get("last_scraped_at") or doc.get("created_at")
                if isinstance(dt, datetime.datetime):
                    c_date = dt.date().isoformat()
                elif isinstance(dt, str) and len(dt) >= 10:
                    c_date = dt[:10]
                else:
                    c_date = today_str
                updates.append(UpdateOne({"_id": doc["_id"]}, {"$set": {"crawled_date": c_date}}))
            if updates:
                self.jobs_col.bulk_write(updates, ordered=False)
                logger.info(f"Backfilled crawled_date for {len(updates)} existing jobs.")
        except Exception as e:
            logger.debug(f"Crawled date backfill note: {e}")

    @staticmethod
    def _format_crawled_tag(crawled_date_str: str) -> str:
        if not crawled_date_str:
            return "Crawled Recently"
        today = datetime.date.today()
        yesterday = today - datetime.timedelta(days=1)
        if crawled_date_str == today.isoformat():
            return "Crawled Today"
        if crawled_date_str == yesterday.isoformat():
            return "Crawled Yesterday"
        try:
            parsed = datetime.date.fromisoformat(crawled_date_str[:10])
            return f"Crawled {parsed.strftime('%b %d')}"
        except ValueError:
            return f"Crawled {crawled_date_str}"

    @classmethod
    def _serialize_job_doc(cls, doc: Dict[str, Any]) -> Dict[str, Any]:
        doc["_id"] = str(doc["_id"])
        for dt_field in ("created_at", "last_scraped_at", "applied_at", "contacted_at"):
            if isinstance(doc.get(dt_field), datetime.datetime):
                doc[dt_field] = doc[dt_field].isoformat()

        crawled_date = doc.get("crawled_date")
        if not crawled_date:
            raw_ts = doc.get("last_scraped_at") or doc.get("created_at") or ""
            crawled_date = raw_ts[:10] if isinstance(raw_ts, str) and len(raw_ts) >= 10 else ""
        doc["crawled_date"] = crawled_date
        doc["crawled_tag"] = cls._format_crawled_tag(crawled_date)
        return doc

    @staticmethod
    def _append_and_clause(query: Dict[str, Any], clause: Dict[str, Any]) -> None:
        if "$and" in query:
            query["$and"].append(clause)
        elif "$or" in query:
            existing_or = query.pop("$or")
            query["$and"] = [{"$or": existing_or}, clause]
        else:
            query["$and"] = [clause]

    @staticmethod
    def _build_crawl_date_clause(crawl_date: str) -> Optional[Dict[str, Any]]:
        val = (crawl_date or "").strip().lower()
        if not val or val in ("all", "any"):
            return None

        today = datetime.date.today()
        if val == "today":
            target_date = today
        elif val == "yesterday":
            target_date = today - datetime.timedelta(days=1)
        elif val in ("last_7_days", "7d", "week"):
            start_date = today - datetime.timedelta(days=6)
            start_dt = datetime.datetime.combine(start_date, datetime.time.min)
            return {
                "$or": [
                    {"crawled_date": {"$gte": start_date.isoformat()}},
                    {"last_scraped_at": {"$gte": start_dt}},
                ]
            }
        else:
            try:
                target_date = datetime.date.fromisoformat(val[:10])
            except ValueError:
                return None

        start_dt = datetime.datetime.combine(target_date, datetime.time.min)
        end_dt = start_dt + datetime.timedelta(days=1)
        return {
            "$or": [
                {"crawled_date": target_date.isoformat()},
                {"last_scraped_at": {"$gte": start_dt, "$lt": end_dt}},
            ]
        }

    def is_connected(self) -> bool:
        if not self.client:
            return False
        try:
            self.client.admin.command("ping")
            return True
        except:
            return False

    def clear_all_data(self) -> Dict[str, int]:
        """Clears all jobs, runs, and outreach logs from the database."""
        deleted = {"jobs": 0, "runs": 0, "outreach": 0}
        if self.jobs_col is not None:
            deleted["jobs"] = self.jobs_col.delete_many({}).deleted_count
        if self.runs_col is not None:
            deleted["runs"] = self.runs_col.delete_many({}).deleted_count
        if self.outreach_col is not None:
            deleted["outreach"] = self.outreach_col.delete_many({}).deleted_count
            logger.info(f"Database reset: cleared {deleted['jobs']} jobs, {deleted['runs']} runs, {deleted['outreach']} outreach logs.")
        return deleted

    def purge_junk_jobs(self) -> int:
        """Removes legacy non-job URLs (YouTube, tutorials) and aggregator category listing pages from MongoDB."""
        if self.jobs_col is None:
            return 0
        junk_regex = re.compile(
            r"(youtube\.com|youtu\.be|reddit\.com|quora\.com|medium\.com|dev\.to|github\.com|udemy\.com|"
            r"naukri\.com|indeed\.com|simplyhired\.|glassdoor\.|ambitionbox\.|"
            r"jobleads\.|weekday\.works|myinternships\.|techreferrals\.|startup\.jobs|hiredoor\.|javabykiran\.|"
            r"cutshort\.io/jobs/|wellfound\.com/role/|instahyre\.com/[^/]*-jobs|devsunite\.|iitjobs\.)",
            re.IGNORECASE
        )
        title_junk_regex = re.compile(
            r"(\b\d+\s*\+\s*.*jobs\b|jobs in pune|jobs in india|job vacancies|apply to \d+|better-auth with)",
            re.IGNORECASE
        )
        res = self.jobs_col.delete_many({
            "$or": [
                {"url": {"$regex": junk_regex}},
                {"title": {"$regex": title_junk_regex}}
            ]
        })
        logger.info(f"Purged {res.deleted_count} unverified/aggregator/noise entries from MongoDB.")
        return res.deleted_count

    def upsert_jobs(self, jobs: List[Dict[str, Any]]) -> Dict[str, int]:
        """
        Upserts jobs into MongoDB with 3-level deduplication:
        1. Canonical URL match
        2. Exact SHA-256 fingerprint (normalized company + title + location)
        3. Description/Title similarity within the same normalized company
        Preserves user-updated fields (status, notes), first_seen_at, and discovered_first_by.
        """
        if self.jobs_col is None:
            return {"inserted": 0, "updated": 0, "deduped": 0}

        now = datetime.datetime.now()
        crawled_date_str = now.date().isoformat()
        inserted_count = 0
        updated_count = 0
        deduped_count = 0

        for job in jobs:
            url = (job.get("url") or "").strip()
            if not url:
                continue

            canonical_url = job.get("canonical_url") or normalize_url(url)
            title_val = job.get("title", "")
            company_val = job.get("company", "")
            loc_val = job.get("location", "Remote")
            norm_company = normalize_company_name(company_val)
            fingerprint = job.get("fingerprint_sha256") or compute_job_fingerprint(company_val, title_val, loc_val)
            country_val = job.get("country") or config.detect_country(loc_val)
            state_val = job.get("state", "")
            source_name = job.get("source", "Web")

            page_cls = classify_application_page(url, source_name)
            freshness = compute_freshness_fields(
                date_posted_str=job.get("date_posted"),
                first_seen_at=now,
                now=now,
            )
            match_score = int(job.get("match_score", 0))
            ranking_score = round(
                (match_score * 0.72)
                + (freshness["freshness_score"] * 0.23)
                + (5.0 if page_cls["is_direct_employer"] else 0.0),
                2,
            )

            # 3-level lookup in MongoDB
            existing = self.jobs_col.find_one({
                "$or": [
                    {"url": url},
                    {"canonical_url": canonical_url},
                    {"fingerprint_sha256": fingerprint},
                ]
            })
            dup_confidence = float(job.get("duplicate_confidence", 1.0))

            if existing is None and norm_company:
                candidates = list(
                    self.jobs_col.find(
                        {"normalized_company": norm_company},
                        {"_id": 1, "url": 1, "canonical_url": 1, "fingerprint_sha256": 1,
                         "company": 1, "title": 1, "location": 1, "description": 1,
                         "source_urls": 1, "first_seen_at": 1, "discovered_first_by": 1,
                         "is_direct_employer": 1, "primary_job_id": 1}
                    ).limit(25)
                )
                for cand in candidates:
                    is_dup, conf, _ = are_jobs_near_duplicate(job, cand)
                    if is_dup:
                        existing = cand
                        dup_confidence = max(dup_confidence, conf)
                        break

            incoming_sources = job.get("source_urls") or [
                {"url": url, "source": source_name, "discovered_at": now.isoformat()}
            ]

            if existing is not None:
                existing_sources = existing.get("source_urls") or []
                seen_src_urls = {normalize_url(s.get("url", "")) for s in existing_sources if isinstance(s, dict)}
                merged_sources = list(existing_sources)
                for s in incoming_sources:
                    s_norm = normalize_url(s.get("url", ""))
                    if s_norm and s_norm not in seen_src_urls:
                        seen_src_urls.add(s_norm)
                        merged_sources.append(s)

                first_seen = existing.get("first_seen_at") or existing.get("created_at") or now
                freshness = compute_freshness_fields(
                    date_posted_str=job.get("date_posted"),
                    first_seen_at=first_seen,
                    now=now,
                )
                primary_id = existing.get("primary_job_id") or str(existing["_id"])

                update_fields = {
                    "canonical_url": existing.get("canonical_url") or canonical_url,
                    "fingerprint_sha256": existing.get("fingerprint_sha256") or fingerprint,
                    "normalized_company": norm_company,
                    "primary_job_id": primary_id,
                    "source_urls": merged_sources,
                    "duplicate_confidence": dup_confidence,
                    "last_seen_at": now,
                    "last_verified_at": freshness["last_verified_at"],
                    "expires_at": freshness["expires_at"],
                    "job_status": freshness["job_status"],
                    "freshness_score": freshness["freshness_score"],
                    "ranking_score": ranking_score,
                    "match_score": match_score,
                    "match_summary": job.get("match_summary", ""),
                    "matched_skills": job.get("matched_skills", []),
                    "crawled_date": crawled_date_str,
                    "last_scraped_at": now,
                }
                # Prefer direct employer URL if the existing one was an aggregator
                if page_cls["is_direct_employer"] and not existing.get("is_direct_employer", False):
                    update_fields["url"] = url
                    update_fields["canonical_url"] = canonical_url
                    update_fields["is_direct_employer"] = True
                    update_fields["application_page_type"] = page_cls["application_page_type"]

                self.jobs_col.update_one({"_id": existing["_id"]}, {"$set": update_fields})
                updated_count += 1
                if existing.get("url") != url:
                    deduped_count += 1
            else:
                doc = {
                    "url": url,
                    "canonical_url": canonical_url,
                    "fingerprint_sha256": fingerprint,
                    "normalized_company": norm_company,
                    "title": title_val,
                    "company": company_val,
                    "location": loc_val,
                    "country": country_val,
                    "state": state_val,
                    "match_score": match_score,
                    "freshness_score": freshness["freshness_score"],
                    "ranking_score": ranking_score,
                    "match_summary": job.get("match_summary", ""),
                    "matched_skills": job.get("matched_skills", []),
                    "contact_email": job.get("contact_email", "careers@company.com"),
                    "contact_type": job.get("contact_type", "Careers Desk"),
                    "cold_outreach_subject": job.get("cold_outreach_subject", ""),
                    "cold_outreach_body": job.get("cold_outreach_body", ""),
                    "source": source_name,
                    "discovered_first_by": source_name,
                    "source_urls": incoming_sources,
                    "duplicate_confidence": dup_confidence,
                    "is_direct_employer": page_cls["is_direct_employer"],
                    "application_page_type": page_cls["application_page_type"],
                    "date_posted": job.get("date_posted", datetime.date.today().isoformat()),
                    "published_at": freshness["published_at"],
                    "first_seen_at": freshness["first_seen_at"],
                    "last_seen_at": freshness["last_seen_at"],
                    "last_verified_at": freshness["last_verified_at"],
                    "expires_at": freshness["expires_at"],
                    "job_status": freshness["job_status"],
                    "description": job.get("description", "")[:getattr(config, "MAX_JD_CHAR_LIMIT", 5000)],
                    "is_verified": bool(job.get("is_verified", True)),
                    "verification_tier": job.get("verification_tier", "Verified Source"),
                    "verification_badge": job.get("verification_badge", "Verified Single Role"),
                    "linkedin_contacts": job.get("linkedin_contacts", []),
                    "linkedin_search_url": job.get("linkedin_search_url", ""),
                    "linkedin_connection_note": job.get("linkedin_connection_note", ""),
                    "crawled_date": crawled_date_str,
                    "last_scraped_at": now,
                    "created_at": now,
                    "first_crawled_date": crawled_date_str,
                    "status": "new",
                    "notes": "",
                    "applied_at": None,
                    "contacted_at": None,
                }
                res = self.jobs_col.insert_one(doc)
                self.jobs_col.update_one(
                    {"_id": res.inserted_id},
                    {"$set": {"primary_job_id": str(res.inserted_id)}}
                )
                inserted_count += 1

        logger.info(
            f"MongoDB Upsert: {inserted_count} new jobs inserted, {updated_count} updated "
            f"({deduped_count} cross-platform duplicates merged)."
        )
        return {
            "inserted": inserted_count,
            "updated": updated_count,
            "deduped": deduped_count,
            "total_processed": len(jobs),
        }

    def get_jobs(
        self,
        search: Optional[str] = None,
        status: Optional[str] = None,
        country: Optional[str] = None,
        state: Optional[str] = None,
        crawl_date: Optional[str] = None,
        min_score: int = 0,
        sort_by: str = "match_score",
        sort_order: int = -1,
        limit: int = 10,
        skip: int = 0
    ) -> Dict[str, Any]:
        """Fetches jobs with flexible search, location/date filtering, and structured pagination."""
        if self.jobs_col is None:
            return {
                "jobs": [],
                "total": 0,
                "returned": 0,
                "page": 1,
                "limit": limit,
                "total_pages": 1,
                "has_next": False,
                "has_prev": False
            }

        query: Dict[str, Any] = {}

        if min_score > 0:
            query["match_score"] = {"$gte": min_score}

        if status and status.lower() != "all":
            query["status"] = status.lower()

        # Crawl Date Filter (today, yesterday, last_7_days, or YYYY-MM-DD)
        if crawl_date:
            date_clause = self._build_crawl_date_clause(crawl_date)
            if date_clause:
                self._append_and_clause(query, date_clause)

        # Country Filter
        if country and country.lower() not in ["all", "any", "all countries", ""]:
            c_norm = country.strip()
            if c_norm.lower() == "india":
                self._append_and_clause(query, {"$or": [
                    {"country": "India"},
                    {"location": {"$regex": r"india|pune|bangalore|bengaluru|mumbai|hyderabad|noida|gurgaon|gurugram|delhi|chennai", "$options": "i"}}
                ]})
            elif c_norm.lower() in ["united states", "us", "usa"]:
                self._append_and_clause(query, {"$or": [
                    {"country": "United States"},
                    {"location": {"$regex": r"united states|usa|\bus\b|san francisco|chicago|seattle|austin|new york|toronto|canada", "$options": "i"}}
                ]})
            elif c_norm.lower() in ["europe", "eu", "uk"]:
                self._append_and_clause(query, {"$or": [
                    {"country": "Europe"},
                    {"location": {"$regex": r"europe|uk|united kingdom|london|berlin|germany|spain|poland|amsterdam", "$options": "i"}}
                ]})
            elif c_norm.lower() in ["remote", "worldwide"]:
                self._append_and_clause(query, {"$or": [
                    {"country": "Remote"},
                    {"location": {"$regex": r"worldwide|anywhere|global|\bremote\b", "$options": "i"}}
                ]})
            else:
                query["country"] = c_norm

        # State / Tech Hub Filter
        if state and state.lower() not in ["all", "all india", "all us", "all europe", "any location", "any remote", ""]:
            clean_state = state.split("(")[0].strip()
            clean_state = clean_state.replace("Remote", "").strip()
            if not clean_state and "remote" in state.lower():
                clean_state = "remote"
            
            if clean_state:
                if clean_state.lower() == "pune":
                    state_pattern = {"$regex": r"pune|maharashtra|hinjewadi|baner|magarpatta|kharadi|remote", "$options": "i"}
                else:
                    state_pattern = {"$regex": clean_state, "$options": "i"}
                self._append_and_clause(query, {"$or": [{"location": state_pattern}, {"state": state_pattern}]})

        if search and search.strip():
            # SEC-04 Fix: escape regex metacharacters and bound length to prevent ReDoS
            s = re.escape(search.strip()[:100])
            regex = {"$regex": s, "$options": "i"}
            search_clause = {"$or": [
                {"title": regex},
                {"company": regex},
                {"location": regex},
                {"matched_skills": regex},
                {"match_summary": regex}
            ]}
            self._append_and_clause(query, search_clause)

        # Exclude EXPIRED/CLOSED lifecycle jobs from active feed by default
        self._append_and_clause(query, {"job_status": {"$nin": ["EXPIRED", "CLOSED"]}})

        # Sorting: match_score uses freshness-calibrated ranking_score when available
        if sort_by == "match_score":
            sort_spec = [("ranking_score", sort_order), ("match_score", sort_order), ("last_scraped_at", -1)]
        elif sort_by == "date":
            sort_spec = [("last_scraped_at", sort_order)]
        else:
            sort_spec = [("company", sort_order)]

        total_count = self.jobs_col.count_documents(query)
        cursor = self.jobs_col.find(query).sort(sort_spec).skip(skip).limit(limit)

        jobs = [self._serialize_job_doc(doc) for doc in cursor]

        safe_limit = max(1, limit)
        total_pages = max(1, (total_count + safe_limit - 1) // safe_limit)
        page = (skip // safe_limit) + 1
        has_next = page < total_pages
        has_prev = page > 1

        return {
            "jobs": jobs,
            "total": total_count,
            "returned": len(jobs),
            "page": page,
            "limit": safe_limit,
            "total_pages": total_pages,
            "has_next": has_next,
            "has_prev": has_prev
        }

    def get_job_by_id(self, job_id: str) -> Optional[Dict[str, Any]]:
        if self.jobs_col is None:
            return None
        try:
            doc = self.jobs_col.find_one({"_id": ObjectId(job_id)})
            if doc:
                return self._serialize_job_doc(doc)
            return None
        except Exception:
            return None

    def update_job_status(self, job_id: str, status: str, notes: Optional[str] = None) -> bool:
        if self.jobs_col is None:
            return False
        try:
            update_data = {"status": status.lower()}
            if notes is not None:
                update_data["notes"] = notes

            now = datetime.datetime.now()
            if status.lower() == "applied":
                update_data["applied_at"] = now
            elif status.lower() == "contacted":
                update_data["contacted_at"] = now

            res = self.jobs_col.update_one({"_id": ObjectId(job_id)}, {"$set": update_data})
            return res.modified_count > 0 or res.matched_count > 0
        except Exception as e:
            logger.error(f"Failed to update job status: {e}")
            return False

    def update_job_linkedin_contacts(self, job_id: str, contacts: list, search_url: str = "", note: str = "") -> bool:
        if self.jobs_col is None:
            return False
        try:
            update_data = {
                "linkedin_contacts": contacts,
                "linkedin_search_url": search_url,
                "linkedin_connection_note": note
            }
            res = self.jobs_col.update_one({"_id": ObjectId(job_id)}, {"$set": update_data})
            return res.modified_count > 0 or res.matched_count > 0
        except Exception as e:
            logger.error(f"Failed to update LinkedIn contacts for {job_id}: {e}")
            return False

    def log_crawler_run(self, run_data: Dict[str, Any]):
        if self.runs_col is None:
            return
        try:
            doc = run_data.copy()
            doc["timestamp"] = datetime.datetime.now()
            self.runs_col.insert_one(doc)
        except Exception as e:
            logger.error(f"Failed to log crawler run: {e}")

    def log_outreach(self, outreach_data: Dict[str, Any]):
        if self.outreach_col is None:
            return
        try:
            doc = outreach_data.copy()
            doc["sent_at"] = datetime.datetime.now()
            self.outreach_col.insert_one(doc)
        except Exception as e:
            logger.error(f"Failed to log outreach: {e}")

    def get_stats(self) -> Dict[str, Any]:
        if self.jobs_col is None:
            return {}
        try:
            total_jobs = self.jobs_col.count_documents({})
            high_matches = self.jobs_col.count_documents({"match_score": {"$gte": 70}})
            new_jobs = self.jobs_col.count_documents({"status": "new"})
            applied_jobs = self.jobs_col.count_documents({"status": "applied"})
            contacted_jobs = self.jobs_col.count_documents({"status": "contacted"})
            interviewing_jobs = self.jobs_col.count_documents({"status": "interviewing"})
            saved_jobs = self.jobs_col.count_documents({"status": "saved"})
            not_applied_jobs = self.jobs_col.count_documents({"status": "not_applied"})
            flagged_jobs = self.jobs_col.count_documents({"status": "fake_or_not_found"})
            today_clause = self._build_crawl_date_clause("today") or {}
            yesterday_clause = self._build_crawl_date_clause("yesterday") or {}
            today_jobs = self.jobs_col.count_documents(today_clause)
            yesterday_jobs = self.jobs_col.count_documents(yesterday_clause)

            # Get distinct companies
            companies_count = len(self.jobs_col.distinct("company"))

            return {
                "total_jobs": total_jobs,
                "high_matches": high_matches,
                "new_jobs": new_jobs,
                "applied_jobs": applied_jobs,
                "contacted_jobs": contacted_jobs,
                "interviewing_jobs": interviewing_jobs,
                "saved_jobs": saved_jobs,
                "not_applied_jobs": not_applied_jobs,
                "flagged_jobs": flagged_jobs,
                "today_jobs": today_jobs,
                "yesterday_jobs": yesterday_jobs,
                "distinct_companies": companies_count
            }
        except Exception as e:
            logger.error(f"Failed to compute stats: {e}")
            return {}

    def get_jobs_to_verify(self, limit: int = 25) -> List[Dict[str, Any]]:
        """Returns active jobs whose application URLs have not been verified recently."""
        if self.jobs_col is None:
            return []
        cutoff = datetime.datetime.now() - datetime.timedelta(hours=12)
        cursor = self.jobs_col.find({
            "job_status": {"$nin": ["EXPIRED", "CLOSED"]},
            "$or": [
                {"last_verified_at": {"$exists": False}},
                {"last_verified_at": {"$lt": cutoff}},
            ],
        }).sort("last_verified_at", 1).limit(limit)
        return [self._serialize_job_doc(doc) for doc in cursor]

    def update_job_lifecycle(self, job_id: str, job_status: str, last_verified_at: Optional[datetime.datetime] = None) -> bool:
        if self.jobs_col is None:
            return False
        try:
            now = last_verified_at or datetime.datetime.now()
            res = self.jobs_col.update_one(
                {"_id": ObjectId(job_id)},
                {"$set": {"job_status": job_status, "last_verified_at": now}}
            )
            return res.modified_count > 0 or res.matched_count > 0
        except Exception:
            return False

    def get_discovery_analytics(self) -> Dict[str, Any]:
        """Returns which platforms discover jobs first and duplicate merge counts."""
        if self.jobs_col is None:
            return {"platforms": [], "multi_source_jobs": 0}
        try:
            pipeline = [
                {"$group": {"_id": {"$ifNull": ["$discovered_first_by", "$source"]}, "count": {"$sum": 1}}},
                {"$sort": {"count": -1}},
            ]
            platforms = [
                {"platform": doc["_id"] or "Unknown", "first_discovered_count": doc["count"]}
                for doc in self.jobs_col.aggregate(pipeline)
            ]
            multi_source = self.jobs_col.count_documents({"source_urls.1": {"$exists": True}})
            return {"platforms": platforms, "multi_source_jobs": multi_source}
        except Exception as e:
            logger.error(f"Discovery analytics error: {e}")
            return {"platforms": [], "multi_source_jobs": 0}

    def save_telegram_message(self, chat_id: str, message_id: int, ttl_hours: int = 24, job_id: Optional[str] = None) -> None:
        if self.telegram_col is None:
            return
        try:
            now = datetime.datetime.now()
            self.telegram_col.insert_one({
                "chat_id": str(chat_id),
                "message_id": int(message_id),
                "job_id": job_id,
                "sent_at": now,
                "delete_at": now + datetime.timedelta(hours=ttl_hours),
                "deleted": False,
            })
        except Exception as e:
            logger.debug(f"Failed to save Telegram message TTL record: {e}")

    def get_expired_telegram_messages(self, now: Optional[datetime.datetime] = None) -> List[Dict[str, Any]]:
        if self.telegram_col is None:
            return []
        try:
            now = now or datetime.datetime.now()
            docs = list(self.telegram_col.find({"deleted": False, "delete_at": {"$lte": now}}).limit(100))
            for d in docs:
                d["_id"] = str(d["_id"])
            return docs
        except Exception:
            return []

    def mark_telegram_message_deleted(self, chat_id: str, message_id: int) -> None:
        if self.telegram_col is None:
            return
        try:
            self.telegram_col.update_one(
                {"chat_id": str(chat_id), "message_id": int(message_id)},
                {"$set": {"deleted": True, "deleted_at": datetime.datetime.now()}}
            )
        except Exception:
            pass

# Global singleton
db_instance = Database()
