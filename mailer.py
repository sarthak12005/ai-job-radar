import base64
import datetime
import html as html_mod  # SEC-07: for escaping untrusted data in HTML emails
import smtplib
from email import encoders
from email.mime.base import MIMEBase
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from pathlib import Path
from typing import Any, Dict, List, Optional

import requests

import config
from logger_config import get_logger

logger = get_logger("Mailer")


class Mailer:
    def __init__(self):
        self.server = config.SMTP_SERVER
        self.port = config.SMTP_PORT
        self.sender_email = config.SENDER_EMAIL
        self.sender_password = config.SENDER_PASSWORD
        self.recipient_email = config.RECIPIENT_EMAIL

        self.gmail_client_id = getattr(config, "GMAIL_CLIENT_ID", "")
        self.gmail_client_secret = getattr(config, "GMAIL_CLIENT_SECRET", "")
        self.gmail_refresh_token = getattr(config, "GMAIL_REFRESH_TOKEN", "")
        self.gmail_sender_email = getattr(config, "GMAIL_SENDER_EMAIL", self.sender_email)

    def is_gmail_api_configured(self) -> bool:
        return bool(
            self.gmail_client_id
            and self.gmail_client_secret
            and self.gmail_refresh_token
        )

    def is_smtp_configured(self) -> bool:
        return bool(self.sender_password and self.sender_password.strip())

    def get_active_transport(self) -> str:
        if self.is_gmail_api_configured():
            return "gmail_api"
        if self.is_smtp_configured():
            return "smtp"
        return "none"

    def _get_gmail_access_token(self) -> str:
        resp = requests.post(
            "https://oauth2.googleapis.com/token",
            data={
                "client_id": self.gmail_client_id,
                "client_secret": self.gmail_client_secret,
                "refresh_token": self.gmail_refresh_token,
                "grant_type": "refresh_token",
            },
            timeout=15,
        )
        if resp.status_code != 200:
            raise RuntimeError(f"Gmail OAuth2 token refresh failed ({resp.status_code}): {resp.text[:200]}")
        token = resp.json().get("access_token")
        if not token:
            raise RuntimeError("Gmail OAuth2 response missing access_token")
        return token

    def _send_via_gmail_api(self, msg: MIMEMultipart) -> Dict[str, Any]:
        access_token = self._get_gmail_access_token()
        raw_bytes = msg.as_bytes()
        raw_b64 = base64.urlsafe_b64encode(raw_bytes).decode("ascii")

        resp = requests.post(
            "https://gmail.googleapis.com/gmail/v1/users/me/messages/send",
            headers={
                "Authorization": f"Bearer {access_token}",
                "Content-Type": "application/json",
            },
            json={"raw": raw_b64},
            timeout=25,
        )
        if resp.status_code not in (200, 201):
            raise RuntimeError(f"Gmail API send failed ({resp.status_code}): {resp.text[:240]}")

        payload = resp.json()
        return {
            "success": True,
            "transport": "gmail_api",
            "message_id": payload.get("id", ""),
        }

    def _send_via_smtp(self, msg: MIMEMultipart, to_addrs: List[str]) -> Dict[str, Any]:
        with smtplib.SMTP(self.server, self.port) as s:
            s.ehlo()
            s.starttls()
            s.ehlo()
            s.login(self.sender_email, self.sender_password)
            s.sendmail(self.sender_email, to_addrs, msg.as_string())
        return {"success": True, "transport": "smtp"}

    def _dispatch_mime(self, msg: MIMEMultipart, to_addrs: List[str]) -> Dict[str, Any]:
        if self.is_gmail_api_configured():
            try:
                res = self._send_via_gmail_api(msg)
                logger.info(f"Email delivered via Gmail API to {', '.join(to_addrs)} (id={res.get('message_id')})")
                return res
            except Exception as api_err:
                logger.error(f"Gmail API dispatch failed: {api_err}")
                if not self.is_smtp_configured():
                    return {"success": False, "error": str(api_err)}
                logger.warning("Falling back to Gmail SMTP...")

        if self.is_smtp_configured():
            try:
                res = self._send_via_smtp(msg, to_addrs)
                logger.info(f"Email delivered via SMTP to {', '.join(to_addrs)}")
                return res
            except Exception as smtp_err:
                logger.error(f"SMTP dispatch failed: {smtp_err}")
                return {"success": False, "error": str(smtp_err)}

        return {
            "success": False,
            "error": "No email transport configured. Set Gmail API OAuth2 (GMAIL_CLIENT_ID/SECRET/REFRESH_TOKEN) or SENDER_PASSWORD in .env.",
        }

    def send_daily_report(
        self, excel_path: Path, jobs: List[Dict[str, Any]], candidate_name: str = "Sarthak Joshi"
    ) -> bool:
        """
        Sends daily job report email with HTML summary and attached Excel workbook.
        Uses Gmail API OAuth2 if configured, otherwise falls back to SMTP.
        """
        today_str = datetime.date.today().strftime("%d %b %Y")
        sorted_jobs = sorted(jobs, key=lambda j: j.get("match_score", 0), reverse=True)
        top_matches = [j for j in sorted_jobs if j.get("match_score", 0) >= 60][:10]

        subject = f"Daily Job Matches ({len(jobs)} Found) for {candidate_name} — {today_str}"

        html_content = f"""
        <!DOCTYPE html>
        <html>
        <head>
            <style>
                body {{ font-family: 'Segoe UI', Arial, sans-serif; color: #333; line-height: 1.6; background-color: #f7fafc; padding: 20px; }}
                .container {{ max-width: 800px; margin: 0 auto; background: #ffffff; border-radius: 8px; overflow: hidden; border: 1px solid #e2e8f0; }}
                .header {{ background: #1F4E79; color: #ffffff; padding: 24px; text-align: center; }}
                .header h1 {{ margin: 0; font-size: 22px; }}
                .header p {{ margin: 6px 0 0; font-size: 14px; opacity: 0.9; }}
                .kpi-row {{ display: flex; justify-content: space-around; padding: 16px; background: #ebf8fa; border-bottom: 1px solid #e2e8f0; text-align: center; }}
                .kpi-item {{ padding: 0 10px; }}
                .kpi-val {{ font-size: 22px; font-weight: bold; color: #1F4E79; }}
                .kpi-label {{ font-size: 12px; color: #4a5568; text-transform: uppercase; }}
                .content {{ padding: 24px; }}
                table {{ width: 100%; border-collapse: collapse; margin-top: 16px; }}
                th {{ background: #f1f5f9; color: #334155; text-align: left; padding: 10px; font-size: 13px; border-bottom: 2px solid #cbd5e1; }}
                td {{ padding: 10px; font-size: 13px; border-bottom: 1px solid #f1f5f9; }}
                .badge-green {{ background: #def7ec; color: #03543f; padding: 3px 8px; border-radius: 12px; font-weight: bold; font-size: 12px; }}
                .badge-blue {{ background: #e1effe; color: #1e429f; padding: 3px 8px; border-radius: 12px; font-weight: bold; font-size: 12px; }}
                .btn-apply {{ background: #1F4E79; color: #ffffff; text-decoration: none; padding: 6px 12px; border-radius: 4px; font-size: 12px; font-weight: bold; display: inline-block; }}
                .footer {{ padding: 16px 24px; background: #f8fafc; color: #64748b; font-size: 12px; text-align: center; border-top: 1px solid #e2e8f0; }}
            </style>
        </head>
        <body>
            <div class="container">
                <div class="header">
                    <h1>Today's Curated Job Matches</h1>
                    <p>Automated Daily Briefing for <strong>{html_mod.escape(candidate_name)}</strong></p>
                </div>
                <div class="kpi-row">
                    <div class="kpi-item"><div class="kpi-val">{len(jobs)}</div><div class="kpi-label">Total Jobs</div></div>
                    <div class="kpi-item"><div class="kpi-val">{len(top_matches)}</div><div class="kpi-label">High Matches</div></div>
                    <div class="kpi-item"><div class="kpi-val">24-48h</div><div class="kpi-label">Freshness</div></div>
                </div>
                <div class="content">
                    <p>Good morning {html_mod.escape(candidate_name)},</p>
                    <p>Attached is today's verified job report matching your Node.js, NestJS, TypeScript, PostgreSQL, and Redis profile.</p>
                    <table>
                        <thead>
                            <tr><th>Match</th><th>Role</th><th>Company</th><th>Location</th><th>Action</th></tr>
                        </thead>
                        <tbody>
        """

        for j in top_matches:
            score = j.get("match_score", 0)
            badge_class = "badge-green" if score >= 75 else "badge-blue"
            raw_url = str(j.get("url", "#"))
            safe_url = html_mod.escape(raw_url) if raw_url.startswith(("http://", "https://")) else "#"
            title = html_mod.escape(str(j.get("title", "")))
            company = html_mod.escape(str(j.get("company", "")))
            summary = html_mod.escape(str(j.get("match_summary", "")))
            location = html_mod.escape(str(j.get("location", "Remote")))
            html_content += f"""
                            <tr>
                                <td><span class="{badge_class}">{score}%</span></td>
                                <td><strong>{title}</strong><br><small style="color: #64748b;">{summary}</small></td>
                                <td>{company}</td>
                                <td>{location}</td>
                                <td><a href="{safe_url}" class="btn-apply" target="_blank">Direct Apply</a></td>
                            </tr>
            """

        html_content += f"""
                        </tbody>
                    </table>
                </div>
                <div class="footer">
                    Attached File: <strong>{html_mod.escape(excel_path.name if excel_path else '')}</strong>
                </div>
            </div>
        </body>
        </html>
        """

        sender = self.gmail_sender_email if self.is_gmail_api_configured() else self.sender_email
        msg = MIMEMultipart("alternative")
        msg["Subject"] = subject
        msg["From"] = sender
        msg["To"] = self.recipient_email
        msg.attach(MIMEText(html_content, "html"))

        if excel_path and excel_path.exists():
            with open(excel_path, "rb") as f:
                part = MIMEBase("application", "vnd.openxmlformats-officedocument.spreadsheetml.sheet")
                part.set_payload(f.read())
            encoders.encode_base64(part)
            part.add_header("Content-Disposition", f"attachment; filename=\"{excel_path.name}\"")
            msg.attach(part)

        if self.get_active_transport() == "none":
            preview_html = config.REPORTS_DIR / f"Email_Preview_{datetime.date.today().isoformat()}.html"
            preview_html.write_text(html_content, encoding="utf-8")
            logger.warning(f"No email transport configured. Saved briefing preview to {preview_html}")
            return False

        res = self._dispatch_mime(msg, [self.recipient_email])
        return bool(res.get("success"))

    def send_cold_outreach(
        self,
        to_email: str,
        subject: str,
        body: str,
        candidate_name: str = "Sarthak Joshi",
        resume_path: Optional[Path] = None,
    ) -> Dict[str, Any]:
        """
        Sends a cold outreach email to a recruiter, attaching the active PDF resume.
        Prefers Gmail API OAuth2 when configured, with SMTP fallback.
        """
        if self.get_active_transport() == "none":
            return {
                "success": False,
                "error": "No email transport configured. Add Gmail API OAuth2 credentials or SMTP password in .env.",
            }

        sender = self.gmail_sender_email if self.is_gmail_api_configured() else self.sender_email
        msg = MIMEMultipart("mixed")
        msg["Subject"] = subject
        msg["From"] = f"{candidate_name} <{sender}>"
        msg["To"] = to_email
        msg["Reply-To"] = sender

        alt = MIMEMultipart("alternative")
        html_body = html_mod.escape(body).replace("\n", "<br>")
        html_content = (
            "<html><body style=\"font-family: 'Segoe UI', Arial, sans-serif; "
            f"font-size: 14px; line-height: 1.6; color: #222;\">{html_body}</body></html>"
        )
        alt.attach(MIMEText(body, "plain", "utf-8"))
        alt.attach(MIMEText(html_content, "html", "utf-8"))
        msg.attach(alt)

        resume_p = Path(resume_path) if resume_path else config.get_active_resume_path()
        attached_name: Optional[str] = None
        if resume_p.exists() and resume_p.is_file():
            with open(resume_p, "rb") as f:
                part = MIMEBase("application", "pdf")
                part.set_payload(f.read())
            encoders.encode_base64(part)
            part.add_header("Content-Disposition", f"attachment; filename=\"{resume_p.name}\"")
            msg.attach(part)
            attached_name = resume_p.name
        else:
            logger.warning(f"Active resume not found at {resume_p}; sending outreach without PDF attachment.")

        res = self._dispatch_mime(msg, [to_email])
        if res.get("success"):
            transport = res.get("transport", "unknown")
            logger.info(
                f"Cold outreach sent via {transport} to {to_email} (resume={attached_name or 'none'})"
            )
            return {
                "success": True,
                "transport": transport,
                "resume_used": attached_name,
                "message_id": res.get("message_id"),
                "message": f"Email delivered to {to_email} via {transport.upper()}"
                + (f" with {attached_name}" if attached_name else ""),
            }
        return res
