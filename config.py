import os
from pathlib import Path
from dotenv import load_dotenv

# Load .env file
BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")

# Candidate Profile Defaults
CANDIDATE_NAME = os.getenv("CANDIDATE_NAME", "Sarthak Joshi")
CANDIDATE_EMAIL = os.getenv("CANDIDATE_EMAIL", "sarthakjoshi12005@gmail.com")
CANDIDATE_PHONE = os.getenv("CANDIDATE_PHONE", "+91 9325619172")
RESUME_PATH = os.getenv("RESUME_PATH", str(BASE_DIR / "sarthak_joshi_fullstack_developer_nov_2026.pdf"))

# Vercel / Serverless Environment Detection
IS_VERCEL = bool(os.getenv("VERCEL") or os.getenv("AWS_LAMBDA_FUNCTION_NAME"))
CRON_SECRET = os.getenv("CRON_SECRET", "")
ADMIN_API_KEY = os.getenv("ADMIN_API_KEY", "")  # Security: required for destructive endpoints

# Email / SMTP Settings
SMTP_SERVER = os.getenv("SMTP_SERVER", "smtp.gmail.com")
SMTP_PORT = int(os.getenv("SMTP_PORT", "587"))
SENDER_EMAIL = os.getenv("SENDER_EMAIL", CANDIDATE_EMAIL)
SENDER_PASSWORD = os.getenv("SENDER_PASSWORD", "")  # Gmail App Password (16 chars)
RECIPIENT_EMAIL = os.getenv("RECIPIENT_EMAIL", CANDIDATE_EMAIL)

# Gmail API OAuth2 Settings (Direct HTTPS send without SMTP port 587)
GMAIL_CLIENT_ID = os.getenv("GMAIL_CLIENT_ID", "")
GMAIL_CLIENT_SECRET = os.getenv("GMAIL_CLIENT_SECRET", "")
GMAIL_REFRESH_TOKEN = os.getenv("GMAIL_REFRESH_TOKEN", "")
GMAIL_SENDER_EMAIL = os.getenv("GMAIL_SENDER_EMAIL", SENDER_EMAIL)

# Firecrawl Settings
FIRECRAWL_API_KEY = os.getenv("FIRECRAWL_API_KEY", "")
FIRECRAWL_API_URL = os.getenv("FIRECRAWL_API_URL", "https://api.firecrawl.dev")

# Match Score Threshold
MIN_MATCH_SCORE = int(os.getenv("MIN_MATCH_SCORE", "70"))

# Freshness & Text Extraction Thresholds (Default 2 days = 24-48h fresh jobs)
MAX_JOB_AGE_DAYS = int(os.getenv("MAX_JOB_AGE_DAYS", "2"))
MAX_ATS_JOB_AGE_DAYS = int(os.getenv("MAX_ATS_JOB_AGE_DAYS", "2"))
MAX_JD_CHAR_LIMIT = int(os.getenv("MAX_JD_CHAR_LIMIT", "5000"))

# Anti-Noise & Anti-Fraud Filtering Rules
NON_JOB_DOMAINS = [
    "youtube.com", "youtu.be", "medium.com", "dev.to", "hashnode.dev",
    "reddit.com", "quora.com", "stackoverflow.com", "github.com",
    "udemy.com", "coursera.org", "geeksforgeeks.org", "tutorialspoint.com",
    "w3schools.com", "instagram.com", "facebook.com", "twitter.com", "x.com",
    "tiktok.com", "javabykiran.com", "qspiders.com", "jspiders.com"
]

AGGREGATOR_LISTING_DOMAINS = [
    "naukri.com", "indeed.com", "in.indeed.com", "simplyhired.co.in", "simplyhired.com",
    "glassdoor.co.in", "glassdoor.com", "ambitionbox.com", "jobleads.com",
    "myinternships.in", "techreferrals.in", "startup.jobs", "weekday.works",
    "hiredoor.in", "shine.com", "timesjobs.com", "foundit.in", "monsterindia.com",
    "freshersworld.com", "internshala.com", "jooble.org", "adzuna.in", "trovit.co.in",
    "hirist.tech", "hirist.com", "iitjobs.com", "devsunite.com"
]

FRAUD_OR_SPAM_PHRASES = [
    "registration fee", "security deposit", "refundable deposit", "training fee",
    "pay to apply", "pay for laptop", "processing fee", "pay after placement",
    "100% placement guarantee", "work from home earn daily", "no skills needed",
    "telegram me @", "whatsapp only for job", "daily payout typing", "form filling job",
    "ad posting job", "data entry earn"
]

# AI & LLM Pitch Generation (Gemini API)
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "")

# Real-Time Mobile Push Alerts (Telegram Bot)
TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "")
TELEGRAM_CHAT_ID = os.getenv("TELEGRAM_CHAT_ID", "")

# Crawl & Filter Settings
TARGET_ROLES = [
    "Backend Developer",
    "Node.js Developer",
    "NestJS Developer",
    "Full Stack Developer",
    "Software Engineer - Backend",
    "API Developer",
    "TypeScript Developer",
    "Software Engineer"
]

DEFAULT_TARGET_COUNTRY = "India"
DEFAULT_TARGET_STATE = "All India"

