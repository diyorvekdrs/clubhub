"""Application factory: builds and configures the Flask app."""
import logging
import os
from pathlib import Path
from zoneinfo import ZoneInfo

import click
import segno
from flask import Flask
from flask.logging import default_handler
from markupsafe import Markup
from werkzeug.middleware.proxy_fix import ProxyFix

from config import CONFIGS

from . import db
from .errors import error_response, register_error_handlers
from .extensions import csrf, limiter, login_manager, talisman
from .middleware import register_middleware
from .models import User

ROOT = Path(__file__).resolve().parent.parent

# Content Security Policy: the browser only runs scripts and styles from our
# own origin and the Bootstrap/Chart.js CDN. Injected <script> tags from
# anywhere else are blocked, which is a second line of defence against XSS.
CSP = {
    "default-src": "'self'",
    "script-src": ["'self'", "https://cdn.jsdelivr.net"],
    "style-src": ["'self'", "https://cdn.jsdelivr.net"],
    "font-src": ["'self'", "https://cdn.jsdelivr.net"],
    "img-src": ["'self'", "data:", "https:"],
    "connect-src": "'self'",
    "frame-ancestors": "'none'",
    "form-action": "'self'",
    "base-uri": "'self'",
}


def create_app(config_name=None):
    config_name = config_name or os.environ.get("FLASK_CONFIG", "production")
    app = Flask(__name__)
    app.config.from_object(CONFIGS[config_name])

    if not app.config.get("SECRET_KEY"):
        raise RuntimeError("SECRET_KEY is not set. Copy .env.example to .env and fill it in.")

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    app.logger.setLevel(logging.INFO)
    # Show connection-pool errors (e.g. why the DB is unreachable) in the same log as the app
    pool_log = logging.getLogger("psycopg")
    pool_log.setLevel(logging.INFO)
    if default_handler not in pool_log.handlers:
        pool_log.addHandler(default_handler)

    # Render terminates TLS at its proxy and forwards plain HTTP to Gunicorn,
    # adding X-Forwarded-For / X-Forwarded-Proto. ProxyFix trusts one proxy
    # hop so Flask sees the real client IP and knows the request was HTTPS.
    app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1)

    db.init_pool(app)

    login_manager.init_app(app)
    csrf.init_app(app)
    limiter.init_app(app)
    talisman.init_app(
        app,
        force_https=app.config["FORCE_HTTPS"],
        strict_transport_security=app.config["FORCE_HTTPS"],
        session_cookie_secure=app.config["SESSION_COOKIE_SECURE"],
        content_security_policy=CSP,
        referrer_policy="strict-origin-when-cross-origin",
        frame_options="DENY",                # match the CSP's frame-ancestors 'none'
    )

    @login_manager.user_loader
    def load_user(user_id):
        return User.get(int(user_id))

    @login_manager.unauthorized_handler
    def unauthorized():
        # API callers get 401 JSON; browsers get redirected to the login page
        from flask import redirect, request, url_for
        if request.path.startswith("/api/"):
            return error_response(401)
        return redirect(url_for("auth.login", next=request.path))

    register_middleware(app)
    register_error_handlers(app)

    from . import main
    from .api import bp as api_bp
    from .auth import bp as auth_bp
    from .events import bp as events_bp

    app.register_blueprint(main.bp)
    app.register_blueprint(auth_bp)
    app.register_blueprint(events_bp)
    app.register_blueprint(api_bp)

    tz = ZoneInfo(app.config["APP_TIMEZONE"])

    @app.template_filter("local")
    def local_time(dt, fmt="%a %d %b, %H:%M"):
        return dt.astimezone(tz).strftime(fmt) if dt else ""

    @app.template_filter("qr")
    def qr_svg(code, title="QR ticket"):
        # White background so it still scans when the page is in dark mode.
        svg = segno.make(str(code), error="m").svg_inline(scale=5, dark="#000", light="#fff", title=title)
        return Markup(svg)

    register_cli(app)
    return app


def register_cli(app):

    @app.cli.command("init-db")
    @click.option("--yes", is_flag=True, help="Skip the confirmation prompt.")
    def init_db(yes):
        """Drop and recreate all tables from db/schema.sql."""
        if not yes:
            click.confirm("This DELETES all data in the database. Continue?", abort=True)
        db.run_sql_file(ROOT / "db" / "schema.sql")
        click.echo("Database schema created.")

    @app.cli.command("seed-db")
    def seed_db():
        """Insert sample users, clubs, events and registrations."""
        from db.seed import seed
        counts = seed()
        click.echo("Seeded: " + ", ".join(f"{n} {t}" for t, n in counts.items()))
