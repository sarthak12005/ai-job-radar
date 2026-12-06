"""
source_intelligence.py
======================
Adaptive crawl scheduler with per-source intervals, content-hash change tracking,
HTTP 429 Retry-After compliance, and failure circuit breakers.
"""

import os
import json
import logging
import datetime
from pathlib import Path
from email.utils import parsedate_to_datetime
from typing import Dict, Any, Optional, List

logger = logging.getLogger("SourceIntelligence")

SOURCE_TIER_DEFAULTS: Dict[str, Dict[str, int]] = {
    "ats_board": {"default_min": 20, "min_min": 15, "max_min": 120},
    "active_career_page": {"default_min": 90, "min_min": 60, "max_min": 360},
    "small_career_page": {"default_min": 360, "min_min": 180, "max_min": 720},
    "search_discovery": {"default_min": 480, "min_min": 360, "max_min": 720},
    "inactive": {"default_min": 1440, "min_min": 720, "max_min": 1440},
}


def parse_retry_after(header_value: Optional[str], now: Optional[datetime.datetime] = None) -> int:
    """
    Parses HTTP Retry-After header (delta-seconds or HTTP-date).
    Returns seconds to wait (minimum 30s, capped at 3600s).
    """
    if not header_value:
        return 120
    raw = str(header_value).strip()
    if raw.isdigit():
        return max(30, min(3600, int(raw)))
    try:
        now = now or datetime.datetime.now(datetime.timezone.utc)
        target = parsedate_to_datetime(raw)
        if target.tzinfo is None:
            target = target.replace(tzinfo=datetime.timezone.utc)
        if now.tzinfo is None:
            now = now.replace(tzinfo=datetime.timezone.utc)
        delta = int((target - now).total_seconds())
        return max(30, min(3600, delta))
    except Exception:
        return 120