SUPPORTED_LOCATIONS = {
    "India": {
        "code": "IN",
        "name": "India 🇮🇳",
        "states": [
            "All India",
            "Pune (Maharashtra)",
            "Bangalore (Karnataka)",
            "Mumbai (Maharashtra)",
            "Hyderabad (Telangana)",
            "Delhi NCR (Noida / Gurgaon)",
            "Chennai (Tamil Nadu)",
            "Remote (India)"
        ],
        "keywords": ["india", "pune", "bangalore", "bengaluru", "mumbai", "hyderabad", "noida", "gurgaon", "gurugram", "delhi", "chennai"]
    },
    "United States": {
        "code": "US",
        "name": "United States 🇺🇸",
        "states": [
            "All US",
            "San Francisco / Bay Area",
            "New York",
            "Austin (Texas)",
            "Seattle (Washington)",
            "Remote (US)"
        ],
        "keywords": ["united states", "usa", "us-remote", "remote in us", "san francisco", "chicago", "seattle", "austin", "new york", "california", "texas"]
    },
    "Europe": {
        "code": "EU",
        "name": "Europe / UK 🇪🇺",
        "states": [
            "All Europe",
            "London (UK)",
            "Berlin (Germany)",
            "Amsterdam (Netherlands)",
            "Spain / Barcelona",
            "Poland",
            "Remote (Europe)"
        ],
        "keywords": ["europe", "uk", "united kingdom", "london", "berlin", "germany", "amsterdam", "netherlands", "spain", "barcelona", "poland", "costa rica"]
    },
    "Remote": {
        "code": "REMOTE",
        "name": "Worldwide Remote 🌐",
        "states": [
            "Any Remote",
            "Global / Worldwide",
            "APAC",
            "EMEA",
            "Americas"
        ],
        "keywords": ["worldwide", "anywhere", "global", "telecommute", "work from home"]
    }
}

def detect_country(location_str: str) -> str:
    """Classifies a raw location string into a normalized country category."""
    loc = (location_str or "").lower()
    if any(k in loc for k in ["india", "pune", "bangalore", "bengaluru", "mumbai", "hyderabad", "noida", "gurgaon", "gurugram", "delhi", "chennai"]):
        return "India"
    if any(k in loc for k in ["united states", "usa", "us-remote", "remote in us", "san francisco", "chicago", "seattle", "austin", "new york", "canada", "toronto"]):
        return "United States"
    if any(k in loc for k in ["uk", "united kingdom", "london", "germany", "berlin", "spain", "barcelona", "poland", "amsterdam", "netherlands", "europe", "costa rica"]):
        return "Europe"
    if any(k in loc for k in ["worldwide", "anywhere", "remote", "global"]):
        return "Remote"
    return "Other"

TARGET_LOCATIONS = [
    "Pune",
    "Bangalore",
    "Bengaluru",
    "Mumbai",
    "Hyderabad",
    "Noida",
    "Gurgaon",
    "Gurugram",
    "Delhi NCR",
    "Remote",
    "India",
    "Hybrid"
]

CORE_SKILLS = [
    "Node.js", "NestJS", "TypeScript", "JavaScript", "Express.js",
    "PostgreSQL", "MongoDB", "MySQL", "Prisma", "Prisma ORM",
    "Redis", "BullMQ", "REST APIs", "REST API", "WebSockets",
    "Docker", "AWS", "Azure", "Git", "System Design", "Microservices",
    "React.js", "Next.js", "Nginx", "Docker Compose", "GitLab CI/CD", "Razorpay"
]

MIN_EXPERIENCE_YEARS = 0
MAX_EXPERIENCE_YEARS = 3.5

# Paths (Serverless uses /tmp for writeable storage)
if IS_VERCEL:
    REPORTS_DIR = Path("/tmp/reports")
    LOGS_DIR = Path("/tmp/logs")
    RESUMES_DIR = Path("/tmp/resumes")
else:
    REPORTS_DIR = BASE_DIR / "reports"
    LOGS_DIR = BASE_DIR / "logs"
    RESUMES_DIR = BASE_DIR / "resumes"

REPORTS_DIR.mkdir(parents=True, exist_ok=True)
LOGS_DIR.mkdir(parents=True, exist_ok=True)
RESUMES_DIR.mkdir(parents=True, exist_ok=True)

ACTIVE_RESUME_FILE = RESUMES_DIR / "active_resume.txt"
CAREER_SITES_FILE = RESUMES_DIR / "career_sites.json"


def get_active_resume_path() -> Path:
    """Returns the currently selected active resume PDF path, falling back to RESUME_PATH."""
    if ACTIVE_RESUME_FILE.exists():
        try:
            saved = ACTIVE_RESUME_FILE.read_text(encoding="utf-8").strip()
            if saved:
                p = Path(saved)
                if not p.is_absolute():
                    p = BASE_DIR / p
                if p.exists() and p.is_file():
                    return p
        except Exception:
            pass
    return Path(RESUME_PATH)


def set_active_resume_path(path: Path) -> Path:
    """Persists the active resume PDF path."""
    resolved = Path(path).resolve()
    try:
        rel = resolved.relative_to(BASE_DIR.resolve())
        ACTIVE_RESUME_FILE.write_text(str(rel), encoding="utf-8")
    except ValueError:
        ACTIVE_RESUME_FILE.write_text(str(resolved), encoding="utf-8")
    return resolved

