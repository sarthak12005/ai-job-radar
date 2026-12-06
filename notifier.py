"""
notifier.py
===========
Real-time push alert notification engine for AI Job Radar.
Supports Telegram Bot alerts when prime job opportunities (match score >= 75%)
are discovered during automated morning crawls.
"""

import os
import json
import logging
import datetime
import requests
from pathlib import Path
from typing import Dict, Any, List, Optional
import config
from database import db_instance

logger = logging.getLogger("Notifier")
TTL_FALLBACK_FILE = Path(__file__).resolve().parent / ".telegram_ttl.json"


class Notifier:
    def __init__(self):
        self.bot_token = getattr(config, "TELEGRAM_BOT_TOKEN", "") or os.getenv("TELEGRAM_BOT_TOKEN", "")
        self.chat_id = getattr(config, "TELEGRAM_CHAT_ID", "") or os.getenv("TELEGRAM_CHAT_ID", "")

    def is_configured(self) -> bool:
        return bool(self.bot_token and self.chat_id)

    @property
    def telegram_enabled(self) -> bool:
        return self.is_configured()

    def send_high_match_alert(self, job: Dict[str, Any]) -> bool:
        """
        Sends an instant mobile notification via Telegram when a high-match job is found.
        """
        if not self.is_configured():
            logger.debug("Telegram alerts not configured (TELEGRAM_BOT_TOKEN / TELEGRAM_CHAT_ID missing).")
            return False

        score = job.get("match_score", 0)
        title = job.get("title", "Software Engineer")
        company = job.get("company", "Company")
        location = job.get("location", "Remote")
        url = job.get("url", "#")
        skills = ", ".join(job.get("matched_skills", [])[:4])

        message = (
            f"🎯 *New Prime Job Match ({score}%) Found!*\n\n"
            f"💼 *Role:* {title}\n"
            f"🏢 *Company:* {company}\n"
            f"📍 *Location:* {location}\n"
            f"⚡ *Key Skills:* {skills}\n\n"
            f"🔗 [Direct Application Link]({url})\n"
            f"⏳ _Auto-clears in 24h to keep feed fresh_"
        )

        return self._send_telegram_message(message, job_id=str(job.get("_id") or ""))

    def send_daily_summary_alert(self, total_jobs: int, high_matches: int, candidate_name: str = "Sarthak Joshi") -> bool:
        """
        Sends a morning summary alert to Telegram after crawl completion.
        """
        if not self.is_configured():
            return False

        message = (
            f"🚀 *Daily Job Radar Complete for {candidate_name}*\n\n"
            f"📊 *Total Jobs Crawled:* {total_jobs}\n"
            f"🌟 *High Matches (≥70%):* {high_matches}\n\n"
            f"Access your dashboard to review leads and send 1-click cold emails.\n"
            f"⏳ _Auto-clears in 24h_"
        )

        return self._send_telegram_message(message)

    def _record_ttl(self, message_id: int, ttl_hours: int = 24, job_id: Optional[str] = None) -> None:
        db_instance.save_telegram_message(self.chat_id, message_id, ttl_hours=ttl_hours, job_id=job_id)
        try:
            records = []
            if TTL_FALLBACK_FILE.exists():
                records = json.loads(TTL_FALLBACK_FILE.read_text(encoding="utf-8"))
            delete_at = (datetime.datetime.now() + datetime.timedelta(hours=ttl_hours)).isoformat()
            records.append({
                "chat_id": str(self.chat_id),
                "message_id": int(message_id),
                "delete_at": delete_at,
                "deleted": False,
            })
            TTL_FALLBACK_FILE.write_text(json.dumps(records[-300:], indent=2), encoding="utf-8")
        except Exception:
            pass

    def cleanup_expired_messages(self) -> int:
        """
        Deletes Telegram messages whose 24-hour TTL has expired via Bot API deleteMessage.
        Returns the number of messages cleared.
        """
        if not self.is_configured():
            return 0

        now = datetime.datetime.now()
        to_delete: List[Dict[str, Any]] = db_instance.get_expired_telegram_messages(now)

        # Merge fallback records if DB is empty or offline
        fallback_records: List[Dict[str, Any]] = []
        if TTL_FALLBACK_FILE.exists():
            try:
                fallback_records = json.loads(TTL_FALLBACK_FILE.read_text(encoding="utf-8"))
                seen_ids = {(str(m["chat_id"]), int(m["message_id"])) for m in to_delete}
                for rec in fallback_records:
                    if rec.get("deleted"):
                        continue
                    try:
                        del_dt = datetime.datetime.fromisoformat(rec["delete_at"])
                    except Exception:
                        continue
                    key = (str(rec["chat_id"]), int(rec["message_id"]))
                    if del_dt <= now and key not in seen_ids:
                        to_delete.append(rec)
                        seen_ids.add(key)
            except Exception:
                fallback_records = []

        if not to_delete:
            return 0

        cleared = 0
        delete_url = f"https://api.telegram.org/bot{self.bot_token}/deleteMessage"
        cleared_keys = set()
        for item in to_delete:
            cid = str(item.get("chat_id") or self.chat_id)
            mid = int(item["message_id"])
            try:
                res = requests.post(delete_url, json={"chat_id": cid, "message_id": mid}, timeout=6)
                ok = res.status_code == 200 or "message to delete not found" in res.text.lower() or "message can't be deleted" in res.text.lower()
                if ok:
                    db_instance.mark_telegram_message_deleted(cid, mid)
                    cleared_keys.add((cid, mid))
                    cleared += 1
            except Exception as e:
                logger.debug(f"Telegram deleteMessage error for {mid}: {e}")

        if cleared_keys and fallback_records:
            try:
                for rec in fallback_records:
                    if (str(rec.get("chat_id")), int(rec.get("message_id", 0))) in cleared_keys:
                        rec["deleted"] = True
                TTL_FALLBACK_FILE.write_text(json.dumps(fallback_records[-300:], indent=2), encoding="utf-8")
            except Exception:
                pass

        if cleared:
            logger.info(f"Telegram 24h TTL cleanup removed {cleared} expired message(s).")
        return cleared

    def _send_telegram_message(self, text: str, job_id: Optional[str] = None, ttl_hours: int = 24) -> bool:
        try:
            api_url = f"https://api.telegram.org/bot{self.bot_token}/sendMessage"
            payload = {
                "chat_id": self.chat_id,
                "text": text,
                "parse_mode": "Markdown",
                "disable_web_page_preview": False
            }
            res = requests.post(api_url, json=payload, timeout=8)
            if res.status_code == 200:
                data = res.json()
                msg_id = (data.get("result") or {}).get("message_id")
                if msg_id is not None:
                    self._record_ttl(int(msg_id), ttl_hours=ttl_hours, job_id=job_id)
                logger.info(f"Telegram alert delivered successfully (24h auto-delete scheduled, msg_id={msg_id}).")
                return True
            else:
                logger.warning(f"Telegram API responded with {res.status_code}: {res.text}")
                return False
        except Exception as e:
            logger.error(f"Failed to dispatch Telegram notification: {e}")
            return False