class SourceIntelligence:
    """
    Manages adaptive crawl frequencies, priorities, Retry-After cooldowns,
    and circuit breakers per source.
    """

    def __init__(self, db_instance=None, state_file: Optional[Path] = None):
        self.db = db_instance
        self.state_file = state_file or (Path(__file__).resolve().parent / ".source_intelligence.json")
        self._memory_state: Dict[str, Dict[str, Any]] = self._load_local_state()

    def _load_local_state(self) -> Dict[str, Dict[str, Any]]:
        if self.state_file.exists():
            try:
                return json.loads(self.state_file.read_text(encoding="utf-8"))
            except Exception:
                return {}
        return {}

    def _save_local_state(self):
        try:
            self.state_file.write_text(json.dumps(self._memory_state, indent=2, default=str), encoding="utf-8")
        except Exception as e:
            logger.debug(f"Could not persist local source state: {e}")

    def _get_col(self):
        if self.db is not None and getattr(self.db, "db", None) is not None:
            return self.db.db["crawl_sources"]
        return None

    def get_source(self, source_id: str, source_type: str = "search_discovery") -> Dict[str, Any]:
        col = self._get_col()
        if col is not None:
            doc = col.find_one({"source_id": source_id})
            if doc:
                doc.pop("_id", None)
                return doc

        if source_id in self._memory_state:
            return self._memory_state[source_id]

        tier = SOURCE_TIER_DEFAULTS.get(source_type, SOURCE_TIER_DEFAULTS["search_discovery"])
        return {
            "source_id": source_id,
            "source_type": source_type,
            "interval_minutes": tier["default_min"],
            "priority_score": 50,
            "unchanged_streak": 0,
            "consecutive_failures": 0,
            "total_new_jobs": 0,
            "last_content_hash": None,
            "last_crawled_at": None,
            "next_crawl_at": None,
            "paused_until": None,
            "retry_after_until": None,
            "status": "ACTIVE",
        }

    def _save_source(self, record: Dict[str, Any]):
        source_id = record["source_id"]
        self._memory_state[source_id] = record
        col = self._get_col()
        if col is not None:
            try:
                col.update_one({"source_id": source_id}, {"$set": record}, upsert=True)
            except Exception as e:
                logger.debug(f"Mongo save source error: {e}")
        self._save_local_state()

    def should_crawl(self, source_id: str, source_type: str = "search_discovery", force: bool = False) -> bool:
        """
        Determines whether a source is due to be crawled right now.
        Respects HTTP 429 Retry-After and failure circuit breakers even when force=False.
        """
        rec = self.get_source(source_id, source_type)
        now = datetime.datetime.now()

        for gate_key in ("retry_after_until", "paused_until"):
            gate_val = rec.get(gate_key)
            if gate_val:
                gate_dt = gate_val if isinstance(gate_val, datetime.datetime) else datetime.datetime.fromisoformat(str(gate_val))
                if now < gate_dt:
                    logger.info(f"[SourceIntelligence] Skipping '{source_id}' ({gate_key} active until {gate_dt.strftime('%H:%M:%S')}).")
                    return False

        if force:
            return True

        next_at = rec.get("next_crawl_at")
        if not next_at:
            return True
        next_dt = next_at if isinstance(next_at, datetime.datetime) else datetime.datetime.fromisoformat(str(next_at))
        return now >= next_dt

    def record_result(
        self,
        source_id: str,
        source_type: str = "search_discovery",
        content_hash: Optional[str] = None,
        new_jobs_count: int = 0,
        status_code: int = 200,
        retry_after_header: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Updates interval, priority, Retry-After, or circuit-breaker state after a crawl attempt."""
        now = datetime.datetime.now()
        rec = self.get_source(source_id, source_type)
        tier = SOURCE_TIER_DEFAULTS.get(source_type, SOURCE_TIER_DEFAULTS["search_discovery"])

        rec["source_type"] = source_type
        rec["last_crawled_at"] = now.isoformat()

        # Case 1: HTTP 429 Rate Limit -> obey Retry-After strictly
        if status_code == 429:
            wait_sec = parse_retry_after(retry_after_header, now)
            retry_dt = now + datetime.timedelta(seconds=wait_sec)
            rec["retry_after_until"] = retry_dt.isoformat()
            rec["consecutive_failures"] = rec.get("consecutive_failures", 0) + 1
            rec["priority_score"] = max(10, rec.get("priority_score", 50) - 10)
            rec["status"] = "RATE_LIMITED"
            rec["next_crawl_at"] = retry_dt.isoformat()
            self._save_source(rec)
            logger.warning(f"[SourceIntelligence] '{source_id}' returned 429; respecting Retry-After ({wait_sec}s).")
            return rec

        # Case 2: HTTP / Network failure -> increment failure streak, trip circuit breaker at 3+
        if status_code >= 400 or status_code == 0:
            failures = rec.get("consecutive_failures", 0) + 1
            rec["consecutive_failures"] = failures
            rec["priority_score"] = max(5, rec.get("priority_score", 50) - 12)
            if failures >= 3:
                pause_hours = min(24, 2 ** (failures - 2))
                paused_until = now + datetime.timedelta(hours=pause_hours)
                rec["paused_until"] = paused_until.isoformat()
                rec["status"] = "PAUSED"
                rec["next_crawl_at"] = paused_until.isoformat()
                logger.warning(f"[SourceIntelligence] Circuit breaker tripped for '{source_id}' ({failures} failures). Paused {pause_hours}h.")
            else:
                rec["status"] = "DEGRADED"
                rec["next_crawl_at"] = (now + datetime.timedelta(minutes=tier["default_min"])).isoformat()
            self._save_source(rec)
            return rec

        # Case 3: Success
        rec["consecutive_failures"] = 0
        rec["paused_until"] = None
        rec["retry_after_until"] = None

        prev_hash = rec.get("last_content_hash")
        is_unchanged = bool(content_hash and prev_hash and content_hash == prev_hash and new_jobs_count == 0)

        if new_jobs_count > 0:
            # Regularly publishing / started publishing new jobs -> increase priority & shorten interval
            rec["unchanged_streak"] = 0
            rec["total_new_jobs"] = rec.get("total_new_jobs", 0) + new_jobs_count
            rec["priority_score"] = min(100, rec.get("priority_score", 50) + min(15, 3 * new_jobs_count))
            current_interval = rec.get("interval_minutes", tier["default_min"])
            rec["interval_minutes"] = max(tier["min_min"], int(current_interval * 0.75))
            rec["status"] = "ACTIVE"
        elif is_unchanged:
            # Repeated unchanged content -> reduce frequency
            streak = rec.get("unchanged_streak", 0) + 1
            rec["unchanged_streak"] = streak
            rec["priority_score"] = max(15, rec.get("priority_score", 50) - 5)
            current_interval = rec.get("interval_minutes", tier["default_min"])
            next_interval = min(tier["max_min"], int(current_interval * 1.5))
            if streak >= 5:
                next_interval = SOURCE_TIER_DEFAULTS["inactive"]["default_min"]
                rec["status"] = "INACTIVE"
            else:
                rec["status"] = "ACTIVE"
            rec["interval_minutes"] = next_interval
        else:
            rec["unchanged_streak"] = 0
            rec["interval_minutes"] = tier["default_min"]
            rec["status"] = "ACTIVE"

        if content_hash:
            rec["last_content_hash"] = content_hash
        rec["next_crawl_at"] = (now + datetime.timedelta(minutes=rec["interval_minutes"])).isoformat()
        self._save_source(rec)
        return rec

    def get_all_sources(self) -> List[Dict[str, Any]]:
        col = self._get_col()
        if col is not None:
            docs = list(col.find({}, {"_id": 0}).sort("priority_score", -1))
            if docs:
                return docs
        return sorted(self._memory_state.values(), key=lambda x: x.get("priority_score", 0), reverse=True)
