"""Application configuration.

All secrets come from environment variables. Locally they are loaded from a
.env file (never committed). On Render they are set in the dashboard.
"""
import os
from datetime import timedelta

from dotenv import load_dotenv

load_dotenv()


class Config:
    SECRET_KEY = os.environ.get("SECRET_KEY")
    DATABASE_URL = os.environ.get("DATABASE_URL")

    # Session cookie hardening
    SESSION_COOKIE_HTTPONLY = True          # JavaScript cannot read the cookie (limits XSS damage)
    SESSION_COOKIE_SAMESITE = "Lax"         # Cookie not sent on cross-site POSTs (CSRF defence in depth)
    SESSION_COOKIE_SECURE = True            # Cookie only sent over HTTPS
    REMEMBER_COOKIE_HTTPONLY = True
    REMEMBER_COOKIE_SECURE = True
    REMEMBER_COOKIE_SAMESITE = "Lax"
    REMEMBER_COOKIE_DURATION = timedelta(days=14)   # Flask-Login's default is a year

    # Reject request bodies larger than 1 MB (returns 413)
    MAX_CONTENT_LENGTH = 1 * 1024 * 1024

    # Rate limiter storage. memory:// is fine for one Gunicorn worker on the
    # free tier; with several workers each keeps its own count.
    RATELIMIT_STORAGE_URI = os.environ.get("RATELIMIT_STORAGE_URI", "memory://")
    RATELIMIT_HEADERS_ENABLED = True

    # Talisman forces HTTPS and sets security headers in production
    FORCE_HTTPS = True

    # Times are stored as timestamptz (UTC) and shown in this zone.
    APP_TIMEZONE = os.environ.get("APP_TIMEZONE", "Asia/Tashkent")

    DB_POOL_MIN = int(os.environ.get("DB_POOL_MIN", 1))
    DB_POOL_MAX = int(os.environ.get("DB_POOL_MAX", 5))


class DevelopmentConfig(Config):
    DEBUG = True
    SESSION_COOKIE_SECURE = False           # Local dev runs on plain http://localhost
    REMEMBER_COOKIE_SECURE = False
    FORCE_HTTPS = False


class TestingConfig(Config):
    TESTING = True
    SECRET_KEY = "test-secret-key"
    DATABASE_URL = os.environ.get("TEST_DATABASE_URL")
    WTF_CSRF_ENABLED = False                # Tests post forms directly
    SESSION_COOKIE_SECURE = False
    REMEMBER_COOKIE_SECURE = False
    FORCE_HTTPS = False


class ProductionConfig(Config):
    pass


CONFIGS = {
    "development": DevelopmentConfig,
    "testing": TestingConfig,
    "production": ProductionConfig,
}
